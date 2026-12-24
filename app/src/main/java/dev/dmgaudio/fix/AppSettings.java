package dev.dmgaudio.fix;

import java.util.LinkedHashMap;
import java.util.Map;

/**
 * The app's own settings as they travel in a preset file: how the app looks and behaves.
 * Plain Java.
 *
 * Not in it: the Tweaks page's choices, which change the device's audio and take Apply and a
 * restart; the Speaker EQ's on/off; Spectrum bars on/off, which the device has to be asked
 * about; and anything that names the device or the person.
 *
 * Lines are "key TAB value". Nothing read from a file is trusted: an unknown key, a value out
 * of range or a key given twice is left out, and what is left out keeps its present value.
 */
final class AppSettings {
    static final String THEME = "theme", TEXT = "text", SOUNDS = "navigation_sounds", HINTS = "explain_with_y",
            FREE_NAVIGATION = "free_navigation", WRITE_DELAY = "eq_write_delay_s",
            RESTORE_ON_BOOT = "eq_restore_after_restart", OVERLAY_CONTROLLER = "eq_panel_controller",
            BARS_LEVEL = "bars_level_db", BARS_FOLLOW = "bars_follow_volume", UPDATE_NOTIFY = "update_notify",
            UPDATE_HOUR = "update_check_hour";
    /** Every key, in the order a file lists them. */
    static final String[] KEYS = {THEME, TEXT, SOUNDS, HINTS, FREE_NAVIGATION, WRITE_DELAY, RESTORE_ON_BOOT,
            OVERLAY_CONTROLLER, BARS_LEVEL, BARS_FOLLOW, UPDATE_NOTIFY, UPDATE_HOUR};
    static final int MAX_LINES = 64;
    /** EqPrefs.WRITE_DELAY_MAX_S and Spectrum.TRIM_MAX_DB, repeated so this class stays plain Java; a test keeps them equal. */
    static final int WRITE_DELAY_MAX_S = 10, BARS_LEVEL_MAX_DB = 16;

    private AppSettings() { }

    // ------------------------------------------------------------- the Tweaks page's choices
    // They change the device's audio, so they belong to one device and firmware: the app that
    // reads a file uses them only where both match the file's "From" line, and even then only
    // sets the page's controls. Nothing is applied without Apply selections.
    static final String VOLUME = "volume_curve_on", VOLUME_MODE = "volume_mode", VOLUME_CURVE = "volume_curve",
            GATE = "amplifier_idle_off", PRECISION = "precision", AYA_EQ = "aya_eq", EQ_PERIODIC = "eq_periodic",
            EXPANDER_LL = "expander_ll", EXPANDER_ULL = "expander_ull", EXPANDER_MEDIA = "expander_media",
            ULL_BASS = "ull_bass_bypass", MEDIA_GAIN = "media_gain_unity", EXACT_MUSIC = "exact_volume_music",
            EXACT_ULL = "exact_volume_ull", GAME_PATH = "game_path";
    static final String[] TWEAK_KEYS = {VOLUME, VOLUME_MODE, VOLUME_CURVE, GATE, PRECISION, AYA_EQ, EQ_PERIODIC,
            EXPANDER_LL, EXPANDER_ULL, EXPANDER_MEDIA, ULL_BASS, MEDIA_GAIN, EXACT_MUSIC, EXACT_ULL, GAME_PATH};

    /** Whether a Tweaks value is well formed. The curve is checked by the caller's own curve check. */
    static boolean validTweak(String key, String value, Library.Check curve) {
        if (key == null || value == null) return false;
        switch (key) {
            case VOLUME: case GATE: case PRECISION: case EQ_PERIODIC: case EXPANDER_LL: case EXPANDER_ULL:
            case EXPANDER_MEDIA: case ULL_BASS: case MEDIA_GAIN: case EXACT_MUSIC: case EXACT_ULL:
                return "0".equals(value) || "1".equals(value);
            case VOLUME_MODE: return "recommended".equals(value) || "custom".equals(value);
            case VOLUME_CURVE: return curve != null && value.equals(curve.canonical(value));
            case AYA_EQ: return "off".equals(value) || "aya".equals(value);
            case GAME_PATH: return "ull".equals(value) || "primary".equals(value);
            default: return false;
        }
    }

    static String encodeTweaks(Map<String, String> tweaks, Library.Check curve) {
        StringBuilder text = new StringBuilder();
        for (String key : TWEAK_KEYS) {
            String value = tweaks.get(key);
            if (validTweak(key, value, curve)) text.append(key).append('\t').append(value).append('\n');
        }
        return text.toString();
    }

    /**
     * The Tweaks choices of a file, or an empty map unless the part is whole: every line must be a
     * known key with a good value, given once. Half a set of audio choices is never used. A custom
     * volume mode needs its curve.
     */
    static Map<String, String> parseTweaks(String lines, Library.Check curve) {
        Map<String, String> found = new LinkedHashMap<>(), none = new LinkedHashMap<>();
        if (lines == null || lines.isEmpty()) return none;
        String[] each = lines.split("\r?\n", -1);
        if (each.length > MAX_LINES) return none;
        for (String line : each) {
            if (line.isEmpty()) continue;
            String[] parts = line.split("\t", -1);
            if (parts.length != 2 || !validTweak(parts[0], parts[1], curve) || found.containsKey(parts[0])) return none;
            found.put(parts[0], parts[1]);
        }
        if ("custom".equals(found.get(VOLUME_MODE)) && !found.containsKey(VOLUME_CURVE)) return none;
        Map<String, String> ordered = new LinkedHashMap<>();
        for (String key : TWEAK_KEYS) if (found.containsKey(key)) ordered.put(key, found.get(key));
        return ordered;
    }

    /**
     * Whether Tweaks choices from a file may be used here: the file must name the device and
     * firmware it was made on, and both must be this device's, letter for letter.
     */
    static boolean sameDevice(String[] origin, String model, String firmware) {
        String here = PresetFile.cleanSource(model), build = PresetFile.cleanSource(firmware);
        return origin != null && origin.length == 2 && here != null && build != null
                && here.equals(origin[0]) && build.equals(origin[1]);
    }

    /** Whether a value is one this app would store itself under that key. */
    static boolean valid(String key, String value) {
        if (key == null || value == null) return false;
        switch (key) {
            case THEME:
                for (Palette palette : Palette.ALL) if (palette.id.equals(value)) return true;
                for (Palette palette : Palette.SEASONAL) if (palette.id.equals(value)) return true;
                return false;
            case TEXT:
                for (String mode : Palette.TEXT_MODES) if (mode.equals(value)) return true;
                return false;
            case SOUNDS: case HINTS: case FREE_NAVIGATION: case RESTORE_ON_BOOT: case OVERLAY_CONTROLLER:
            case BARS_FOLLOW: case UPDATE_NOTIFY:
                return "0".equals(value) || "1".equals(value);
            case WRITE_DELAY: return whole(value, 0, WRITE_DELAY_MAX_S);
            case BARS_LEVEL: return whole(value, -BARS_LEVEL_MAX_DB, BARS_LEVEL_MAX_DB);
            case UPDATE_HOUR: return whole(value, 0, 23);
            default: return false;
        }
    }

    /** A whole number in its plainest form ("7", "-3", never "+7", "07" or "7.0") within the limits. */
    private static boolean whole(String value, int least, int most) {
        if (!value.matches("0|-?[1-9][0-9]{0,2}")) return false;
        int number = Integer.parseInt(value);
        return number >= least && number <= most;
    }

    /** The lines for a file: the valid entries in the order of {@link #KEYS}. */
    static String encode(Map<String, String> settings) {
        StringBuilder text = new StringBuilder();
        for (String key : KEYS) {
            String value = settings.get(key);
            if (valid(key, value)) text.append(key).append('\t').append(value).append('\n');
        }
        return text.toString();
    }

    /** The usable entries of a file's settings lines, in the order of {@link #KEYS}. */
    static Map<String, String> parse(String lines) {
        Map<String, String> found = new LinkedHashMap<>();
        if (lines == null) return found;
        java.util.Set<String> twice = new java.util.HashSet<>();
        String[] each = lines.split("\r?\n", -1);
        for (int index = 0; index < each.length && index < MAX_LINES; index++) {
            String[] parts = each[index].split("\t", -1);
            if (parts.length != 2 || !valid(parts[0], parts[1])) continue;
            if (found.containsKey(parts[0])) twice.add(parts[0]);
            else found.put(parts[0], parts[1]);
        }
        // A key given twice says nothing certain: neither value is used.
        for (String key : twice) found.remove(key);
        Map<String, String> ordered = new LinkedHashMap<>();
        for (String key : KEYS) if (found.containsKey(key)) ordered.put(key, found.get(key));
        return ordered;
    }
}
