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

/** Optional read-only route monitor. Never starts audio or changes EQ. */
public final class RouteOverlayService extends Service {
    private static final String CHANNEL = "speaker-route";
    private static final String STOP = "dev.dmgaudio.fix.STOP_ROUTE_OVERLAY";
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
    private static final int TILE_WIDTH = 264;
    // A read-only check through the app's open root shell; no new root request each time.
    private static final long REFRESH_MS = 3000;
    private static final long BUSY_RETRY_MS = 700;
    private static final int BUSY_LIMIT = 8;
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
        LinearLayout.LayoutParams hintParams = new LinearLayout.LayoutParams(-1, -2);
        hintParams.topMargin = dp(4);
        labels.addView(refreshHint, hintParams);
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
        PowerManager power = getSystemService(PowerManager.class);
        if (!requested && power != null && !power.isInteractive()) {
            // Nobody is looking: wait without waking the audio backend.
            handler.postDelayed(refresher, REFRESH_MS);
            return;
        }
        inFlight = true;
        if (!shown) render(RouteOverlayStatus.checking());
        worker.execute(() -> {
            RootClient.Result result = root.inspectRouteOverlay();
            RouteOverlayStatus status = RouteOverlayStatus.parse(result.exitCode, result.output, result.timedOut);
            handler.post(() -> {
                inFlight = false;
                if (stopped) return;
                boolean busy = status.state == RouteOverlayStatus.State.BUSY;
                // Another audio operation held the lock for a moment. Keep what is
                // shown and look again shortly; never ask the user to do that.
                if (!busy || !shown || ++busyStreak > BUSY_LIMIT) {
                    render(status);
                    shown = !busy;
                }
                if (!busy) busyStreak = 0;
                handler.postDelayed(refresher, busy ? BUSY_RETRY_MS : REFRESH_MS);
            });
        });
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
        if (overlayContext != null) overlayContext.unregisterComponentCallbacks(windowChanges);
        if (tile != null && tile.isAttachedToWindow()) windows.removeView(tile);
        tile = null;
        stopForeground(STOP_FOREGROUND_REMOVE);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
    private int dp(int value) { return Math.round(value * overlayContext.getResources().getDisplayMetrics().density); }
}
