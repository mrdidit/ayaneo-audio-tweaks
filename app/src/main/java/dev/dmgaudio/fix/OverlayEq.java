package dev.dmgaudio.fix;

import android.content.Context;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.TextView;

import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The Speaker EQ over a game, opened from the route tile: ten faders for one speaker path or for all, the
 * on/off choice and the presets. Touch only: its window never takes the focus, so the game keeps
 * the controller. It writes through the same backend commands, checks and journal as the
 * Equalizer page, and stores its changes where that page reads them.
 */
final class OverlayEq {
    interface Host { void close(); }

    static final String LAST_PATH = "overlay_eq_path";
    /** How solid the panel is, and how much the see-through cover behind it dims the game. One value each, so a setting can drive them later. */
    static final float PANEL_OPACITY = 0.9f;
    static final float COVER_DIM = 0.35f;
    private static final int BANK_DP = 170;
    private static final long BUSY_RETRY_MS = 700;
    private static final int BUSY_LIMIT = 8;

    private final Context context;
    private final RootClient root;
    private final Host host;
    private final SharedPreferences preferences;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final EqSpec[] specs = {new EqSpec(), new EqSpec(), new EqSpec()};
    /** Paths changed here and not yet written. A read of the backend keeps these as they are. */
    private final boolean[] dirty = new boolean[3];
    private final BandSlider[] faders = new BandSlider[EqSpec.BANDS];
    private final TextView[] values = new TextView[EqSpec.BANDS];
    /** All paths, then Primary, ULL and Media, as on the Equalizer page. */
    private final Button[] pathChips = new Button[4];
    private static final int ALL = -1;
    /**
     * Asked of {@link #build} instead of a path: the panel is the Headphone EQ's, for USB headphones
     * that are in use. One curve, no paths; it reads and writes through the headphone EQ backend.
     */
    static final int HEADPHONES = 3;
    private boolean headphones;
    private final java.util.List<Button> presetChips = new java.util.ArrayList<>();
    /** The user's preset chips with their curves, and the built-in ones, for marking the one in use. */
    private final java.util.List<Button> customChipList = new java.util.ArrayList<>();
    private final java.util.List<String> customValues = new java.util.ArrayList<>();
    private final Button[] builtInChips = new Button[SystemEqPanel.PRESET_NAMES.length];
    private Button power;
    private TextView state;
    private TextView allWarning;
    /** The path edited (0 Primary, 1 ULL, 2 Media), or ALL: one setting for every path. */
    private int path;
    private boolean enabled;
    private SpectrumView spectrum;
    private boolean powerDirty;
    private boolean usable;
    private boolean loaded;
    private boolean busy;
    /** The same mark as beside Speaker EQ on the Equalizer page: it moves while the EQ is read or written. */
    private final Ui.Mark mark = new Ui.Mark();

    private void setBusy(boolean value) {
        busy = value;
        mark.setWorking(value);
    }
    private boolean pending;
    private boolean tracking;
    private boolean disposed;
    private boolean closing;
    private boolean syncing;
    private int busyStreak;
    /** The write count this panel has seen; -1 until its first read, so it always reads first. */
    private long seenWrites = -1;
    private final Runnable submit = this::write;
    /** The "i" beside On and the lines it shows; only in a panel opened without the route tile. */
    private Button infoChip;
    private TextView routeInfo;
    private boolean routeReading;
    /** The host's one look at what is playing: the panel's own root calls stay the EQ's. */
    private java.util.function.Supplier<RouteOverlayStatus> routeReader;
    static final String ROUTE_READING = "Checking speaker route…";
    static final String ROUTE_UNREAD = "The speaker route could not be read.";
    static final String USB_READING = "Checking USB output…";
    static final String USB_UNREAD = "The USB output could not be read.";

    private String routeReading() { return headphones ? USB_READING : ROUTE_READING; }
    private String routeUnread() { return headphones ? USB_UNREAD : ROUTE_UNREAD; }

    /** The panel is the Headphone EQ's. */
    boolean headphones() { return headphones; }

    /** Told once when the headphone backend says the Headphone EQ is not there: the host opens the Speaker EQ instead. */
    private Runnable refused;
    void onRefused(Runnable refused) { this.refused = refused; }
    /** Under what the "i" shows: the only way a look is ever taken again. */
    static final String ROUTE_AGAIN = "Tap this text to read again.";
    /** What the host's look at opening found, as the "i" shows it; null until it has ended. */
    private String routeAnswer;
    /** The host's look at opening is still running: the "i" waits for it and takes none of its own. */
    private boolean routeChecking;
    /** A path was picked by hand, or a fader, a preset or On/Off was used on the one shown: the look's answer no longer moves the panel. */
    private boolean pathPicked;

    OverlayEq(Context context, RootClient root, Host host) {
        this.context = context;
        this.root = root;
        this.host = host;
        preferences = context.getSharedPreferences(EqPrefs.FILE, 0);
    }

    /** A second line under the state, about the path the panel opened on; gone once a path is chosen by hand. */
    private String openingNote;

    void noteOpening(String note) { openingNote = note; }

    /** The panel, for a route on path (0 Primary, 1 ULL, 2 Media), or -1 for the choice used last. */
    View build(int routePath) {
        headphones = routePath == HEADPHONES;
        path = headphones ? 0 : routePath >= 0 && routePath <= 2 ? routePath : Math.max(ALL, Math.min(2, preferences.getInt(LAST_PATH, 1)));
        if (headphones) specs[0].set(HeadphoneEqPanel.stored(preferences));
        LinearLayout panel = Ui.column(context);
        column = panel;
        panel.setBackground(new Ui.PixelBox(context, Palette.alpha(Ui.SURFACE, Math.round(PANEL_OPACITY * 255)),
                Ui.STROKE, 2, 3, false));
        panel.setPadding(dp(12), dp(8), dp(12), dp(10));
        panel.setClickable(true); // A touch on the panel never reaches the cover behind it.
        panel.setFocusable(false); // Clickable, but not something the controller selects.

        LinearLayout header = Ui.row(context);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = Ui.title(context, headphones ? "Headphone EQ" : "Speaker EQ", 17);
        header.addView(title, new LinearLayout.LayoutParams(-2, -2));
        ImageView markView = new ImageView(context);
        markView.setImageDrawable(mark);
        markView.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams markParams = new LinearLayout.LayoutParams(dp(29), dp(23));
        markParams.setMarginStart(dp(8));
        header.addView(markView, markParams);
        header.addView(new View(context), new LinearLayout.LayoutParams(0, 1, 1));
        power = quiet(Ui.chip(context, "Off"));
        power.setOnClickListener(view -> {
            enabled = !enabled;
            powerDirty = true;
            // The user is working on this path: the look's answer no longer moves the panel.
            pathPicked = true;
            showPower();
            queue(0);
        });
        infoChip = quiet(Ui.chip(context, "i"));
        infoChip.setContentDescription(headphones ? "Show what the USB output is playing" : "Show what is playing on the speakers");
        infoChip.setOnClickListener(view -> toggleRouteInfo());
        infoChip.setVisibility(View.GONE);
        LinearLayout.LayoutParams infoParams = new LinearLayout.LayoutParams(-2, -2);
        infoParams.setMarginEnd(dp(8));
        visualiserChip = quiet(Ui.chip(context, "Visualiser"));
        visualiserChip.setContentDescription("Open the visualiser");
        visualiserChip.setOnClickListener(view -> { if (visualiserOpener != null) visualiserOpener.run(); });
        visualiserChip.setVisibility(visualiserOpener != null ? View.VISIBLE : View.GONE);
        LinearLayout.LayoutParams visualiserParams = new LinearLayout.LayoutParams(-2, -2);
        visualiserParams.setMarginEnd(dp(8));
        header.addView(visualiserChip, visualiserParams);
        header.addView(infoChip, infoParams);
        header.addView(power, new LinearLayout.LayoutParams(-2, -2));
        TextView close = Ui.title(context, "×", 24);
        close.setGravity(Gravity.CENTER);
        close.setContentDescription("Close the EQ panel");
        close.setOnClickListener(view -> host.close());
        // Touch only: B closes the panel. It shows no focus mark, and it was the one control ready
        // while the state was still being read, so in key state the first focus fell on it unseen.
        close.setFocusable(false);
        header.addView(close, new LinearLayout.LayoutParams(dp(44), dp(40)));
        panel.addView(header, new LinearLayout.LayoutParams(-1, -2));
        routeInfo = Ui.label(context, "", 14, Ui.MUTED);
        routeInfo.setVisibility(View.GONE);
        routeInfo.setPadding(0, dp(2), 0, dp(6));
        // The user's own tap is the only thing that reads again; nothing refreshes by itself.
        routeInfo.setOnClickListener(view -> readRoute());
        panel.addView(routeInfo, new LinearLayout.LayoutParams(-1, -2));

        LinearLayout paths = Ui.row(context);
        for (int index = 0; index < pathChips.length; index++) {
            final int chosen = index;
            pathChips[index] = quiet(Ui.chip(context, index == 0 ? "All paths" : SystemEqPanel.PATH_NAMES[index - 1]));
            pathChips[index].setOnClickListener(view -> {
                path = chosen - 1;
                pathPicked = true;
                preferences.edit().putInt(LAST_PATH, path).apply();
                if (openingNote != null) {
                    // The note was about the path the panel chose; this one is the user's.
                    String said = String.valueOf(state.getText());
                    if (said.endsWith("\n" + openingNote)) state.setText(said.substring(0, said.length() - openingNote.length() - 1));
                    openingNote = null;
                }
                show();
            });
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
            if (index > 0) params.setMarginStart(dp(6));
            paths.addView(pathChips[index], params);
            // USB headphones have one curve: no paths to choose.
            if (headphones) pathChips[index].setVisibility(View.GONE);
        }
        // Save sits with the path it saves, in reach without scrolling. No keyboard over a game:
        // the curve gets a "Custom N" name, renamed on the Equalizer page.
        Button save = quiet(Ui.chip(context, "Save"));
        LinearLayout.LayoutParams saveParams = new LinearLayout.LayoutParams(-2, -2);
        saveParams.setMarginStart(headphones ? 0 : dp(16));
        paths.addView(save, saveParams);
        presetChips.add(save);
        Ui.add(panel, paths, 4);
        // As on the Equalizer page: with separate curves, All paths replaces them.
        allWarning = Ui.label(context, "The paths have separate curves. A change made here sets all three paths.", 12, Ui.ACCENT);
        allWarning.setVisibility(View.GONE);
        Ui.add(panel, allWarning, 4);

        LinearLayout bank = Ui.row(context);
        for (int index = 0; index < faders.length; index++) {
            final int band = index;
            LinearLayout column = Ui.column(context);
            column.setGravity(Gravity.CENTER_HORIZONTAL);
            values[index] = Ui.label(context, "0", 11, Ui.ACCENT);
            values[index].setGravity(Gravity.CENTER);
            column.addView(values[index], new LinearLayout.LayoutParams(-1, -2));
            BandSlider fader = new BandSlider(context);
            fader.setMax(24);
            fader.setFocusable(padOn()); // Touch only unless the controller is on: the game keeps it.
            fader.setFocusableInTouchMode(false);
            faders[index] = fader;
            column.addView(fader, new LinearLayout.LayoutParams(-1, 0, 1));
            TextView name = Ui.label(context, SystemEqPanel.SHORT_BANDS[index], 11, Ui.MUTED);
            name.setGravity(Gravity.CENTER);
            column.addView(name, new LinearLayout.LayoutParams(-1, -2));
            fader.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                    if (!fromUser || syncing) return;
                    shown().gains[band] = progress - 12;
                    edited();
                    showValues();
                    if (!tracking) queue(writeDelay());
                }
                @Override public void onStartTrackingTouch(SeekBar view) {
                    tracking = true;
                    handler.removeCallbacks(submit);
                }
                @Override public void onStopTrackingTouch(SeekBar view) {
                    tracking = false;
                    // Written when the fader is let go, as on the Equalizer page.
                    if (anyDirty()) queue(writeDelay());
                }
            });
            bank.addView(column, new LinearLayout.LayoutParams(0, -1, 1));
        }
        // Spectrum bars behind the faders, as on the Equalizer page: a removable module.
        spectrum = SpectrumView.FEATURE ? new SpectrumView(context) : null;
        // A fixed height: a bar view that fills a wrapping frame would take the whole screen.
        Ui.add(panel, SpectrumView.behind(context, spectrum, bank, dp(BANK_DP - 32), dp(16), 0, false), 6);
        bank.getLayoutParams().height = dp(BANK_DP);

        HorizontalScrollView scroller = new HorizontalScrollView(context);
        scroller.setHorizontalScrollBarEnabled(false);
        LinearLayout presets = Ui.row(context);
        // The user's own curves first, then the built-in ones.
        Library library = SystemEqPanel.parsePresets(preferences.getString(SystemEqPanel.CUSTOM_PRESETS, ""));
        for (int index = 0; index < library.size(); index++) addCustom(presets, library.name(index), library.value(index));
        for (int index = 0; index < SystemEqPanel.PRESET_NAMES.length; index++) {
            final int[] gains = SystemEqPanel.PRESETS[index];
            builtInChips[index] = addPreset(presets, -1, SystemEqPanel.PRESET_NAMES[index], () -> {
                // The preamp choice of the path is kept, as on the Equalizer page.
                System.arraycopy(gains, 0, shown().gains, 0, EqSpec.BANDS);
                return true;
            });
        }
        final LinearLayout presetRow = presets;
        save.setOnClickListener(view -> {
            if (!usable) return;
            String said = SystemEqPanel.saveFromOverlay(preferences, shown());
            state.setText(said);
            if (said.startsWith("Saved as ")) {
                Library now = SystemEqPanel.parsePresets(preferences.getString(SystemEqPanel.CUSTOM_PRESETS, ""));
                int added = now.find(shown().encode());
                if (added >= 0) addCustom(presetRow, now.name(added), now.value(added));
                markPreset();
            }
        });
        scroller.addView(presets);
        // "Preamp" stands before the presets and opens its own small window, to keep the panel clear.
        LinearLayout presetLine = Ui.row(context);
        presetLine.setGravity(Gravity.CENTER_VERTICAL);
        preampChip = quiet(Ui.chip(context, "Preamp"));
        preampChip.setContentDescription("Open the preamp choices");
        preampChip.setOnClickListener(view -> openPreamp());
        presetChips.add(preampChip);
        LinearLayout.LayoutParams preampParams = new LinearLayout.LayoutParams(-2, -2);
        preampParams.setMarginEnd(dp(10));
        presetLine.addView(preampChip, preampParams);
        presetLine.addView(scroller, new LinearLayout.LayoutParams(0, -2, 1));
        Ui.add(panel, presetLine, 6);

        state = Ui.label(context, headphones ? "Reading the Headphone EQ…" : "Reading the Speaker EQ…", 13, Ui.MUTED);
        state.setMaxLines(2);
        state.setEllipsize(TextUtils.TruncateAt.END);
        Ui.add(panel, state, 6);
        show();
        read();
        // The panel in a frame of its own size, so the "Preamp" window can lie over it.
        frame = new FrameLayout(context);
        frame.addView(panel, new FrameLayout.LayoutParams(-1, -2));
        return frame;
    }

    private FrameLayout frame;
    private LinearLayout column;
    private Button preampChip;
    private View preampWindow;
    private final Button[] preampModes = new Button[3];
    private SeekBar preampSlider;
    private TextView preampValue;
    private TextView preampNote;

    /** "−3.5 dB" for a level in half decibels. */
    static String levelText(int halfDb) {
        if (halfDb == 0) return "0 dB";
        return "−" + (Math.abs(halfDb) / 2) + (Math.abs(halfDb) % 2 == 1 ? ".5" : "") + " dB";
    }

    /** What the "Preamp" button says: the choice in force for the curve shown. */
    static String preampText(EqSpec spec) {
        return "Preamp · " + (spec.peak ? "Curve peak" : spec.manual ? levelText(spec.preamp) : "Auto");
    }

    /** The one line under the choices, in the Equalizer page's own words. */
    static String preampNote(EqSpec spec) {
        int positive = 0;
        for (int gain : spec.gains) positive += Math.max(0, gain);
        if (spec.manual) {
            return positive + spec.preamp > 0 ? "Boosts may clip. Lower the manual level if you hear distortion."
                    : "0 dB adds no overall reduction. Move left to reduce the level.";
        }
        return spec.peak ? "Curve peak lowers the level by the curve's highest point, so it stays at 0 dB or below."
                : "Auto reduces the overall level by the sum of your boosts.";
    }

    /** The "Preamp" window over the panel: Auto, Curve peak or Manual with its level. A change is written like a fader's. */
    private void openPreamp() {
        if (preampWindow != null || frame == null || !usable) return;
        FrameLayout shade = new FrameLayout(context);
        shade.setBackgroundColor(Palette.alpha(Ui.SHADOW, 150));
        shade.setClickable(true);
        shade.setOnClickListener(view -> closePreamp());
        LinearLayout box = Ui.column(context);
        box.setBackground(new Ui.PixelBox(context, Ui.SURFACE, Ui.STROKE, 2, 3, false));
        box.setPadding(dp(12), dp(8), dp(15), dp(15));
        box.setClickable(true); // A touch on the window never closes it.
        LinearLayout header = Ui.row(context);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.addView(Ui.title(context, "Preamp", 17), new LinearLayout.LayoutParams(0, -2, 1));
        TextView close = Ui.title(context, "×", 24);
        close.setGravity(Gravity.CENTER);
        close.setContentDescription("Close the preamp window");
        close.setOnClickListener(view -> closePreamp());
        close.setFocusable(false); // B closes it, as it closes the panel.
        header.addView(close, new LinearLayout.LayoutParams(dp(44), dp(40)));
        box.addView(header, new LinearLayout.LayoutParams(-1, -2));
        LinearLayout modes = Ui.row(context);
        String[] names = {"Auto", "Curve peak", "Manual"};
        for (int index = 0; index < names.length; index++) {
            final int mode = index;
            preampModes[index] = quiet(Ui.chip(context, names[index]));
            preampModes[index].setOnClickListener(view -> {
                EqSpec spec = shown();
                spec.peak = mode == 1;
                spec.manual = mode == 2;
                preampChanged();
                queue(0);
            });
            LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
            if (index > 0) params.setMarginStart(dp(6));
            modes.addView(preampModes[index], params);
        }
        Ui.add(box, modes, 4);
        LinearLayout levelRow = Ui.row(context);
        levelRow.addView(Ui.label(context, "Manual level", 13, Ui.MUTED), new LinearLayout.LayoutParams(0, -2, 1));
        preampValue = Ui.label(context, "0 dB", 13, Ui.ACCENT);
        levelRow.addView(preampValue, new LinearLayout.LayoutParams(-2, -2));
        Ui.add(box, levelRow, 10);
        preampSlider = Ui.slider(context, 48, false);
        preampSlider.setFocusable(padOn());
        preampSlider.setFocusableInTouchMode(false);
        preampSlider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                if (!fromUser || syncing) return;
                shown().preamp = progress - 48;
                preampChanged();
                if (!tracking) queue(writeDelay());
            }
            @Override public void onStartTrackingTouch(SeekBar view) {
                tracking = true;
                handler.removeCallbacks(submit);
            }
            @Override public void onStopTrackingTouch(SeekBar view) {
                tracking = false;
                if (anyDirty()) queue(writeDelay());
            }
        });
        Ui.add(box, preampSlider, 0);
        preampNote = Ui.label(context, "", 12, Ui.MUTED);
        Ui.add(box, preampNote, 4);
        shade.addView(box, new FrameLayout.LayoutParams(dp(380), -2, Gravity.CENTER));
        preampWindow = shade;
        frame.addView(shade, new FrameLayout.LayoutParams(-1, -1));
        // While it is open the controller stays inside it.
        column.setDescendantFocusability(android.view.ViewGroup.FOCUS_BLOCK_DESCENDANTS);
        showPreamp();
        if (padOn()) focusPreamp();
    }

    private void preampChanged() {
        edited();
        showPreamp();
        markPreset();
    }

    private void focusPreamp() {
        EqSpec spec = shown();
        Button chosen = preampModes[spec.peak ? 1 : spec.manual ? 2 : 0];
        if (chosen != null) chosen.requestFocusFromTouch();
    }

    private void showPreamp() {
        if (preampChip != null) preampChip.setText(preampText(shown()));
        if (preampWindow == null) return;
        EqSpec spec = shown();
        int chosen = spec.peak ? 1 : spec.manual ? 2 : 0;
        for (int index = 0; index < preampModes.length; index++) {
            preampModes[index].setSelected(index == chosen);
            preampModes[index].setEnabled(usable);
        }
        boolean before = syncing;
        syncing = true;
        preampSlider.setProgress(spec.preamp + 48);
        syncing = before;
        preampSlider.setEnabled(usable && spec.manual);
        preampValue.setText(levelText(spec.preamp));
        String note = preampNote(spec);
        preampNote.setText(note);
        preampNote.setTextColor(note.startsWith("Boosts may clip") ? Ui.ACCENT : Ui.MUTED);
    }

    private void closePreamp() {
        if (preampWindow == null) return;
        frame.removeView(preampWindow);
        preampWindow = null;
        column.setDescendantFocusability(android.view.ViewGroup.FOCUS_AFTER_DESCENDANTS);
        if (padOn() && preampChip != null) preampChip.requestFocus();
    }

    /** B: closes the "Preamp" window when it is open, and says so; the host closes the panel otherwise. */
    boolean back() {
        if (preampWindow == null) return false;
        closePreamp();
        return true;
    }

    private interface Preset { boolean apply(); }

    /** Custom chips shown so far: they come before the built-in ones, a new one after the last. */
    private int customChips;

    private void addCustom(LinearLayout row, String name, String value) {
        customChipList.add(addPreset(row, customChips++, name, () -> {
            EqSpec saved = EqSpec.decode(value);
            if (saved == null) return false;
            shown().set(saved);
            return true;
        }));
        customValues.add(value);
    }

    /** The preset the faders match, as on the Equalizer page: one of the user's first, else a built-in one. */
    static int[] matching(EqSpec spec, java.util.List<String> custom) {
        for (int index = 0; index < custom.size(); index++) {
            if (spec.sameSound(EqSpec.decode(custom.get(index)))) return new int[] {index, -1};
        }
        for (int index = 0; index < SystemEqPanel.PRESETS.length; index++) {
            if (java.util.Arrays.equals(SystemEqPanel.PRESETS[index], spec.gains)) return new int[] {-1, index};
        }
        return new int[] {-1, -1};
    }

    private void markPreset() {
        int[] match = matching(shown(), customValues);
        for (int index = 0; index < customChipList.size(); index++) customChipList.get(index).setSelected(index == match[0]);
        for (int index = 0; index < builtInChips.length; index++) {
            if (builtInChips[index] != null) builtInChips[index].setSelected(index == match[1]);
        }
    }

    private Button addPreset(LinearLayout row, int at, String name, Preset preset) {
        Button chip = quiet(Ui.chip(context, name));
        chip.setOnClickListener(view -> {
            if (!usable || !preset.apply()) return;
            edited();
            show();
            queue(0);
        });
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(-2, -2);
        params.setMarginEnd(dp(6));
        row.addView(chip, at, params);
        presetChips.add(chip);
        return chip;
    }

    /**
     * With Controller in the EQ panel on, the chips and faders take the D-pad focus; the first
     * fader starts with it. Off, everything stays touch only.
     */
    void useController() {
        if (!padOn() || faders.length == 0) return;
        final View first = faders[0];
        // The panel is opened by touch. Android itself takes the first D-pad press to leave touch
        // mode and gives the focus to the window's default view: without this that is the first
        // control from the top, the On switch.
        first.setFocusedByDefault(true);
        // And where Android still picks another view: focus that arrives from nowhere goes to the
        // first fader. Moving on from there, and a fader that cannot take it (EQ not usable), are left alone.
        startOnFirst = true;
        first.getViewTreeObserver().addOnGlobalFocusChangeListener((old, now) -> {
            // A step from one control to another is the user's own: the start is over.
            if (old != null && now != null) startOnFirst = false;
            if (old != null || now == null || now == first || !first.isEnabled() || !first.isShown()) return;
            first.post(() -> {
                View window = first.getRootView();
                if (window != null && window.findFocus() == now) first.requestFocus();
            });
        });
        first.post(first::requestFocus);
    }

    /** Until the user moves the focus, it belongs on the first fader (controller on). */
    private boolean startOnFirst;

    /**
     * Seen on a Pocket S mini (2026-12-14): Android was in key state when the panel opened, and gave
     * out the first focus at once. The faders were still disabled, the state not read yet, so another
     * control got it, and the first D-pad press went on from there. Called when the controls have
     * been set from an answer: once the first fader can take the focus, it gets it. In touch state
     * nothing changes: no control has the focus there, and the first press brings it.
     */
    private void startFocus() {
        if (!startOnFirst || !usable || faders.length == 0 || faders[0] == null) return;
        final View first = faders[0];
        first.post(() -> {
            if (!startOnFirst || disposed || closing || !first.isEnabled() || !first.isShown()) return;
            if (first.isFocused() || first.requestFocus()) startOnFirst = false;
        });
    }

    /** The first controller press: leave touch mode and start on the first fader. */
    void focusFirst() {
        if (preampWindow != null) { focusPreamp(); return; }
        if (faders.length > 0 && faders[0] != null) faders[0].requestFocusFromTouch();
    }

    private boolean padOn() {
        return preferences.getBoolean(EqPrefs.OVERLAY_CONTROLLER, false);
    }

    /** No click sounds over a game. */
    private Button quiet(Button button) {
        Ui.sound(button, Sfx.NONE);
        button.setFocusable(padOn()); // Touch only unless the controller is on: the game keeps it.
        return button;
    }

    /**
     * The panel was closed. A change not yet written (the fader was let go a moment ago) is still
     * sent; the panel lets go of its worker once that is done.
     */
    void close() {
        if (closing || disposed) return;
        closing = true;
        tracking = false;
        handler.removeCallbacks(submit);
        if (usable && (pending || anyDirty() || powerDirty)) {
            pending = true;
            if (!busy) write(); // Otherwise the answer under way sends it.
        } else if (!busy) {
            dispose();
        }
    }

    /** After an answer while closing: done once nothing is left to send. */
    private boolean finishedClosing() {
        if (!closing || pending && usable) return false;
        dispose();
        return true;
    }

    /**
     * Offers the "i" beside On. For a panel opened from the volume bar: there is no route tile
     * beside it to say what is playing.
     */
    private Button visualiserChip;
    private Runnable visualiserOpener;

    /** Offers "Visualiser" in the header; the host opens it. Only where the host found it can run. */
    void offerVisualiser(Runnable opener) {
        visualiserOpener = opener;
        if (visualiserChip != null && opener != null) visualiserChip.setVisibility(View.VISIBLE);
    }

    void showRouteInfo(java.util.function.Supplier<RouteOverlayStatus> reader) {
        routeReader = reader;
        if (infoChip != null && reader != null) infoChip.setVisibility(View.VISIBLE);
    }

    /** The host has started its look at opening; {@link #routeFound} ends it. */
    void routeChecking() { routeChecking = true; }

    private static String shownName(int path) { return path == ALL ? "all paths" : SystemEqPanel.PATH_NAMES[path] + " curve"; }

    /**
     * The host's look at opening has ended. The panel moves to the path that is playing, unless a
     * path was picked by hand meanwhile; the note under the state line becomes the look's own; and
     * the answer is kept for the "i", which shows it without reading again. {@code status} is null
     * for a look that got no answer.
     */
    void routeFound(RouteOverlayStatus status, int playing, String note) {
        if (disposed) return;
        routeChecking = false;
        routeAnswer = routeSaid(status);
        if (routeInfo != null && routeInfo.getVisibility() == View.VISIBLE && !routeReading) routeInfo.setText(routeAnswer + "\n" + ROUTE_AGAIN);
        String said = String.valueOf(state.getText());
        boolean noted = openingNote != null && said.endsWith("\n" + openingNote);
        if (noted) said = said.substring(0, said.length() - openingNote.length() - 1);
        openingNote = pathPicked ? null : note;
        if (!pathPicked && playing >= 0 && playing <= 2 && playing != path) {
            said = said.replace("On · " + shownName(path) + " shown", "On · " + shownName(playing) + " shown");
            path = playing;
        }
        // The note goes back only under the plain line it stood under.
        if (noted && openingNote != null) said += "\n" + openingNote;
        state.setText(said);
        show();
    }

    /**
     * A tap on "i" shows what the look at opening found, without reading again; a second tap hides
     * it. While that look still runs the lines say so and fill in when it ends. Only a panel that
     * had no look at opening reads here.
     */
    private void toggleRouteInfo() {
        if (routeInfo.getVisibility() == View.VISIBLE) {
            routeInfo.setVisibility(View.GONE);
            return;
        }
        routeInfo.setVisibility(View.VISIBLE);
        if (routeReading) return;
        if (routeAnswer != null) routeInfo.setText(routeAnswer + "\n" + ROUTE_AGAIN);
        else if (routeChecking) routeInfo.setText(routeReading());
        else readRoute();
    }

    /**
     * One read-only look at what is playing, shown as the route tile's two lines: on the user's own
     * tap on those lines, and nowhere else. Nothing repeats by itself. The look runs on a thread of
     * its own, so an EQ change never waits behind it.
     */
    private void readRoute() {
        if (routeReading || routeChecking || routeReader == null) return;
        routeReading = true;
        routeInfo.setText(routeReading());
        final String unread = routeUnread();
        new Thread(() -> {
            String said;
            try {
                // A look that got no answer (the lock still taken, a fault) is said plainly, not as "trying again".
                RouteOverlayStatus found = routeReader.get();
                said = RouteOverlayStatus.answered(found) ? routeSaid(found) : unread;
            } catch (RuntimeException failed) {
                said = unread;
            }
            final String shown = said;
            handler.post(() -> {
                routeReading = false;
                routeAnswer = shown;
                if (!disposed) routeInfo.setText(shown + "\n" + ROUTE_AGAIN);
            });
        }, "eq-panel-route").start();
    }

    /** The route tile's title and detail, as the panel shows them. */
    static String routeSaid(RouteOverlayStatus status) {
        if (status == null || status.title == null) return ROUTE_UNREAD;
        return status.detail == null || status.detail.isEmpty() ? status.title : status.title + "\n" + status.detail;
    }

    void dispose() {
        disposed = true;
        handler.removeCallbacksAndMessages(null);
        worker.shutdown();
    }

    // ------------------------------------------------------------------ backend

    /** Reads what the backend holds. Paths changed here and not yet written are kept. */
    private void read() {
        if (disposed || busy) return;
        setBusy(true);
        if (headphones) {
            worker.execute(() -> {
                RootClient.Result result = root.inspectUsbEq();
                handler.post(() -> {
                    setBusy(false);
                    if (disposed) return;
                    takeHeadphones(result, true);
                    if (finishedClosing()) return;
                    if (pending) queue(0);
                });
            });
            return;
        }
        final long before = SystemEqPanel.WRITES.get();
        worker.execute(() -> {
            RootClient.Result result = root.inspectSystemEq();
            handler.post(() -> {
                setBusy(false);
                if (disposed) return;
                Map<String, String> data = MainActivity.parseStatus(result.output);
                if (busyAnswer(result, data)) {
                    retry(this::read);
                    return;
                }
                busyStreak = 0;
                if (!result.timedOut && result.exitCode == 0 && !"0".equals(data.get("success"))) seenWrites = before;
                take(result, data, true);
                if (finishedClosing()) return;
                if (pending) queue(0);
            });
        });
    }

    /** Delay EQ writes from the Equalizer page applies here too (owner, 2026-12-11). */
    private long writeDelay() {
        return EqPrefs.writeDelayMs(EqPrefs.writeDelaySeconds(preferences));
    }

    private void queue(long delay) {
        pending = true;
        handler.removeCallbacks(submit);
        if (!tracking) handler.postDelayed(submit, delay);
    }

    private void write() {
        if (disposed || tracking) return;
        if (busy) return; // The answer that is coming sends what is pending.
        if (!usable) { pending = false; finishedClosing(); return; }
        pending = false;
        setBusy(true);
        if (headphones) {
            final EqSpec mine = specs[0].copy();
            final boolean on = enabled;
            state.setText("Writing…");
            worker.execute(() -> {
                RootClient.Result result = root.setUsbEq(on, mine.manual || mine.peak, mine.level(), mine.gains);
                handler.post(() -> {
                    setBusy(false);
                    Map<String, String> data = MainActivity.parseStatus(result.output);
                    boolean failed = result.timedOut || result.exitCode != 0 || "0".equals(data.get("success"));
                    if (!failed) {
                        // What the Equalizer page shows next: the setting and the switch as written here.
                        HeadphoneEqPanel.store(preferences, mine);
                        preferences.edit().putBoolean(HeadphoneEqPanel.ON, on).apply();
                        if (mine.equals(specs[0])) dirty[0] = false;
                        if (on == enabled) powerDirty = false;
                    }
                    HeadphoneEqPanel.overlayWrote();
                    if (disposed) return;
                    takeHeadphones(result, false);
                    if (failed && closing) pending = false; // A failed write is not repeated by itself.
                    if (pending || anyDirty() && !failed && !tracking) queue(0);
                    finishedClosing();
                });
            });
            return;
        }
        final boolean stale = seenWrites != SystemEqPanel.WRITES.get();
        final EqSpec[] mine = {specs[0].copy(), specs[1].copy(), specs[2].copy()};
        final boolean[] edited = dirty.clone();
        final boolean wantedPower = enabled;
        final boolean powerEdited = powerDirty;
        state.setText("Writing…");
        SystemEqPanel.OVERLAY_WRITING.incrementAndGet();
        worker.execute(() -> {
            EqSpec[] send = mine;
            boolean on = wantedPower;
            if (stale) {
                // The Equalizer page wrote since this panel read: start from what the backend holds now.
                RootClient.Result current = root.inspectSystemEq();
                Map<String, String> data = MainActivity.parseStatus(current.output);
                EqSpec[] stored = current.exitCode == 0 && !current.timedOut ? SystemEqPanel.backendSpecs(data) : null;
                if (stored == null || blocked(data) != null || !"1".equals(data.get("eq_supported"))) {
                    handler.post(() -> {
                        SystemEqPanel.OVERLAY_WRITING.decrementAndGet();
                        setBusy(false);
                        if (disposed) return;
                        if (busyAnswer(current, data)) { pending = true; retry(this::write); return; }
                        take(current, data, true);
                        finishedClosing();
                    });
                    return;
                }
                send = new EqSpec[3];
                for (int index = 0; index < 3; index++) send[index] = edited[index] ? mine[index] : stored[index];
                if (!powerEdited) on = "1".equals(data.get("eq_enabled"));
            }
            final EqSpec[] sent = send;
            final boolean sentOn = on;
            final long before = SystemEqPanel.WRITES.get();
            boolean together = sent[0].sameSound(sent[1]) && sent[0].sameSound(sent[2]);
            RootClient.Result result = together
                    ? root.setSystemEqV2(sentOn, sent[0].mode(), sent[0].level(), sent[0].gains)
                    : root.setSystemEqV3(sentOn, new String[]{sent[0].mode(), sent[1].mode(), sent[2].mode()},
                            new int[]{sent[0].level(), sent[1].level(), sent[2].level()},
                            new int[][]{sent[0].gains, sent[1].gains, sent[2].gains});
            handler.post(() -> {
                SystemEqPanel.OVERLAY_WRITING.decrementAndGet();
                setBusy(false);
                Map<String, String> data = MainActivity.parseStatus(result.output);
                if (busyAnswer(result, data)) {
                    // Nothing was changed: the lock was never taken. Send the same again shortly.
                    if (!disposed) { pending = true; retry(this::write); }
                    return;
                }
                busyStreak = 0;
                // A write counts once it was attempted: a failed one may still have changed the DSP.
                seenWrites = SystemEqPanel.countWrite(before);
                boolean failed = result.timedOut || result.exitCode != 0 || "0".equals(data.get("success"));
                if (!failed) {
                    SystemEqPanel.storeSpecs(preferences, sent);
                    if (powerEdited) preferences.edit().putBoolean(EqPrefs.ON_INTENT, sentOn).apply();
                    for (int index = 0; index < 3; index++) {
                        if (!edited[index] || mine[index].equals(specs[index])) dirty[index] = false;
                        if (!dirty[index]) specs[index].set(sent[index]);
                    }
                    if (powerEdited && wantedPower == enabled) powerDirty = false;
                } else {
                    seenWrites = -1; // Read again before the next try.
                }
                SystemEqPanel.overlayWrote();
                if (disposed) return;
                take(result, data, false);
                if (failed && closing) pending = false; // A failed write is not repeated by itself.
                if (pending || anyDirty() && !failed && !tracking) queue(0);
                finishedClosing();
            });
        });
    }

    /** The setting the faders show: the chosen path, or the first one while all are edited together. */
    private EqSpec shown() { return specs[path == ALL ? 0 : path]; }

    /**
     * The shown setting was changed. With All paths, every path takes it whole, preamp choice
     * included, as the Equalizer page does, so one setting is left everywhere.
     */
    private void edited() {
        // The user is working on this path: the look's answer no longer moves the panel.
        pathPicked = true;
        if (headphones) {
            dirty[0] = true;
        } else if (path == ALL) {
            for (int index = 1; index < specs.length; index++) specs[index].set(specs[0]);
            dirty[0] = dirty[1] = dirty[2] = true;
        } else {
            dirty[path] = true;
        }
    }

    private boolean anyDirty() { return dirty[0] || dirty[1] || dirty[2]; }

    private static boolean busyAnswer(RootClient.Result result, Map<String, String> data) {
        return !result.timedOut && "0".equals(data.get("success")) && "1".equals(data.get("operation_busy"));
    }

    private void retry(Runnable again) {
        if (++busyStreak > BUSY_LIMIT) {
            busyStreak = 0;
            pending = false;
            state.setText("Another audio operation kept running. Your change is kept; move a fader to try again.");
            finishedClosing();
            return;
        }
        state.setText("Another audio operation is running; trying again…");
        handler.postDelayed(again, BUSY_RETRY_MS);
    }

    /** Why this panel must leave the EQ to the Equalizer page, or null. */
    static String blocked(Map<String, String> data) {
        if ("1".equals(data.get("eq_restore_required"))) {
            return "Some EQ settings still need restoring. Open the Equalizer page in the app.";
        }
        if (SystemEqPanel.positive(data.get("eq_pilot_active"))) {
            return "An earlier bass test is active. Open the Equalizer page in the app.";
        }
        if ("legacy5".equals(data.get("eq_layout")) && "1".equals(data.get("eq_enabled"))) {
            return "Earlier five-band settings are active. Open the Equalizer page in the app once.";
        }
        return null;
    }

    /** Shows one answer of the headphone EQ backend. A setting changed here and not yet written is kept. */
    private void takeHeadphones(RootClient.Result result, boolean inspect) {
        Map<String, String> data = MainActivity.parseStatus(result.output);
        boolean failed = result.timedOut || result.exitCode != 0 || "0".equals(data.get("success"));
        boolean supported = "1".equals(data.get("usb_eq_supported"));
        // The backend's own word that the Headphone EQ is not there (never a busy or failed read):
        // the host opens the Speaker EQ in this panel's place.
        if (inspect && refused != null && RouteOverlayStatus.usbRefused(result.output, result.timedOut)) {
            final Runnable tell = refused;
            refused = null;
            handler.post(tell);
        }
        // Before its first use the backend holds nothing: the page's own stored setting stays.
        boolean holds = data.containsKey("usb_eq_gains") && !"never_used".equals(data.get("usb_eq_status"));
        if (supported && holds) {
            if (!dirty[0]) specs[0].set(HeadphoneEqPanel.backendSpec(data, specs[0]));
            if (!powerDirty) enabled = "1".equals(data.get("usb_eq_enabled"));
        } else if (supported && inspect && !powerDirty) {
            enabled = preferences.getBoolean(HeadphoneEqPanel.ON, false);
        }
        if (inspect) loaded = supported;
        usable = loaded && supported;
        String text = HeadphoneEqPanel.describe(data, failed, result.timedOut, enabled);
        state.setText(text);
        state.setTextColor(!supported || result.timedOut || text.contains("not heard") || text.startsWith("Could not") ? Ui.ACCENT : Ui.MUTED);
        show();
    }

    /** Shows one backend answer. */
    private void take(RootClient.Result result, Map<String, String> data, boolean inspect) {
        boolean failed = result.timedOut || result.exitCode != 0 || "0".equals(data.get("success"));
        boolean supported = "1".equals(data.get("eq_supported"));
        String why = blocked(data);
        EqSpec[] stored = SystemEqPanel.backendSpecs(data);
        if (!failed && stored != null) {
            for (int index = 0; index < 3; index++) if (!dirty[index]) specs[index].set(stored[index]);
        }
        if (!failed && data.containsKey("eq_enabled") && !powerDirty) enabled = "1".equals(data.get("eq_enabled"));
        if (inspect && !failed) loaded = stored != null;
        usable = loaded && supported && why == null && !(inspect && failed);
        String text;
        if (result.timedOut) text = "The EQ did not answer in time. Close and open the panel to read it again.";
        else if (failed) text = SystemEqPanel.friendlyError(data.get("error"));
        else if (!supported) text = data.getOrDefault("error", "Speaker EQ is not available on this device.");
        else if (why != null) text = why;
        else if (!loaded) text = "The EQ settings could not be read. Open the Equalizer page in the app.";
        else if (!enabled) text = "Off · original speaker filters";
        else if ("waiting".equals(data.getOrDefault("eq_status", ""))) text = "On · waiting for supported speaker playback";
        else text = "On · " + (path == ALL ? "all paths" : SystemEqPanel.PATH_NAMES[path] + " curve") + " shown";
        // Only under a plain On or Off line: a fault's own text is never pushed out of the two lines.
        if (openingNote != null && !failed && supported && why == null && loaded) text += "\n" + openingNote;
        state.setText(text);
        state.setTextColor(failed || why != null ? Ui.ACCENT : Ui.MUTED);
        show();
    }

    // ------------------------------------------------------------------- view

    private void show() {
        if (power == null) return;
        syncing = true;
        for (int band = 0; band < faders.length; band++) {
            faders[band].setProgress(shown().gains[band] + 12);
            faders[band].setEnabled(usable);
        }
        syncing = false;
        for (int index = 0; index < pathChips.length; index++) pathChips[index].setSelected(index - 1 == path);
        for (Button chip : presetChips) chip.setEnabled(usable);
        boolean linked = specs[0].sameSound(specs[1]) && specs[0].sameSound(specs[2]);
        allWarning.setVisibility(!headphones && path == ALL && !linked ? View.VISIBLE : View.GONE);
        showPower();
        showValues();
        showPreamp();
        startFocus();
    }

    private void showPower() {
        power.setText(enabled ? "On" : "Off");
        power.setSelected(enabled);
        power.setEnabled(usable);
    }

    private void showValues() {
        for (int band = 0; band < values.length; band++) {
            int half = shown().gains[band];
            values[band].setText(half == 0 ? "0" : (half > 0 ? "+" : "−") + (Math.abs(half) / 2)
                    + (Math.abs(half) % 2 == 1 ? ".5" : ""));
        }
        markPreset();
    }

    private int dp(int value) { return Math.round(value * context.getResources().getDisplayMetrics().density); }
}
