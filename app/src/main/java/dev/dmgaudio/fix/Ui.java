package dev.dmgaudio.fix;

import android.animation.ValueAnimator;
import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.InsetDrawable;
import android.graphics.drawable.StateListDrawable;
import android.os.SystemClock;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;

/**
 * The app's visual language: one palette and one factory per control, so every
 * screen, dialog and the floating overlay look the same. Framework widgets are
 * restyled rather than replaced, which keeps touch, gamepad focus and
 * accessibility behaviour exactly as Android provides it.
 *
 * The look is a handheld of the early nineties: four shades of LCD green on a
 * dark case, a pixel typeface, square boxes with stepped corners and hard
 * shadows, and level meters built from separate segments.
 *
 * Text that asks for attention is written in the theme's own accent colour. The
 * amber of {@link #WARNING} is kept for the small state lamps only, where a
 * second colour is what tells "needs a look" from "on".
 */
final class Ui {
    // The four LCD greens, plus tints of them for text on a dark background.
    // The colours of the theme in use. They are set once, before any screen is built,
    // by use(); a change of theme rebuilds the screen.
    static int BACKGROUND, SURFACE, SURFACE_HIGH, STROKE, TEXT, MUTED, FAINT, ACCENT, ACCENT_DIM, ACCENT_WASH;
    static int ON_ACCENT, WARNING, DANGER, IDLE, SHADOW, WELL;
    /** The small spaced captions' colour: the accent, or a seasonal theme's second highlight. */
    static int SECOND;
    private static Palette palette;
    static { use(Palette.ALL[0]); }

    static Palette palette() { return palette; }

    /** The text colour choice: one of Palette.TEXT_MODES. */
    private static String textMode = Palette.DEFAULT_TEXT_MODE;

    static String textMode() { return textMode; }

    static void use(Palette theme) {
        palette = theme;
        BACKGROUND = theme.background;
        SURFACE = theme.surface;
        SURFACE_HIGH = theme.surfaceHigh;
        STROKE = theme.stroke;
        int[] text = theme.textColours(textMode);
        TEXT = text[0];
        MUTED = text[1];
        FAINT = text[2];
        ACCENT = theme.accent;
        ACCENT_DIM = theme.accentDim;
        ACCENT_WASH = Palette.alpha(theme.accent, 64);
        ON_ACCENT = theme.onAccent;
        WARNING = theme.warning;
        DANGER = theme.danger;
        IDLE = theme.idle;
        SHADOW = theme.shadow;
        WELL = theme.well;
        SECOND = theme.second;
    }

    private static final String LOOK = "look";

    /** Puts the saved theme into use. Call before building any view. */
    static void loadTheme(Context context) {
        android.content.SharedPreferences look = context.getSharedPreferences(LOOK, Context.MODE_PRIVATE);
        textMode = validTextMode(look.getString("text", Palette.DEFAULT_TEXT_MODE));
        use(Palette.byId(look.getString("theme", "")));
    }

    static String validTextMode(String mode) {
        for (String known : Palette.TEXT_MODES) if (known.equals(mode)) return known;
        return Palette.DEFAULT_TEXT_MODE;
    }

    static void saveTextMode(Context context, String mode) {
        textMode = validTextMode(mode);
        context.getSharedPreferences(LOOK, Context.MODE_PRIVATE).edit().putString("text", textMode).apply();
        use(palette);
    }

    /** Which list the theme chooser opens with: the seasonal one once switched to, until switched back. */
    static boolean seasonalList(Context context) {
        return context.getSharedPreferences(LOOK, Context.MODE_PRIVATE).getBoolean("seasonal_list", false);
    }

    static void saveSeasonalList(Context context, boolean seasonal) {
        context.getSharedPreferences(LOOK, Context.MODE_PRIVATE).edit().putBoolean("seasonal_list", seasonal).apply();
    }

    static void saveTheme(Context context, Palette theme) {
        context.getSharedPreferences(LOOK, Context.MODE_PRIVATE).edit().putString("theme", theme.id).apply();
        use(theme);
    }

    static final int BUTTON_PRIMARY = 0;
    static final int BUTTON_TONAL = 1;
    static final int BUTTON_QUIET = 2;
    static final int BUTTON_DANGER = 3;

    private static Typeface pixelFace;

    private Ui() { }

    static int dp(Context context, float value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }

    /** The pixel typeface (Jersey 15, SIL Open Font License). It has one weight; titles differ by size. */
    static Typeface font(Context context, boolean strong) {
        if (pixelFace == null) {
            try {
                pixelFace = new Typeface.Builder(context.getAssets(), "fonts/Jersey15-Regular.ttf").build();
            } catch (RuntimeException unavailable) {
                pixelFace = null;
            }
            if (pixelFace == null) pixelFace = Typeface.MONOSPACE;
        }
        return pixelFace;
    }

    /** Text sizes are given as for an ordinary typeface; the pixel one is drawn smaller in its box. */
    static float sized(float size) { return size * 1.22f; }

    /** A flat square of colour. The radius is kept for callers and ignored: nothing here is round. */
    static GradientDrawable shape(int color, float radius) {
        GradientDrawable drawable = new GradientDrawable();
        drawable.setColor(color);
        return drawable;
    }

    /** A box with stepped corners and a border, as a pixel artist would round it. */
    static Drawable box(Context context, int fill, int border) {
        return new PixelBox(context, fill, border, 2, 0, false);
    }

    /** A box that stands off the page on a hard shadow, for things that can be pressed. */
    static Drawable raised(Context context, int fill, int border, int borderDp) {
        return new PixelBox(context, fill, border, borderDp, 3, true);
    }

    static Drawable outlined(Context context, int color, float radiusDp, int stroke) {
        return box(context, color, stroke);
    }

    /** A background that shows a clear accent frame when reached with a gamepad or keyboard. */
    static Drawable focusable(Context context, int color, int stroke, float radiusDp) {
        StateListDrawable states = new StateListDrawable();
        states.addState(new int[]{android.R.attr.state_focused}, new PixelBox(context, color, ACCENT, 3, 0, false));
        states.addState(new int[]{android.R.attr.state_pressed}, box(context, SURFACE_HIGH, stroke == 0 ? 0 : ACCENT_DIM));
        states.addState(new int[]{}, box(context, color, stroke));
        return states;
    }

    /** Thin dark lines across a picture, like the rows of an old screen. */
    static Drawable scanlines(Context context) {
        return new Scanlines(dp(context, 3));
    }

    static TextView label(Context context, CharSequence value, float size, int color) {
        TextView view = new TextView(context);
        view.setText(value);
        view.setTextSize(sized(size));
        view.setTextColor(color);
        view.setLineSpacing(dp(context, 2), 1);
        view.setTypeface(font(context, false));
        return view;
    }

    static TextView title(Context context, CharSequence value, float size) {
        TextView view = label(context, value, size, TEXT);
        view.setTypeface(font(context, true));
        return view;
    }

    /** Small spaced capitals used above a group of related controls. */
    static TextView caption(Context context, CharSequence value) {
        TextView view = label(context, value.toString().toUpperCase(java.util.Locale.ROOT), 11, SECOND);
        view.setLetterSpacing(0.14f);
        view.setTypeface(font(context, true));
        return view;
    }

    static TextView mono(Context context, CharSequence value, float size, int color) {
        TextView view = label(context, value, size, color);
        view.setTypeface(Typeface.MONOSPACE);
        return view;
    }

    static LinearLayout column(Context context) {
        LinearLayout layout = new LinearLayout(context);
        layout.setOrientation(LinearLayout.VERTICAL);
        return layout;
    }

    static LinearLayout row(Context context) {
        LinearLayout layout = new LinearLayout(context);
        layout.setOrientation(LinearLayout.HORIZONTAL);
        layout.setGravity(Gravity.CENTER_VERTICAL);
        return layout;
    }

    static LinearLayout card(Context context) {
        LinearLayout card = column(context);
        int padding = dp(context, 16);
        card.setPadding(padding, padding, padding, padding);
        card.setBackground(new PixelBox(context, SURFACE, STROKE, 2, 4, false));
        card.setPadding(padding, padding, padding + dp(context, 4), padding + dp(context, 4));
        return card;
    }

    static View divider(Context context) {
        View line = new View(context);
        line.setBackgroundColor(STROKE);
        return line;
    }

    static void add(LinearLayout parent, View child, int topDp) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, -2);
        params.topMargin = dp(parent.getContext(), topDp);
        parent.addView(child, params);
    }

    static void addDivider(LinearLayout parent, int verticalDp) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-1, Math.max(1, dp(parent.getContext(), 1)));
        params.topMargin = dp(parent.getContext(), verticalDp);
        params.bottomMargin = dp(parent.getContext(), verticalDp);
        parent.addView(divider(parent.getContext()), params);
    }

    /**
     * Switching a control off while the gamepad is on it makes Android drop its focus, which then lands
     * on the first control on screen: the menu. The app switches controls off for the moment a request
     * runs, so pressing the Speaker EQ switch threw focus to the menu and back. The controls made here
     * therefore stay where they are while they have focus: they are dimmed and ignore presses instead,
     * and are switched off for real once focus has moved on.
     */
    private static final float WAITING_ALPHA = .45f;

    /** A button that makes its sound when it is used, by touch or by gamepad. */
    static final class Press extends Button {
        int sound = Sfx.SELECT;
        private boolean waiting;
        Press(Context context) { super(context); }
        @Override public void setEnabled(boolean enabled) {
            if (!enabled && isFocused()) {
                waiting = true;
                setAlpha(WAITING_ALPHA);
                return;
            }
            if (waiting) {
                waiting = false;
                setAlpha(1f);
            }
            super.setEnabled(enabled);
        }
        @Override public boolean performClick() {
            if (waiting) return true;
            Sfx.play(sound);
            return super.performClick();
        }
    }

    private static final class Flip extends Switch {
        private boolean waiting;
        Flip(Context context) { super(context); }
        @Override public void setEnabled(boolean enabled) {
            if (!enabled && isFocused()) {
                waiting = true;
                setAlpha(WAITING_ALPHA);
                return;
            }
            if (waiting) {
                waiting = false;
                setAlpha(1f);
            }
            super.setEnabled(enabled);
        }
        @Override public boolean performClick() {
            if (waiting) return true;
            Sfx.play(Sfx.SELECT);
            return super.performClick();
        }
        // A switch can also be dragged; a waiting one takes no touch at all.
        @Override public boolean onTouchEvent(android.view.MotionEvent event) {
            return waiting || super.onTouchEvent(event);
        }
    }

    private static final class Choice extends RadioButton {
        private boolean waiting;
        Choice(Context context) { super(context); }
        @Override public void setEnabled(boolean enabled) {
            if (!enabled && isFocused()) {
                waiting = true;
                setAlpha(WAITING_ALPHA);
                return;
            }
            if (waiting) {
                waiting = false;
                setAlpha(1f);
            }
            super.setEnabled(enabled);
        }
        @Override public boolean performClick() {
            if (waiting) return true;
            Sfx.play(Sfx.SELECT);
            return super.performClick();
        }
    }

    /** Gives a button made here another sound, or none. */
    static Button sound(Button button, int sound) {
        if (button instanceof Press) ((Press) button).sound = sound;
        return button;
    }

    /** The way out of a dialog: quiet, and with the cancel sound. */
    static Button cancel(Context context, CharSequence value) {
        return sound(button(context, value, BUTTON_QUIET), Sfx.CANCEL);
    }

    static Button button(Context context, CharSequence value, int style) {
        Press view = new Press(context);
        if (style == BUTTON_PRIMARY) view.sound = Sfx.APPLY;
        view.setText(value);
        view.setAllCaps(false);
        view.setTextSize(sized(15));
        view.setTypeface(font(context, true));
        view.setMinHeight(dp(context, 46));
        view.setMinimumHeight(dp(context, 46));
        view.setMinWidth(0);
        view.setMinimumWidth(0);
        view.setStateListAnimator(null);
        view.setElevation(0);
        // The shadow sits to the right of and below the face, so the label is centred on the face.
        view.setPadding(dp(context, 14), 0, dp(context, 17), dp(context, 3));
        int fill = style == BUTTON_PRIMARY ? ACCENT : style == BUTTON_QUIET ? Color.TRANSPARENT : SURFACE_HIGH;
        int text = style == BUTTON_PRIMARY ? ON_ACCENT : style == BUTTON_DANGER ? DANGER : TEXT;
        int stroke = style == BUTTON_PRIMARY ? ON_ACCENT : style == BUTTON_DANGER ? Palette.mix(DANGER, SURFACE, 0.45f)
                : style == BUTTON_QUIET ? FAINT : STROKE;
        int[][] states = {{-android.R.attr.state_enabled}, {android.R.attr.state_selected}, {}};
        view.setTextColor(new ColorStateList(states, new int[]{FAINT, ON_ACCENT, text}));
        StateListDrawable background = new StateListDrawable();
        background.addState(new int[]{-android.R.attr.state_enabled},
                new PixelBox(context, style == BUTTON_QUIET ? Color.TRANSPARENT : Palette.mix(SURFACE, WELL, 0.3f),
                        Palette.mix(SURFACE, SURFACE_HIGH, 0.9f), 2, 3, false));
        // A chosen chip keeps its filled face in focus, so its dark label stays readable.
        background.addState(new int[]{android.R.attr.state_focused, android.R.attr.state_selected},
                raised(context, ACCENT, TEXT, 3));
        background.addState(new int[]{android.R.attr.state_focused},
                raised(context, style == BUTTON_PRIMARY || style == BUTTON_QUIET ? fill : Palette.mix(SURFACE_HIGH, STROKE, 0.5f),
                        style == BUTTON_PRIMARY ? TEXT : ACCENT, 3));
        background.addState(new int[]{android.R.attr.state_selected}, raised(context, ACCENT, ON_ACCENT, 2));
        background.addState(new int[]{}, raised(context, fill, stroke, 2));
        view.setBackground(background);
        return view;
    }

    /** A compact button, used for presets and small inline actions. Selected marks the one in use. */
    static Button chip(Context context, CharSequence value) {
        Button view = button(context, value, BUTTON_TONAL);
        view.setTextSize(sized(14));
        view.setMinHeight(dp(context, 40));
        view.setMinimumHeight(dp(context, 40));
        view.setPadding(dp(context, 12), 0, dp(context, 15), dp(context, 3));
        return view;
    }

    static Switch toggle(Context context, CharSequence value) {
        Switch view = new Flip(context);
        view.setText(value);
        view.setTextSize(sized(16));
        view.setTypeface(font(context, true));
        int[][] enabledStates = {{-android.R.attr.state_enabled}, {}};
        view.setTextColor(new ColorStateList(enabledStates, new int[]{FAINT, TEXT}));
        view.setMinHeight(dp(context, 48));
        view.setMinimumHeight(dp(context, 48));
        view.setSwitchPadding(dp(context, 14));
        view.setPadding(dp(context, 8), 0, dp(context, 6), 0);
        view.setShowText(false);
        int[][] states = {{-android.R.attr.state_enabled, android.R.attr.state_checked},
                {-android.R.attr.state_enabled}, {android.R.attr.state_checked}, {}};
        // A square block that slides in a square slot.
        GradientDrawable thumb = new GradientDrawable();
        thumb.setSize(dp(context, 20), dp(context, 20));
        // The bright block is the handle: left and dim for off, right and lit for on.
        // Off uses the theme's own grey, not the text colour choice: Tinted text would pull it toward on.
        thumb.setColor(new ColorStateList(states, new int[]{ACCENT_DIM, Palette.mix(SURFACE_HIGH, STROKE, 0.4f), ACCENT, palette.muted}));
        view.setThumbDrawable(new InsetDrawable(thumb, dp(context, 5)));
        GradientDrawable track = new GradientDrawable();
        track.setSize(dp(context, 54), dp(context, 30));
        track.setColor(new ColorStateList(states, new int[]{Palette.mix(SURFACE, SURFACE_HIGH, 0.6f), Palette.mix(WELL, SURFACE, 0.5f),
                Palette.mix(ACCENT_DIM, SURFACE_HIGH, 0.5f), WELL}));
        track.setStroke(dp(context, 2), new ColorStateList(states,
                new int[]{ACCENT_DIM, SURFACE_HIGH, ACCENT, palette.faint}));
        view.setTrackDrawable(track);
        view.setSwitchMinWidth(dp(context, 54));
        view.setBackground(focusable(context, Color.TRANSPARENT, 0, 12));
        return view;
    }

    /** One choice of a segmented control; see {@link #segments(Context)}. */
    static RadioButton segment(Context context, CharSequence value) {
        RadioButton view = new Choice(context);
        view.setId(View.generateViewId());
        view.setText(value);
        view.setTextSize(sized(14));
        view.setTypeface(font(context, true));
        view.setGravity(Gravity.CENTER);
        view.setSingleLine(true);
        view.setEllipsize(TextUtils.TruncateAt.END);
        view.setButtonDrawable(null);
        view.setMinHeight(dp(context, 42));
        view.setMinimumHeight(dp(context, 42));
        view.setPadding(dp(context, 10), 0, dp(context, 10), 0);
        int[][] states = {{-android.R.attr.state_enabled, android.R.attr.state_checked},
                {-android.R.attr.state_enabled}, {android.R.attr.state_checked}, {}};
        view.setTextColor(new ColorStateList(states, new int[]{ON_ACCENT, FAINT, ON_ACCENT, MUTED}));
        StateListDrawable background = new StateListDrawable();
        background.addState(new int[]{-android.R.attr.state_enabled, android.R.attr.state_checked}, box(context, ACCENT_DIM, 0));
        background.addState(new int[]{android.R.attr.state_checked, android.R.attr.state_focused},
                new PixelBox(context, ACCENT, TEXT, 3, 0, false));
        background.addState(new int[]{android.R.attr.state_checked}, box(context, ACCENT, 0));
        background.addState(new int[]{android.R.attr.state_focused},
                new PixelBox(context, Color.TRANSPARENT, ACCENT, 3, 0, false));
        background.addState(new int[]{}, shape(Color.TRANSPARENT, 0));
        view.setBackground(background);
        return view;
    }

    /** Container for {@link #segment} choices; add each with {@link #addSegment}. */
    static RadioGroup segments(Context context) {
        RadioGroup group = new RadioGroup(context);
        group.setOrientation(LinearLayout.HORIZONTAL);
        int padding = dp(context, 4);
        group.setPadding(padding, padding, padding, padding);
        group.setBackground(box(context, WELL, STROKE));
        return group;
    }

    static void addSegment(RadioGroup group, RadioButton choice) {
        group.addView(choice, new RadioGroup.LayoutParams(0, -2, 1));
    }

    /**
     * A horizontal slider. A bipolar slider fills from its centre, for values
     * that are boosts and cuts around zero. With a gamepad it is picked up
     * with A before left and right change it; see {@link HoldSlider}.
     */
    static SeekBar slider(Context context, int max, boolean bipolar) {
        SeekBar view = new HoldSlider(context);
        view.setMax(max);
        view.setSplitTrack(false);
        view.setBackground(null);
        view.setProgressDrawable(new TrackDrawable(context, bipolar));
        view.setThumb(new ThumbDrawable(context));
        view.setThumbOffset(dp(context, 10));
        view.setPadding(dp(context, 10), 0, dp(context, 10), 0);
        view.setMinimumHeight(dp(context, 44));
        return view;
    }

    /** A row for chips that goes on in a new line when the screen is too narrow for all of them. */
    static LinearLayout flow(Context context) {
        return new Flow(context);
    }

    /**
     * Lays its children out side by side and starts a new line where the next one would not fit. Every chip is
     * in view whole and nothing scrolls sideways. A child wider than a whole line is given the line's width.
     */
    static final class Flow extends LinearLayout {
        private final int gap;

        Flow(Context context) {
            super(context);
            setOrientation(HORIZONTAL);
            gap = dp(context, 8);
        }

        /** Places the children for a line of the given width; returns the height and, in size[0], the width used. */
        private int place(int available, boolean layout, int[] size) {
            int x = 0, y = 0, line = 0, widest = 0;
            for (int index = 0; index < getChildCount(); index++) {
                View child = getChildAt(index);
                if (child.getVisibility() == GONE) continue;
                int width = child.getMeasuredWidth(), height = child.getMeasuredHeight();
                if (x > 0 && x + gap + width > available) {
                    y += line + gap;
                    x = 0;
                    line = 0;
                }
                if (x > 0) x += gap;
                if (layout) {
                    int left = getPaddingLeft() + x, top = getPaddingTop() + y;
                    child.layout(left, top, left + width, top + height);
                }
                x += width;
                line = Math.max(line, height);
                widest = Math.max(widest, x);
            }
            if (size != null) size[0] = widest;
            return y + line;
        }

        @Override
        protected void onMeasure(int widthSpec, int heightSpec) {
            boolean unbounded = MeasureSpec.getMode(widthSpec) == MeasureSpec.UNSPECIFIED;
            int available = unbounded ? Integer.MAX_VALUE / 2
                    : Math.max(0, MeasureSpec.getSize(widthSpec) - getPaddingLeft() - getPaddingRight());
            int childWidth = unbounded ? MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED)
                    : MeasureSpec.makeMeasureSpec(available, MeasureSpec.AT_MOST);
            int childHeight = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED);
            for (int index = 0; index < getChildCount(); index++) {
                View child = getChildAt(index);
                if (child.getVisibility() != GONE) child.measure(childWidth, childHeight);
            }
            int[] size = new int[1];
            int height = place(available, false, size);
            setMeasuredDimension(resolveSize(size[0] + getPaddingLeft() + getPaddingRight(), widthSpec),
                    resolveSize(height + getPaddingTop() + getPaddingBottom(), heightSpec));
        }

        @Override
        protected void onLayout(boolean changed, int left, int top, int right, int bottom) {
            place(Math.max(0, right - left - getPaddingLeft() - getPaddingRight()), true, null);
        }
    }

    /** A small filled square that carries a state colour. */
    static View dot(Context context, int color) {
        View view = new View(context);
        // A square lamp.
        GradientDrawable lamp = new GradientDrawable();
        lamp.setColor(color);
        view.setBackground(lamp);
        return view;
    }

    static void tintDot(View dot, int color) {
        if (dot.getBackground() instanceof GradientDrawable) ((GradientDrawable) dot.getBackground()).setColor(color);
    }

    /** Track of a horizontal slider, drawn as a row of segments; the level is supplied by the SeekBar. */
    private static final class TrackDrawable extends Drawable {
        private final Paint paint = new Paint();
        private final boolean bipolar;
        private final float thickness;
        private final float step;
        private final float gap;
        private boolean enabled = true;

        TrackDrawable(Context context, boolean bipolar) {
            this.bipolar = bipolar;
            thickness = dp(context, 10);
            step = dp(context, 6);
            gap = dp(context, 2);
        }

        @Override public void draw(Canvas canvas) {
            Rect bounds = getBounds();
            float top = Math.round(bounds.exactCenterY() - thickness / 2);
            float position = bounds.left + bounds.width() * getLevel() / 10000f;
            float origin = bipolar ? bounds.exactCenterX() : bounds.left;
            float from = Math.min(origin, position);
            float to = Math.max(origin, position);
            for (float x = bounds.left; x + step <= bounds.right + .5f; x += step + gap) {
                float middle = x + step / 2;
                boolean lit = middle >= from && middle <= to && to > from;
                paint.setColor(lit ? (enabled ? ACCENT : ACCENT_DIM) : SURFACE_HIGH);
                canvas.drawRect(x, top, x + step, top + thickness, paint);
            }
            if (bipolar) {
                paint.setColor(enabled ? MUTED : FAINT);
                canvas.drawRect(origin - gap / 2, top - gap * 2, origin + gap / 2, top + thickness + gap * 2, paint);
            }
        }

        @Override protected boolean onLevelChange(int level) { invalidateSelf(); return true; }
        @Override public boolean isStateful() { return true; }
        @Override protected boolean onStateChange(int[] states) {
            boolean now = false;
            for (int state : states) if (state == android.R.attr.state_enabled) now = true;
            if (now == enabled) return false;
            enabled = now;
            invalidateSelf();
            return true;
        }
        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** Square slider handle: framed while focused, lit while it is being moved. */
    private static final class ThumbDrawable extends Drawable {
        private final Paint paint = new Paint();
        private final int width;
        private final int height;
        private final float unit;
        private boolean enabled = true;
        private boolean focused;
        private boolean grabbed;

        ThumbDrawable(Context context) {
            width = dp(context, 20);
            height = dp(context, 30);
            unit = dp(context, 2);
        }

        @Override public void draw(Canvas canvas) {
            Rect bounds = getBounds();
            float left = Math.round(bounds.exactCenterX() - width / 2f + unit);
            float right = left + width - 2 * unit;
            float top = Math.round(bounds.exactCenterY() - height / 2f + unit);
            float bottom = top + height - 2 * unit;
            boolean lit = enabled && grabbed;
            if (enabled && (focused || grabbed)) {
                paint.setColor(lit ? TEXT : ACCENT);
                canvas.drawRect(left - unit, top - unit, right + unit, bottom + unit, paint);
            } else {
                paint.setColor(SHADOW);
                canvas.drawRect(left + unit, top + unit, right + unit, bottom + unit, paint);
            }
            paint.setColor(lit ? ACCENT : enabled ? TEXT : FAINT);
            canvas.drawRect(left, top, right, bottom, paint);
            paint.setColor(enabled ? ON_ACCENT : SURFACE);
            float middle = Math.round(bounds.exactCenterX());
            canvas.drawRect(middle - unit / 2, top + 2 * unit, middle + unit / 2, bottom - 2 * unit, paint);
        }

        @Override public int getIntrinsicWidth() { return width; }
        @Override public int getIntrinsicHeight() { return height; }
        @Override public boolean isStateful() { return true; }
        @Override protected boolean onStateChange(int[] states) {
            boolean nowEnabled = false;
            boolean nowFocused = false;
            boolean nowGrabbed = false;
            for (int state : states) {
                if (state == android.R.attr.state_enabled) nowEnabled = true;
                if (state == android.R.attr.state_focused) nowFocused = true;
                if (state == android.R.attr.state_pressed || state == android.R.attr.state_selected) nowGrabbed = true;
            }
            if (nowEnabled == enabled && nowFocused == focused && nowGrabbed == grabbed) return false;
            enabled = nowEnabled;
            focused = nowFocused;
            grabbed = nowGrabbed;
            invalidateSelf();
            return true;
        }
        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** A text field's cursor and selection in the theme's colours. */
    static void tint(android.widget.EditText field) {
        field.setHighlightColor(Palette.alpha(ACCENT, 110));
        if (android.os.Build.VERSION.SDK_INT >= 29) {
            GradientDrawable cursor = new GradientDrawable();
            cursor.setColor(ACCENT);
            cursor.setSize(dp(field.getContext(), 2), 0);
            field.setTextCursorDrawable(cursor);
            Drawable[] handles = {field.getTextSelectHandle(), field.getTextSelectHandleLeft(),
                    field.getTextSelectHandleRight()};
            for (Drawable handle : handles) {
                if (handle != null) handle.mutate().setTint(ACCENT);
            }
            if (handles[0] != null) field.setTextSelectHandle(handles[0]);
            if (handles[1] != null) field.setTextSelectHandleLeft(handles[1]);
            if (handles[2] != null) field.setTextSelectHandleRight(handles[2]);
        }
    }

    /**
     * The app's mark: five equaliser faders, as on the launcher icon, drawn in the theme's colours.
     * The launcher icon is the same picture in the original greens, drawn larger by
     * tools/make_icon.py.
     */
    /** A seasonal theme's header decoration, square by square. */
    static final class Pixels extends Drawable {
        private final Festive.Art art;
        private final int cell;
        private final Paint paint = new Paint();

        Pixels(Festive.Art art, int cell) {
            this.art = art;
            this.cell = cell;
        }

        @Override public void draw(Canvas canvas) {
            Rect bounds = getBounds();
            for (int row = 0; row < art.rows.length; row++) {
                for (int column = 0; column < art.rows[row].length(); column++) {
                    int colour = art.at(column, row);
                    if (colour == 0) continue;
                    paint.setColor(colour);
                    canvas.drawRect(bounds.left + column * cell, bounds.top + row * cell,
                            bounds.left + (column + 1) * cell, bounds.top + (row + 1) * cell, paint);
                }
            }
        }

        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    static final class Mark extends Drawable {
        // The launcher icon's five faders, one letter per square. O cap, S lit track, B unlit track,
        // s, G and D spare shades, a dot for nothing. tools/make_icon.py draws the same picture larger.
        static final String[] ROWS = {
                ".B...B...B...B...B.",
                ".B...B...B...B...B.",
                ".B...B..OOO..B...B.",
                ".B...B..OOO..B...B.",
                "OOO..B...S...B...B.",
                "OOO..B...S...B...B.",
                ".S...B...S...B..OOO",
                ".S...S...S...S..OOO",
                ".B...S...B...S...B.",
                ".B..OOO..B...S...B.",
                ".B..OOO..B..OOO..B.",
                ".B...B...B..OOO..B.",
                ".B...B...B...B...B.",
                ".B...B...B...B...B.",
                ".B...B...B...B...B.",
        };
        /** One step of the caps while the app works, and the least time the movement is shown. */
        private static final long STEP_MS = 110, SHOWN_MS = 660;
        private final Paint paint = new Paint();
        private boolean working;
        private boolean moving;
        private int step;
        private long shownUntil;
        private final Runnable tick = new Runnable() {
            @Override public void run() {
                long now = SystemClock.uptimeMillis();
                if (!working && now >= shownUntil) {
                    moving = false;
                    invalidateSelf();
                    return;
                }
                step++;
                invalidateSelf();
                scheduleSelf(this, now + STEP_MS);
            }
        };

        /**
         * Moves the caps while the app waits for the device, and puts them back when it has its
         * answer. A short wait is still shown for a moment, so that a quick request can be seen.
         * With animations switched off in Android's settings the mark stays still.
         */
        void setWorking(boolean value) {
            if (value == working) return;
            working = value;
            if (!value || !ValueAnimator.areAnimatorsEnabled()) return;
            long now = SystemClock.uptimeMillis();
            shownUntil = now + SHOWN_MS;
            // Scheduled afresh every time: a tick is lost when the mark's view was off screen.
            unscheduleSelf(tick);
            if (!moving) step = 0;
            moving = true;
            invalidateSelf();
            scheduleSelf(tick, now + STEP_MS);
        }

        @Override public void draw(Canvas canvas) {
            Rect bounds = getBounds();
            final String[] ROWS = moving ? Faders.rows(Faders.caps(step)) : Mark.ROWS;
            int columns = ROWS[0].length();
            int cell = Math.max(1, Math.min(bounds.width() / columns, bounds.height() / ROWS.length));
            int gap = Math.max(1, cell / 4);
            int left = bounds.left + (bounds.width() - cell * columns) / 2;
            int top = bounds.top + (bounds.height() - cell * ROWS.length) / 2;
            // A seasonal theme gives each fader's cap a colour of its own (a fader is four squares wide).
            int[] caps = palette.capColours();
            for (int row = 0; row < ROWS.length; row++) {
                for (int column = 0; column < columns; column++) {
                    char mark = ROWS[row].charAt(column);
                    int color;
                    switch (mark) {
                        case 'O': case 'D': color = caps == null ? TEXT : caps[(column / 4) % caps.length]; break;
                        case 'S': color = ACCENT; break;
                        case 's': color = ACCENT_DIM; break;
                        case 'B': color = SURFACE_HIGH; break;
                        case 'G': color = STROKE; break;
                        default: continue;
                    }
                    paint.setColor(color);
                    // A track is a column of separate segments; a cap is one solid block.
                    boolean solid = mark == 'O' || mark == 'D';
                    canvas.drawRect(left + column * cell, top + row * cell,
                            left + (column + 1) * cell, top + (row + 1) * cell - (solid ? 0 : gap), paint);
                }
            }
        }

        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /**
     * A rectangle whose corners are cut by one square step, with an optional
     * border and an optional hard shadow to its lower right. A pressable box
     * drops onto its shadow while pressed.
     */
    static final class PixelBox extends Drawable {
        private final Paint paint = new Paint();
        private final int fill;
        private final int border;
        private final float unit;
        private final float line;
        private final float shadow;
        private final boolean pressable;
        private boolean pressed;

        PixelBox(Context context, int fill, int border, int borderDp, int shadowDp, boolean pressable) {
            this.fill = fill;
            this.border = border;
            unit = dp(context, 2);
            line = dp(context, borderDp);
            shadow = dp(context, shadowDp);
            this.pressable = pressable;
        }

        @Override public void draw(Canvas canvas) {
            Rect bounds = getBounds();
            float left = bounds.left;
            float top = bounds.top;
            float right = bounds.right - shadow;
            float bottom = bounds.bottom - shadow;
            if (right - left < 4 * unit || bottom - top < 4 * unit) return;
            if (shadow > 0 && pressed) {
                left += shadow; top += shadow; right += shadow; bottom += shadow;
            } else if (shadow > 0) {
                paint.setColor(SHADOW);
                stepped(canvas, left + shadow, top + shadow, right + shadow, bottom + shadow);
            }
            if (Color.alpha(fill) != 0) {
                paint.setColor(fill);
                stepped(canvas, left, top, right, bottom);
            }
            if (Color.alpha(border) == 0 || line <= 0) return;
            paint.setColor(border);
            canvas.drawRect(left + unit, top, right - unit, top + line, paint);
            canvas.drawRect(left + unit, bottom - line, right - unit, bottom, paint);
            canvas.drawRect(left, top + unit, left + line, bottom - unit, paint);
            canvas.drawRect(right - line, top + unit, right, bottom - unit, paint);
            if (line > unit) {
                // A thick frame also fills the step between its edges.
                canvas.drawRect(left + unit, top + unit, left + line, top + line, paint);
                canvas.drawRect(right - line, top + unit, right - unit, top + line, paint);
                canvas.drawRect(left + unit, bottom - line, left + line, bottom - unit, paint);
                canvas.drawRect(right - line, bottom - line, right - unit, bottom - unit, paint);
            }
        }

        private void stepped(Canvas canvas, float left, float top, float right, float bottom) {
            canvas.drawRect(left + unit, top, right - unit, bottom, paint);
            canvas.drawRect(left, top + unit, right, bottom - unit, paint);
        }

        @Override public boolean isStateful() { return pressable; }
        @Override protected boolean onStateChange(int[] states) {
            boolean now = false;
            for (int state : states) if (state == android.R.attr.state_pressed) now = true;
            if (!pressable || now == pressed) return false;
            pressed = now;
            invalidateSelf();
            return true;
        }
        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    private static final class Scanlines extends Drawable {
        private final Paint paint = new Paint();
        private final int pitch;

        Scanlines(int pitch) {
            this.pitch = Math.max(2, pitch);
            paint.setColor(Palette.alpha(SHADOW, 70));
        }

        @Override public void draw(Canvas canvas) {
            Rect bounds = getBounds();
            for (int y = bounds.top; y < bounds.bottom; y += pitch) {
                canvas.drawRect(bounds.left, y, bounds.right, y + Math.max(1, pitch / 3), paint);
            }
        }
        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }
}
