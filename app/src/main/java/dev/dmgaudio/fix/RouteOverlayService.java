package dev.dmgaudio.fix;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.content.Context;
import android.content.ComponentCallbacks;
import android.content.res.Configuration;
import android.graphics.PixelFormat;
import android.graphics.Point;
import android.graphics.Insets;
import android.graphics.Rect;
import android.os.Handler;
import android.os.Build;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.hardware.display.DisplayManager;
import android.provider.Settings;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.Display;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.WindowManager;
import android.view.WindowInsets;
import android.view.WindowMetrics;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Optional route monitor. The tile only reads; its EQ button opens {@link OverlayEq}, which changes
 * the Speaker EQ only when the user moves a fader, picks a preset or switches it.
 */
public final class RouteOverlayService extends Service {
    private static final String CHANNEL = "speaker-route";
    private static final String STOP = "dev.dmgaudio.fix.STOP_ROUTE_OVERLAY";
    /** From the themed volume bar: open the Speaker EQ panel, with or without the tile on screen. */
    static final String OPEN_EQ = "dev.dmgaudio.fix.OPEN_EQ_PANEL";
    /** From the user's own buttons: the visualiser at once, with no panel before or after it. */
    static final String OPEN_VISUALISER = "dev.dmgaudio.fix.OPEN_VISUALISER";
    private static final int NOTIFICATION_ID = 17;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private WindowManager windows;
    private Context overlayContext;
    private WindowManager.LayoutParams position;
    private int appliedX = Integer.MIN_VALUE, appliedY = Integer.MIN_VALUE, appliedWidth;
    private FrameLayout tile;
    private TextView title;
    private TextView detail;
    private TextView refreshHint;
    private boolean stopped;
    private boolean inFlight;
    private boolean shown; // A real answer is on the tile.
    private int busyStreak;
    private int failStreak;
    private int lastEqPath = -1;
    /** What the panel says about the path it opened on, or null; see RouteOverlayStatus.openedNote. */
    private String lastEqNote;
    /** A look for the panel without the tile that found no real answer is taken again, this often and after this long: about 4 s. */
    /**
     * How long a look asked for by the user waits its turn. The panel's own first read of the EQ can
     * hold the app's audio commands for five seconds and more (seen on the Pocket DMG, 2026-12-26:
     * 5.5 s), and a look that gave up after 3.6 s never ran at all.
     */
    static final long OPEN_WAIT_MS = 10000;
    static final long OPEN_BUSY_WAIT_MS = 400;
    private FrameLayout cover;
    private OverlayEq eqPanel;
    // Started for the panel alone: no tile, and the service ends when the panel closes.
    private boolean panelOnly;
    // The one route read before the panel opens without the tile is still running.
    private boolean opening;
    /** Failed reads in a row kept off the tile: a single one is retried, a repeated one is shown. */
    private static final int FAIL_LIMIT = 1;
    private static final int TILE_WIDTH = 264;
    // A read-only check through the app's open root shell; no new root request each time.
    private static final long REFRESH_MS = 3000;
    private static final long BUSY_RETRY_MS = 700;
    private static final int BUSY_LIMIT = 8;
    /**
     * Once a real answer is shown, a busy lock never replaces it: the tile looks again on this
     * beat, off the Speaker EQ worker's three seconds, and says the answer is out of date only
     * when none came for {@link #STALE_AFTER_MS}.
     */
    private static final long SHOWN_BUSY_RETRY_MS = 1300;
    private static final long STALE_AFTER_MS = 30_000;
    private long answeredAt;
    private RootClient root;
    private Palette themed;
    private boolean keepPlace;
    private int placeX, placeY;
    private final ComponentCallbacks windowChanges = new ComponentCallbacks() {
        @Override public void onConfigurationChanged(Configuration configuration) {
            handler.post(RouteOverlayService.this::clampAndUpdate);
        }
        @Override public void onLowMemory() { }
    };

    @Override public void onCreate() {
        super.onCreate();
        Ui.loadTheme(this); // The service can start in a process that has not shown the app yet.
        root = new RootClient(this);
        Display display = getSystemService(DisplayManager.class).getDisplay(Display.DEFAULT_DISPLAY);
        Context displayContext = createDisplayContext(display);
        overlayContext = Build.VERSION.SDK_INT >= 30
                ? displayContext.createWindowContext(WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY, null)
                : displayContext;
        windows = overlayContext.getSystemService(WindowManager.class);
        overlayContext.registerComponentCallbacks(windowChanges);
        try {
            android.media.AudioManager audio = getSystemService(android.media.AudioManager.class);
            if (audio != null) audio.registerAudioDeviceCallback(outputs, handler);
        } catch (RuntimeException unavailable) {
            // Without it the panel still decides at opening, as before.
        }
        NotificationManager manager = getSystemService(NotificationManager.class);
        NotificationChannel channel = new NotificationChannel(CHANNEL, "Speaker route overlay",
                NotificationManager.IMPORTANCE_LOW);
        channel.setDescription("Shown while the floating speaker route monitor is running.");
        channel.setSound(null, null);
        manager.createNotificationChannel(channel);
    }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        // Promotion happens immediately, including when permission was just revoked.
        startForeground(NOTIFICATION_ID, notification());
        if ((intent != null && STOP.equals(intent.getAction())) || !Settings.canDrawOverlays(this)) {
            stopSelf();
            return START_NOT_STICKY;
        }
        if (intent != null && OPEN_EQ.equals(intent.getAction())) {
            if (cover != null || opening) return START_NOT_STICKY;
            if (tile != null) {
                // The tile is on screen and knows the path that is playing.
                openEqPanel();
                return START_NOT_STICKY;
            }
            panelOnly = true;
            openOnPlayingPath();
            return START_NOT_STICKY;
        }
        if (intent != null && OPEN_VISUALISER.equals(intent.getAction())) {
            if (visualiser != null || opening) return START_NOT_STICKY;
            boolean trial = overlayContext.getSharedPreferences(EqPrefs.FILE, 0).getBoolean(VisualiserEngine.TRIAL, false);
            // Started for this alone: the service ends with the visualiser, as it does with the panel.
            if (tile == null && cover == null) panelOnly = true;
            if (!trial) {
                if (cover == null && panelOnly && tile == null) stopSelf();
                return START_NOT_STICKY;
            }
            Spectrum.checkAvailable(overlayContext, available -> {
                if (stopped) return;
                // With the panel open the visualiser takes its place and gives it back; otherwise it comes and goes alone.
                if (available && visualiser == null) openVisualiser(cover == null);
                if (visualiser == null && cover == null && panelOnly && tile == null) stopSelf();
            });
            return START_NOT_STICKY;
        }
        if (panelOnly) {
            // The tile was asked for while the panel alone is open: the panel closes, the tile comes.
            panelOnly = false;
            closeEqPanel();
        }
        if (tile == null) {
            try {
                showTile();
            } catch (RuntimeException error) {
                // The app checks the display-over-apps permission before it starts this service.
                android.util.Log.w("AudioTweaks", "Could not show the route overlay", error);
                stopSelf();
            }
        }
        // Rebooting or killing the app does not silently restart the monitor.
        return START_NOT_STICKY;
    }

    private Notification notification() {
        int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE;
        PendingIntent open = PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), flags);
        PendingIntent stop = PendingIntent.getService(this, 1,
                new Intent(this, RouteOverlayService.class).setAction(STOP), flags);
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setContentTitle("Speaker route overlay")
                .setContentText("Shows what is playing through the speakers. Tap here to open " + MainActivity.APP_NAME + ".")
                .setContentIntent(open).setOngoing(true).setOnlyAlertOnce(true)
                .addAction(new Notification.Action.Builder(null, "Stop overlay", stop).build())
                .build();
    }

    private void showTile() {
        // Text on the left; the close button sits in the top right corner, above the text.
        themed = Ui.palette();
        tile = new FrameLayout(overlayContext);
        tile.setBackground(new Ui.PixelBox(overlayContext, Palette.alpha(Ui.SURFACE, 240), Ui.STROKE, 2, 3, false));
        LinearLayout labels = new LinearLayout(overlayContext);
        labels.setOrientation(LinearLayout.VERTICAL);
        labels.setPadding(dp(12), dp(9), dp(14), dp(12));
        title = new TextView(overlayContext);
        title.setTextSize(17);
        title.setTextColor(Ui.TEXT);
        title.setTypeface(Ui.font(overlayContext, true));
        title.setMaxLines(3);
        title.setEllipsize(TextUtils.TruncateAt.END);
        // Keep the heading clear of the close button.
        title.setPadding(0, 0, dp(30), 0);
        detail = new TextView(overlayContext);
        detail.setTextSize(15);
        detail.setTypeface(Ui.font(overlayContext, false));
        detail.setLineSpacing(dp(1), 1);
        detail.setMaxLines(10);
        detail.setEllipsize(TextUtils.TruncateAt.END);
        labels.addView(title);
        LinearLayout.LayoutParams detailParams = new LinearLayout.LayoutParams(-1, -2);
        detailParams.topMargin = dp(3);
        labels.addView(detail, detailParams);
        refreshHint = new TextView(overlayContext);
        refreshHint.setTextSize(13);
        refreshHint.setTypeface(Ui.font(overlayContext, false));
        refreshHint.setTextColor(Ui.FAINT);
        refreshHint.setText("Updates by itself · Drag to move");
        LinearLayout footer = new LinearLayout(overlayContext);
        footer.setOrientation(LinearLayout.HORIZONTAL);
        footer.setGravity(Gravity.CENTER_VERTICAL);
        footer.addView(refreshHint, new LinearLayout.LayoutParams(0, -2, 1));
        // Bottom right: opens the Speaker EQ over the game.
        TextView eq = new TextView(overlayContext);
        eq.setText("EQ");
        eq.setTextSize(15);
        eq.setTypeface(Ui.font(overlayContext, true));
        eq.setTextColor(Ui.ON_ACCENT);
        eq.setGravity(Gravity.CENTER);
        eq.setBackground(new Ui.PixelBox(overlayContext, Ui.ACCENT, Ui.TEXT, 2, 2, false));
        eq.setContentDescription("Open the Speaker EQ panel");
        eq.setOnClickListener(view -> openEqPanel());
        LinearLayout.LayoutParams eqParams = new LinearLayout.LayoutParams(dp(52), dp(34));
        eqParams.setMarginStart(dp(8));
        footer.addView(eq, eqParams);
        LinearLayout.LayoutParams hintParams = new LinearLayout.LayoutParams(-1, -2);
        hintParams.topMargin = dp(4);
        labels.addView(footer, hintParams);
        labels.setContentDescription("Speaker route status. Drag to move; tap to check now.");
        labels.setOnClickListener(view -> refreshRoute(true));
        labels.setOnTouchListener(new View.OnTouchListener() {
            private float downX, downY;
            private int originX, originY;
            private boolean dragging;
            private final int slop = ViewConfiguration.get(overlayContext).getScaledTouchSlop();

            @Override public boolean onTouch(View view, MotionEvent event) {
                switch (event.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        downX = event.getRawX(); downY = event.getRawY();
                        originX = position.x; originY = position.y; dragging = false;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        float dx = event.getRawX() - downX, dy = event.getRawY() - downY;
                        if (Math.hypot(dx, dy) > slop) dragging = true;
                        if (dragging) {
                            position.x = originX + Math.round(dx);
                            position.y = originY + Math.round(dy);
                            clampAndUpdate();
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (!dragging) view.performClick();
                        return true;
                    case MotionEvent.ACTION_CANCEL: return true;
                    default: return false;
                }
            }
        });
        tile.addView(labels, new FrameLayout.LayoutParams(-1, -2));
        TextView close = new TextView(overlayContext);
        close.setText("×");
        close.setTextSize(24);
        close.setTypeface(Ui.font(overlayContext, true));
        close.setTextColor(Ui.TEXT);
        close.setGravity(Gravity.CENTER);
        close.setContentDescription("Close speaker route overlay");
        close.setOnClickListener(view -> stopSelf());
        tile.addView(close, new FrameLayout.LayoutParams(dp(40), dp(40), Gravity.TOP | Gravity.END));
        position = new WindowManager.LayoutParams(dp(TILE_WIDTH), WindowManager.LayoutParams.WRAP_CONTENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
                PixelFormat.TRANSLUCENT);
        position.gravity = Gravity.TOP | Gravity.LEFT;
        if (Build.VERSION.SDK_INT >= 30) {
            position.setFitInsetsTypes(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            position.setFitInsetsIgnoringVisibility(false);
        }
        position.x = keepPlace ? placeX : dp(8);
        position.y = keepPlace ? placeY : dp(80);
        render(RouteOverlayStatus.ready());
        tile.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            if (right - left != oldRight - oldLeft || bottom - top != oldBottom - oldTop)
                tile.post(this::clampAndUpdate);
        });
        tile.setOnApplyWindowInsetsListener((view, insets) -> {
            view.post(this::clampAndUpdate);
            return insets;
        });
        windows.addView(tile, position);
        tile.post(this::clampAndUpdate);
        refreshRoute(true);
    }

    private final Runnable refresher = () -> refreshRoute(false);

    /**
     * One read-only look at the speaker route. The tile keeps itself up to date
     * while the screen is on; tapping it checks at once.
     */
    private void refreshRoute(boolean requested) {
        if (stopped) return;
        if (!Settings.canDrawOverlays(this)) { stopSelf(); return; }
        handler.removeCallbacks(refresher);
        if (tile != null && themed != Ui.palette()) {
            // The theme was changed in the app: draw the tile again where it is.
            placeX = position.x;
            placeY = position.y;
            keepPlace = true;
            if (tile.isAttachedToWindow()) windows.removeView(tile);
            tile = null;
            shown = false;
            showTile();
            return;
        }
        if (inFlight) return; // Its answer schedules the next check.
        // An EQ write of this app holds the lock: wait for it instead of counting a miss.
        if (SystemEqPanel.OVERLAY_WRITING.get() > 0 || RootClient.writing()) {
            // The same rule as a busy answer: a shown answer is kept, but only for so long.
            if (shown && android.os.SystemClock.uptimeMillis() - answeredAt > STALE_AFTER_MS) {
                render(RouteOverlayStatus.stale());
                shown = false;
            }
            handler.postDelayed(refresher, SHOWN_BUSY_RETRY_MS);
            return;
        }
        PowerManager power = getSystemService(PowerManager.class);
        if (!requested && power != null && !power.isInteractive()) {
            // Nobody is looking: wait without waking the audio backend.
            handler.postDelayed(refresher, REFRESH_MS);
            return;
        }
        inFlight = true;
        if (!shown) render(RouteOverlayStatus.checking());
        worker.execute(() -> {
            // With USB headphones in use the tile shows their output and the Headphone EQ instead.
            boolean phones = phones();
            RootClient.Result asked = phones ? root.inspectUsbEqOverlay() : root.inspectRouteOverlay();
            // The backend says the Headphone EQ is not there: the speakers' answer is shown instead.
            final boolean refused = phones && RouteOverlayStatus.usbRefused(asked.output, asked.timedOut);
            if (refused) {
                phones = false;
                asked = root.inspectRouteOverlay();
            }
            final RootClient.Result result = asked;
            RouteOverlayStatus status = phones ? RouteOverlayStatus.usb(result.exitCode, result.output, result.timedOut)
                    : RouteOverlayStatus.parse(result.exitCode, result.output, result.timedOut);
            handler.post(() -> {
                inFlight = false;
                if (stopped) return;
                if (refused) headphonesRefused();
                boolean busy = status.state == RouteOverlayStatus.State.BUSY;
                // A read that failed once, while a real answer is shown, is retried before it is
                // shown; one that fails again is shown. Root refusal is never held back.
                boolean failed = (status.state == RouteOverlayStatus.State.ERROR
                        || status.state == RouteOverlayStatus.State.STALE) && !"Root access required".equals(status.title);
                if (failed) {
                    android.util.Log.w("AudioTweaks", "Route check failed: exit " + result.exitCode
                            + (result.timedOut ? " (timed out)" : "") + "\n" + clip(result.output));
                }
                boolean held = failed && shown && ++failStreak <= FAIL_LIMIT;
                if (!failed) failStreak = 0;
                // Another audio operation held the lock for a moment. Keep what is
                // shown and look again shortly; never ask the user to do that.
                long now = android.os.SystemClock.uptimeMillis();
                if (busy && shown) {
                    // A real answer is on the tile: keep it, unless it has grown old.
                    if (now - answeredAt > STALE_AFTER_MS) {
                        render(RouteOverlayStatus.stale());
                        shown = false;
                    }
                } else if (!held && (!busy || !shown || ++busyStreak > BUSY_LIMIT)) {
                    render(status);
                    shown = !busy && !failed;
                    if (shown) answeredAt = now;
                }
                if (!busy) busyStreak = 0;
                if (status.state == RouteOverlayStatus.State.SUPPORTED || status.state == RouteOverlayStatus.State.MIXED) {
                    lastEqPath = RouteOverlayStatus.opensOn(status, musicActive());
                    lastEqNote = RouteOverlayStatus.openedNote(status, lastEqPath);
                }
                handler.postDelayed(refresher, busy && shown ? SHOWN_BUSY_RETRY_MS
                        : busy || held ? BUSY_RETRY_MS : REFRESH_MS);
            });
        });
    }

    private static String clip(String output) {
        if (output == null) return "";
        return output.length() > 4000 ? output.substring(0, 4000) : output;
    }

    /**
     * Opens the Speaker EQ over the game: a see-through cover over the whole screen catches every
     * touch, so none reaches the game, and the panel sits in its centre, over the route tile too. Neither takes
     * the focus, so the game keeps the controller. A touch on the cover closes the panel.
     */
    private void openEqPanel() {
        if (stopped || cover != null) return;
        // The panel was asked for while the visualiser shows: it takes the visualiser's place.
        if (visualiser != null) {
            panelFollows = true;
            visualiser.close(false);
            panelFollows = false;
        }
        boolean pad = overlayContext.getSharedPreferences(EqPrefs.FILE, 0).getBoolean(EqPrefs.OVERLAY_CONTROLLER, false);
        cover = new FrameLayout(overlayContext) {
            // With the controller on: B (or Back) closes the panel once nothing inside used it,
            // so a held fader is put down first.
            /** The panel closes with the screen: nothing of it stays open, or awake, behind a dark screen. */
            @Override public void onScreenStateChanged(int screenState) {
                super.onScreenStateChanged(screenState);
                if (screenState == SCREEN_STATE_OFF) post(RouteOverlayService.this::closeEqPanel);
            }

            @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {
                int code = event.getKeyCode();
                // The panel was opened by touch, so the window is in touch mode and no control has the
                // focus: the first D-pad or A press leaves touch mode and puts it on the first fader.
                // The focus on the cover itself counts as none: A there would be a tap that closes the panel.
                View focused = findFocus();
                if ((focused == null || focused == this) && eqPanel != null && pressesIntoPanel(code)) {
                    if (event.getAction() == android.view.KeyEvent.ACTION_DOWN) eqPanel.focusFirst();
                    return true;
                }
                if (super.dispatchKeyEvent(event)) return true;
                if (code != android.view.KeyEvent.KEYCODE_BUTTON_B && code != android.view.KeyEvent.KEYCODE_BACK
                        && code != android.view.KeyEvent.KEYCODE_ESCAPE) return false;
                // B first closes the "Preamp" window when it is open, then the panel.
                if (event.getAction() == android.view.KeyEvent.ACTION_UP && (eqPanel == null || !eqPanel.back())) closeEqPanel();
                return true;
            }
        };
        cover.setBackgroundColor(Palette.alpha(Ui.SHADOW, Math.round(OverlayEq.COVER_DIM * 255)));
        cover.setOnClickListener(view -> closeEqPanel());
        // A tap closes the panel, but the controller never selects the cover: a clickable view is
        // focusable by default, and the first D-pad press gave it the focus, so A closed the panel.
        cover.setFocusable(false);
        cover.setDescendantFocusability(android.view.ViewGroup.FOCUS_AFTER_DESCENDANTS);
        eqPanel = new OverlayEq(overlayContext, root, this::closeEqPanel);
        // While USB headphones are in use the panel is the Headphone EQ's; unplugged, the Speaker EQ's as always.
        final boolean phones = phones();
        eqPanel.onRefused(this::headphonesRefused);
        View panel = eqPanel.build(phones ? OverlayEq.HEADPHONES : lastEqPath);
        if (!phones) eqPanel.noteOpening(lastEqNote);
        // The visualiser: a trial, where the device is named for it and has the sound helper.
        if (overlayContext.getSharedPreferences(EqPrefs.FILE, 0).getBoolean(VisualiserEngine.TRIAL, false)) {
            final OverlayEq asked = eqPanel;
            Spectrum.checkAvailable(overlayContext, available -> {
                if (available && eqPanel == asked && !stopped) asked.offerVisualiser(this::openVisualiser);
            });
        }
        // Opened from the volume bar, with no route tile to say what is playing: the panel offers its own "i".
        // For USB headphones it shows what the route tile would: the output's rate and the Headphone EQ.
        if (panelOnly && tile == null) {
            eqPanel.showRouteInfo(phones ? this::lookAtHeadphonesUntilAnswered : this::lookUntilAnswered);
        }
        FrameLayout.LayoutParams panelParams = new FrameLayout.LayoutParams(dp(560), -2, Gravity.CENTER);
        panelParams.setMargins(dp(12), dp(12), dp(12), dp(12));
        cover.addView(panel, panelParams);
        if (pad) eqPanel.useController();
        cover.addOnLayoutChangeListener((view, left, top, right, bottom, oldLeft, oldTop, oldRight, oldBottom) -> {
            int width = Math.min(dp(560), Math.max(1, right - left - dp(24)));
            if (panel.getLayoutParams().width != width) {
                panel.getLayoutParams().width = width;
                panel.post(panel::requestLayout);
            }
        });
        WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                // Touch only by default: not focusable, so the game keeps the controller.
                (pad ? 0 : WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE) | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        params.gravity = Gravity.TOP | Gravity.LEFT;
        // The app's own blips stay quiet while a game plays under the panel.
        Sfx.mute(true);
        try {
            windows.addView(cover, params);
        } catch (RuntimeException error) {
            android.util.Log.w("AudioTweaks", "Could not show the EQ panel", error);
            closeEqPanel();
        }
    }

    /**
     * Without the tile nothing has read the route yet: one read-only look, the same the tile
     * takes, then the panel opens on the path that is playing. When that look fails or finds no
     * supported path, the panel opens on the path used last.
     */
    /** One read-only look at what is playing: for opening the panel from the bar, and for its "i". */
    private RouteOverlayStatus lookAtRoute() {
        RootClient.Result result = root.inspectRouteOverlay();
        return RouteOverlayStatus.parse(result.exitCode, result.output, result.timedOut);
    }

    /** Android's own word on whether music is playing; false when it cannot be asked. */
    private boolean musicActive() {
        try {
            android.media.AudioManager audio = getSystemService(android.media.AudioManager.class);
            return audio != null && audio.isMusicActive();
        } catch (RuntimeException failed) {
            return false;
        }
    }

    /**
     * The look for a panel without the tile. The Speaker EQ's own worker holds the audio lock for
     * seconds at a time, and the panel's own first read holds the app's audio commands, so one look
     * often finds them taken: it is taken again every OPEN_BUSY_WAIT_MS while they are taken or
     * playback is just changing, for OPEN_WAIT_MS at most. A look that failed for good (refused root, a fault, no answer in time) is not repeated.
     * Read only, like every look.
     */
    private RouteOverlayStatus lookUntilAnswered() { return lookUntilAnswered(this::lookAtRoute); }

    private RouteOverlayStatus lookAtHeadphonesUntilAnswered() {
        return lookUntilAnswered(() -> {
            RootClient.Result result = root.inspectUsbEqOverlay();
            return RouteOverlayStatus.usbForInfo(result.exitCode, result.output, result.timedOut);
        });
    }

    /** Waits its turn behind the app's other audio commands, for OPEN_WAIT_MS at most. */
    private RouteOverlayStatus lookUntilAnswered(java.util.function.Supplier<RouteOverlayStatus> look) {
        long until = android.os.SystemClock.uptimeMillis() + OPEN_WAIT_MS;
        RouteOverlayStatus status = look.get();
        while (RouteOverlayStatus.worthAgain(status) && !stopped && android.os.SystemClock.uptimeMillis() < until) {
            android.os.SystemClock.sleep(OPEN_BUSY_WAIT_MS);
            status = look.get();
        }
        return status;
    }

    /** The headphone backend said the Headphone EQ is not there; forgotten when an output is plugged in or pulled. */
    private boolean headphonesRefused;

    /** USB headphones are in use and their EQ is there: the tile and the panel are theirs. */
    private boolean phones() { return !headphonesRefused && HeadphoneEqPanel.inUse(this); }

    private void headphonesRefused() {
        if (stopped || headphonesRefused) return;
        headphonesRefused = true;
        turnPanel();
    }

    /** The panel is closing only to open again for the other output: the service stays. */
    private boolean turning;

    /** An open panel that shows the wrong output is opened again for the right one. */
    private void turnPanel() {
        if (stopped || cover == null || eqPanel == null || eqPanel.headphones() == phones()) return;
        turning = true;
        closeEqPanel();
        turning = false;
        if (tile != null) openEqPanel(); else openOnPlayingPath();
    }

    /** Plugged in or pulled while the panel is open: it follows at once, with no tap. */
    private final android.media.AudioDeviceCallback outputs = new android.media.AudioDeviceCallback() {
        @Override public void onAudioDevicesAdded(android.media.AudioDeviceInfo[] added) { outputsChanged(); }
        @Override public void onAudioDevicesRemoved(android.media.AudioDeviceInfo[] removed) { outputsChanged(); }
    };

    private void outputsChanged() {
        if (stopped) return;
        // Another output may be another answer: the backend is asked again.
        headphonesRefused = false;
        turnPanel();
    }

    /**
     * From the volume bar, with no tile: the panel opens at once on the path used last and says that
     * it is checking. The look goes on behind it; its answer moves the panel to the path that is
     * playing, unless the user has picked a path meanwhile, and is what the panel's "i" then shows.
     */
    private void openOnPlayingPath() {
        if (phones()) {
            // The Headphone EQ has no paths to look for: its panel opens at once.
            openEqPanel();
            if (cover == null && panelOnly && tile == null) stopSelf();
            return;
        }
        lastEqPath = -1;
        lastEqNote = RouteOverlayStatus.CHECKING_NOTE;
        openEqPanel();
        if (cover == null || eqPanel == null) {
            if (cover == null && panelOnly && tile == null) stopSelf();
            return;
        }
        final OverlayEq asked = eqPanel;
        asked.routeChecking();
        worker.execute(() -> {
            RouteOverlayStatus status = null;
            int path = -1;
            try {
                status = lookUntilAnswered();
                // An answer that is none (still busy, a fault) counts as not read.
                if (!RouteOverlayStatus.answered(status)) status = null;
                path = RouteOverlayStatus.opensOn(status, musicActive());
            } catch (RuntimeException failed) {
                // The panel stays on the path used last, and says so.
                status = null;
            }
            final RouteOverlayStatus found = status;
            final int playing = path;
            final String note = RouteOverlayStatus.openedNote(status, path);
            handler.post(() -> {
                if (stopped) return;
                // A tile started meanwhile keeps its own answer.
                if (tile == null) lastEqPath = playing;
                if (tile == null) lastEqNote = note;
                // The panel that asked may be closed by now, or another one open.
                if (eqPanel == asked) asked.routeFound(found, playing, note);
            });
        });
    }

    private static boolean pressesIntoPanel(int code) {
        switch (code) {
            case android.view.KeyEvent.KEYCODE_DPAD_UP: case android.view.KeyEvent.KEYCODE_DPAD_DOWN:
            case android.view.KeyEvent.KEYCODE_DPAD_LEFT: case android.view.KeyEvent.KEYCODE_DPAD_RIGHT:
            case android.view.KeyEvent.KEYCODE_DPAD_CENTER: case android.view.KeyEvent.KEYCODE_BUTTON_A:
                return true;
            default:
                return false;
        }
    }

    private Visualiser visualiser;
    /** The visualiser is being closed for the panel that opens next: the service stays. */
    private boolean panelFollows;

    /** The panel closes and the visualiser takes the screen. Closed by the user, it gives the panel back. */
    private void openVisualiser() { openVisualiser(false); }

    /** {@code alone}: opened by the user's own buttons with no panel, so closing it opens none. */
    private void openVisualiser(boolean alone) {
        if (stopped || visualiser != null) return;
        Visualiser opening = new Visualiser(overlayContext, windows, back -> {
            visualiser = null;
            if (stopped || panelFollows) return;
            if (back && !alone) openEqPanel();
            if (cover == null && panelOnly && tile == null) stopSelf();
        });
        if (!opening.open()) return;
        visualiser = opening;
        // The panel goes, the service stays: a service started only for the panel would stop with it.
        boolean only = panelOnly;
        panelOnly = false;
        closeEqPanel();
        panelOnly = only;
    }

    private void closeEqPanel() {
        if (cover == null) return;
        if (eqPanel != null) eqPanel.close();
        eqPanel = null;
        if (cover.isAttachedToWindow()) windows.removeView(cover);
        cover = null;
        Sfx.mute(false);
        if (panelOnly && tile == null && !turning) stopSelf();
    }

    private void render(RouteOverlayStatus status) {
        if (stopped || title == null) return;
        title.setText(status.title);
        detail.setText(status.detail);
        // The theme's own colour when Speaker EQ reaches the path; the wording says the rest.
        detail.setTextColor(status.state == RouteOverlayStatus.State.SUPPORTED ? Ui.ACCENT : Ui.TEXT);
        if (tile != null) tile.post(this::clampAndUpdate);
    }

    private void clampAndUpdate() {
        if (stopped || tile == null || !tile.isAttachedToWindow()) return;
        int width, height;
        if (Build.VERSION.SDK_INT >= 30) {
            WindowMetrics metrics = windows.getCurrentWindowMetrics();
            Rect bounds = metrics.getBounds();
            Insets insets = metrics.getWindowInsets().getInsets(position.getFitInsetsTypes());
            // Coordinates are relative to the fitted overlay frame. Subtract real insets once.
            width = bounds.width() - insets.left - insets.right;
            height = bounds.height() - insets.top - insets.bottom;
        } else {
            Point size = new Point();
            windows.getDefaultDisplay().getSize(size);
            width = size.x; height = size.y;
        }
        int newWidth = Math.min(dp(TILE_WIDTH), Math.max(1, width));
        int newX = Math.max(0, Math.min(position.x, width - newWidth));
        int newY = Math.max(0, Math.min(position.y, height - tile.getHeight()));
        // View stores this same LayoutParams object; keep a separate copy of applied coordinates.
        boolean changed = appliedX != newX || appliedY != newY || appliedWidth != newWidth;
        position.x = newX; position.y = newY; position.width = newWidth;
        if (!changed) return;
        try {
            windows.updateViewLayout(tile, position);
            appliedX = newX; appliedY = newY; appliedWidth = newWidth;
        }
        catch (RuntimeException error) { stopSelf(); }
    }

    @Override public void onConfigurationChanged(Configuration configuration) {
        super.onConfigurationChanged(configuration);
        if (tile != null) tile.post(this::clampAndUpdate);
    }

    @Override public void onDestroy() {
        stopped = true;
        handler.removeCallbacksAndMessages(null);
        // This dedicated command only reads route metadata, so interruption is safe.
        worker.shutdownNow();
        if (visualiser != null) visualiser.close(false);
        closeEqPanel();
        if (overlayContext != null) overlayContext.unregisterComponentCallbacks(windowChanges);
        try {
            android.media.AudioManager audio = getSystemService(android.media.AudioManager.class);
            if (audio != null) audio.unregisterAudioDeviceCallback(outputs);
        } catch (RuntimeException ignored) {
            // Never registered, or the audio service is gone with the device shutting down.
        }
        if (tile != null && tile.isAttachedToWindow()) windows.removeView(tile);
        tile = null;
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
    private int dp(int value) { return Math.round(value * overlayContext.getResources().getDisplayMetrics().density); }
}
