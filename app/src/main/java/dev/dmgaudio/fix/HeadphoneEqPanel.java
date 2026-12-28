package dev.dmgaudio.fix;

import android.app.Activity;
import android.content.SharedPreferences;
import android.media.AudioDeviceCallback;
import android.media.AudioDeviceInfo;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.SeekBar;
import android.widget.Switch;
import android.widget.TextView;

import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * The headphone EQ over USB, a trial on the Pocket DMG 0708: the Speaker EQ's ten bands and
 * layout, preamp choices and presets, written to the filter stage the app's own calibration file
 * adds to the USB output. One curve for all USB headphones. The root backend owns the settings
 * that are in force; this page keeps what the faders show. The user's own presets are the
 * Speaker EQ's list: one list for both.
 */
final class HeadphoneEqPanel extends LinearLayout {
    /** True once the user has the headphone EQ switched on. */
    static final String ON = "usb_eq_on";
    /** The faders: ten gains in half decibels, comma separated. */
    static final String GAINS = "usb_eq_gains";
    /** Stored by the app once it has seen that the option's two files are loaded; the overlay service reads it. */
    static final String READY = "usb_eq_ready";

    /** The Headphone EQ can be used right now: its files are loaded and USB headphones are plugged in. */
    static boolean inUse(android.content.Context context) {
        return context.getSharedPreferences(EqPrefs.FILE, 0).getBoolean(READY, false) && usbConnected(context);
    }

    /** The Equalizer page that is open, so a write from the overlay panel makes it read again. */
    private static java.lang.ref.WeakReference<HeadphoneEqPanel> open = new java.lang.ref.WeakReference<>(null);

    /** Called on the main thread after the overlay panel wrote the Headphone EQ. */
    static void overlayWrote() {
        HeadphoneEqPanel page = open.get();
        if (page != null) page.refresh();
    }

    /** The whole setting, gains and preamp choice, as {@link EqSpec#encode} writes it. */
    static final String SPEC = "usb_eq_spec";

    /** The user's own presets: the Speaker EQ's list and its dialogs. */
    interface Presets {
        Library library();
        /** Asks for a name and saves the setting under it. */
        void askName(String suggestion, EqSpec spec);
        void manage();
    }
    private static final int LEVEL_IDLE = 0, LEVEL_ON = 1, LEVEL_ATTENTION = 2;

    private final Activity activity;
    private final RootClient root;
    private final SharedPreferences preferences;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final SeekBar[] sliders = new SeekBar[EqSpec.BANDS];
    private final TextView[] values = new TextView[EqSpec.BANDS];
    private final Switch enabled;
    private final android.view.View stateDot;
    private final TextView state;
    private final EqCurveView curve;
    private final Button reset;
    private final Button refresh;
    private final Button[] builtIns = new Button[SystemEqPanel.PRESET_NAMES.length];
    private final java.util.List<Button> customChips = new java.util.ArrayList<>();
    private final LinearLayout builtInRow;
    private final LinearLayout customRow;
    private final LinearLayout presetRows;
    private final Button savePreset;
    private final Button editPresets;
    private final android.widget.RadioButton autoHeadroom;
    private final android.widget.RadioButton peakHeadroom;
    private final android.widget.RadioButton manualHeadroom;
    private final SeekBar manualPreamp;
    private final TextView preampLabel;
    private final TextView preampValue;
    private final TextView headroom;
    private final TextView headroomNote;
    private Presets presets;
    private Runnable workingSync;
    private boolean supported;
    private boolean busy;
    private boolean reflecting;
    private boolean pending;
    private boolean dragging;
    private boolean disposed;
    private AudioDeviceCallback devices;
    private Runnable outputsChanged;
    private final Runnable submit = () -> dispatch(false);

    HeadphoneEqPanel(Activity activity, RootClient root) {
        super(activity);
        this.activity = activity;
        this.root = root;
        preferences = activity.getSharedPreferences(EqPrefs.FILE, 0);
        setOrientation(VERTICAL);

        LinearLayout main = Ui.card(activity);
        addView(main, new LayoutParams(-1, -2));
        main.addView(Ui.caption(activity, "USB headphones · Trial"));
        enabled = Ui.toggle(activity, "Headphone EQ");
        enabled.setTextSize(24);
        Ui.add(main, enabled, 4);
        Help.set(enabled, "Headphone EQ", "Switches the ten-band equaliser for USB headphones on or off. It works on "
                + "the sound as it plays, on games, players and videos alike, and never touches the speakers. A trial: "
                + "one curve for every pair of USB headphones.");
        LinearLayout stateRow = Ui.row(activity);
        stateDot = Ui.dot(activity, Ui.IDLE);
        LayoutParams dotParams = new LayoutParams(dp(8), dp(8));
        dotParams.setMarginStart(dp(8));
        stateRow.addView(stateDot, dotParams);
        state = Ui.label(activity, "Checking headphone EQ…", 14, Ui.MUTED);
        state.setAccessibilityLiveRegion(ACCESSIBILITY_LIVE_REGION_POLITE);
        LayoutParams stateParams = new LayoutParams(0, -2, 1);
        stateParams.setMarginStart(dp(8));
        stateRow.addView(state, stateParams);
        Ui.add(main, stateRow, 2);
        curve = new EqCurveView(activity);
        LayoutParams curveParams = new LayoutParams(-1, dp(106));
        curveParams.topMargin = dp(10);
        main.addView(curve, curveParams);

        // The two rows change places as on the Speaker EQ: the user's own presets first once there is one.
        presetRows = Ui.column(activity);
        Ui.add(main, presetRows, 12);
        builtInRow = Ui.flow(activity);
        for (int index = 0; index < builtIns.length; index++) {
            final int[] gains = SystemEqPanel.PRESETS[index];
            Button chip = Ui.chip(activity, SystemEqPanel.PRESET_NAMES[index]);
            chip.setContentDescription(SystemEqPanel.PRESET_NAMES[index] + " preset");
            chip.setOnClickListener(view -> {
                if (!supported || busy) return;
                // The preamp choice on screen is kept, as on the Speaker EQ.
                EqSpec chosen = shown();
                System.arraycopy(gains, 0, chosen.gains, 0, gains.length);
                show(chosen);
                changed();
            });
            Help.set(chip, SystemEqPanel.PRESET_NAMES[index] + " preset", "Moves the faders to a ready-made curve and "
                    + "applies it like any other change. These presets only cut, so the overall level stays the same.");
            builtIns[index] = chip;
            builtInRow.addView(chip);
        }
        customRow = Ui.flow(activity);
        savePreset = Ui.chip(activity, "+ Save");
        savePreset.setContentDescription("Save the faders as your own preset");
        savePreset.setOnClickListener(view -> {
            if (presets != null) presets.askName(suggestedPresetName(), shown());
        });
        Help.set(savePreset, "Save preset", "Keeps what the faders show, with its preamp choice, under a name of your own. "
                + "The list is the Speaker EQ's: a preset saved here is there too. Saving changes no sound.");
        customRow.addView(savePreset);
        editPresets = Ui.chip(activity, "Edit");
        editPresets.setContentDescription("Rename or delete your own presets");
        editPresets.setOnClickListener(view -> {
            if (presets != null) presets.manage();
        });
        Help.set(editPresets, "Edit presets", "Rename or delete your own presets. The built-in ones stay as they are.");
        customRow.addView(editPresets);

        EqSpec stored = stored(preferences);
        int[] saved = stored.gains;
        LinearLayout bank = Ui.row(activity);
        for (int index = 0; index < sliders.length; index++) {
            LinearLayout column = Ui.column(activity);
            column.setGravity(Gravity.CENTER_HORIZONTAL);
            values[index] = Ui.label(activity, "0", 11, Ui.ACCENT);
            values[index].setGravity(Gravity.CENTER);
            column.addView(values[index], new LayoutParams(-1, -2));
            SeekBar slider = new BandSlider(activity);
            slider.setMax(24);
            slider.setProgress(saved[index] + 12);
            sliders[index] = slider;
            column.addView(slider, new LayoutParams(-1, dp(160)));
            Help.set(slider, SystemEqPanel.BANDS[index], SystemEqPanel.bandHelp());
            TextView name = Ui.label(activity, SystemEqPanel.SHORT_BANDS[index], 11, Ui.MUTED);
            name.setGravity(Gravity.CENTER);
            column.addView(name, new LayoutParams(-1, -2));
            bank.addView(column, new LayoutParams(0, -2, 1));
            slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
                @Override public void onProgressChanged(SeekBar bar, int progress, boolean fromUser) {
                    updateValues();
                    if (fromUser && !reflecting) changed();
                }
                @Override public void onStartTrackingTouch(SeekBar bar) { dragging = true; }
                @Override public void onStopTrackingTouch(SeekBar bar) {
                    dragging = false;
                    if (pending) handler.postDelayed(submit, EqPrefs.DEFAULT_WRITE_DELAY_MS);
                }
            });
        }
        Ui.add(main, bank, 12);
        Ui.add(main, Ui.label(activity, "Drag a cap · 0.5 dB steps · applied when you let go · gamepad: A, then ↑ ↓",
                12, Ui.FAINT), 8);
        LinearLayout actions = Ui.row(activity);
        reset = Ui.button(activity, "Reset flat", Ui.BUTTON_TONAL);
        refresh = Ui.button(activity, "Refresh EQ", Ui.BUTTON_TONAL);
        actions.addView(reset, new LayoutParams(0, -2, 1));
        LayoutParams next = new LayoutParams(0, -2, 1);
        next.setMarginStart(dp(8));
        actions.addView(refresh, next);
        Ui.add(main, actions, 12);
        Ui.add(main, Ui.label(activity, "The curve is written again each time USB headphones start playing; that can "
                + "take about three seconds.", 12, Ui.FAINT), 8);

        // The preamp, as on the Speaker EQ: Auto, Curve peak or Manual.
        LinearLayout level = Ui.card(activity);
        Ui.add(this, level, 12);
        level.addView(Ui.caption(activity, "Preamp"), new LayoutParams(-1, -2));
        android.widget.RadioGroup headroomModes = Ui.segments(activity);
        autoHeadroom = Ui.segment(activity, "Auto");
        peakHeadroom = Ui.segment(activity, "Curve peak");
        manualHeadroom = Ui.segment(activity, "Manual");
        Ui.addSegment(headroomModes, autoHeadroom);
        Ui.addSegment(headroomModes, peakHeadroom);
        Ui.addSegment(headroomModes, manualHeadroom);
        Help.set(autoHeadroom, "Auto preamp", "Lowers the overall level by the sum of your boosts, so a boosted band "
                + "cannot push the headphones into distortion. A curve that only cuts costs nothing.");
        Help.set(peakHeadroom, "Curve peak preamp", "Lowers the overall level by exactly as much as the curve rises "
                + "at its highest point, so it stays at 0 dB or below and costs less level than Auto.");
        Help.set(manualHeadroom, "Manual preamp", "You choose the overall level yourself. At 0 dB a boosted band is "
                + "not held back and may distort.");
        headroomModes.check(stored.manual ? manualHeadroom.getId() : stored.peak ? peakHeadroom.getId() : autoHeadroom.getId());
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
        manualPreamp.setProgress(stored.preamp + 48);
        Ui.add(level, manualPreamp, 0);
        Help.set(manualPreamp, "Manual level", "The overall level of the equalised sound, from −24 to 0 dB, used while "
                + "Manual is chosen.");
        headroomNote = Ui.label(activity, "", 12, Ui.MUTED);
        Ui.add(level, headroomNote, 2);
        headroomModes.setOnCheckedChangeListener((group, checkedId) -> {
            if (!reflecting) changed();
            else updateValues();
        });
        manualPreamp.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            @Override public void onProgressChanged(SeekBar bar, int progress, boolean fromUser) {
                updateValues();
                if (fromUser && !reflecting && manualHeadroom.isChecked()) changed();
            }
            @Override public void onStartTrackingTouch(SeekBar bar) { dragging = true; }
            @Override public void onStopTrackingTouch(SeekBar bar) {
                dragging = false;
                if (pending) handler.postDelayed(submit, EqPrefs.DEFAULT_WRITE_DELAY_MS);
            }
        });
        reset.setOnClickListener(view -> {
            if (!supported || busy) return;
            // Every band back to 0 dB; the preamp choice is kept and a Manual level goes back to 0 dB.
            EqSpec flat = shown();
            java.util.Arrays.fill(flat.gains, 0);
            flat.preamp = 0;
            show(flat);
            changed();
        });
        refresh.setOnClickListener(view -> refresh());
        enabled.setChecked(preferences.getBoolean(ON, false));
        enabled.setOnCheckedChangeListener((view, on) -> {
            if (reflecting) return;
            preferences.edit().putBoolean(ON, on).apply();
            changed();
        });
        rebuildCustomChips();
        updateValues();
        updateControls();
        open = new java.lang.ref.WeakReference<>(this);
    }

    /** The stored setting; one saved by the first trial builds had the gains alone, with the automatic level. */
    static EqSpec stored(SharedPreferences preferences) {
        EqSpec spec = EqSpec.decode(preferences.getString(SPEC, null));
        if (spec != null) return spec;
        spec = new EqSpec();
        System.arraycopy(decode(preferences.getString(GAINS, "")), 0, spec.gains, 0, EqSpec.BANDS);
        return spec;
    }

    static void store(SharedPreferences preferences, EqSpec spec) {
        preferences.edit().putString(SPEC, spec.encode()).putString(GAINS, encode(spec.gains)).apply();
    }

    /**
     * What the backend says is in force, as a setting. It knows a level of its own choosing
     * ("manual") or the automatic one: "Curve peak" is kept when {@code local} is that choice and
     * works out to the very level the backend holds.
     */
    static EqSpec backendSpec(Map<String, String> data, EqSpec local) {
        EqSpec spec = new EqSpec();
        System.arraycopy(decode(data.get("usb_eq_gains")), 0, spec.gains, 0, EqSpec.BANDS);
        String level = data.get("usb_eq_level");
        int preamp = 0;
        if (level != null && level.matches("0|-[1-9]|-[1-3][0-9]|-4[0-8]")) preamp = Integer.parseInt(level);
        if ("manual".equals(data.get("usb_eq_mode"))) {
            if (local != null && local.peak && java.util.Arrays.equals(local.gains, spec.gains)
                    && EqResponse.peakCutHalfDb(spec.gains) == preamp) {
                spec.peak = true;
                spec.preamp = local.preamp;
            } else {
                spec.manual = true;
                spec.preamp = preamp;
            }
        } else if (local != null) {
            spec.preamp = local.preamp;
        }
        return spec;
    }

    /** The level this setting takes off, in decibels, as the curve view draws it. */
    static float preampDb(EqSpec spec) {
        if (spec.manual) return spec.preamp / 2f;
        if (spec.peak) return EqResponse.peakCutHalfDb(spec.gains) / 2f;
        return autoPreampDb(spec.gains);
    }

    void setPresets(Presets host) {
        presets = host;
        rebuildCustomChips();
        updateValues();
        updateControls();
    }

    /** The shared list was changed, here or on the Speaker EQ. */
    void presetsChanged() {
        if (disposed) return;
        rebuildCustomChips();
        updateValues();
        updateControls();
    }

    /** True while a request to the headphone EQ backend is running: the app's mark moves, as for the speakers. */
    boolean working() { return busy; }

    void setWorkingSync(Runnable sync) { workingSync = sync; }

    private Library library() { return presets == null ? null : presets.library(); }

    private void rebuildCustomChips() {
        for (Button chip : customChips) customRow.removeView(chip);
        customChips.clear();
        Library library = library();
        for (int index = 0; library != null && index < library.size(); index++) {
            final String value = library.value(index);
            Button chip = Ui.chip(activity, library.name(index));
            chip.setContentDescription(library.name(index) + ", your preset");
            chip.setOnClickListener(view -> {
                EqSpec saved = EqSpec.decode(value);
                if (!supported || busy || saved == null) return;
                show(saved);
                changed();
            });
            customRow.addView(chip);
            customChips.add(chip);
        }
        boolean ownFirst = !customChips.isEmpty();
        presetRows.removeAllViews();
        presetRows.addView(ownFirst ? customRow : builtInRow, new LayoutParams(-1, -2));
        Ui.add(presetRows, ownFirst ? builtInRow : customRow, 8);
    }

    private int matchingCustom(EqSpec spec) {
        Library library = library();
        for (int index = 0; library != null && index < library.size(); index++) {
            if (spec.sameSound(EqSpec.decode(library.value(index)))) return index;
        }
        return -1;
    }

    private String suggestedPresetName() {
        Library library = library();
        if (library == null) return "Custom";
        int match = matchingCustom(shown());
        if (match >= 0) return library.name(match);
        for (int number = 1; number <= Library.MAX_ENTRIES + 1; number++) {
            if (library.indexOf("Custom " + number) < 0) return "Custom " + number;
        }
        return "Custom";
    }

    /** Ten gains from "0,0,-4,…"; anything else is flat. */
    static int[] decode(String text) {
        int[] gains = new int[EqSpec.BANDS];
        if (text == null) return gains;
        String[] parts = text.split(",", -1);
        if (parts.length != EqSpec.BANDS) return gains;
        int[] read = new int[EqSpec.BANDS];
        for (int band = 0; band < EqSpec.BANDS; band++) {
            if (!parts[band].matches("-?[0-9]{1,2}")) return gains;
            read[band] = Integer.parseInt(parts[band]);
            if (read[band] < -12 || read[band] > 12) return gains;
        }
        return read;
    }

    static String encode(int[] gains) {
        StringBuilder text = new StringBuilder();
        for (int band = 0; band < gains.length; band++) {
            if (band > 0) text.append(',');
            text.append(gains[band]);
        }
        return text.toString();
    }

    /** The level the automatic preamp takes off for these gains, in decibels: the boosts' sum plus 0.05. */
    static float autoPreampDb(int[] gains) {
        int sum = 0;
        for (int gain : gains) if (gain > 0) sum += gain;
        return sum == 0 ? 0f : -(sum / 2f + 0.05f);
    }

    /** Whether one of these outputs is a USB headset or USB audio device. */
    static boolean usb(int[] types) {
        if (types == null) return false;
        for (int type : types) {
            if (type == AudioDeviceInfo.TYPE_USB_HEADSET || type == AudioDeviceInfo.TYPE_USB_DEVICE) return true;
        }
        return false;
    }

    /** Whether USB headphones are an output right now. */
    static boolean usbConnected(android.content.Context context) {
        AudioManager audio = (AudioManager) context.getSystemService(android.content.Context.AUDIO_SERVICE);
        if (audio == null) return false;
        AudioDeviceInfo[] outputs = audio.getDevices(AudioManager.GET_DEVICES_OUTPUTS);
        int[] types = new int[outputs.length];
        for (int index = 0; index < outputs.length; index++) types[index] = outputs[index].getType();
        return usb(types);
    }

    /** Calls back on the main thread whenever an output is plugged in or pulled. */
    void watchOutputs(Runnable changed) {
        outputsChanged = changed;
        AudioManager audio = (AudioManager) activity.getSystemService(android.content.Context.AUDIO_SERVICE);
        if (audio == null || devices != null) return;
        devices = new AudioDeviceCallback() {
            @Override public void onAudioDevicesAdded(AudioDeviceInfo[] added) { outputs(); }
            @Override public void onAudioDevicesRemoved(AudioDeviceInfo[] removed) { outputs(); }
        };
        audio.registerAudioDeviceCallback(devices, handler);
    }

    private void outputs() {
        if (disposed) return;
        if (outputsChanged != null) outputsChanged.run();
        refresh();
    }

    /** What the state line says for one answer of the backend. */
    static String describe(Map<String, String> data, boolean failed, boolean timeout, boolean on) {
        if (timeout) return "No answer in time. Tap Refresh EQ.";
        if ("1".equals(data.get("operation_busy"))) return "Another audio operation is running. Tap Refresh EQ.";
        if ("0".equals(data.get("usb_eq_supported"))) {
            String error = data.get("error");
            return error == null || error.isEmpty() ? "Not available on this device." : error + ".";
        }
        String status = data.get("usb_eq_status");
        if (status == null) status = "";
        if (!on) return failed ? "Off · could not be confirmed. Tap Refresh EQ." : "Off";
        switch (status) {
            case "on": return "On · USB headphones are playing with this curve";
            case "off": return "On · flat curve, nothing to change";
            case "idle":
            case "never_used": return "On · waits for USB headphones to play";
            case "waiting_for_stable_route": return "On · the sound is just starting, it follows in a moment";
            case "unsupported_bit_width":
                return "On · not heard: the USB output runs at 32 bit. Restart the device.";
            case "unsupported_rate":
                return "On · not heard at this sample rate (" + data.get("usb_rate") + " Hz): only 44.1 to 384 kHz.";
            case "stage_missing":
            case "unsupported_route": return "On · not heard on this USB output: it is not one the trial knows.";
            default: return failed ? "Could not be written. Tap Refresh EQ." : "On";
        }
    }

    private void setState(String text, int level) {
        state.setText(text);
        state.setTextColor(level == LEVEL_ATTENTION ? Ui.ACCENT : Ui.MUTED);
        Ui.tintDot(stateDot, level == LEVEL_ATTENTION ? Ui.WARNING : level == LEVEL_ON ? Ui.ACCENT : Ui.IDLE);
    }

    private int[] gains() {
        int[] result = new int[sliders.length];
        for (int band = 0; band < sliders.length; band++) result[band] = sliders[band].getProgress() - 12;
        return result;
    }

    /** The setting the faders and the preamp controls show. */
    private EqSpec shown() {
        EqSpec spec = new EqSpec();
        System.arraycopy(gains(), 0, spec.gains, 0, EqSpec.BANDS);
        if (manualHeadroom == null) return spec;
        spec.manual = manualHeadroom.isChecked();
        spec.peak = peakHeadroom.isChecked();
        spec.preamp = manualPreamp.getProgress() - 48;
        return spec;
    }

    private void show(EqSpec spec) {
        boolean before = reflecting;
        reflecting = true;
        for (int band = 0; band < sliders.length; band++) sliders[band].setProgress(spec.gains[band] + 12);
        (spec.manual ? manualHeadroom : spec.peak ? peakHeadroom : autoHeadroom).setChecked(true);
        manualPreamp.setProgress(spec.preamp + 48);
        reflecting = before;
        updateValues();
    }

    private static String halfDb(int units) {
        return units == 0 ? "0" : (units > 0 ? "+" : "−") + (Math.abs(units) / 2) + (Math.abs(units) % 2 == 1 ? ".5" : "");
    }

    private void updateValues() {
        int[] gains = gains();
        int positive = 0;
        boolean flat = true;
        for (int band = 0; band < values.length; band++) {
            if (values[band] == null) return;
            int gain = gains[band];
            values[band].setText(halfDb(gain));
            values[band].setTextColor(gain == 0 ? Ui.FAINT : Ui.ACCENT);
            sliders[band].setContentDescription(SystemEqPanel.BANDS[band] + ", " + halfDb(gain) + " decibels");
            positive += Math.max(0, gain);
            if (gain != 0) flat = false;
        }
        if (headroomNote == null) return;
        EqSpec spec = shown();
        preampValue.setText(halfDb(spec.preamp).replace("+", "") + " dB");
        manualPreamp.setContentDescription("Manual preamp, " + halfDb(spec.preamp) + " decibels");
        preampLabel.setTextColor(spec.manual ? Ui.TEXT : Ui.FAINT);
        if (spec.manual) headroom.setText("Manual preamp: " + halfDb(spec.preamp) + " dB");
        else if (spec.peak) headroom.setText("Curve peak preamp: " + halfDb(EqResponse.peakCutHalfDb(gains)) + " dB");
        else headroom.setText("Automatic preamp: " + (flat ? "0" : "−" + String.format(java.util.Locale.US, "%.2f", positive / 2.0 + .05)) + " dB");
        boolean mayClip = spec.manual && positive + spec.preamp > 0;
        headroomNote.setText(spec.manual ? (mayClip
                ? "Boosts may clip. Lower the manual level if you hear distortion."
                : "0 dB adds no overall reduction. Move left to reduce the level.")
                : spec.peak ? "Curve peak lowers the level by the curve's highest point, so it stays at 0 dB or below."
                : "Auto reduces the overall level by the sum of your boosts.");
        headroomNote.setTextColor(mayClip ? Ui.ACCENT : Ui.MUTED);
        curve.setCurve(gains, preampDb(spec), enabled.isChecked(), supported);
        int custom = matchingCustom(spec);
        int builtIn = -1;
        for (int index = 0; custom < 0 && index < SystemEqPanel.PRESETS.length; index++) {
            if (java.util.Arrays.equals(SystemEqPanel.PRESETS[index], gains)) builtIn = index;
        }
        for (int index = 0; index < builtIns.length; index++) builtIns[index].setSelected(index == builtIn);
        for (int index = 0; index < customChips.size(); index++) customChips.get(index).setSelected(index == custom);
    }

    private void updateControls() {
        boolean usable = supported && !busy;
        enabled.setEnabled(usable);
        reset.setEnabled(usable);
        refresh.setEnabled(!busy);
        for (SeekBar slider : sliders) if (slider != null) slider.setEnabled(supported);
        if (headroomNote != null) {
            autoHeadroom.setEnabled(usable);
            peakHeadroom.setEnabled(usable);
            manualHeadroom.setEnabled(usable);
            manualPreamp.setEnabled(supported && manualHeadroom.isChecked());
            for (Button chip : builtIns) chip.setEnabled(usable);
            for (Button chip : customChips) chip.setEnabled(usable);
            Library library = library();
            savePreset.setEnabled(presets != null);
            editPresets.setEnabled(presets != null && library != null && library.size() > 0);
        }
        updateValues();
        if (workingSync != null) workingSync.run();
    }

    private void changed() {
        store(preferences, shown());
        pending = true;
        handler.removeCallbacks(submit);
        if (enabled.isChecked()) state.setText("EQ changes pending…");
        updateValues();
        if (!dragging) handler.postDelayed(submit, EqPrefs.DEFAULT_WRITE_DELAY_MS);
    }

    void refresh() {
        if (disposed || busy || pending) return;
        dispatch(true);
    }

    private void dispatch(boolean inspect) {
        if (disposed || busy || dragging) return;
        if (!inspect && !supported) {
            pending = false;
            return;
        }
        pending = false;
        busy = true;
        final boolean on = enabled.isChecked();
        final EqSpec spec = shown();
        state.setText(inspect ? "Checking headphone EQ…" : "Updating headphone EQ…");
        updateControls();
        worker.execute(() -> {
            RootClient.Result result = inspect ? root.inspectUsbEq() : root.setUsbEq(on, spec.manual || spec.peak, spec.level(), spec.gains);
            activity.runOnUiThread(() -> {
                if (disposed || activity.isFinishing() || activity.isDestroyed()) return;
                busy = false;
                reflect(inspect, result);
                // A change made while this one was on its way goes out next.
                if (pending && !dragging) handler.post(submit);
            });
        });
    }

    private void reflect(boolean inspect, RootClient.Result result) {
        Map<String, String> data = MainActivity.parseStatus(result.output);
        boolean failed = result.exitCode != 0 || "0".equals(data.get("success"));
        supported = "1".equals(data.get("usb_eq_supported"));
        if (inspect && supported && !pending && data.containsKey("usb_eq_enabled") && !"never_used".equals(data.get("usb_eq_status"))) {
            // The root-owned settings are what is in force: the page follows them.
            reflecting = true;
            boolean on = "1".equals(data.get("usb_eq_enabled"));
            enabled.setChecked(on);
            show(backendSpec(data, shown()));
            reflecting = false;
            preferences.edit().putBoolean(ON, on).apply();
            store(preferences, shown());
        }
        boolean on = enabled.isChecked();
        String text = describe(data, failed, result.timedOut, on);
        boolean playing = "on".equals(data.get("usb_eq_status")) && on && !failed;
        boolean attention = !supported || result.timedOut || (failed && !"1".equals(data.get("operation_busy")))
                || text.contains("not heard");
        setState(text, attention ? LEVEL_ATTENTION : playing ? LEVEL_ON : LEVEL_IDLE);
        updateControls();
    }

    void dispose() {
        disposed = true;
        if (open.get() == this) open.clear();
        handler.removeCallbacksAndMessages(null);
        AudioManager audio = (AudioManager) activity.getSystemService(android.content.Context.AUDIO_SERVICE);
        if (audio != null && devices != null) audio.unregisterAudioDeviceCallback(devices);
        devices = null;
        worker.shutdown();
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
}
