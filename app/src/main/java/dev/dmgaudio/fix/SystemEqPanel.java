package dev.dmgaudio.fix;

import android.app.Activity;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.Switch;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Map;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Experimental live controls. Merely opening this panel never applies EQ. */
final class SystemEqPanel extends LinearLayout {
    interface Reporter { void report(String action, RootClient.Result result); }
    /** Shows the dialogs for the user's own presets; the panel has no windows of its own. */
    interface PresetHost {
        void askPresetName(String suggestion);
        void managePresets();
        /** Opens the large editor; it mirrors this panel through the editor methods below. */
        void openEditor();
        /** Starts the sample music, or stops it when it is playing. The host tells the panel with setSample. */
        void toggleSample();
    }
    /** The speaker paths that can each carry their own curve, in backend order. */
    static final String[] PATH_NAMES = {"Primary", "ULL", "Media"};
    private static final String[] PATH_KEYS = {"", "_ull", "_media"};
    /**
     * Counts Speaker EQ writes made in this process, by this page or by the overlay panel. A writer
     * that has not seen the latest count reads the backend again first, so neither puts back an
     * older curve over the other's change.
     */
    static final java.util.concurrent.atomic.AtomicLong WRITES = new java.util.concurrent.atomic.AtomicLong();
    private long seenWrites = WRITES.get();
    private static final String[] SCOPE_NAMES = {"All paths", "Primary", "ULL", "Media"};
    static final String CUSTOM_PRESETS = "custom_presets";
    /** Set once the stored settings were looked at for the Curve peak default of an EQ never set. */
    static final String PEAK_DEFAULT_DONE = "peak_default_done";
    static final int LEVEL_IDLE = 0;
    static final int LEVEL_ON = 1;
    static final int LEVEL_ATTENTION = 2;
    static final String[] BANDS = {"31.5 Hz · Sub bass", "63 Hz · Bass", "125 Hz · Bass",
            "250 Hz · Warmth", "500 Hz · Low mids", "1 kHz · Midrange", "2 kHz · Upper mids",
            "4 kHz · Presence", "8 kHz · Treble", "16 kHz · Air"};
    static final String[] SHORT_BANDS = {"31", "63", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"};
    // Starting points, in half decibels. Each shapes the sound by cutting only, so
    // the automatic preamp (sum of boosts plus a 0.05 dB margin) keeps the level.
    static final String[] PRESET_NAMES = {"Flat", "Bass", "Warm", "Vocal", "Bright", "V-shape", "Smooth"};
    static final int[][] PRESETS = {
            {0, 0, 0, 0, 0, 0, 0, 0, 0, 0},
            {0, 0, 0, -2, -5, -6, -6, -6, -6, -6},
            {0, 0, 0, -1, -2, -4, -6, -7, -7, -6},
            {-8, -7, -5, -3, -1, 0, 0, -1, -4, -6},
            {-6, -6, -6, -6, -5, -4, -2, 0, 0, 0},
            {0, 0, -2, -5, -7, -8, -6, -3, 0, 0},
            {0, 0, 0, 0, 0, -1, -4, -6, -4, -1}};
    private final Activity activity;
    private final RootClient root;
    private final Reporter reporter;
    private final SharedPreferences preferences;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final SeekBar[] sliders = new SeekBar[BANDS.length];
    private final TextView[] values = new TextView[BANDS.length];
    private final Button[] presets = new Button[PRESET_NAMES.length];
    private final EqSpec[] specs = {new EqSpec(), new EqSpec(), new EqSpec()};
    private final RadioButton[] scopes = new RadioButton[SCOPE_NAMES.length];
    private final java.util.List<Button> customChips = new java.util.ArrayList<>();
    /** The row of Save, Edit and the user's own preset chips. */
    private final LinearLayout customRow;
    /** The built-in presets' row; the user's own row stands before it once there is a preset of their own. */
    private final LinearLayout builtInRow;
    private final LinearLayout presetParent;
    private final Button savePreset;
    private final Button editPresets;
    private final TextView pathSummary;
    private Library library;
    private PresetHost presetHost;
    /** 0 edits every path together; 1..3 edit one path. */
    private int scope;
    private final Switch enabled;
    private final SpectrumView spectrum;
    private final View stateDot;
    private final TextView state;
    private final EqCurveView curve;
    private final TextView headroom;
    private final RadioButton autoHeadroom;
    private final RadioButton peakHeadroom;
    private final SeekBar writeDelay;
    private final TextView writeDelayValue;
    /** When a fader or the manual level last changed, for the write delay. */
    private long lastEditAt;
    private final RadioButton manualHeadroom;
    private final SeekBar manualPreamp;
    private final TextView preampLabel;
    private final TextView preampValue;
    private final TextView headroomNote;
    private final Switch restoreOnBoot;
    private final TextView bootResult;
    private final Button reset;
    /** Shown only while the original filters need putting back: the notice and its one action. */
    private final LinearLayout restoreRow;
    private final Button restore;
    private final Button refresh;
    private final Button fullScreen;
    private static final String SAMPLE_IDLE = "A short tune with bass, to hear the EQ without a game. ";
    private Button sample;
    private TextView sampleNote;
    private boolean samplePlaying;
    /** Redraws the full-screen editor, while one is open. */
    private Runnable editorSync;
    private Runnable workingSync;
    private java.util.function.LongSupplier settleWait;
    private float shownPreampDb;
    private boolean supported;
    private boolean busy;
    private boolean reflecting;
    private boolean disposed;
    private boolean initialRead = true;
    private boolean pending;
    private boolean dragging;
    private boolean legacyPilot;
    private boolean legacyFive;
    private boolean restoreRequired;
    private boolean restoreWaiting;
    private boolean observedEnabled;
    private boolean unappliedDraft;
    private boolean cancelDragSubmit;
    private int stateLevel = LEVEL_IDLE;
    private long revision;
    private final Runnable submit = () -> dispatch(false);

    SystemEqPanel(Activity activity, RootClient root, Reporter reporter) {
        super(activity);
        this.activity = activity;
        this.root = root;
        this.reporter = reporter;
        preferences = activity.getSharedPreferences(EqPrefs.FILE, 0);
        open = new java.lang.ref.WeakReference<>(this);
        setOrientation(VERTICAL);

        // Card 1: power, state, response curve, presets and the ten faders.
        LinearLayout main = Ui.card(activity);
        addView(main, new LayoutParams(-1, -2));
        enabled = Ui.toggle(activity, "Speaker EQ");
        enabled.setTextSize(24);
        main.addView(enabled, new LayoutParams(-1, -2));
        Help.set(enabled, "Speaker EQ", "Switches the ten-band equaliser for the built-in speakers on or off. "
                + "It works on the sound as it plays, so no restart is needed. The Ayaneo Equalizer has to be "
                + "disabled first (Tweaks page). Off puts the original speaker filters back.");
        LinearLayout stateRow = Ui.row(activity);
        stateDot = Ui.dot(activity, Ui.IDLE);
        LayoutParams dotParams = new LayoutParams(dp(8), dp(8));
        dotParams.setMarginStart(dp(8));
        stateRow.addView(stateDot, dotParams);
        state = Ui.label(activity, "Checking speaker EQ…", 14, Ui.MUTED);
        state.setAccessibilityLiveRegion(ACCESSIBILITY_LIVE_REGION_POLITE);
        LayoutParams stateParams = new LayoutParams(0, -2, 1);
        stateParams.setMarginStart(dp(8));
        stateRow.addView(state, stateParams);
        Ui.add(main, stateRow, 2);
        // Right under the switch, and only while it is needed: it does the restore and nothing else.
        restoreRow = Ui.row(activity);
        restoreRow.setGravity(Gravity.CENTER_VERTICAL);
        restoreRow.setBackground(new Ui.PixelBox(activity, Ui.SURFACE_HIGH, Ui.WARNING, 2, 0, false));
        restoreRow.setPadding(dp(12), dp(8), dp(8), dp(8));
        TextView restoreSaid = Ui.label(activity, RESTORE_NOTE, 14, Ui.TEXT);
        restoreRow.addView(restoreSaid, new LayoutParams(0, -2, 1));
        restore = Ui.button(activity, "Restore filters", Ui.BUTTON_PRIMARY);
        LayoutParams restoreParams = new LayoutParams(-2, -2);
        restoreParams.setMarginStart(dp(12));
        restoreRow.addView(restore, restoreParams);
        restoreRow.setVisibility(GONE);
        Ui.add(main, restoreRow, 8);
        Help.set(restore, "Restore filters", "Puts the original speaker filters back after a change that did not "
                + "finish, and leaves Speaker EQ off. It appears only while that is needed.");
        library = Library.parse(preferences.getString(CUSTOM_PRESETS, ""), SystemEqPanel::canonicalPreset);
        loadSpecs();
        RadioGroup scopeModes = Ui.segments(activity);
        for (int index = 0; index < scopes.length; index++) {
            scopes[index] = Ui.segment(activity, SCOPE_NAMES[index]);
            scopes[index].setContentDescription(index == 0 ? "Edit the curve of every speaker path together"
                    : "Edit the curve of the " + SCOPE_NAMES[index] + " speaker path only");
            Ui.addSegment(scopeModes, scopes[index]);
            Help.set(scopes[index], SCOPE_NAMES[index], index == 0
                    ? "One curve for every speaker path. A change made here is given to Primary, ULL and Media alike."
                    : index == 1 ? "A curve for the Primary low-latency path only: native Android games and RetroArch. "
                    + "The other paths keep theirs."
                    : index == 2 ? "A curve for the ultra-low-latency (MMAP) path only, as GameNative uses. "
                    + "The other paths keep theirs."
                    : "A curve for the Media paths only: music and video players. The other paths keep theirs.");
        }
        scopeModes.check(scopes[0].getId());
        Ui.add(main, scopeModes, 12);
        pathSummary = Ui.label(activity, "", 12, Ui.MUTED);
        Ui.add(main, pathSummary, 6);
        curve = new EqCurveView(activity);
        LayoutParams curveParams = new LayoutParams(-1, dp(106));
        curveParams.topMargin = dp(10);
        main.addView(curve, curveParams);

        // Seven presets do not fit one line on the Pocket DMG: the row goes on in a second line.
        LinearLayout chips = Ui.flow(activity);
        for (int index = 0; index < presets.length; index++) {
            final int[] gains = PRESETS[index];
            presets[index] = Ui.chip(activity, PRESET_NAMES[index]);
            presets[index].setContentDescription(PRESET_NAMES[index] + " preset");
            presets[index].setOnClickListener(view -> applyPreset(gains));
            Help.set(presets[index], PRESET_NAMES[index] + " preset", "Moves the faders to a ready-made curve and applies it "
                    + "like any other change. These presets only cut, so the overall level stays the same.");
            chips.addView(presets[index]);
        }
        Ui.add(main, chips, 12);
        builtInRow = chips;
        presetParent = main;
        // The user's own presets follow their two actions, and go on in further lines as they grow in number.
        LinearLayout mine = Ui.flow(activity);
        savePreset = Ui.chip(activity, "+ Save");
        savePreset.setContentDescription("Save the faders as your own preset");
        savePreset.setOnClickListener(view -> {
            if (presetHost != null) presetHost.askPresetName(suggestedPresetName());
        });
        mine.addView(savePreset);
        Help.set(savePreset, "Save preset", "Keeps what the faders show, with its preamp choice, under a name of your own. "
                + "Saving changes no sound.");
        editPresets = Ui.chip(activity, "Edit");
        editPresets.setContentDescription("Rename or delete your own presets");
        editPresets.setOnClickListener(view -> {
            if (presetHost != null) presetHost.managePresets();
        });
        mine.addView(editPresets);
        Help.set(editPresets, "Edit presets", "Rename or delete your own presets. The built-in ones stay as they are.");
        customRow = mine;
        Ui.add(main, mine, 8);

        LinearLayout bank = Ui.row(activity);
        for (int index = 0; index < sliders.length; index++) {
            LinearLayout column = Ui.column(activity);
            column.setGravity(Gravity.CENTER_HORIZONTAL);
            values[index] = Ui.label(activity, "0", 11, Ui.ACCENT);
            values[index].setGravity(Gravity.CENTER);
            column.addView(values[index], new LayoutParams(-1, -2));
            SeekBar slider = new BandSlider(activity);
            slider.setMax(24);
            slider.setProgress(specs[0].gains[index] + 12);
            sliders[index] = slider;
            column.addView(slider, new LayoutParams(-1, dp(160)));
            Help.set(slider, BANDS[index], bandHelp());
            TextView name = Ui.label(activity, SHORT_BANDS[index], 11, Ui.MUTED);
            name.setGravity(Gravity.CENTER);
            column.addView(name, new LayoutParams(-1, -2));
            bank.addView(column, new LayoutParams(0, -2, 1));
        }
        // Spectrum bars behind the faders, between the value and name labels: a removable module.
        spectrum = SpectrumView.FEATURE ? new SpectrumView(activity) : null;
        Ui.add(main, SpectrumView.behind(activity, spectrum, bank, dp(160), dp(16), 0, false), 12);
        Ui.add(main, Ui.label(activity, "Drag a cap · 0.5 dB steps · applied when you let go · gamepad: A, then ↑ ↓",
                12, Ui.FAINT), 8);
        LinearLayout actions = Ui.row(activity);
        reset = Ui.button(activity, "Reset flat", Ui.BUTTON_TONAL);
        refresh = Ui.button(activity, "Refresh EQ", Ui.BUTTON_TONAL);
        fullScreen = Ui.button(activity, "Full screen", Ui.BUTTON_TONAL);
        fullScreen.setContentDescription("Edit the EQ on the whole screen");
        fullScreen.setOnClickListener(view -> {
            if (presetHost != null) presetHost.openEditor();
        });
        actions.addView(reset, new LayoutParams(0, -2, 1));
        LayoutParams next = new LayoutParams(0, -2, 1);
        next.setMarginStart(dp(8));
        actions.addView(refresh, next);
        LayoutParams last = new LayoutParams(0, -2, 1);
        last.setMarginStart(dp(8));
        actions.addView(fullScreen, last);
        Ui.add(main, actions, 12);
        // Something to listen to while the faders move, without starting a game or a player.
        LinearLayout listen = Ui.row(activity);
        listen.setGravity(Gravity.CENTER_VERTICAL);
        sample = Ui.button(activity, "Play sample", Ui.BUTTON_TONAL);
        sample.setOnClickListener(view -> {
            if (presetHost != null) presetHost.toggleSample();
        });
        Help.set(sample, "Sample music", sampleHelp());
        // As wide as each of the three buttons above: a third of the row, less their two gaps.
        listen.addView(sample, new LayoutParams(0, -2, 1));
        sampleNote = Ui.label(activity, sampleIdle(), 12, Ui.FAINT);
        LayoutParams sampleNoteParams = new LayoutParams(0, -2, 2);
        sampleNoteParams.setMarginStart(dp(16));
        listen.addView(sampleNote, sampleNoteParams);
        Ui.add(main, listen, 8);
        Help.set(reset, "Reset flat", "Sets every band of the path being edited back to 0 dB. The Auto, Curve peak or Manual preamp "
                + "choice is kept; a Manual preamp goes back to 0 dB.");
        Help.set(refresh, "Refresh EQ", "Reads the equaliser's state from the device again. It changes nothing.");
        Help.set(fullScreen, "Full screen", "Opens the faders, the curve and the presets on the whole screen, "
                + "with longer faders. Changes apply the same way as here.");

        // Card 2: when slider changes are written.
        LinearLayout pacing = Ui.card(activity);
        Ui.add(this, pacing, 12);
        pacing.addView(Ui.caption(activity, "EQ writes"), new LayoutParams(-1, -2));
        LinearLayout delayRow = Ui.row(activity);
        delayRow.addView(Ui.label(activity, "Delay EQ writes", 13, Ui.TEXT), new LayoutParams(0, -2, 1));
        writeDelayValue = Ui.label(activity, "", 13, Ui.ACCENT);
        delayRow.addView(writeDelayValue, new LayoutParams(-2, -2));
        Ui.add(pacing, delayRow, 10);
        writeDelay = Ui.slider(activity, EqPrefs.WRITE_DELAY_MAX_S, false);
        writeDelay.setProgress(EqPrefs.writeDelaySeconds(preferences));
        Ui.add(pacing, writeDelay, 0);
        Help.set(writeDelay, "Delay EQ writes", "How long the EQ waits after your last fader change before it writes "
                + "to the speakers, from 0 to 10 seconds, here and in the overlay EQ panel. At 0 it writes shortly after you let go of a fader. A longer "
                + "delay lets you move several bands first and hear them together. Gamepad: A picks the slider up, then "
                + "left and right change it.");
        Ui.add(pacing, Ui.label(activity, "Faders are written once you let go, never while you hold one.", 12, Ui.MUTED), 2);
        if (spectrum != null) SpectrumView.addSetting(activity, pacing, preferences, spectrum);
        writeDelay.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                if (fromUser) preferences.edit().putInt(EqPrefs.WRITE_DELAY, progress).apply();
                showWriteDelay();
            }
            @Override public void onStartTrackingTouch(SeekBar view) { }
            @Override public void onStopTrackingTouch(SeekBar view) { }
        });
        showWriteDelay();

        // Card 3: overall level.
        LinearLayout level = Ui.card(activity);
        Ui.add(this, level, 12);
        level.addView(Ui.caption(activity, "Preamp"), new LayoutParams(-1, -2));
        RadioGroup headroomModes = Ui.segments(activity);
        autoHeadroom = Ui.segment(activity, "Auto");
        peakHeadroom = Ui.segment(activity, "Curve peak");
        manualHeadroom = Ui.segment(activity, "Manual");
        Ui.addSegment(headroomModes, autoHeadroom);
        Ui.addSegment(headroomModes, peakHeadroom);
        Ui.addSegment(headroomModes, manualHeadroom);
        Help.set(autoHeadroom, "Auto preamp", "Lowers the overall level by the sum of your boosts, so a boosted band "
                + "cannot push the speakers into distortion. A curve that only cuts costs nothing.");
        Help.set(peakHeadroom, "Curve peak preamp", "Lowers the overall level by exactly as much as the curve rises "
                + "at its highest point, rounded up to 0.5 dB, so the curve never goes above 0 dB. Boosts on "
                + "neighbouring bands overlap, so this is usually much less than Auto. A curve that only cuts costs nothing.");
        Help.set(manualHeadroom, "Manual preamp", "You choose the overall level yourself. At 0 dB a boosted band is "
                + "as loud as it can be and may distort; lower the level if it does.");
        headroomModes.check(specs[0].manual ? manualHeadroom.getId()
                : specs[0].peak ? peakHeadroom.getId() : autoHeadroom.getId());
        Ui.add(level, headroomModes, 10);
        headroom = Ui.label(activity, "", 14, Ui.TEXT);
        Ui.add(level, headroom, 12);
        LinearLayout preampRow = Ui.row(activity);
        preampLabel = Ui.label(activity, "Manual level", 13, Ui.MUTED);
        preampRow.addView(preampLabel, new LayoutParams(0, -2, 1));
        preampValue = Ui.label(activity, "0 dB", 13, Ui.ACCENT);
        preampRow.addView(preampValue, new LayoutParams(-2, -2));
        Ui.add(level, preampRow, 10);
        manualPreamp = Ui.slider(activity, 48, false);
        manualPreamp.setProgress(specs[0].preamp + 48);
        Ui.add(level, manualPreamp, 0);
        Help.set(manualPreamp, "Manual level", "The overall level of the equalised sound, from −24 to 0 dB, used while "
                + "Manual is chosen. Gamepad: A picks the slider up, then left and right change it.");
        headroomNote = Ui.label(activity, "", 12, Ui.MUTED);
        Ui.add(level, headroomNote, 2);

        // Card 4: what happens after a restart.
        LinearLayout after = Ui.card(activity);
        Ui.add(this, after, 12);
        restoreOnBoot = Ui.toggle(activity, "Turn EQ back on after a restart");
        restoreOnBoot.setChecked(preferences.getBoolean(EqPrefs.RESTORE_ON_BOOT, true));
        after.addView(restoreOnBoot, new LayoutParams(-1, -2));
        Help.set(restoreOnBoot, "EQ after a restart", "A restart always returns the speakers to their original sound. "
                + "With this on, and if the EQ was on, the app switches it back on a few seconds after Android has "
                + "started and shows \"Speaker EQ restored\".");
        TextView restoreNote = Ui.label(activity, "A restart returns the speakers to their original sound. "
                + "If EQ was on, the app switches it back on a few seconds after Android starts.", 13, Ui.MUTED);
        LayoutParams noteParams = new LayoutParams(-1, -2);
        noteParams.setMarginStart(dp(8));
        noteParams.topMargin = dp(2);
        after.addView(restoreNote, noteParams);
        bootResult = Ui.label(activity, "", 12, Ui.FAINT);
        LayoutParams resultParams = new LayoutParams(-1, -2);
        resultParams.setMarginStart(dp(8));
        resultParams.topMargin = dp(6);
        after.addView(bootResult, resultParams);

        for (int index = 0; index < sliders.length; index++) {
            final int band = index;
            sliders[index].setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                    updateValues();
                    if (fromUser && !reflecting && !restoreRequired) {
                        capture();
                        // Keyboard/accessibility changes do not produce a touch-stop callback.
                        if (!cancelDragSubmit) edited();
                    }
                }
                @Override public void onStartTrackingTouch(SeekBar view) { editorTouch(true); }
                @Override public void onStopTrackingTouch(SeekBar view) { editorTouch(false); }
            });
        }
        enabled.setOnCheckedChangeListener((view, checked) -> {
            if (reflecting) return;
            // Switching off is the user's decision whatever the backend then reports.
            if (!checked) rememberIntent(false);
            changed();
        });
        headroomModes.setOnCheckedChangeListener((group, checkedId) -> {
            if (reflecting || restoreRequired) return;
            capture();
            updateValues();
            updateControls();
            changed();
        });
        manualPreamp.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar view, int progress, boolean fromUser) {
                updateValues();
                if (fromUser && !reflecting && !restoreRequired) {
                    capture();
                    if (!cancelDragSubmit) edited();
                }
            }
            @Override public void onStartTrackingTouch(SeekBar view) {
                dragging = true;
                cancelDragSubmit = false;
                handler.removeCallbacks(submit);
            }
            @Override public void onStopTrackingTouch(SeekBar view) {
                dragging = false;
                if (!reflecting && !restoreRequired && !cancelDragSubmit) edited();
                cancelDragSubmit = false;
            }
        });
        restoreOnBoot.setOnCheckedChangeListener((view, checked) ->
                preferences.edit().putBoolean(EqPrefs.RESTORE_ON_BOOT, checked).apply());
        restore.setOnClickListener(view -> {
            if (!needsRestore()) return;
            reflecting = true;
            enabled.setChecked(false);
            reflecting = false;
            rememberIntent(false);
            changed();
        });
        reset.setOnClickListener(view -> {
            if (restoreRequired) return;
            // Flat for the paths being edited; the preamp choice is kept.
            for (int path = 0; path < specs.length; path++) {
                if (!inScope(path)) continue;
                java.util.Arrays.fill(specs[path].gains, 0);
                specs[path].preamp = 0;
            }
            saveSpecs();
            show();
            changed();
        });
        refresh.setOnClickListener(view -> refresh());
        scopeModes.setOnCheckedChangeListener((group, checkedId) -> {
            for (int index = 0; index < scopes.length; index++) {
                if (scopes[index].getId() == checkedId) scope = index;
            }
            // Only what the faders show changes; nothing is sent until a control is moved.
            show();
            // The sample follows the path being edited the next time it is started.
            if (!samplePlaying) sampleNote.setText(sampleIdle());
        });
        rebuildCustomChips();
        updateValues();
        updateControls();
        updateBootResult();
    }

    static String bandHelp() {
        return "Raises or lowers this part of the sound by up to 6 dB in half-decibel steps. The change is applied "
                + "when you let go. Touch: drag the cap. Gamepad: A picks the fader up, up and down change it, "
                + "A or B puts it down.";
    }

    // ------------------------------------------------- full-screen editor
    // The editor is a second view of this panel. It owns no settings: its faders
    // call in here, and it redraws itself from here whenever anything changes.

    /** True while a request to the Speaker EQ backend is running. */
    boolean working() { return busy; }

    /** Writes of any Equalizer page under way, also of a page that was closed meanwhile. */
    static final java.util.concurrent.atomic.AtomicInteger WRITING = new java.util.concurrent.atomic.AtomicInteger();

    /** A Speaker EQ write from this app is running: the sample's path must stay open. */
    static boolean writing() { return WRITING.get() > 0 || OVERLAY_WRITING.get() > 0; }

    /** Writes of the overlay panel under way: the app's sample stream stays open through them too. */
    static final java.util.concurrent.atomic.AtomicInteger OVERLAY_WRITING = new java.util.concurrent.atomic.AtomicInteger();
    /** The Equalizer page that is open, so a panel write can make it read the device again. */
    private static java.lang.ref.WeakReference<SystemEqPanel> open = new java.lang.ref.WeakReference<>(null);

    /** Called on the main thread after a panel write: the open page shows what the device now holds. */
    static void overlayWrote() {
        SystemEqPanel page = open.get();
        if (page != null) page.resyncIfChanged();
    }

    /**
     * Called on the main thread when the switch-back after a restart has ended, whatever its outcome.
     * A page opened before that read the EQ while it was still off, and showed "Off" for an EQ that
     * came back on a moment later: the answer it kept no longer stands, and an open page reads again.
     */
    static void bootRestoreEnded() {
        WRITES.incrementAndGet();
        lastInspect = null;
        SystemEqPanel page = open.get();
        if (page != null) page.readAfterBootRestore(BOOT_READ_TRIES);
    }

    private static final int BOOT_READ_TRIES = 8;

    /** Reads the device again; a read or write of the page's own that is still running is waited out. */
    private void readAfterBootRestore(int tries) {
        if (disposed) return;
        if ((busy || dragging) && tries > 0) {
            handler.postDelayed(() -> readAfterBootRestore(tries - 1), 1000);
            return;
        }
        updateBootResult();
        // A fader change still waiting is dropped by the read, as after a write of the overlay panel.
        pending = false;
        handler.removeCallbacks(submit);
        resyncIfChanged();
    }

    /**
     * How long, in milliseconds, a change must still wait (zero or less: none). The host knows
     * when a stream of the app's own was closed; Android keeps such a speaker path open for a few
     * seconds more and then closes it, and a change that is being written at that moment is cut
     * off half way, which leaves the EQ off until Restore filters is pressed.
     */
    void setSettleWait(java.util.function.LongSupplier wait) { settleWait = wait; }

    /** Called whenever {@link #working()} may have changed, so the host can show it. */
    void setWorkingSync(Runnable sync) { workingSync = sync; }

    /** The editor's redraw, or null when it closes. */
    void setEditor(Runnable sync) {
        editorSync = sync;
        if (sync != null) sync.run();
    }

    int bandProgress(int band) { return sliders[band].getProgress(); }
    String bandValue(int band) { return halfDb(sliders[band].getProgress() - 12, true); }
    String bandName(int band) { return BANDS[band]; }
    String bandShortName(int band) { return SHORT_BANDS[band]; }
    // What the editor may use is read from this page's own controls, so the two can never disagree.
    boolean bandsUsable() { return sliders[0].isEnabled(); }
    boolean presetsUsable() { return presets[0].isEnabled(); }
    boolean saveUsable() { return savePreset.isEnabled(); }
    /** Asks for a name and saves what the faders show, as the page's own "+ Save" does. */
    void saveShown() {
        if (presetHost != null) presetHost.askPresetName(suggestedPresetName());
    }
    boolean sampleUsable() { return sample.isEnabled(); }
    boolean samplePlaying() { return samplePlaying; }
    String sampleNote() { return String.valueOf(sampleNote.getText()); }
    void toggleSample() {
        if (presetHost != null) presetHost.toggleSample();
    }

    /** The host's report on the sample music: whether it plays, and a line about it ("" for the usual one). */
    void setSample(boolean playing, String note) {
        samplePlaying = playing;
        sample.setText(playing ? "Stop sample" : "Play sample");
        sampleNote.setText(note == null || note.isEmpty() ? sampleIdle() : note);
        sampleNote.setTextColor(playing ? Ui.MUTED : Ui.FAINT);
        if (editorSync != null) editorSync.run();
    }

    /** The line beside the sample button while nothing plays: what it is, and the path it will use. */
    private String sampleIdle() {
        return SAMPLE_IDLE + (scope == 0 ? "Plays on Primary; choose ULL or Media to hear those paths."
                : "Plays on " + SCOPE_NAMES[scope] + ".");
    }

    static String sampleHelp() {
        return "Plays a short tune made by the app, in the style of 1990s sound-card music, with a bass line, "
                + "drums, piano, lead and bells, so every band of the equaliser has something to work on. It loops "
                + "until you stop it or leave the app, and plays at the media volume. It plays on the path being "
                + "edited: Primary as a native game does, ULL as a low-latency (MMAP) game does, Media as a "
                + "music player does; All paths plays on Primary. Android has the last word on the path, so the "
                + "line beside the button names the one the app found once it has checked. Stop and start the "
                + "sample to move it to another path. Starting the sample hides the route overlay, and the "
                + "navigation sounds are quiet while it plays. With navigation sounds on, a Media sample starts a "
                + "few seconds after the press: the app first closes its own silent stream on Primary, because a "
                + "Media stream that starts beside a Primary one makes the device reset the Primary filters.";
    }
    boolean scopeUsable(int index) { return scopes[index].isEnabled(); }
    boolean resetUsable() { return reset.isEnabled(); }
    String resetLabel() { return String.valueOf(reset.getText()); }
    int scope() { return scope; }
    String[] scopeNames() { return SCOPE_NAMES.clone(); }
    String[] builtInNames() { return PRESET_NAMES.clone(); }
    int shownBuiltIn() { return matchingCustom(shown()) >= 0 ? -1 : matchingBuiltIn(shown()); }
    int shownCustom() { return matchingCustom(shown()); }
    /** The name of the preset on the faders, or "Custom" for a hand-made curve. */
    String shownPresetName() { return presetName(shown()); }

    /** The EQ lines of a preset file as a library; lines that are not presets are dropped. */
    static Library parsePresets(String lines) { return Library.parse(lines, SystemEqPanel::canonicalPreset); }

    void setScope(int index) {
        if (index >= 0 && index < scopes.length && scopes[index].isEnabled()) scopes[index].setChecked(true);
    }

    void chooseBuiltIn(int index) {
        if (index >= 0 && index < PRESETS.length) applyPreset(PRESETS[index]);
    }

    void chooseCustom(int index) { applyCustom(index); }

    void resetShown() { reset.performClick(); }

    /** Draws what the faders ask for on another curve view. */
    void drawCurve(EqCurveView target) {
        target.setCurve(gains(), shownPreampDb, enabled.isChecked(), supported && !restoreRequired);
    }

    /** A fader of the editor was moved by the user. */
    void editorBand(int band, int progress) {
        if (band < 0 || band >= sliders.length || reflecting || !supported || restoreRequired) return;
        if (sliders[band].getProgress() == progress) return;
        sliders[band].setProgress(progress);
        capture();
        updateValues();
        // Keyboard and gamepad changes do not produce a touch-stop callback.
        if (!cancelDragSubmit) edited();
    }

    /** A drag began or ended, on this page or in the editor. Nothing is sent while a fader is held. */
    void editorTouch(boolean began) {
        if (began) {
            dragging = true;
            cancelDragSubmit = false;
            handler.removeCallbacks(submit);
            return;
        }
        dragging = false;
        if (!reflecting && !restoreRequired && !cancelDragSubmit) edited();
        cancelDragSubmit = false;
    }

    /** Adds presets from a file. Nothing the user already has is replaced. See {@link PresetFile#merge}. */
    int[] mergeCustom(Library incoming) {
        int[] counts = PresetFile.merge(library, incoming);
        if (counts[0] > 0) storeLibrary();
        return counts;
    }

    /** Moves the faders to a preset. It is applied like any other slider change. */
    private void applyPreset(int[] gains) {
        if (!supported || restoreRequired) return;
        // The preamp choice on screen is kept, so "All paths" really leaves one setting everywhere.
        EqSpec chosen = shown().copy();
        System.arraycopy(gains, 0, chosen.gains, 0, gains.length);
        for (int path = 0; path < specs.length; path++) {
            if (inScope(path)) specs[path].set(chosen);
        }
        saveSpecs();
        show();
        changed();
    }

    /** One of the user's presets: its gains and its preamp choice. */
    private void applyCustom(int index) {
        if (!supported || restoreRequired || index < 0 || index >= library.size()) return;
        EqSpec saved = EqSpec.decode(library.value(index));
        if (saved == null) return;
        for (int path = 0; path < specs.length; path++) {
            if (inScope(path)) specs[path].set(saved);
        }
        saveSpecs();
        show();
        changed();
    }

    void setPresetHost(PresetHost host) {
        presetHost = host;
        updateControls();
    }

    /** The user's presets, for the dialog that renames and deletes them. */
    Library presetLibrary() { return library; }

    /** Saves what the faders show under a name; an existing preset of that name is replaced. */
    boolean saveCustom(String name) {
        if (!library.put(name, shown().encode())) return false;
        storeLibrary();
        return true;
    }

    /** Saves a setting of the headphone EQ in the same list: one list of own presets for both outputs. */
    boolean saveCustom(String name, EqSpec spec) {
        if (spec == null || !library.put(name, spec.encode())) return false;
        storeLibrary();
        return true;
    }

    /** Told whenever the list of own presets changes: the headphone EQ shows the same list. */
    void setLibraryListener(Runnable listener) { libraryListener = listener; }
    private Runnable libraryListener;

    boolean renameCustom(int index, String name) {
        if (!library.rename(index, name)) return false;
        storeLibrary();
        return true;
    }

    void deleteCustom(int index) {
        library.remove(index);
        storeLibrary();
    }

    /** Changes to the saved presets made outside this page (the overlay's Save chip). */
    static final java.util.concurrent.atomic.AtomicLong LIBRARY_CHANGES = new java.util.concurrent.atomic.AtomicLong();
    private long seenLibrary = LIBRARY_CHANGES.get();

    /**
     * Saves a curve from the overlay panel, which cannot type a name over a game: it gets the
     * first free "Custom N", to be renamed on this page. The same curve is never saved twice.
     *
     * @return the line to show: the name it was saved under, or why it was not
     */
    static String saveFromOverlay(android.content.SharedPreferences preferences, EqSpec spec) {
        Library saved = parsePresets(preferences.getString(CUSTOM_PRESETS, ""));
        String value = spec.encode();
        int match = saved.find(value);
        if (match >= 0) return "Already saved as " + saved.name(match) + ".";
        String name = null;
        for (int number = 1; number <= Library.MAX_ENTRIES + 1 && name == null; number++) {
            if (saved.indexOf("Custom " + number) < 0) name = "Custom " + number;
        }
        if (name == null || !saved.put(name, value)) return "Not saved: the list is full (24).";
        preferences.edit().putString(CUSTOM_PRESETS, saved.encode()).apply();
        LIBRARY_CHANGES.incrementAndGet();
        // The panel can be open over this app's own Equalizer page: that page takes the new preset
        // in now, or its next save, rename, delete or import would write its older list over it.
        SystemEqPanel page = open.get();
        if (page != null) page.reloadLibraryIfChanged();
        return "Saved as " + name + ". Rename it on the Equalizer page.";
    }

    /** Takes in presets saved on the overlay since this page last looked. */
    void reloadLibraryIfChanged() {
        long now = LIBRARY_CHANGES.get();
        if (disposed || now == seenLibrary) return;
        seenLibrary = now;
        library = Library.parse(preferences.getString(CUSTOM_PRESETS, ""), SystemEqPanel::canonicalPreset);
        rebuildCustomChips();
        updateValues();
        updateControls();
        if (libraryListener != null) libraryListener.run();
    }

    private void storeLibrary() {
        preferences.edit().putString(CUSTOM_PRESETS, library.encode()).apply();
        rebuildCustomChips();
        updateValues();
        updateControls();
        if (libraryListener != null) libraryListener.run();
    }

    private static String canonicalPreset(String value) {
        EqSpec spec = EqSpec.decode(value);
        return spec == null ? null : spec.encode();
    }

    private String suggestedPresetName() {
        int match = matchingCustom(shown());
        if (match >= 0) return library.name(match);
        for (int number = 1; number <= Library.MAX_ENTRIES + 1; number++) {
            if (library.indexOf("Custom " + number) < 0) return "Custom " + number;
        }
        return "Custom";
    }

    private void rebuildCustomChips() {
        for (Button chip : customChips) customRow.removeView(chip);
        customChips.clear();
        for (int index = 0; index < library.size(); index++) {
            final int entry = index;
            Button chip = Ui.chip(activity, library.name(index));
            chip.setContentDescription(library.name(index) + ", your preset");
            chip.setOnClickListener(view -> applyCustom(entry));
            customRow.addView(chip);
            customChips.add(chip);
        }
        orderPresetRows();
    }

    /**
     * The user's own presets first, as in the overlay EQ panel, once there is one; with none, the
     * built-in row stays first and the row with Save and Edit follows it.
     */
    private void orderPresetRows() {
        LinearLayout parent = presetParent;
        int custom = parent.indexOfChild(customRow), builtIn = parent.indexOfChild(builtInRow);
        if (custom < 0 || builtIn < 0 || (library.size() > 0) == (custom < builtIn)) return;
        int first = Math.min(custom, builtIn);
        View upper = library.size() > 0 ? customRow : builtInRow, lower = upper == customRow ? builtInRow : customRow;
        parent.removeView(customRow);
        parent.removeView(builtInRow);
        LayoutParams upperParams = new LayoutParams(-1, -2), lowerParams = new LayoutParams(-1, -2);
        upperParams.topMargin = dp(12);
        lowerParams.topMargin = dp(8);
        parent.addView(upper, first, upperParams);
        parent.addView(lower, first + 1, lowerParams);
    }

    private int matchingCustom(EqSpec spec) {
        for (int index = 0; index < library.size(); index++) {
            if (spec.sameSound(EqSpec.decode(library.value(index)))) return index;
        }
        return -1;
    }

    private static int matchingBuiltIn(EqSpec spec) {
        for (int index = 0; index < PRESETS.length; index++) {
            if (java.util.Arrays.equals(PRESETS[index], spec.gains)) return index;
        }
        return -1;
    }

    /** "Bass", the name of one of the user's presets, or "Custom" for a hand-made curve. */
    private String presetName(EqSpec spec) {
        int custom = matchingCustom(spec);
        if (custom >= 0) return library.name(custom);
        int builtIn = matchingBuiltIn(spec);
        return builtIn >= 0 ? PRESET_NAMES[builtIn] : "Custom";
    }

    private boolean inScope(int path) { return scope == 0 || scope == path + 1; }

    /** The setting the faders show: the chosen path, or the first one while all are edited together. */
    private EqSpec shown() { return specs[scope == 0 ? 0 : scope - 1]; }

    private boolean linked() { return specs[0].sameSound(specs[1]) && specs[0].sameSound(specs[2]); }

    /** Reads the faders and preamp controls into the paths being edited, and keeps them as the draft. */
    private void capture() {
        EqSpec edited = new EqSpec();
        for (int band = 0; band < sliders.length; band++) edited.gains[band] = sliders[band].getProgress() - 12;
        edited.manual = manualHeadroom.isChecked();
        edited.peak = peakHeadroom.isChecked();
        edited.preamp = manualPreamp.getProgress() - 48;
        for (int path = 0; path < specs.length; path++) {
            if (inScope(path)) specs[path].set(edited);
        }
        saveSpecs();
    }

    /** Puts the setting of the chosen path on the faders without sending anything. */
    private void show() {
        EqSpec spec = shown();
        boolean before = reflecting;
        reflecting = true;
        for (int band = 0; band < sliders.length; band++) sliders[band].setProgress(spec.gains[band] + 12);
        manualPreamp.setProgress(spec.preamp + 48);
        if (spec.manual) manualHeadroom.setChecked(true);
        else if (spec.peak) peakHeadroom.setChecked(true);
        else autoHeadroom.setChecked(true);
        reflecting = before;
        updateValues();
        updateControls();
    }

    private void loadSpecs() {
        for (int path = 0; path < specs.length; path++) {
            String key = PATH_KEYS[path];
            // A path never edited on its own follows the first one.
            String source = path == 0 || preferences.contains("band0" + key) ? key : "";
            for (int band = 0; band < EqSpec.BANDS; band++) {
                specs[path].gains[band] = Math.max(-12, Math.min(12, preferences.getInt("band" + band + source, 0)));
            }
            String mode = preferences.getString("headroom_mode" + source, "auto");
            specs[path].manual = "manual".equals(mode);
            specs[path].peak = "peak".equals(mode);
            specs[path].preamp = Math.max(-48, Math.min(0, preferences.getInt("preamp_half_db" + source, 0)));
        }
    }

    private void saveSpecs() { storeSpecs(preferences, specs); }

    /** Keeps the three path settings as the app's draft; the overlay panel stores its changes the same way. */
    static void storeSpecs(SharedPreferences preferences, EqSpec[] specs) {
        SharedPreferences.Editor edit = preferences.edit();
        for (int path = 0; path < specs.length; path++) {
            String key = PATH_KEYS[path];
            for (int band = 0; band < EqSpec.BANDS; band++) edit.putInt("band" + band + key, specs[path].gains[band]);
            edit.putString("headroom_mode" + key, specs[path].mode());
            edit.putInt("preamp_half_db" + key, specs[path].preamp);
        }
        edit.apply();
    }

    /**
     * Counts a write that started when the count was before. The count it returns is the one the
     * writer has seen: if another write came in between, -1, so the writer reads again first.
     */
    static long countWrite(long before) {
        if (WRITES.compareAndSet(before, before + 1)) return before + 1;
        WRITES.incrementAndGet();
        return -1;
    }

    /** The overlay panel changed the EQ while this page was away: show what the backend now holds. */
    void resyncIfChanged() {
        if (disposed || busy || pending || dragging || seenWrites == WRITES.get()) return;
        initialRead = true;
        dispatch(true);
    }

    private void rememberIntent(boolean on) {
        preferences.edit().putBoolean(EqPrefs.ON_INTENT, on).apply();
    }

    private void setState(String text, int level) {
        stateLevel = level;
        state.setText(text);
        state.setTextColor(level == LEVEL_ATTENTION ? Ui.ACCENT : Ui.MUTED);
        Ui.tintDot(stateDot, level == LEVEL_ATTENTION ? Ui.WARNING : level == LEVEL_ON ? Ui.ACCENT : Ui.IDLE);
        if (editorSync != null) editorSync.run();
    }

    /** The current state line, for the overview page. */
    String stateText() { return String.valueOf(state.getText()); }

    static final String NOT_BACK_ON = "Off · could not be switched back on";
    static final String RESTORE_NOTE = "A change did not finish. The original speaker filters need putting back.";

    static final String RESTART_NOTE = " Restart the device to put the original speaker filters back.";

    /**
     * The original filters are waiting for the user's Restore filters, not for playback to resume.
     * Not on a device the app does not support right now: every change is refused there, Restore
     * filters too, so the state line names the restart that puts them back instead.
     */
    boolean needsRestore() { return restoreRequired && !restoreWaiting && supported; }

    /** What the Overview page and the menu say when the EQ needs the user, or null. */
    String attention() {
        if (needsRestore()) return "Speaker EQ needs restoring";
        return stateText().startsWith(NOT_BACK_ON) ? "Speaker EQ is off: it could not be switched back on" : null;
    }

    /** The Overview tile's text: the short form when the EQ could not be switched back on. */
    String tileText() {
        String text = stateText();
        return text.startsWith(NOT_BACK_ON) ? NOT_BACK_ON : text;
    }

    /**
     * The EQ was left on and should be on again, but is off: the device became unsupported, or the
     * restore after a restart did not succeed. Null when that is not the case, including when the
     * user switched it off, or switched off its restore at boot. Shortly after a restart, before
     * the restore has had its time, it is not called a failure yet.
     */
    private String notSwitchedBackOn(Map<String, String> data, boolean failed, boolean timeout) {
        if (timeout || !preferences.getBoolean(EqPrefs.ON_INTENT, false)) return null;
        if ("1".equals(data.get("eq_enabled")) || positive(data.get("eq_pilot_active"))) return null;
        if (!supported) {
            String error = data.getOrDefault("error", "");
            return NOT_BACK_ON + ". Speaker EQ was on, but this device is not supported right now: "
                    + (error.contains("GameWindow")
                    ? "Ayaneo updated GameWindow to a version this app does not know yet. Check for an app update."
                    : error.isEmpty() ? "check Diagnostics." : error);
        }
        if (failed || !data.containsKey("eq_enabled")) return null;
        if (!preferences.getBoolean(EqPrefs.RESTORE_ON_BOOT, true)) return null;
        if (!restoreReportedThisBoot()) {
            // The restore of this boot has not reported yet; it has about a minute.
            // The same two minutes as EqPrefs.BOOT_RESTORE_TIME_MS.
            if (SystemClock.elapsedRealtime() < 120_000) return null;
            return NOT_BACK_ON + ". Speaker EQ was on, but no restore ran after the restart. Switch it on here.";
        }
        String outcome = preferences.getString(EqPrefs.LAST_OUTCOME, "");
        if (!EqPrefs.bootRestoreNeedsAttention(outcome)) return null;
        return NOT_BACK_ON + " after the restart. " + EqPrefs.describeBootRestore(outcome) + ".";
    }
    int stateLevel() { return stateLevel; }

    /** Whether the switch-back after this restart has recorded its outcome. */
    private boolean restoreReportedThisBoot() {
        String boot = EqPrefs.bootId();
        // Recorded by an older build (no boot id yet): fall back to the time.
        return !boot.isEmpty() && preferences.contains(EqPrefs.LAST_BOOT)
                ? boot.equals(preferences.getString(EqPrefs.LAST_BOOT, ""))
                : preferences.getLong(EqPrefs.LAST_TIME, 0) >= System.currentTimeMillis() - SystemClock.elapsedRealtime();
    }

    static final String COMING_BACK = "Coming back on after restart…";

    /** Shows the result of the most recent restart restore, recorded by the boot receiver. */
    void updateBootResult() {
        String outcome = preferences.getString(EqPrefs.LAST_OUTCOME, "");
        long time = preferences.getLong(EqPrefs.LAST_TIME, 0);
        if (outcome.isEmpty() || time <= 0) {
            bootResult.setText("No restart restore has run yet.");
            bootResult.setTextColor(Ui.FAINT);
            return;
        }
        bootResult.setText("Last restart · " + new SimpleDateFormat("d MMM HH:mm", Locale.UK).format(new Date(time))
                + " · " + EqPrefs.describeBootRestore(outcome));
        bootResult.setTextColor(EqPrefs.bootRestoreNeedsAttention(outcome) ? Ui.ACCENT : Ui.FAINT);
    }

    private void showWriteDelay() {
        int seconds = writeDelay.getProgress();
        writeDelayValue.setText(seconds == 0 ? "Off" : seconds + " s");
        writeDelay.setContentDescription("Delay EQ writes, " + (seconds == 0 ? "off" : seconds + " seconds"));
    }

    /** How long after a fader change it is written: the chosen delay, or the short default. */
    private long editDelayMs() { return EqPrefs.writeDelayMs(writeDelay.getProgress()); }

    /** A fader or the manual level changed: written after the chosen delay. */
    private void edited() {
        lastEditAt = SystemClock.uptimeMillis();
        changed(editDelayMs());
    }

    private void changed() { changed(EqPrefs.DEFAULT_WRITE_DELAY_MS); }

    private void changed(long delay) {
        cancelDragSubmit = false;
        revision++;
        pending = true;
        handler.removeCallbacks(submit);
        if (enabled.isChecked()) {
            state.setText("EQ changes pending…");
        }
        updateValues();
        if (!dragging) handler.postDelayed(submit, delay);
    }

    void refresh() {
        if (disposed || busy || pending) return;
        dispatch(true);
    }

    /** The last successful read, kept for a rebuilt screen (a theme change); with the write count then. */
    private static volatile RootClient.Result lastInspect;
    private static volatile long lastInspectWrites = -1;

    /**
     * Shows the last read again without asking the device, after a theme change. False when there is
     * none, or the EQ was written since: then the caller reads it.
     */
    boolean restoreLast() {
        RootClient.Result last = lastInspect;
        if (disposed || busy || pending || last == null || lastInspectWrites != WRITES.get()) return false;
        seenWrites = lastInspectWrites;
        reflect(true, last, revision, enabled.isChecked());
        reporter.report("speaker_eq_inspect", last);
        return true;
    }

    private int[] gains() {
        int[] result = new int[sliders.length];
        for (int i = 0; i < sliders.length; i++) result[i] = sliders[i].getProgress() - 12;
        return result;
    }

    private int preampHalfDb() { return manualPreamp.getProgress() - 48; }

    private void dispatch(boolean inspect) {
        if (disposed || busy || dragging) return;
        if (!inspect && !supported) {
            pending = false;
            updateControls();
            return;
        }
        if (!inspect && seenWrites != WRITES.get()) {
            // The overlay panel wrote since this page last read: never send an older curve over it.
            pending = false;
            handler.removeCallbacks(submit);
            initialRead = true;
            dispatch(true);
            return;
        }
        long wait = inspect || settleWait == null ? 0 : settleWait.getAsLong();
        if (wait > 0) {
            // Kept as the pending change and sent when the path has closed.
            pending = true;
            handler.removeCallbacks(submit);
            handler.postDelayed(submit, Math.min(wait, 6000) + 50);
            state.setText("Waiting for a speaker path to close…");
            updateControls();
            return;
        }
        pending = false;
        busy = true;
        final long requestedRevision = revision;
        final boolean requestedEnabled = enabled.isChecked();
        final EqSpec[] requested = {specs[0].copy(), specs[1].copy(), specs[2].copy()};
        // One curve for every path is the long-proven request; separate curves use the per-path one.
        final boolean together = linked();
        state.setText(inspect ? "Checking speaker EQ…" : "Updating speaker EQ…");
        updateControls();
        final long writesBefore = WRITES.get();
        if (!inspect) WRITING.incrementAndGet();
        worker.execute(() -> {
            RootClient.Result result;
            try {
                result = inspect ? root.inspectSystemEq()
                        : together ? root.setSystemEqV2(requestedEnabled, requested[0].mode(), requested[0].level(),
                                requested[0].gains)
                        : root.setSystemEqV3(requestedEnabled,
                                new String[]{requested[0].mode(), requested[1].mode(), requested[2].mode()},
                                new int[]{requested[0].level(), requested[1].level(), requested[2].level()},
                                new int[][]{requested[0].gains, requested[1].gains, requested[2].gains});
            } finally {
                if (!inspect) WRITING.decrementAndGet();
            }
            activity.runOnUiThread(() -> {
                if (disposed || activity.isFinishing() || activity.isDestroyed()) {
                    // The page is gone, the write was still made: the next page reads the device again.
                    if (!inspect) {
                        countWrite(writesBefore);
                        lastInspect = null;
                        overlayWrote();
                    }
                    return;
                }
                busy = false;
                // A write counts once it was attempted: a failed one may still have changed the DSP.
                seenWrites = inspect ? writesBefore : countWrite(writesBefore);
                if (inspect && !result.timedOut && result.exitCode == 0) {
                    lastInspect = result;
                    lastInspectWrites = writesBefore;
                } else {
                    // A write, or a read that failed: the kept answer no longer stands.
                    lastInspect = null;
                }
                try {
                    reflect(inspect, result, requestedRevision, requestedEnabled);
                } finally {
                    // Reported last, so the listener reads the state this result produced.
                    reporter.report(inspect ? "speaker_eq_inspect" : "speaker_eq_set", result);
                }
            });
        });
    }

    /** Updates the controls from one backend answer. Runs on the UI thread. */
    private void reflect(boolean inspect, RootClient.Result result, long requestedRevision, boolean requestedEnabled) {
        Map<String, String> data = MainActivity.parseStatus(result.output);
        boolean failure = result.exitCode != 0 || "0".equals(data.get("success"));
        // This marker is emitted only when the backend never acquired its
        // operation lock, before reading or changing configuration/DSP state.
        // A later wrapper error may replace the error text, so use the marker.
        boolean operationBusy = !result.timedOut && "0".equals(data.get("success"))
                && "1".equals(data.get("operation_busy"));
        if (operationBusy) {
            unappliedDraft |= !inspect || pending || requestedRevision != revision;
            if (unappliedDraft) initialRead = false;
            pending = false;
            handler.removeCallbacks(submit);
            cancelDragSubmit = dragging;
            reflecting = true;
            enabled.setChecked(observedEnabled);
            reflecting = false;
            setState(inspect
                    ? "Another audio operation is busy. State was not checked; tap Refresh EQ to try again."
                    : "Another audio operation is busy. This change did not start; your draft is kept. Tap Refresh EQ.",
                    LEVEL_ATTENTION);
            updateValues();
            updateControls();
            return;
        }
        if (data.containsKey("eq_supported")) supported = "1".equals(data.get("eq_supported"));
        if (data.containsKey("eq_enabled")) {
            observedEnabled = "1".equals(data.get("eq_enabled"))
                    || (positive(data.get("eq_pilot_active"))
                    && !"1".equals(data.get("eq_restore_required")));
        }
        // Remember that EQ is on only once the backend has confirmed it. An app
        // update keeps an EQ that was already on before this was recorded.
        if (!failure && "1".equals(data.get("eq_enabled"))
                && ((!inspect && requestedEnabled) || !preferences.contains(EqPrefs.ON_INTENT))) {
            rememberIntent(true);
        }
        if (failure) {
            // Preserve the user's draft, but never retry a failed transaction
            // automatically with a newer slider revision.
            pending = false;
            handler.removeCallbacks(submit);
        }
        if (requestedRevision == revision || failure) {
            reflecting = true;
            boolean pilot = positive(data.get("eq_pilot_active"));
            legacyPilot = pilot;
            legacyFive = "legacy5".equals(data.get("eq_layout")) && "1".equals(data.get("eq_enabled"));
            restoreRequired = data.containsKey("eq_restore_required")
                    ? "1".equals(data.get("eq_restore_required"))
                    // A read that was refused changes nothing and leaves this as it was. One that timed
                    // out is unknown, and stays on the careful side like a failed write.
                    : failure && (inspect && !result.timedOut ? restoreRequired
                            : requestedEnabled || restoreRequired || result.timedOut);
            restoreWaiting = "1".equals(data.get("eq_restore_waiting"));
            if (data.containsKey("eq_enabled")) {
                enabled.setChecked("1".equals(data.get("eq_enabled")) || (pilot && !restoreRequired));
            } else if (failure) {
                enabled.setChecked(inspect && !result.timedOut && !restoreRequired && observedEnabled);
            }
            if (initialRead && !failure && !pilot) reflectStoredSettings(data);
            if (!failure && (!inspect || draftMatches(data))) unappliedDraft = false;
            reflecting = false;
            String off = notSwitchedBackOn(data, failure, result.timedOut);
            String restart = !supported && restoreRequired ? RESTART_NOTE : "";
            if (off != null) off += restart;
            if (off != null) setState(off, LEVEL_ATTENTION);
            else setState(describe(data, failure, result.timedOut) + restart, failure ? LEVEL_ATTENTION
                    : enabled.isChecked() && supported ? LEVEL_ON : LEVEL_IDLE);
            updateValues();
        }
        updateControls();
        // A change made while the last write ran still waits out its delay.
        if (pending && !dragging) {
            handler.removeCallbacks(submit);
            handler.postDelayed(submit, Math.max(0, lastEditAt + editDelayMs() - SystemClock.uptimeMillis()));
        }
    }

    /** The three path settings the backend holds, or null if its answer is not a ten-band layout or is malformed. */
    static EqSpec[] backendSpecs(Map<String, String> data) {
        String layout = data.get("eq_layout");
        String[] suffixes;
        if ("ten".equals(layout)) suffixes = new String[]{"", "", ""};
        else if ("ten_paths".equals(layout)) suffixes = new String[]{"_primary", "_ull", "_media"};
        else return null;
        EqSpec[] found = new EqSpec[suffixes.length];
        for (int path = 0; path < suffixes.length; path++) {
            found[path] = EqSpec.decode(data.get("eq_headroom_mode" + suffixes[path]) + ";"
                    + data.get("eq_preamp_half_db" + suffixes[path]) + ";" + data.get("eq_gains" + suffixes[path]));
            if (found[path] == null) return null;
        }
        return found;
    }

    private void reflectStoredSettings(Map<String, String> data) {
        EqSpec[] stored = backendSpecs(data);
        if (stored == null) return;
        // The backend's own default is Auto. An EQ nobody has set yet starts on Curve peak here
        // instead: flat, both sound the same. Done once, so a later choice of Auto on a flat curve stays.
        if (!preferences.getBoolean(PEAK_DEFAULT_DONE, false)) {
            boolean untouched = !"1".equals(data.get("eq_enabled"));
            for (EqSpec spec : stored) untouched &= spec.isFlat() && !spec.manual && !spec.peak && spec.preamp == 0;
            if (untouched) for (EqSpec spec : stored) spec.peak = true;
            preferences.edit().putBoolean(PEAK_DEFAULT_DONE, true).apply();
        }
        for (int path = 0; path < specs.length; path++) specs[path].set(stored[path]);
        show();
        initialRead = false;
    }

    private boolean draftMatches(Map<String, String> data) {
        EqSpec[] stored = backendSpecs(data);
        if (stored == null) return false;
        for (int path = 0; path < specs.length; path++) {
            if (!specs[path].sameSound(stored[path])) return false;
        }
        return true;
    }

    private String describe(Map<String, String> data, boolean failed, boolean timeout) {
        if (timeout) return "The update timed out. Refresh EQ before trying again.";
        if (failed) return friendlyError(data.get("error"));
        if (!supported) return data.getOrDefault("error", "Speaker EQ is not available on this device or firmware.");
        if ("1".equals(data.get("eq_restore_required"))) {
            return "1".equals(data.get("eq_restore_waiting"))
                    ? "Off requested · Original filters will return when paused playback resumes."
                    : "Some EQ settings still need restoring. Tap Restore filters.";
        }
        if (positive(data.get("eq_pilot_active"))) {
            return "Earlier bass test is active. Turn EQ off to restore, or adjust a slider to replace it.";
        }
        if (unappliedDraft) {
            return ("1".equals(data.get("eq_enabled")) ? "On · Earlier settings retained. " : "Off · ")
                    + "Slider changes are not applied. Adjust a control to try again.";
        }
        if (!"1".equals(data.get("eq_enabled"))) {
            // Opened before Android reported the end of start-up: the switch-back has not run yet.
            return EqPrefs.comingBack(preferences.getBoolean(EqPrefs.ON_INTENT, false),
                    preferences.getBoolean(EqPrefs.RESTORE_ON_BOOT, true), restoreReportedThisBoot(),
                    SystemClock.elapsedRealtime()) ? COMING_BACK : "Off · No app EQ requested";
        }
        if (legacyFive) return "Previous five-band settings retained. Adjust a control to switch to ten bands.";
        String mode = data.getOrDefault("eq_status", "waiting");
        if ("waiting".equals(mode)) return "On · Waiting for supported speaker playback";
        boolean flat = specs[0].isFlat() && specs[1].isFlat() && specs[2].isFlat();
        if (flat && positive(data.get("eq_restore_pending_count"))) {
            return "Flat selected · Paused playback will restore when it resumes.";
        }
        if ("flat".equals(mode) || (flat && !positive(data.get("eq_modified_count")))) {
            return "On · Flat settings; original speaker filters";
        }
        if ("partial".equals(mode) || !"0".equals(data.getOrDefault("eq_unknown_count", "0"))) {
            return "Only some active paths accepted EQ. See Diagnostics for details.";
        }
        if (!flat && !positive(data.get("eq_modified_count"))) {
            return "On requested · Waiting for EQ to apply";
        }
        LinkedHashSet<String> names = new LinkedHashSet<>();
        for (String path : data.getOrDefault("eq_paths", "").split(",")) {
            if ("primary".equals(path)) names.add("Primary");
            else if ("ull1".equals(path) || "ull2".equals(path)) names.add("MMAP");
            else if (path.startsWith("media_")) names.add("Media");
        }
        String paths = String.join(" · ", names);
        return "On · " + (paths.isEmpty() ? "Speaker settings verified" : paths);
    }

    static boolean positive(String value) {
        try { return value != null && Integer.parseInt(value) > 0; }
        catch (NumberFormatException ignored) { return false; }
    }

    static String friendlyError(String error) {
        if (error == null || error.isEmpty() || "none".equals(error)) {
            return "EQ could not be updated. Refresh to check its state.";
        }
        switch (error) {
            case "unsupported_profile_or_libraries":
                return "Speaker EQ needs a supported device and firmware with its original audio files.";
            case "unsupported_active_speaker_route":
                return "An active speaker route is not supported by this EQ test. See Diagnostics for coverage.";
            case "parameter_read_or_route_changed":
            case "prewrite_state_changed":
            case "transition_prewrite_changed":
            case "identity_or_maps":
            case "discovery_failed":
                return "Playback changed during the check. Refresh EQ once playback is steady.";
            case "unknown_parameter_state":
                return "Current speaker processing is not recognised. See Diagnostics before retrying.";
            case "previous_transaction_failed_use_off_to_restore":
            case "pending_previous_curve_use_off_to_restore":
                return "The previous EQ change did not finish. Tap Restore filters.";
            case "journal_or_lock_unavailable":
                return "EQ state is temporarily unavailable. Refresh EQ; details are in Diagnostics.";
            case "set_or_readback_failed":
                return "The EQ update could not be confirmed. Tap Restore filters, then refresh.";
            default:
                return error.contains(" ") ? error : "EQ stopped: the current audio state needs checking. See Diagnostics.";
        }
    }

    private void updateValues() {
        int positive = 0;
        boolean flat = true;
        for (int i = 0; i < sliders.length; i++) {
            if (sliders[i] == null) continue;
            int gain = sliders[i].getProgress() - 12;
            values[i].setText(halfDb(gain, true));
            values[i].setTextColor(gain == 0 ? Ui.FAINT : Ui.ACCENT);
            sliders[i].setContentDescription(BANDS[i] + ", " + halfDb(gain, false) + " decibels");
            positive += Math.max(0, gain);
            if (gain != 0) flat = false;
        }
        if (headroom == null || manualPreamp == null) return;
        boolean manual = manualHeadroom.isChecked();
        boolean peak = peakHeadroom.isChecked();
        int preamp = preampHalfDb();
        int peakCut = peak ? EqResponse.peakCutHalfDb(gains()) : 0;
        preampValue.setText(halfDb(preamp, false) + " dB");
        manualPreamp.setContentDescription("Manual preamp, " + halfDb(preamp, false) + " decibels");
        if (legacyPilot || legacyFive) {
            headroom.setText("Controls show your next settings; the earlier EQ is retained.");
        } else if (manual) {
            headroom.setText("Manual preamp: " + halfDb(preamp, false) + " dB");
        } else if (peak) {
            headroom.setText("Curve peak preamp: " + halfDb(peakCut, false) + " dB");
        } else {
            headroom.setText("Automatic preamp: " + (flat ? "0" : "−" + String.format(Locale.US, "%.2f", positive / 2.0 + .05)) + " dB");
        }
        boolean mayClip = manual && positive + preamp > 0;
        headroomNote.setText(manual ? (mayClip
                ? "Boosts may clip. Lower the manual level if you hear distortion."
                : "0 dB adds no overall reduction. Move left to reduce the level.")
                : peak ? "Curve peak lowers the level by the curve's highest point, so it stays at 0 dB or below."
                : "Auto reduces the overall level by the sum of your boosts.");
        headroomNote.setTextColor(mayClip ? Ui.ACCENT : Ui.MUTED);
        float preampDb = legacyPilot || legacyFive ? 0 : manual ? preamp / 2f : peak ? peakCut / 2f
                : flat ? 0 : -(positive / 2f + .05f);
        shownPreampDb = preampDb;
        curve.setCurve(gains(), preampDb, enabled.isChecked(), supported && !restoreRequired);
        // Mark the preset the faders match, and say what each path carries.
        EqSpec current = shown();
        int custom = matchingCustom(current);
        int builtIn = custom >= 0 ? -1 : matchingBuiltIn(current);
        for (int i = 0; i < presets.length; i++) presets[i].setSelected(i == builtIn);
        for (int i = 0; i < customChips.size(); i++) customChips.get(i).setSelected(i == custom);
        if (linked()) {
            pathSummary.setText(scope == 0 ? "One curve for every speaker path · " + presetName(specs[0])
                    : "Editing " + SCOPE_NAMES[scope] + " only. The other paths keep their curve.");
        } else {
            StringBuilder summary = new StringBuilder();
            for (int path = 0; path < specs.length; path++) {
                if (path > 0) summary.append(" · ");
                summary.append(PATH_NAMES[path]).append(": ").append(presetName(specs[path]));
            }
            if (scope == 0) summary.append("\nA change made here sets all three paths.");
            pathSummary.setText(summary.toString());
        }
        if (editorSync != null) editorSync.run();
    }

    private static String halfDb(int units, boolean plus) {
        int absolute = Math.abs(units);
        return (units < 0 ? "−" : units > 0 && plus ? "+" : "")
                + (absolute / 2) + (absolute % 2 == 0 ? "" : ".5");
    }

    private void updateControls() {
        enabled.setEnabled(supported && !busy && !restoreRequired);
        for (SeekBar slider : sliders) if (slider != null) slider.setEnabled(supported && !restoreRequired);
        autoHeadroom.setEnabled(supported && !restoreRequired);
        peakHeadroom.setEnabled(supported && !restoreRequired);
        manualHeadroom.setEnabled(supported && !restoreRequired);
        manualPreamp.setEnabled(supported && !restoreRequired && manualHeadroom.isChecked());
        for (Button preset : presets) if (preset != null) preset.setEnabled(supported && !restoreRequired);
        for (Button chip : customChips) chip.setEnabled(supported && !restoreRequired);
        for (RadioButton choice : scopes) if (choice != null) choice.setEnabled(supported && !restoreRequired);
        savePreset.setEnabled(supported && !restoreRequired && presetHost != null);
        editPresets.setEnabled(presetHost != null && library.size() > 0);
        preampLabel.setTextColor(manualHeadroom.isChecked() ? Ui.TEXT : Ui.FAINT);
        reset.setEnabled(supported && !busy && !restoreRequired);
        restoreRow.setVisibility(needsRestore() ? VISIBLE : GONE);
        restore.setEnabled(supported && !busy);
        refresh.setEnabled(!busy && !pending);
        fullScreen.setEnabled(presetHost != null);
        sample.setEnabled(presetHost != null);
        if (editorSync != null) editorSync.run();
        if (workingSync != null) workingSync.run();
    }

    void dispose() {
        if (open.get() == this) open.clear();
        // A fader change still waiting out its "Delay EQ writes" time is sent now, so the speakers
        // get what the screen showed. Not while a speaker path is closing: that one is left out.
        if (pending && !busy && !dragging && !disposed) {
            handler.removeCallbacks(submit);
            dispatch(false);
        }
        disposed = true;
        handler.removeCallbacksAndMessages(null);
        worker.shutdown();
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
}
