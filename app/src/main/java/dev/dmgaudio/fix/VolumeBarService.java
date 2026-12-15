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
 * window content and no accessibility events. The component is disabled until the switch in the
 * app enables it, so no other device lists it; switched on and off through root; off by default.
 */
public final class VolumeBarService extends AccessibilityService {
    static final String COMPONENT = "dev.dmgaudio.fix/dev.dmgaudio.fix.VolumeBarService";

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final Runnable hide = this::hideBar;
    private final Runnable repeat = this::repeatStep;
    private AudioManager audio;
    private WindowManager windows;
    private BarView bar;
    private String barPosition;
    // Whether the press of volume up / volume down was taken, so its release is taken too.
    private boolean upTaken, downTaken;
    private int held = VolumeBar.IGNORE, repeats;
    // The media step after the bar's own last step; a hold ends when something else changed it.
    private int leftAt = -1;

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
    }

    @Override
    public void onDestroy() {
        if (running == this) running = null;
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
        if (!step(action)) return false; // Refused: this key is Android's, release included.
        if (up) upTaken = true; else downTaken = true;
        held = action;
        repeats = 0;
        handler.removeCallbacks(repeat);
        handler.postDelayed(repeat, VolumeBar.REPEAT_FIRST_MS);
        return true;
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
        upTaken = false;
        downTaken = false;
        hideBar();
        return super.onUnbind(intent);
    }

    private void showBar() {
        int step = audio.getStreamVolume(AudioManager.STREAM_MUSIC);
        int max = audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
        // The place chosen in the app, read at each showing: a change needs no restart.
        String position = VolumeBar.validPosition(
                getSharedPreferences(VolumeBar.PREFS, Context.MODE_PRIVATE).getString(VolumeBar.POSITION, null));
        if (bar != null && !position.equals(barPosition)) hideBar();
        if (bar == null) {
            Ui.loadTheme(this);
            boolean upright = VolumeBar.upright(position);
            BarView view = new BarView(this, upright);
            // Sized to fit the blocks exactly: the same space after the last block as before the first.
            int longSide = VolumeBar.exactLength(Ui.dp(this, BarView.LONG_DP), Ui.dp(this, 2), max);
            WindowManager.LayoutParams params = new WindowManager.LayoutParams(
                    upright ? Ui.dp(this, BarView.THICK_DP) : longSide,
                    upright ? longSide : Ui.dp(this, BarView.THICK_DP),
                    WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                    PixelFormat.TRANSLUCENT);
            int margin = Ui.dp(this, 24);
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
            try {
                windows.addView(view, params);
            } catch (RuntimeException refused) {
                return;
            }
            bar = view;
            barPosition = position;
        }
        bar.set(step, max);
        handler.removeCallbacks(hide);
        handler.postDelayed(hide, VolumeBar.SHOWN_MS);
    }

    private void hideBar() {
        handler.removeCallbacks(hide);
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
            int numbered = VolumeBar.numberedBlock(step, max);
            for (int index = 0; index < max; index++) {
                int offset = index * (block + gap);
                int x0 = upright ? left : left + offset, x1 = upright ? right : x0 + block;
                // Upright: the first step is the lowest block.
                int y0 = upright ? bottom - offset - block : top, y1 = upright ? y0 + block : bottom;
                boolean current = index == numbered;
                paint.setColor(index < step && !current ? theme.accent : theme.well);
                canvas.drawRect(x0, y0, x1, y1, paint);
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
}
