package dev.dmgaudio.fix;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.widget.SeekBar;

/**
 * A vertical mixing-desk fader for one EQ band.
 *
 * It remains a SeekBar, so progress, listeners and accessibility actions behave
 * as the framework defines them; only drawing, touch and keys are replaced.
 *
 * Touch: drag the fader cap. A touch that starts elsewhere on the track is left
 * to the page, so scrolling past the faders cannot change the sound by
 * accident. Touching a cap also picks that band: it takes the focus and stays
 * highlighted and held, so the D-pad or stick then moves it, until another band
 * is picked. Gamepad or keyboard: left and right move
 * between bands as usual; press A (or Enter) to hold the fader, then up and down
 * change it and A or B releases it. Holding is explicit so that up and down can
 * still leave the row of faders.
 */
final class BandSlider extends SeekBar {
    private final Paint paint = new Paint();
    private final float density;
    private OnSeekBarChangeListener client;
    private boolean userChange;
    private boolean tracking;
    private boolean held;
    private float grabOffset;
    /** 0: one segment per step, lit from the centre line (EQ bands). Otherwise a level meter of this many segments, lit from the bottom. */
    private int meterSegments;

    BandSlider(Context context) {
        super(context);
        density = context.getResources().getDisplayMetrics().density;
        setProgressDrawable(null);
        setThumb(null);
        setBackground(null);
        setPadding(0, 0, 0, 0);
        setFocusable(true);
        // A touched band takes the focus, so the controller carries on with it.
        setFocusableInTouchMode(true);
        setDefaultFocusHighlightEnabled(false); // The cap draws its own focus ring.
    }

    @Override public void setOnSeekBarChangeListener(OnSeekBarChangeListener listener) {
        client = listener;
        // Changes this view makes for the user are reported as user changes,
        // exactly as a framework SeekBar reports its own touch and key input.
        super.setOnSeekBarChangeListener(listener == null ? null : new OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int progress, boolean fromUser) {
                listener.onProgressChanged(bar, progress, fromUser || userChange);
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { listener.onStartTrackingTouch(bar); }
            @Override public void onStopTrackingTouch(SeekBar bar) { listener.onStopTrackingTouch(bar); }
        });
    }

    boolean isHeld() { return held; }

    /** Draws a level, lit from the bottom in this many segments, instead of a gain around a centre line. */
    void setMeter(int segments) {
        meterSegments = Math.max(0, segments);
        invalidate();
    }

    /** A step from the gamepad or keyboard, with its sound. */
    private void step(int change, KeyEvent event) {
        int before = getProgress();
        setByUser(before + change);
        if (getProgress() != before) Sfx.play(change > 0 ? Sfx.UP : Sfx.DOWN);
        else if (event.getRepeatCount() == 0) Sfx.play(Sfx.BUMP);
    }

    private void setByUser(int progress) {
        progress = Math.max(0, Math.min(getMax(), progress));
        if (progress == getProgress()) return;
        userChange = true;
        try {
            setProgress(progress);
        } finally {
            userChange = false;
        }
    }

    @Override protected synchronized void onMeasure(int widthSpec, int heightSpec) {
        int width = getDefaultSize(Math.round(44 * density), widthSpec);
        int height = getDefaultSize(Math.round(160 * density), heightSpec);
        setMeasuredDimension(width, height);
    }

    private float inset() { return 15 * density; }

    private float positionOf(int progress) {
        float travel = getHeight() - 2 * inset();
        return inset() + travel * (1f - progress / (float) Math.max(1, getMax()));
    }

    @Override protected synchronized void onDraw(Canvas canvas) {
        boolean enabled = isEnabled();
        float unit = Math.round(2 * density);
        float x = Math.round(getWidth() / 2f);
        float top = inset();
        float bottom = getHeight() - inset();
        float thumb = Math.round(positionOf(getProgress()));
        boolean meter = meterSegments > 0;
        int steps = meter ? meterSegments : Math.max(1, getMax());
        int zero = steps / 2;
        float pitch = (bottom - top) / steps;
        float half = Math.round(5 * density);
        // A column of segments, lit from the centre line to the cap, or from the bottom for a level.
        int progress = meter ? Math.round(getProgress() * steps / (float) Math.max(1, getMax())) : getProgress();
        Palette theme = Ui.palette();
        boolean seasonal = theme.seasonal();
        for (int step = 0; step < steps; step++) {
            // Segment "step" covers the travel between values step and step + 1, counted from the bottom.
            boolean lit = meter ? step < progress
                    : progress > zero ? step >= zero && step < progress : step < zero && step >= progress;
            float segmentBottom = bottom - step * pitch;
            // A seasonal theme: an EQ fader's lit segments take the volume bar's row colours, counted from the centre line.
            int own = lit && enabled && !meter && seasonal ? theme.faderColour(step >= zero ? step - zero : zero - 1 - step, Math.max(1, zero)) : 0;
            paint.setColor(own != 0 ? Palette.mix(Ui.SURFACE, own, SEASONAL_FILL)
                    : lit ? litColour(enabled, meter) : meter ? Ui.SURFACE_HIGH : Palette.alpha(Ui.SURFACE_HIGH, UNLIT_ALPHA));
            canvas.drawRect(x - half, Math.round(segmentBottom - pitch + unit / 2), x + half,
                    Math.round(segmentBottom - unit / 2), paint);
        }
        if (!meter) {
            // Zero marks either side of the column.
            float middle = Math.round(positionOf(zero));
            paint.setColor(enabled ? Ui.MUTED : Ui.FAINT);
            canvas.drawRect(x - half - 3 * unit, middle - unit / 2, x - half - unit, middle + unit / 2, paint);
            canvas.drawRect(x + half + unit, middle - unit / 2, x + half + 3 * unit, middle + unit / 2, paint);
        }
        // Fader cap: a block with stepped corners on a hard shadow.
        float capWidth = Math.round(Math.min(getWidth() - 4 * density, CAP_WIDTH_DP * density) / 2);
        float capHeight = Math.round(CAP_HEIGHT_DP * density / 2);
        boolean grabbed = held || tracking;
        if (enabled && (grabbed || isFocused())) {
            // Held: bright outline; only focused (controller): the theme's dim colour lightened a little.
            paint.setColor(grabbed ? Ui.ACCENT : Palette.mix(Ui.ACCENT_DIM, Ui.TEXT, 0.35f));
            block(canvas, x - capWidth - 2 * unit, thumb - capHeight - 2 * unit,
                    x + capWidth + 2 * unit, thumb + capHeight + 2 * unit, unit);
        } else {
            paint.setColor(Ui.SHADOW);
            block(canvas, x - capWidth + unit, thumb - capHeight + unit, x + capWidth + unit, thumb + capHeight + unit, unit);
        }
        // A darker shade of the theme's colour, not white; a little lighter while held.
        paint.setColor(!enabled ? Ui.FAINT : grabbed ? Palette.mix(Ui.ACCENT_DIM, Ui.ACCENT, 0.45f) : Ui.ACCENT_DIM);
        block(canvas, x - capWidth, thumb - capHeight, x + capWidth, thumb + capHeight, unit);
        paint.setColor(enabled ? Ui.ACCENT : Ui.SURFACE);
        canvas.drawRect(x - capWidth + 1.5f * unit, thumb - unit / 2, x + capWidth - 1.5f * unit, thumb + unit / 2, paint);
    }

    /**
     * The drawn cap, in dp: about a third of the earlier 30 x 16 block. Only the picture is small;
     * the whole column still takes the touch.
     */
    static final int CAP_WIDTH_DP = 18, CAP_HEIGHT_DP = 8;
    /** How far the EQ fill is lifted from the theme's dim colour towards its bright one. */
    static final float FILL_LIFT = 0.35f;
    private static final int UNLIT_ALPHA = 140;

    /**
     * The lit part of the column. An EQ fader's fill is a darker shade of the theme's colour, so the
     * spectrum bars behind it stay readable; a level meter keeps the bright one.
     */
    /** How much of a seasonal row colour a lit segment shows over the card, so the spectrum behind stays readable. */
    private static final float SEASONAL_FILL = 0.8f;

    static int litColour(boolean enabled, boolean meter) {
        if (!enabled) return Ui.ACCENT_DIM;
        return meter ? Ui.ACCENT : Palette.mix(Ui.ACCENT_DIM, Ui.ACCENT, FILL_LIFT);
    }

    /** A rectangle with each corner cut by one square step. */
    private void block(Canvas canvas, float left, float top, float right, float bottom, float unit) {
        canvas.drawRect(left + unit, top, right - unit, bottom, paint);
        canvas.drawRect(left, top + unit, right, bottom - unit, paint);
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        if (!isEnabled()) return false;
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                grabOffset = event.getY() - positionOf(getProgress());
                if (Math.abs(grabOffset) > 26 * density) return false; // Not on the cap: let the page scroll.
                // A held fader keeps its own vertical drags inside a scrolling page.
                if (getParent() != null) getParent().requestDisallowInterceptTouchEvent(true);
                tracking = true;
                setPressed(true);
                if (!isFocused()) requestFocus();
                held = true; // Picked: highlighted, and up and down move it. No sound: the touch is the feedback.
                if (client != null) client.onStartTrackingTouch(this);
                invalidate();
                return true;
            case MotionEvent.ACTION_MOVE:
                if (tracking) moveTo(event.getY() - grabOffset);
                return true;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_CANCEL:
                if (tracking) {
                    if (event.getActionMasked() == MotionEvent.ACTION_UP) moveTo(event.getY() - grabOffset);
                    tracking = false;
                    setPressed(false);
                    if (client != null) client.onStopTrackingTouch(this);
                    invalidate();
                }
                return true;
            default:
                return true;
        }
    }

    private void moveTo(float y) {
        float travel = Math.max(1, getHeight() - 2 * inset());
        float fraction = 1f - (y - inset()) / travel;
        setByUser(Math.round(fraction * getMax()));
    }

    @Override public boolean onKeyDown(int code, KeyEvent event) {
        if (!isEnabled()) return false;
        boolean confirm = code == KeyEvent.KEYCODE_DPAD_CENTER || code == KeyEvent.KEYCODE_ENTER
                || code == KeyEvent.KEYCODE_NUMPAD_ENTER || code == KeyEvent.KEYCODE_BUTTON_A;
        if (confirm) {
            if (event.getRepeatCount() == 0) setHeld(!held);
            return true;
        }
        if (held) {
            switch (code) {
                case KeyEvent.KEYCODE_DPAD_UP: step(1, event); return true;
                case KeyEvent.KEYCODE_DPAD_DOWN: step(-1, event); return true;
                case KeyEvent.KEYCODE_BUTTON_B:
                case KeyEvent.KEYCODE_BACK:
                case KeyEvent.KEYCODE_ESCAPE: setHeld(false); return true;
                default: break;
            }
        }
        // Plus and minus adjust at any time, as on a framework SeekBar.
        if (code == KeyEvent.KEYCODE_PLUS || code == KeyEvent.KEYCODE_EQUALS) { step(1, event); return true; }
        if (code == KeyEvent.KEYCODE_MINUS) { step(-1, event); return true; }
        return false; // Arrows move focus between the faders and the rest of the page.
    }

    @Override public synchronized void setProgress(int progress) {
        super.setProgress(progress);
        invalidate(); // No framework thumb or track is present to redraw for us.
    }

    private void setHeld(boolean value) {
        if (held == value) return;
        held = value;
        Sfx.play(value ? Sfx.GRAB : Sfx.DROP);
        invalidate();
    }

    @Override protected void onFocusChanged(boolean focused, int direction, android.graphics.Rect previous) {
        super.onFocusChanged(focused, direction, previous);
        if (!focused) held = false;
        invalidate();
    }

    @Override public void setEnabled(boolean enabled) {
        super.setEnabled(enabled);
        if (!enabled) held = false;
        invalidate();
    }

    @Override public CharSequence getAccessibilityClassName() { return SeekBar.class.getName(); }
}
