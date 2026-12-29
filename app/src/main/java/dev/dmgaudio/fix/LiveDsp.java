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
 * Media pregain of −6 dB or 0 dB. On the Pocket S mini the game (Primary) stage carries both: its
 * bass cut or the flat stage that replaces it, and its −6 dB or 0 dB pregain. So a state line for
 * a ULL route, a DMG Media route or an S mini Primary route is a readback of that part of the
 * switch.
 *
 * The helper also reads, read-only, two factory modules of every recognised route and prints a
 * "factory" line: whether the downward expander of the path's MBDRC module is neutral (the
 * expander switch) and, on Media paths, the value of the Gain module (the Media gain switch,
 * unity is 8192 in Q13). Those are direct readbacks, independent of the calibration flags.
 */
final class LiveDsp {
    enum Reading { ACTIVE, FACTORY, NOT_READ }

    /** Why a path was not read. */
    enum Why { NONE, NOT_CHECKED, NO_ROOT, NO_PLAYBACK, UNSUPPORTED, FAILED, NOT_READABLE }

    static final int ULL_BASS_BYPASS = 8;
    static final int MEDIA_GAIN_UNITY = 16;
    /** The expander groups, in the order of the tweaks: Primary, ULL, Media. */
    static final int EXPANDER_PRIMARY = 0, EXPANDER_ULL = 1, EXPANDER_MEDIA = 2;
    static final int UNITY_Q13 = 8192;
    private static final String[] GROUP_NAMES = {"Primary", "ULL", "Media"};
    private static final Pattern STATE = Pattern.compile(
            "^json=\\{\"op\":\"state\",\"session\":[0-9]{1,10},\"path\":\"([a-z0-9_]{1,32})\",\"known\":1,");
    private static final Pattern GET = Pattern.compile(
            "^json=\\{\"op\":\"get\",\"session\":[0-9]{1,10},\"profile\":\"([a-z0-9_]{1,32})\",");
    private static final Pattern FACTORY = Pattern.compile(
            "^json=\\{\"op\":\"factory\",\"session\":[0-9]{1,10},\"path\":\"([a-z0-9_]{1,32})\","
                    + "\"expander\":(-1|0|1),\"gain_q13\":(-1|[0-9]{1,10})(?:,\"tuning\":(-1|0|1))?\\}$");

    final String device;
    final int flags;
    private final boolean ullRead;
    private final Why ullWhy;
    /** The Media pregain, read through the calibration flags (DMG Media, S mini game stage). */
    private final boolean pregainRead;
    /** The Gain module of the Media path: -1 not read, 0 not unity, 1 unity. */
    private final int gain;
    private final Why mediaWhy;
    /** Per expander group: -1 not read, 0 the factory expander, 1 neutral. */
    private final int[] expander;
    private final Why[] expanderWhy;

    private LiveDsp(String device, int flags, boolean ullRead, Why ullWhy, boolean pregainRead, int gain,
                    Why mediaWhy, int[] expander, Why[] expanderWhy) {
        this.device = device;
        this.flags = flags;
        this.ullRead = ullRead;
        this.ullWhy = ullRead ? Why.NONE : ullWhy;
        this.pregainRead = pregainRead;
        this.gain = gain;
        this.mediaWhy = pregainRead || gain >= 0 ? Why.NONE : mediaWhy;
        this.expander = expander.clone();
        this.expanderWhy = new Why[3];
        for (int group = 0; group < 3; group++) this.expanderWhy[group] = expander[group] >= 0 ? Why.NONE : expanderWhy[group];
    }

    static LiveDsp none() { return failed(Why.NOT_CHECKED); }

    private static LiveDsp failed(Why why) {
        return new LiveDsp("", -1, false, why, false, -1, why, new int[]{-1, -1, -1}, new Why[]{why, why, why});
    }

    private static int group(String path) {
        if ("primary".equals(path)) return EXPANDER_PRIMARY;
        if ("ull1".equals(path) || "ull2".equals(path)) return EXPANDER_ULL;
        return path.startsWith("media_") ? EXPANDER_MEDIA : -1;
    }

    /** The speaker paths whose DSP one answer of the Speaker EQ backend read, in the order it read them. */
    static Set<String> routesRead(String output) {
        Set<String> read = new java.util.LinkedHashSet<>();
        if (output == null || output.length() > 256 * 1024) return read;
        for (String line : output.split("\\r?\\n")) {
            for (Pattern pattern : new Pattern[]{STATE, GET, FACTORY}) {
                Matcher found = pattern.matcher(line);
                if (found.find()) { read.add(found.group(1)); break; }
            }
        }
        return read;
    }

    /**
     * One line of the guided Verify tweaks: whether the DSP of the path the muted sample was sent
     * to (an expander group) was read while it played.
     */
    /**
     * On the Pocket FIT Elite a helper that answers eq_supported=0 (an older build) or stopped
     * before it looked at the routes (eq_status=blocked) read nothing; say so instead of
     * suggesting headphones. Every other device keeps {@link #guidedLine(int, boolean, String)}
     * unchanged.
     */
    static String guidedLine(int group, boolean timedOut, String output, String device) {
        if ("fitelite".equals(device) && !timedOut && output != null
                && output.matches("(?s)(.*\\n)?eq_supported=0\\r?(\\n.*)?")) {
            return GROUP_NAMES[group] + ": the DSP cannot be read on this device yet.";
        }
        if ("fitelite".equals(device) && !timedOut && output != null
                && output.matches("(?s)(.*\\n)?eq_status=blocked\\r?(\\n.*)?")) {
            return GROUP_NAMES[group] + ": the DSP read could not start; verify again.";
        }
        return guidedLine(group, timedOut, output);
    }

    static String guidedLine(int group, boolean timedOut, String output) {
        String name = GROUP_NAMES[group];
        if (timedOut) return name + ": the DSP read took too long.";
        if (output != null && output.matches("(?s)(.*\\n)?operation_busy=1\\r?(\\n.*)?")) {
            return name + ": audio was busy; verify again.";
        }
        Set<String> routes = routesRead(output);
        boolean reached = false;
        for (String route : routes) reached |= group(route) == group;
        if (reached) return name + ": read from DSP.";
        if (group == EXPANDER_ULL && routes.contains("primary")) {
            return name + ": games use the Primary path on this device, so there is no ULL path to read.";
        }
        if (routes.isEmpty()) return name + ": no speaker path was found playing. Are headphones plugged in?";
        Set<String> shown = new java.util.LinkedHashSet<>();
        for (String route : routes) {
            shown.add(route.startsWith("ull") ? route.toUpperCase(java.util.Locale.ROOT)
                    : route.startsWith("media_") ? "Media" : "primary".equals(route) ? "Primary" : route);
        }
        return name + ": Android played the sample on " + String.join(" + ", shown) + " instead.";
    }

    /** Parses one answer of the Speaker EQ backend (inspect or set). */
    static LiveDsp parse(int exitCode, String output, boolean timedOut) {
        if (timedOut || output == null || output.length() > 256 * 1024) return failed(Why.FAILED);
        Map<String, String> fields = new HashMap<>();
        Set<String> known = new HashSet<>();
        Set<String> read = new HashSet<>();
        int[] expander = {-1, -1, -1};
        int gain = -1;
        boolean mediaFactoryLine = false;
        // S2 Pro Media tuning filter: -2 no such field, -1 not read, 0 factory, 1 flat.
        int tuning = -2;
        for (String line : output.split("\\r?\\n")) {
            Matcher state = STATE.matcher(line);
            if (state.find()) { known.add(state.group(1)); continue; }
            Matcher get = GET.matcher(line);
            if (get.find()) { read.add(get.group(1)); continue; }
            Matcher factory = FACTORY.matcher(line);
            if (factory.find()) {
                int group = group(factory.group(1));
                mediaFactoryLine |= group == EXPANDER_MEDIA;
                int verdict = Integer.parseInt(factory.group(2));
                // One route with the factory expander outweighs any neutral one of the same group.
                if (group >= 0 && verdict >= 0) expander[group] = expander[group] < 0 ? verdict : Math.min(expander[group], verdict);
                long value = Long.parseLong(factory.group(3));
                if (group == EXPANDER_MEDIA && factory.group(4) != null) {
                    int flat = Integer.parseInt(factory.group(4));
                    tuning = tuning < -1 ? flat : Math.min(tuning, flat);
                }
                if (group == EXPANDER_MEDIA && value >= 0) {
                    int unity = value == UNITY_Q13 ? 1 : 0;
                    gain = gain < 0 ? unity : Math.min(gain, unity);
                }
                continue;
            }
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
                || !("evo0708".equals(device) || "dmg0708".equals(device) || "dmg0303".equals(device)
                || "smini0123".equals(device) || "fitelite0409".equals(device) || "ace0728".equals(device)
                || "s2pro1126".equals(device) || "ds1226".equals(device))) {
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
        // The FIT Elite reads like the S mini: both switches are on the Primary filter stage.
        boolean smini = "smini0123".equals(device) || "fitelite0409".equals(device);
        // On the S mini the game (Primary) stage carries both switches: the ULL bass flag replaces its
        // bass cut with one flat stage, and the Media gain flag sets its pregain to 0 dB.
        // The FIT Elite has no bass cut on ULL: its ULL stage is the one the module adds, so only
        // a Primary read shows the bass switch there.
        boolean fit = "fitelite0409".equals(device);
        // The S2 Pro's bass switch is on the ULL stages and the game (Primary) stage, like the S mini's;
        // its Media level switch is a Gain block only, like the ACE's.
        boolean gameBass = smini || "s2pro1126".equals(device);
        boolean ull = !fit && (known.contains("ull1") || known.contains("ull2")) || gameBass && known.contains("primary");
        Why ullWhy = !fit && (read.contains("ull1") || read.contains("ull2")) || gameBass && read.contains("primary")
                ? Why.FAILED : Why.NO_PLAYBACK;
        // S2 Pro: the cut switch also flattens the Media tuning filter. A Media read that agrees with
        // the calibration's flag counts as a read of the switch; one that disagrees fails it.
        if ("s2pro1126".equals(device) && tuning > -2) {
            boolean agrees = tuning == ((flags & ULL_BASS_BYPASS) != 0 ? 1 : 0);
            if (agrees) ull = true;
            else { ull = false; ullWhy = Why.FAILED; }
        }
        String pregainPath = smini ? "primary" : "media_shared";
        boolean pregain = (dmg || smini) && known.contains(pregainPath);
        boolean mediaRouteRead = false;
        for (String path : read) mediaRouteRead |= path.startsWith("media_") || smini && "primary".equals(path);
        // A helper without the module read prints no factory line; the EVO then has nothing else to read.
        Why mediaWhy = !mediaRouteRead ? Why.NO_PLAYBACK
                : !mediaFactoryLine && !dmg && !smini ? Why.NOT_READABLE : Why.FAILED;
        Why[] expanderWhy = new Why[3];
        for (int group = 0; group < 3; group++) {
            boolean routed = false;
            for (String path : read) routed |= group(path) == group;
            expanderWhy[group] = routed ? Why.FAILED : Why.NO_PLAYBACK;
        }
        return new LiveDsp(device, flags, ull, ullWhy, pregain, gain, mediaWhy, expander, expanderWhy);
    }

    /**
     * A later answer without a route on a path keeps an earlier read of that path: the
     * calibration the DSP loaded at start-up does not change until the next restart, and a
     * changed calibration file changes the flags or the device, which drops the earlier read.
     * (The expander files change neither, but they too are loaded only at start-up, and the app
     * starts again with the device.)
     */
    LiveDsp merge(LiveDsp newer) {
        boolean same = flags >= 0 && newer.flags == flags && device.equals(newer.device);
        if (!same) return newer;
        boolean ull = newer.ullRead || ullRead;
        boolean pregain = newer.pregainRead || pregainRead;
        int mergedGain = newer.gain >= 0 ? newer.gain : gain;
        int[] mergedExpander = new int[3];
        Why[] mergedWhy = new Why[3];
        for (int group = 0; group < 3; group++) {
            mergedExpander[group] = newer.expander[group] >= 0 ? newer.expander[group] : expander[group];
            mergedWhy[group] = keptWhy(newer.expanderWhy[group], expanderWhy[group]);
        }
        return new LiveDsp(newer.device, newer.flags, ull, keptWhy(newer.ullWhy, ullWhy), pregain, mergedGain,
                keptWhy(newer.mediaWhy, mediaWhy), mergedExpander, mergedWhy);
    }

    /**
     * A later check that had no playback on a path says nothing new about it: the reason
     * from the check that did reach the path (or its read) stays, so a later Verify step on
     * another path cannot turn "the last check failed" into "no playback".
     */
    private static Why keptWhy(Why newer, Why older) {
        return newer == Why.NO_PLAYBACK && older != null && older != Why.NONE ? older : newer;
    }

    Reading ullBass() { return reading(ullRead, ULL_BASS_BYPASS); }

    /** Both reads must agree for Active: the Gain module, and the pregain where the device has one. */
    Reading mediaGain() {
        Reading pregain = reading(pregainRead, MEDIA_GAIN_UNITY);
        Reading block = gain < 0 ? Reading.NOT_READ : gain == 1 ? Reading.ACTIVE : Reading.FACTORY;
        if (pregain == Reading.FACTORY || block == Reading.FACTORY) return Reading.FACTORY;
        return pregain == Reading.ACTIVE || block == Reading.ACTIVE ? Reading.ACTIVE : Reading.NOT_READ;
    }

    /** True when only one part of the Media gain switch was read. */
    boolean mediaGainPartial() {
        boolean hasPregain = device.startsWith("dmg") || "smini0123".equals(device) || "fitelite0409".equals(device);
        return gain < 0 || hasPregain && !pregainRead;
    }

    Reading expander(int group) {
        return expander[group] < 0 ? Reading.NOT_READ : expander[group] == 1 ? Reading.ACTIVE : Reading.FACTORY;
    }

    Why ullWhy() { return ullWhy; }
    Why mediaWhy() { return mediaWhy; }
    Why expanderWhy(int group) { return expanderWhy[group]; }

    private Reading reading(boolean read, int bit) {
        if (!read) return Reading.NOT_READ;
        return (flags & bit) != 0 ? Reading.ACTIVE : Reading.FACTORY;
    }

    /** One line for the Diagnostics summary. */
    String summary() {
        boolean smini = "smini0123".equals(device) || "fitelite0409".equals(device);
        StringBuilder line = new StringBuilder("fitelite0409".equals(device) ? "Primary bass cut: " : "ULL bass cut: ")
                .append(describe(ullBass(), ullWhy, "fitelite0409".equals(device) ? "Primary"
                        : "s2pro1126".equals(device) ? "ULL, game or Media"
                        : smini ? "ULL or game" : "ULL", "bypass"))
                .append(" · Media gain: ").append(describe(mediaGain(), mediaWhy, smini ? "Media or game" : "Media",
                        "0 dB" + (mediaGainPartial() && mediaGain() != Reading.NOT_READ ? " (part read)" : "")));
        for (int group = 0; group < 3; group++) {
            line.append(" · ").append(GROUP_NAMES[group]).append(" expander: ")
                    .append(describe(expander(group), expanderWhy[group], GROUP_NAMES[group], "off"));
        }
        return line.toString();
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
            case NOT_READABLE: return "not readable here";
            case FAILED: return "not read, the last check failed";
            default: return "not read yet";
        }
    }
}
