package dev.dmgaudio.fix;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.os.SystemClock;
import android.view.View;

/**
 * Chunky spectrum bars with falling peak dots, one bar behind each EQ fader, in the theme's colours.
 * The bars rise at once and fall smoothly; a peak dot waits, then drops. Listens to {@link Spectrum}
 * only while it is on screen.
 */
final class SpectrumView extends View implements Spectrum.Listener {
    /**
     * The whole feature in one switch. False: no bars, no setting, no helper. To remove it for good,
     * delete Spectrum.java, EchoTap.java and this file, the SpectrumView lines in SystemEqPanel,
     * OverlayEq and MainActivity's full-screen editor (editorBars), and spectrum-tap in dmgaudio.sh
     * and RootClient.
     */
    static final boolean FEATURE = true;
    static final String PREFERENCE = "spectrum_bars";

    /**
     * The fader bank with the bars behind it, or the bank alone when {@code bars} is null.
     * {@code barsHeight} -1 fills the bank; the margins keep the bars between the value and name labels.
     */
    static View behind(Context context, SpectrumView bars, View bank, int barsHeight, int top, int bottom, boolean fill) {
        if (bars == null) return bank;
        android.widget.FrameLayout stage = new android.widget.FrameLayout(context);
        android.widget.FrameLayout.LayoutParams params = new android.widget.FrameLayout.LayoutParams(-1, barsHeight);
        params.topMargin = top;
        params.bottomMargin = bottom;
        stage.addView(bars, params);
        stage.addView(bank, new android.widget.FrameLayout.LayoutParams(-1, fill ? -1 : -2));
        return stage;
    }

    /** The on/off in the Equalizer page's settings. No toast: the line under the switch says what happened. */
    static void addSetting(Context context, android.widget.LinearLayout parent,
                           android.content.SharedPreferences preferences, SpectrumView bars) {
        android.widget.Switch toggle = Ui.toggle(context, "Spectrum bars");
        toggle.setChecked(preferences.getBoolean(PREFERENCE, false));
        android.widget.TextView note = Ui.label(context, NOTE, 12, Ui.MUTED);
        final android.widget.Switch[] shownWhenKnown = new android.widget.Switch[1];
        toggle.setOnCheckedChangeListener((view, on) -> {
            if (on == preferences.getBoolean(PREFERENCE, false)) return;
            if (!on) {
                preferences.edit().putBoolean(PREFERENCE, false).apply();
                bars.refresh();
                return;
            }
            // Off by default. Switched on only where the backend has the helper for this device.
            toggle.setEnabled(false);
            Spectrum.checkAvailable(context, available -> {
                toggle.setEnabled(true);
                preferences.edit().putBoolean(PREFERENCE, available).apply();
                note.setText(available ? NOTE : UNAVAILABLE + NOTE);
                note.setTextColor(available ? Ui.MUTED : Ui.ACCENT);
                if (toggle.isChecked() != available) toggle.setChecked(available);
                if (shownWhenKnown[0] != null) {
                    shownWhenKnown[0].setVisibility(Boolean.TRUE.equals(Spectrum.volumeKnown()) ? VISIBLE : GONE);
                }
                bars.refresh();
            });
        });
        Ui.add(parent, toggle, 10);
        Ui.add(parent, note, 2);
        addLevel(context, parent, preferences);
        android.widget.Switch follow = addFollow(context, parent, preferences);
        shownWhenKnown[0] = follow;
        // With the bars already on, the backend is asked once so the switch can show; no toast.
        if (preferences.getBoolean(PREFERENCE, false) && Spectrum.volumeKnown() == null) {
            Spectrum.checkAvailable(context, available ->
                    follow.setVisibility(Boolean.TRUE.equals(Spectrum.volumeKnown()) ? VISIBLE : GONE));
        }
        Help.set(toggle, "Spectrum bars", "Shows the sound behind the faders. A small root helper reads the speaker "
                + "DSP's own copy of what goes to the speaker: every path, games on ULL included, with your EQ already "
                + "in it. The app needs no permission for it. It runs only while the bars are on screen with the "
                + "screen on. Nothing is recorded or saved. Only on devices where it was measured.");
    }

    /**
     * The bars' sensitivity. The bars read the sound after the volume step, so a quiet step or a
     * custom volume curve can leave them low, and a loud one full: this moves them, nothing else.
     */
    private static void addLevel(Context context, android.widget.LinearLayout parent,
                                 android.content.SharedPreferences preferences) {
        android.widget.LinearLayout row = Ui.row(context);
        row.addView(Ui.label(context, "Bars level", 13, Ui.TEXT),
                new android.widget.LinearLayout.LayoutParams(0, -2, 1));
        android.widget.TextView value = Ui.label(context, "", 13, Ui.ACCENT);
        row.addView(value, new android.widget.LinearLayout.LayoutParams(-2, -2));
        Ui.add(parent, row, 10);
        android.widget.SeekBar slider = Ui.slider(context, Spectrum.TRIM_MAX_DB * 2, true);
        int saved = Spectrum.trim(context);
        slider.setProgress(saved + Spectrum.TRIM_MAX_DB);
        value.setText(levelText(saved));
        slider.setOnSeekBarChangeListener(new android.widget.SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(android.widget.SeekBar view, int progress, boolean fromUser) {
                int decibels = Spectrum.clampTrim(progress - Spectrum.TRIM_MAX_DB);
                value.setText(levelText(decibels));
                if (!fromUser) return;
                // The running helper picks the new value up by itself, without a restart.
                preferences.edit().putInt(Spectrum.TRIM_PREFERENCE, decibels).apply();
            }
            @Override public void onStartTrackingTouch(android.widget.SeekBar view) { }
            @Override public void onStopTrackingTouch(android.widget.SeekBar view) { }
        });
        Ui.add(parent, slider, 0);
        Help.set(slider, "Bars level", "How sensitive the spectrum bars are, from -16 to +16 dB. The bars read the "
                + "sound after the volume step, so they are lower at low volume and can differ with your own volume "
                + "curve. Raise this if they barely move, lower it if they stay full. It changes only the bars, "
                + "never the sound. Gamepad: A picks the slider up, then left and right change it.");
    }

    static String levelText(int decibels) {
        return decibels > 0 ? "+" + decibels + " dB" : decibels + " dB";
    }

    /**
     * Shown only where the backend names the mounted volume curve for the bars. On is how the bars
     * have always behaved; off takes the volume step out of them.
     */
    private static android.widget.Switch addFollow(Context context, android.widget.LinearLayout parent,
                                                   android.content.SharedPreferences preferences) {
        android.widget.Switch follow = Ui.toggle(context, "Bars follow volume");
        follow.setChecked(preferences.getBoolean(Spectrum.FOLLOW_PREFERENCE, false));
        follow.setOnCheckedChangeListener((view, on) ->
                preferences.edit().putBoolean(Spectrum.FOLLOW_PREFERENCE, on).apply());
        follow.setVisibility(Boolean.TRUE.equals(Spectrum.volumeKnown()) ? VISIBLE : GONE);
        Ui.add(parent, follow, 10);
        Help.set(follow, "Bars follow volume", "On: the bars are lower at low volume and higher at high volume, "
                + "because they read the sound after the volume step. Off: the app gives back what the volume step "
                + "takes away, on the firmware's curve or your own, so the bars show the music at the same height at "
                + "every volume. At the lowest steps they can still be a little lower. It changes only the bars, "
                + "never the sound.");
        return follow;
    }

    private static final String NOTE = "Testing. Bars behind the faders, here, in the full-screen editor and in the "
            + "overlay panel. They read the speaker DSP itself, games on ULL included.";
    private static final String UNAVAILABLE = "Not on this device yet, or root did not answer. ";

    /** Fall speeds, in bar heights per second, and how long a peak dot waits before it drops. */
    private static final float FALL = 1.6f, PEAK_FALL = 0.6f;
    private static final long PEAK_HOLD_MS = 600;
    private static final int BLOCKS = 16;
    private static final int PEAK_ALPHA = 105;

    private static final int BAR_ALPHA = 70;
    private final Paint bar = new Paint();
    private final Paint peak = new Paint();
    private final float[] level = new float[Spectrum.BANDS];
    private final float[] top = new float[Spectrum.BANDS];
    private final long[] topAt = new long[Spectrum.BANDS];
    private volatile double[] latest;
    private boolean listening;
    private boolean screenOff;
    private long lastFrame;

    SpectrumView(Context context) {
        super(context);
        bar.setColor(Palette.alpha(Ui.ACCENT, BAR_ALPHA));
        peak.setColor(Palette.alpha(Ui.ACCENT, PEAK_ALPHA));
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override public void onLevels(double[] decibels) {
        latest = decibels;
        postInvalidateOnAnimation();
    }

    /**
     * An overlay window stays "visible" with the screen off: without this the helper kept its audio
     * capture open, which keeps the device awake.
     */
    @Override public void onScreenStateChanged(int screenState) {
        super.onScreenStateChanged(screenState);
        screenOff = screenState == SCREEN_STATE_OFF;
        follow(shownNow());
    }

    private boolean shownNow() {
        return isAttachedToWindow() && isShown() && getWindowVisibility() == VISIBLE;
    }

    /**
     * Shown means this view and every parent are visible in a shown window: the app's pages switch with
     * setVisibility(GONE) in one window, so window visibility alone would keep the helper running on
     * every page.
     */
    @Override public void onVisibilityAggregated(boolean isVisible) {
        super.onVisibilityAggregated(isVisible);
        follow(isVisible && isAttachedToWindow());
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        android.view.Display display = getDisplay();
        screenOff = display != null && display.getState() == android.view.Display.STATE_OFF;
        follow(shownNow());
    }

    @Override protected void onDetachedFromWindow() {
        follow(false);
        super.onDetachedFromWindow();
    }

    private void follow(boolean on) {
        boolean wanted = on && !screenOff && getContext().getSharedPreferences(EqPrefs.FILE, 0).getBoolean(PREFERENCE, false);
        if (wanted == listening) return;
        listening = wanted;
        if (wanted) {
            Spectrum.listen(getContext(), this);
        } else {
            Spectrum.stop(this);
            java.util.Arrays.fill(level, 0);
            java.util.Arrays.fill(top, 0);
            invalidate();
        }
    }

    /** The setting changed: start or stop at once. */
    void refresh() {
        follow(shownNow());
    }

    @Override protected void onDraw(Canvas canvas) {
        long now = SystemClock.uptimeMillis();
        float seconds = lastFrame == 0 ? 0 : Math.min(0.1f, (now - lastFrame) / 1000f);
        lastFrame = now;
        double[] input = latest;
        // Read after the DSP: the levels have the EQ in them already. Null: the helper ended.
        double[] shaped = input;
        boolean moving = false;
        float width = getWidth(), height = getHeight();
        float column = width / Spectrum.BANDS;
        float gap = Math.max(2, column * 0.18f);
        float block = height / BLOCKS;
        float blockGap = Math.max(1, block * 0.22f);
        Palette theme = Ui.palette();
        boolean seasonal = theme.seasonal();
        for (int band = 0; band < Spectrum.BANDS; band++) {
            float target = shaped == null || !listening ? 0 : Spectrum.fraction(Spectrum.tilted(shaped[band], band));
            level[band] = target >= level[band] ? target : Math.max(target, level[band] - FALL * seconds);
            if (level[band] >= top[band]) {
                top[band] = level[band];
                topAt[band] = now;
            } else if (now - topAt[band] > PEAK_HOLD_MS) {
                top[band] = Math.max(level[band], top[band] - PEAK_FALL * seconds);
            }
            if (level[band] > 0 || top[band] > 0) moving = true;
            float left = band * column + gap / 2, right = (band + 1) * column - gap / 2;
            int lit = Math.round(level[band] * BLOCKS);
            for (int index = 0; index < lit; index++) {
                float bottom = height - index * block;
                // A seasonal theme: each row in the volume bar's colour for that row, as see-through as the accent is.
                if (seasonal) bar.setColor(Palette.alpha(theme.barColour(index, lit, BLOCKS, band), BAR_ALPHA));
                canvas.drawRect(left, bottom - block + blockGap, right, bottom, bar);
            }
            int dot = Math.min(BLOCKS - 1, Math.round(top[band] * BLOCKS));
            // Shown only above the bar: it drops back into the bar instead of sitting on it for good.
            if (top[band] > 0 && dot > lit) {
                float bottom = height - dot * block;
                // The dot of a bar with a cap of its own is in the cap's colour.
                int cap = seasonal ? theme.capColour(band) : 0;
                peak.setColor(Palette.alpha(cap != 0 ? cap : Ui.ACCENT, PEAK_ALPHA));
                canvas.drawRect(left, bottom - block + blockGap, right, bottom, peak);
            }
        }
        if (moving) postInvalidateOnAnimation();
    }
}
