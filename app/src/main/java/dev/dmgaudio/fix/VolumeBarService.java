package dev.dmgaudio.fix;

import android.accessibilityservice.AccessibilityService;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;

/**
 * The themed volume bar (optional, Pocket S2 Pro first). Android hands this service every key
 * press while the screen is on; it acts on volume up and down only, changes the media volume
 * itself without Android's panel, and draws a bar in the app's theme over whatever is on screen.
 * Every other key is passed on untouched and nothing is stored. It asks for key presses only: no
 * window content and no accessibility events. Switched on and off through root; off by default.
 * A tap on the bar's EQ block, or both volume keys pressed together, opens the Speaker EQ panel
 * of {@link RouteOverlayService}; the bar itself never takes a touch.
 */
public final class VolumeBarService extends AccessibilityService {
    static final String COMPONENT = "dev.dmgaudio.fix/dev.dmgaudio.fix.VolumeBarService";

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable hide = this::hideBar;
    private final Runnable repeat = this::repeatStep;
    private AudioManager audio;
    private WindowManager windows;
    private BarView bar;
    private View eqBlock;
    // The dial device with the restyled strip: an unseen touch area over the strip's "EQ" label.
    private View stripTap;
    private boolean stripSeen;
    private String barPosition;
    private boolean barCovers;
    // The first key of a possible two-key press: when it went down and the step before it.
    private long pressedAt;
    private int steppedFrom = -1;
    // Whether the press of volume up / volume down was taken, so its release is taken too.
    private boolean upTaken, downTaken;
    private int held = VolumeBar.IGNORE, repeats;
    // The media step after the bar's own last step; a hold ends when something else changed it.
    private int leftAt = -1;

    // The Pocket DMG: a dial instead of volume keys. The bar then follows the media volume itself.
    private boolean dial;
    // The Pocket DS: the keys are left to Ayaneo while its per-screen volume is on.
    private boolean twoScreens;
    private android.content.BroadcastReceiver volumeChanged;

    /** The bar's thickness: wider on the dial device, where it covers GameWindow's own indicator. */
    private int thick() {
        return Ui.dp(this, covers() ? VolumeBar.DIAL_THICK_DP : BarView.THICK_DP);
    }

    /** The dial device: the bar covers GameWindow's own indicator, where that still shows. */
    private boolean covers() {
        return dial;
    }

    /** The dial device with the wheel strip overlay in use: GameWindow's own strip is already restyled. */
    private boolean strip() {
        if (!dial) return false;
        // An overlay comes and goes with a restart only, and the service starts anew with it.
        if (stripSeen) return true;
        try {
            getPackageManager().getPackageInfo(VolumeBar.STRIP_PACKAGE, 0);
            android.content.res.Resources theirs = createPackageContext(VolumeBar.GAMEWINDOW, 0).getResources();
            int layout = theirs.getIdentifier(VolumeBar.STRIP_LAYOUT, "layout", VolumeBar.GAMEWINDOW);
            if (layout == 0) return false;
            android.util.TypedValue value = new android.util.TypedValue();
            theirs.getValue(layout, value, true);
            stripSeen = VolumeBar.stripIn(value.string == null ? null : value.string.toString());
            return stripSeen;
        } catch (android.content.pm.PackageManager.NameNotFoundException | RuntimeException unknown) {
            return false;
        }
    }

    /**
     * Nothing is drawn over the restyled strip: only an unseen touch area sits over its "EQ" label,
     * for as long as GameWindow shows the strip, and opens the panel.
     */
    private void showStripTap() {
        if (bar != null) hideBar();
        if (stripTap == null) {
            android.util.DisplayMetrics screen = new android.util.DisplayMetrics();
            int[] place;
            try {
                windows.getDefaultDisplay().getRealMetrics(screen);
                place = VolumeBar.stripTap(screen.widthPixels, screen.heightPixels, screen.densityDpi);
            } catch (RuntimeException unknown) {
                place = null;
            }
            if (place == null) return;
            WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                    place[0], place[1],
                    WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.TRANSLUCENT);
            params.gravity = Gravity.RIGHT | Gravity.CENTER_VERTICAL;
            params.x = place[2];
            params.y = place[3];
            View tap = new View(this);
            tap.setContentDescription("Open the Speaker EQ panel");
            tap.setOnClickListener(view -> openEq());
            try {
                windows.addView(tap, params);
            } catch (RuntimeException refused) {
                return;
            }
            stripTap = tap;
        }
        handler.removeCallbacks(hide);
        handler.postDelayed(hide, VolumeBar.STRIP_SHOWN_MS);
    }

    /** On the dial device only: show the bar whenever the media volume changes, whoever changed it. */
    private void followVolume() {
        if (!dial || volumeChanged != null) return;
        volumeChanged = new android.content.BroadcastReceiver() {
            @Override public void onReceive(Context context, android.content.Intent intent) {
                if (audio == null || intent == null) return;
                if (intent.getIntExtra(VolumeBar.VOLUME_STREAM, -1) != AudioManager.STREAM_MUSIC) return;
                if (strip()) showStripTap(); else showBar();
            }
        };
        try {
            registerReceiver(volumeChanged, new android.content.IntentFilter(VolumeBar.VOLUME_CHANGED));
        } catch (RuntimeException refused) {
            volumeChanged = null;
        }
    }

    private void stopFollowing() {
        if (volumeChanged == null) return;
        try {
            unregisterReceiver(volumeChanged);
        } catch (RuntimeException gone) {
            // Already unregistered.
        }
        volumeChanged = null;
    }

    // The running service, in this app's own process: lets the switch stop it without root.
    private static volatile VolumeBarService running;

    /**
     * The component is on in the manifest and the app never switches it. Builds up to
     * 2026-12-15 kept it disabled and enabled it at the switch; a state stored by one of those is
     * put back to the manifest's. Android then knows the service from the next restart on.
     * Never kills the app.
     */
    static void restoreComponent(Context context) {
        try {
            ComponentName component = new ComponentName(context, VolumeBarService.class);
            PackageManager packages = context.getPackageManager();
            if (packages.getComponentEnabledSetting(component) == PackageManager.COMPONENT_ENABLED_STATE_DEFAULT) return;
            packages.setComponentEnabledSetting(component, PackageManager.COMPONENT_ENABLED_STATE_DEFAULT,
                    PackageManager.DONT_KILL_APP);
        } catch (RuntimeException refused) {
            // The switch then reports what Android has.
        }
    }

    /** Stops the running service and takes its entry out of Android's list, without root. */
    static void stopRunning() {
        VolumeBarService service = running;
        if (service == null) return;
        try {
            service.disableSelf();
        } catch (RuntimeException refused) {
            // The root step removes the entry.
        }
    }

    /** Whether Android's accessibility manager knows this service: only then may it be listed. */
    static boolean known(Context context) {
        try {
            android.view.accessibility.AccessibilityManager manager = (android.view.accessibility.AccessibilityManager)
                    context.getSystemService(Context.ACCESSIBILITY_SERVICE);
            if (manager == null) return false;
            for (android.accessibilityservice.AccessibilityServiceInfo info : manager.getInstalledAccessibilityServiceList()) {
                android.content.pm.ResolveInfo resolved = info.getResolveInfo();
                if (resolved == null || resolved.serviceInfo == null) continue;
                if (context.getPackageName().equals(resolved.serviceInfo.packageName)
                        && VolumeBarService.class.getName().equals(resolved.serviceInfo.name)) return true;
            }
        } catch (RuntimeException unknown) {
            return false;
        }
        return false;
    }

    /** Waits, off the main thread, until Android knows the service. False when it never does. */
    static boolean awaitKnown(Context context) {
        long waited = 0;
        while (true) {
            if (known(context)) return true;
            if (waited >= VolumeBar.KNOWN_LIMIT_MS) return false;
            try {
                Thread.sleep(VolumeBar.KNOWN_POLL_MS);
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
                return false;
            }
            waited += VolumeBar.KNOWN_POLL_MS;
        }
    }

    /** Read by the app itself, without root: whether Android's list names this service. */
    static boolean listed(Context context) {
        try {
            return VolumeBar.listed(Settings.Secure.getString(context.getContentResolver(),
                    Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES), COMPONENT);
        } catch (RuntimeException unknown) {
            return false;
        }
    }

    @Override
    protected void onServiceConnected() {
        // Listed under Accessibility on every device, offered on few: switched on by hand anywhere
        // else, or before the app has seen the device, it takes itself out again and handles no key.
        if (!getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE).getBoolean(VolumeBar.OFFERED, false)) {
            disableSelf();
            return;
        }
        audio = (AudioManager) getSystemService(Context.AUDIO_SERVICE);
        windows = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
        running = this;
        dial = getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE).getBoolean(VolumeBar.DIAL, false);
        twoScreens = getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE).getBoolean(VolumeBar.TWO_SCREENS, false);
        followVolume();
    }

    @Override
    public void onDestroy() {
        if (running == this) running = null;
        stopFollowing();
        handler.removeCallbacksAndMessages(null);
        hideBar();
        super.onDestroy();
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) { }
    @Override public void onInterrupt() { }

    @Override
    protected boolean onKeyEvent(KeyEvent event) {
        if (audio == null) return false;
        int key = event.getKeyCode();
        boolean up = key == KeyEvent.KEYCODE_VOLUME_UP;
        watchShortcut(event, key);
        if (twoScreens && screenVolumeOn()) return aside(key);
        boolean taken = up ? upTaken : key == KeyEvent.KEYCODE_VOLUME_DOWN && downTaken;
        boolean media = audio.getMode() == AudioManager.MODE_NORMAL;
        int action = VolumeBar.action(key, event.getAction(), event.getRepeatCount(), media, taken);
        if (action == VolumeBar.IGNORE) return false;
        if (action == VolumeBar.SWALLOW) {
            if (event.getAction() == KeyEvent.ACTION_UP) {
                if (up) upTaken = false; else downTaken = false;
                if (held == (up ? VolumeBar.RAISE : VolumeBar.LOWER)) stopRepeat();
            }
            return true;
        }
        // Both volume keys together: the first key's step is taken back and the Speaker EQ opens.
        if (VolumeBar.combo(up ? downTaken : upTaken, event.getEventTime() - pressedAt, repeats)) {
            stopRepeat();
            undoStep();
            pressedAt = 0;
            if (up) upTaken = true; else downTaken = true;
            openEq();
            return true;
        }
        int before = audio.getStreamVolume(AudioManager.STREAM_MUSIC);
        if (!step(action)) return false; // Refused: this key is Android's, release included.
        steppedFrom = before;
        pressedAt = event.getEventTime();
        if (up) upTaken = true; else downTaken = true;
        held = action;
        repeats = 0;
        handler.removeCallbacks(repeat);
        handler.postDelayed(repeat, VolumeBar.REPEAT_FIRST_MS);
        return true;
    }

    /** Read at every volume key, so Ayaneo's switch counts from the next press on. Nothing is written. */
    private boolean screenVolumeOn() {
        String setting;
        try {
            setting = Settings.System.getString(getContentResolver(), VolumeBar.SCREEN_VOLUME_SETTING);
        } catch (RuntimeException unreadable) {
            setting = null;
        }
        return VolumeBar.screenVolumeOn(setting);
    }

    /** The keys are Ayaneo's: no step, no bar, and a press this service had taken is let go. */
    private boolean aside(int key) {
        if (key != KeyEvent.KEYCODE_VOLUME_UP && key != KeyEvent.KEYCODE_VOLUME_DOWN) return false;
        if (upTaken || downTaken || held != VolumeBar.IGNORE) {
            stopRepeat();
            upTaken = false;
            downTaken = false;
        }
        if (bar != null) hideBar();
        return false;
    }

    private final java.util.Set<Integer> padHeld = new java.util.HashSet<>();
    private boolean shortcutDone;

    /**
     * The user's own button or two buttons for the visualiser. Only looked at: this takes no key, so
     * every controller button goes on to the game as before. Nothing happens unless the visualiser is
     * on trial on this device and the user has set buttons.
     */
    private void watchShortcut(KeyEvent event, int key) {
        if (!VisualiserShortcut.allowed(key)) return;
        if (event.getAction() == KeyEvent.ACTION_UP) {
            padHeld.remove(key);
            shortcutDone = false;
            return;
        }
        if (event.getAction() != KeyEvent.ACTION_DOWN || event.getRepeatCount() != 0) return;
        // A release that never came would hold a button for good.
        if (padHeld.size() >= 8) padHeld.clear();
        padHeld.add(key);
        if (shortcutDone || VisualiserShortcut.capturing) return;
        android.content.SharedPreferences preferences = getSharedPreferences(EqPrefs.FILE, MODE_PRIVATE);
        if (!preferences.getBoolean(VisualiserEngine.TRIAL, false)) return;
        if (!VisualiserShortcut.complete(padHeld, VisualiserShortcut.parse(preferences.getString(VisualiserShortcut.KEY, "")))) return;
        shortcutDone = true;
        try {
            if (!Settings.canDrawOverlays(this)) return;
            startForegroundService(new android.content.Intent(this, RouteOverlayService.class)
                    .setAction(RouteOverlayService.OPEN_VISUALISER));
        } catch (RuntimeException refused) {
            // Android did not allow it now.
        }
    }

    /** One step without Android's own panel (flags 0), then the bar. */
    private boolean step(int direction) {
        try {
            audio.adjustStreamVolume(AudioManager.STREAM_MUSIC,
                    direction == VolumeBar.RAISE ? AudioManager.ADJUST_RAISE : AudioManager.ADJUST_LOWER, 0);
        } catch (RuntimeException refused) {
            // Do Not Disturb or a policy refused it.
            return false;
        }
        leftAt = audio.getStreamVolume(AudioManager.STREAM_MUSIC);
        showBar();
        return true;
    }

    /** Puts the media volume back where it was before the first key of a two-key press. */
    private void undoStep() {
        try {
            if (steppedFrom >= 0 && audio.getStreamVolume(AudioManager.STREAM_MUSIC) == leftAt && leftAt != steppedFrom) {
                audio.setStreamVolume(AudioManager.STREAM_MUSIC, steppedFrom, 0);
            }
        } catch (RuntimeException refused) {
            // Do Not Disturb or a policy refused it: the one step stays.
        }
        steppedFrom = -1;
    }

    /**
     * Opens the Speaker EQ panel over whatever is on screen. The panel is the route overlay's and
     * needs Android's "display over other apps" permission. Without it the app first gives itself
     * that permission through root, once per tap, and opens the panel; only when that did not work
     * is the app opened instead.
     */
    private void openEq() {
        hideBar();
        try {
            if (!Settings.canDrawOverlays(this)) {
                if (!overlayAsked) {
                    overlayAsked = true;
                    grantOverlayThenOpenEq();
                    return;
                }
                overlayAsked = false;
                startActivity(new android.content.Intent(this, MainActivity.class)
                        .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK | android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP));
                return;
            }
            overlayAsked = false;
            startForegroundService(new android.content.Intent(this, RouteOverlayService.class)
                    .setAction(RouteOverlayService.OPEN_EQ));
        } catch (RuntimeException refused) {
            // Android did not allow it now: the keys and the bar go on as before.
            overlayAsked = false;
        }
    }

    /** Set while a tap's one root grant is under way or has just been tried; see {@link #openEq}. */
    private boolean overlayAsked;

    /**
     * The same root grant as the floating tile's switch (the backend refuses it on an unsupported
     * device), off the main thread; then {@link #openEq} once more, which opens the panel or the app.
     */
    private void grantOverlayThenOpenEq() {
        new Thread(() -> {
            try {
                RootClient.Result granted = new RootClient(getApplicationContext()).grantOverlay();
                // Android applies the change to this process a moment later.
                for (int tries = 0; granted.exitCode == 0 && tries < 20 && !Settings.canDrawOverlays(this); tries++) {
                    try { Thread.sleep(100); } catch (InterruptedException stopped) { break; }
                }
            } catch (RuntimeException failed) {
                // No root now: openEq opens the app.
            }
            handler.post(() -> { if (audio != null) openEq(); else overlayAsked = false; });
        }, "bar-overlay-grant").start();
    }

    private void repeatStep() {
        if (held == VolumeBar.IGNORE || audio == null || audio.getMode() != AudioManager.MODE_NORMAL
                || !VolumeBar.repeats(held, audio.getStreamVolume(AudioManager.STREAM_MUSIC),
                        audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC), repeats, screenInteractive(), leftAt)
                || !step(held)) {
            held = VolumeBar.IGNORE;
            return;
        }
        repeats++;
        handler.postDelayed(repeat, VolumeBar.REPEAT_MS);
    }

    /** Asked before each repeated step. Unknown counts as off: a hold then stops. */
    private boolean screenInteractive() {
        try {
            android.os.PowerManager power = (android.os.PowerManager) getSystemService(Context.POWER_SERVICE);
            return power != null && power.isInteractive();
        } catch (RuntimeException unknown) {
            return false;
        }
    }

    private void stopRepeat() {
        held = VolumeBar.IGNORE;
        handler.removeCallbacks(repeat);
    }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        stopRepeat();
        stopFollowing();
        upTaken = false;
        downTaken = false;
        hideBar();
        return super.onUnbind(intent);
    }

    private void showBar() {
        if (stripTap != null) hideBar();
        int step = audio.getStreamVolume(AudioManager.STREAM_MUSIC);
        int max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        // The place chosen in the app, read at each showing: a change needs no restart.
        String position = VolumeBar.validPosition(
                getSharedPreferences(VolumeBar.PREFS, Context.MODE_PRIVATE).getString(VolumeBar.POSITION, null));
        // The dial device: always on the right, over GameWindow's own indicator.
        boolean cover = covers();
        if (cover) position = "right";
        if (bar != null && !position.equals(barPosition)) hideBar();
        if (bar != null && cover != barCovers) hideBar();
        if (bar == null) {
            Ui.loadTheme(this);
            boolean upright = VolumeBar.upright(position);
            BarView view = new BarView(this, upright);
            // Sized to fit the blocks exactly: the same space after the last block as before the first.
            int gap = Ui.dp(this, BarView.EQ_GAP_DP);
            // The dial device: no gap, so nothing of the indicator behind shows between bar and block.
            if (cover) gap = 0;
            int blockLong = upright ? thick() : Ui.dp(this, BarView.EQ_LONG_DP);
            int wanted = VolumeBar.fitLong(Ui.dp(this, BarView.LONG_DP), screenLong(upright), gap, blockLong, Ui.dp(this, 8));
            int longSide = VolumeBar.exactLength(wanted, Ui.dp(this, 2), max);
            // The dial device: the EQ block is one block of the bar tall, not as tall as the bar is thick.
            if (cover) blockLong = VolumeBar.dialBlockLong(longSide, Ui.dp(this, 2), max);
            WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                    upright ? thick() : longSide,
                    upright ? longSide : thick(),
                    WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.TRANSLUCENT);
            int margin = Ui.dp(this, 24);
            if (cover) margin = Ui.dp(this, VolumeBar.DIAL_EDGE_DP);
            barCovers = cover;
            if ("bottom".equals(position)) {
                params.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL;
                params.y = margin;
            } else if ("left".equals(position)) {
                params.gravity = Gravity.LEFT | Gravity.CENTER_VERTICAL;
                params.x = margin;
            } else if ("right".equals(position)) {
                params.gravity = Gravity.RIGHT | Gravity.CENTER_VERTICAL;
                params.x = margin;
            } else {
                params.gravity = Gravity.TOP | Gravity.CENTER_HORIZONTAL;
                params.y = margin;
            }
            // Bar and EQ block are centred together, the block after the last step.
            WindowManager.LayoutParams blockParams = blockParams(upright, longSide, gap, blockLong, params);
            // Flat: the bar moves left and the block sits right of it. Upright: the bar moves down, the block sits on top.
            if (upright) params.y = -VolumeBar.barOffset(gap, blockLong); else params.x = VolumeBar.barOffset(gap, blockLong);
            try {
                windows.addView(view, params);
            } catch (RuntimeException refused) {
                return;
            }
            bar = view;
            barPosition = position;
            showEqBlock(blockParams);
        }
        bar.set(step, max);
        handler.removeCallbacks(hide);
        handler.postDelayed(hide, VolumeBar.SHOWN_MS);
    }

    /** The screen's size along the bar. Unknown counts as large: the bar keeps its own length. */
    private int screenLong(boolean upright) {
        try {
            android.graphics.Point size = new android.graphics.Point();
            windows.getDefaultDisplay().getRealSize(size);
            int along = upright ? size.y : size.x;
            return along > 0 ? along : Integer.MAX_VALUE / 4;
        } catch (RuntimeException unknown) {
            return Integer.MAX_VALUE / 4;
        }
    }

    /**
     * The EQ block's window: as thick as the bar and on the same edge, after the bar's last step
     * (right of a flat bar, above an upright one, whose first step is the lowest block).
     */
    private WindowManager.LayoutParams blockParams(boolean upright, int barLong, int gap, int blockLong,
                                                   WindowManager.LayoutParams barParams) {
        int thick = thick();
        WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                upright ? thick : blockLong, upright ? blockLong : thick,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        params.gravity = barParams.gravity;
        params.x = barParams.x;
        params.y = barParams.y;
        int offset = VolumeBar.eqOffset(barLong, gap, blockLong);
        // Upright, the last step is the top block: the EQ block sits above it.
        if (upright) params.y = -offset; else params.x = offset;
        return params;
    }

    /**
     * The EQ block after the end of the bar: a small window of its own, so only it takes a touch
     * and the bar and everything around it let touches through. It comes and goes with the bar.
     */
    private void showEqBlock(WindowManager.LayoutParams params) {
        EqBlockView block = new EqBlockView(this);
        block.setContentDescription("Open the Speaker EQ panel");
        block.setOnClickListener(view -> openEq());
        try {
            windows.addView(block, params);
            eqBlock = block;
        } catch (RuntimeException refused) {
            // The bar works without it; both volume keys together still open the panel.
        }
    }

    private void hideBar() {
        handler.removeCallbacks(hide);
        if (stripTap != null) {
            try {
                windows.removeViewImmediate(stripTap);
            } catch (RuntimeException gone) {
                // Already removed with the service's window token.
            }
            stripTap = null;
        }
        if (eqBlock != null) {
            try {
                windows.removeViewImmediate(eqBlock);
            } catch (RuntimeException gone) {
                // Already removed with the service's window token.
            }
            eqBlock = null;
        }
        if (bar == null) return;
        try {
            windows.removeViewImmediate(bar);
        } catch (RuntimeException gone) {
            // Already removed with the service's window token.
        }
        bar = null;
    }

    /**
     * One block per step and no text but one number: the current step, inside its own block, in
     * the theme's accent colour on the dark of an unlit block (readable in every theme, where a
     * number on a lit block would not be). The steps below it are lit. Flat for Top and Bottom;
     * upright and just as slim for Left and Right, the first step lowest. Muted: every block unlit and no number. No anti-aliasing on the
     * blocks: pixel look.
     */
    private static final class BarView extends View {
        static final int LONG_DP = 330, THICK_DP = 36;
        static final int EQ_LONG_DP = 52, EQ_GAP_DP = 4;
        private final Paint paint = new Paint();
        private final boolean upright;
        private int step, max = 15;

        BarView(Context context, boolean upright) {
            super(context);
            this.upright = upright;
            paint.setAntiAlias(false);
            paint.setTypeface(Ui.font(context, false));
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTextSize(Ui.dp(context, 15));
        }

        void set(int step, int max) {
            this.step = step;
            this.max = Math.max(1, max);
            invalidate();
        }

        /**
         * A seasonal theme's picture in one block, square by square. On an upright bar it stands as
         * drawn; on a flat one it lies with its top toward the higher steps.
         */
        private void picture(Canvas canvas, Festive.Art art, int x0, int y0, int x1, int y1) {
            int wide = Festive.BLOCK_WIDE, high = Festive.BLOCK_HIGH;
            for (int row = 0; row < high; row++) {
                for (int column = 0; column < wide; column++) {
                    int colour = art.at(column, row);
                    if (colour == 0) continue;
                    paint.setColor(colour);
                    if (upright) {
                        canvas.drawRect(x0 + (x1 - x0) * column / wide, y0 + (y1 - y0) * row / high,
                                x0 + (x1 - x0) * (column + 1) / wide, y0 + (y1 - y0) * (row + 1) / high, paint);
                    } else {
                        canvas.drawRect(x0 + (x1 - x0) * (high - 1 - row) / high, y0 + (y1 - y0) * column / wide,
                                x0 + (x1 - x0) * (high - row) / high, y0 + (y1 - y0) * (column + 1) / wide, paint);
                    }
                }
            }
        }

        @Override
        protected void onDraw(Canvas canvas) {
            Palette theme = Ui.palette();
            int width = getWidth(), height = getHeight(), unit = Ui.dp(getContext(), 2);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(theme.shadow);
            canvas.drawRect(unit, unit, width, height, paint);
            paint.setColor(theme.stroke);
            canvas.drawRect(0, 0, width - unit, height - unit, paint);
            paint.setColor(theme.surface);
            canvas.drawRect(unit, unit, width - 2 * unit, height - 2 * unit, paint);
            int gap = unit, left = VolumeBar.NEAR * unit, top = VolumeBar.NEAR * unit;
            int right = width - VolumeBar.FAR * unit, bottom = height - VolumeBar.FAR * unit;
            int length = upright ? bottom - top : right - left;
            int block = Math.max(unit, (length - gap * (max - 1)) / max);
            // The window fits the blocks exactly; should a range ever leave a rest, it is shared by both ends.
            int rest = Math.max(0, length - block * max - gap * (max - 1)) / 2;
            if (upright) bottom -= rest; else left += rest;
            // A seasonal theme draws a picture in every lit block, the top one included, so the step's
            // number moves to the first unlit block above it (and a full bar shows none).
            boolean pictured = theme.seasonal();
            // A seasonal theme's bar is a picture: no step number on it (his word, 2026-12-24).
            int numbered = pictured ? -1 : VolumeBar.numberedBlock(step, max);
            for (int index = 0; index < max; index++) {
                int offset = index * (block + gap);
                int x0 = upright ? left : left + offset, x1 = upright ? right : x0 + block;
                // Upright: the first step is the lowest block.
                int y0 = upright ? bottom - offset - block : top, y1 = upright ? y0 + block : bottom;
                boolean current = index == numbered;
                Festive.Art art = pictured && index < step ? Festive.block(theme, index, step, max) : null;
                paint.setColor(art == null && index < step && !current ? theme.accent : theme.well);
                canvas.drawRect(x0, y0, x1, y1, paint);
                if (art != null) picture(canvas, art, x0, y0, x1, y1);
                if (!current) continue;
                // The current step: an accent frame around the dark block that holds its number.
                paint.setColor(theme.accent);
                canvas.drawRect(x0, y0, x1, y0 + unit, paint);
                canvas.drawRect(x0, y1 - unit, x1, y1, paint);
                canvas.drawRect(x0, y0, x0 + unit, y1, paint);
                canvas.drawRect(x1 - unit, y0, x1, y1, paint);
                Paint.FontMetrics metrics = paint.getFontMetrics();
                canvas.drawText(VolumeBar.blockNumber(step, max), (x0 + x1) / 2f,
                        (y0 + y1) / 2f - (metrics.ascent + metrics.descent) / 2f, paint);
            }
        }
    }

    /**
     * The EQ block: the bar's own frame and dark surface with the letters EQ in the theme's accent
     * colour, and no fill of its own, so it reads as a part of the bar. Pixel look, no anti-aliasing.
     */
    private static final class EqBlockView extends View {
        private final Paint paint = new Paint();

        EqBlockView(Context context) {
            super(context);
            paint.setAntiAlias(false);
            paint.setTypeface(Ui.font(context, false));
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setTextSize(Ui.dp(context, 15));
        }

        @Override
        protected void onDraw(Canvas canvas) {
            Palette theme = Ui.palette();
            int width = getWidth(), height = getHeight(), unit = Ui.dp(getContext(), 2);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(theme.shadow);
            canvas.drawRect(unit, unit, width, height, paint);
            paint.setColor(theme.stroke);
            canvas.drawRect(0, 0, width - unit, height - unit, paint);
            paint.setColor(theme.surface);
            canvas.drawRect(unit, unit, width - 2 * unit, height - 2 * unit, paint);
            paint.setColor(theme.accent);
            Paint.FontMetrics metrics = paint.getFontMetrics();
            canvas.drawText("EQ", (width - unit) / 2f, (height - unit) / 2f - (metrics.ascent + metrics.descent) / 2f, paint);
        }
    }
}
