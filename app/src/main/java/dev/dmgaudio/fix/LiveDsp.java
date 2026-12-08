package dev.dmgaudio.fix;

import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * What the Speaker EQ helper's last read of the running DSP shows about the two factory DSP
 * switches whose result sits in a filter stage the helper reads anyway. No Android, root or UI.
 *
 * The helper reads the four filter parameters of every recognised playing speaker route and
 * prints a "state" line only when they equal a state built on the factory baseline of the
 * calibration file that is mounted (tools/native/eq_engine.h, known_state). That baseline
 * carries the ULL bass cut or its bypass (ULL filter configuration) and, on the Pocket DMG, the
 * Media pregain of −6 dB or 0 dB. So a state line for a ULL or a DMG Media route is a readback
 * of that part of the switch. Nothing else is read: not the expanders, not the Media gain
 * blocks, and on the Pocket EVO nothing of the Media switch at all.
 */
final class LiveDsp {
    enum Reading { ACTIVE, FACTORY, NOT_READ }

    /** Why a path was not read. */
    enum Why { NONE, NOT_CHECKED, NO_ROOT, NO_PLAYBACK, UNSUPPORTED, FAILED, NOT_READABLE }

    static final int ULL_BASS_BYPASS = 8;
    static final int MEDIA_GAIN_UNITY = 16;
    private static final Pattern STATE = Pattern.compile(
            "^json=\\{\"op\":\"state\",\"session\":[0-9]{1,10},\"path\":\"([a-z0-9_]{1,32})\",\"known\":1,");
    private static final Pattern GET = Pattern.compile(
            "^json=\\{\"op\":\"get\",\"session\":[0-9]{1,10},\"profile\":\"([a-z0-9_]{1,32})\",");

    final String device;
    final int flags;
    private final boolean ullRead;
    private final boolean mediaRead;
    private final Why ullWhy;
    private final Why mediaWhy;

    private LiveDsp(String device, int flags, boolean ullRead, Why ullWhy, boolean mediaRead, Why mediaWhy) {
        this.device = device;
        this.flags = flags;
        this.ullRead = ullRead;
        this.ullWhy = ullRead ? Why.NONE : ullWhy;
        this.mediaRead = mediaRead;
        this.mediaWhy = mediaRead ? Why.NONE : mediaWhy;
    }

    static LiveDsp none() { return failed(Why.NOT_CHECKED); }

    private static LiveDsp failed(Why why) { return new LiveDsp("", -1, false, why, false, why); }

    /** Parses one answer of the Speaker EQ backend (inspect or set). */
    static LiveDsp parse(int exitCode, String output, boolean timedOut) {
        if (timedOut || output == null || output.length() > 256 * 1024) return failed(Why.FAILED);
        Map<String, String> fields = new HashMap<>();
        Set<String> known = new HashSet<>();
        Set<String> read = new HashSet<>();
        for (String line : output.split("\\r?\\n")) {
            Matcher state = STATE.matcher(line);
            if (state.find()) { known.add(state.group(1)); continue; }
            Matcher get = GET.matcher(line);
            if (get.find()) { read.add(get.group(1)); continue; }
            int equals = line.indexOf('=');
            if (equals > 0 && !line.startsWith("json=")) fields.put(line.substring(0, equals), line.substring(equals + 1));
        }
        String error = fields.get("error");
        // The route check's root test, plus the root client's and the backend's own messages.
        if (RouteOverlayStatus.rootDenied(exitCode, output, error) || error != null
                && (error.contains("Magisk root is required") || error.startsWith("Root is required"))) {
            return failed(Why.NO_ROOT);
        }
        String device = fields.get("eq_device_profile");
        if (!"1".equals(fields.get("eq_supported")) || device == null
                || !("evo0708".equals(device) || "dmg0708".equals(device) || "dmg0303".equals(device))) {
            return failed("0".equals(fields.get("eq_supported")) ? Why.UNSUPPORTED : Why.FAILED);
        }
        int flags;
        try {
            String raw = fields.get("eq_factory_flags");
            if (raw == null || !raw.matches("[0-9]{1,2}")) return failed(Why.FAILED);
            flags = Integer.parseInt(raw);
        } catch (NumberFormatException malformed) {
            return failed(Why.FAILED);
        }
        // A read that tripped a memory canary or saw the libraries change proves nothing.
        if (flags > 31 || error != null && (error.startsWith("memory_canary")
                || "profile_or_libraries_changed".equals(error))) return failed(Why.FAILED);
        boolean dmg = device.startsWith("dmg");
        boolean ull = known.contains("ull1") || known.contains("ull2");
        Why ullWhy = read.contains("ull1") || read.contains("ull2") ? Why.FAILED : Why.NO_PLAYBACK;
        boolean media = dmg && known.contains("media_shared");
        Why mediaWhy = !dmg ? Why.NOT_READABLE : read.contains("media_shared") ? Why.FAILED : Why.NO_PLAYBACK;
        return new LiveDsp(device, flags, ull, ullWhy, media, mediaWhy);
    }

    /**
     * A later answer without a route on a path keeps an earlier read of that path: the
     * calibration the DSP loaded at start-up does not change until the next restart, and a
     * changed calibration file changes the flags or the device, which drops the earlier read.
     */
    LiveDsp merge(LiveDsp newer) {
        boolean same = flags >= 0 && newer.flags == flags && device.equals(newer.device);
        boolean keepUll = !newer.ullRead && ullRead && same;
        boolean keepMedia = !newer.mediaRead && mediaRead && same;
        if (!keepUll && !keepMedia) return newer;
        return new LiveDsp(newer.device, newer.flags, newer.ullRead || keepUll, newer.ullWhy,
                newer.mediaRead || keepMedia, newer.mediaWhy);
    }

    Reading ullBass() { return reading(ullRead, ULL_BASS_BYPASS); }
    Reading mediaGain() { return reading(mediaRead, MEDIA_GAIN_UNITY); }
    Why ullWhy() { return ullWhy; }
    Why mediaWhy() { return mediaWhy; }

    private Reading reading(boolean read, int bit) {
        if (!read) return Reading.NOT_READ;
        return (flags & bit) != 0 ? Reading.ACTIVE : Reading.FACTORY;
    }

    /** One line for the Diagnostics summary. */
    String summary() {
        return "ULL bass cut: " + describe(ullBass(), ullWhy, "ULL", "bypass") + " · Media gain: "
                + describe(mediaGain(), mediaWhy, "Media", "0 dB pregain");
    }

    private static String describe(Reading reading, Why why, String path, String changed) {
        switch (reading) {
            case ACTIVE: return changed + ", read from DSP";
            case FACTORY: return "factory, read from DSP";
            default: break;
        }
        switch (why) {
            case NO_ROOT: return "not read, no root access";
            case NO_PLAYBACK: return "not read, no " + path + " playback during the last check";
            case UNSUPPORTED: return "not read on this device or firmware";
            case NOT_READABLE: return "not readable here (gain blocks only)";
            case FAILED: return "not read, the last check failed";
            default: return "not read yet";
        }
    }
}
