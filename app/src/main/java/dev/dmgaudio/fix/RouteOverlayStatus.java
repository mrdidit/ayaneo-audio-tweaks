package dev.dmgaudio.fix;

import java.util.HashMap;
import java.util.LinkedHashSet;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** Presentation for a fresh, read-only route snapshot. It never asserts that EQ is applied. */
public final class RouteOverlayStatus {
    public enum State { SUPPORTED, UNSUPPORTED, MIXED, IDLE, BUSY, CHECKING, STALE, ERROR, UNCHECKED }

    public final State state;
    public final String title;
    public final String detail;
    /** The Speaker EQ path (0 Primary, 1 ULL, 2 Media) when every supported route is on one; else -1. */
    public final int eqPath;
    /** One bit for each Speaker EQ path with a supported route open on it (1 Primary, 2 ULL, 4 Media). */
    public final int eqPaths;
    /** The answer is about USB headphones and the Headphone EQ, not about the speakers. */
    public final boolean headphones;

    private RouteOverlayStatus(State state, String title, String detail) { this(state, title, detail, -1, 0); }

    private RouteOverlayStatus(State state, String title, String detail, int eqPath, int eqPaths) {
        this.state = state;
        this.title = title;
        this.detail = detail;
        this.eqPath = eqPath;
        this.eqPaths = eqPaths;
        this.headphones = false;
    }

    private RouteOverlayStatus(State state, String title, String detail, boolean headphones) {
        this.state = state;
        this.title = title;
        this.detail = detail;
        this.eqPath = -1;
        this.eqPaths = 0;
        this.headphones = headphones;
    }

    private RouteOverlayStatus(State state, String detail) {
        this.state = state;
        this.title = USB_TITLE;
        this.detail = detail;
        this.eqPath = -1;
        this.eqPaths = 0;
        this.headphones = true;
    }

    static final String USB_TITLE = "USB headphones";

    /**
     * The headphone backend itself says the Headphone EQ is not there (the option was switched off,
     * or its files are not the loaded ones). Never a look that was busy, timed out or got no answer:
     * those say nothing about it. The tile and the panel then show the Speaker EQ as always.
     */
    public static boolean usbRefused(String output, boolean timedOut) {
        if (timedOut || output == null || output.length() > 128 * 1024) return false;
        String supported = null;
        for (String line : output.split("\\r?\\n")) {
            if (line.equals("operation_busy=1")) return false;
            if (line.startsWith("usb_eq_supported=")) supported = line.substring("usb_eq_supported=".length());
        }
        return "0".equals(supported);
    }

    /**
     * The tile's two lines while USB headphones are plugged in, from the headphone EQ backend's
     * read-only answer: what the USB output plays at, and whether the Headphone EQ is heard.
     * Plain Java, like {@link #parse}.
     */
    public static RouteOverlayStatus usb(int exitCode, String output, boolean timedOut) {
        if (timedOut) return new RouteOverlayStatus(State.STALE, "The audio service did not answer in time");
        if (output == null || output.length() > 128 * 1024) return new RouteOverlayStatus(State.ERROR, "Could not be read");
        Map<String, String> fields = new HashMap<>();
        for (String line : output.split("\\r?\\n")) {
            int equals = line.indexOf('=');
            if (equals > 0) fields.put(line.substring(0, equals), line.substring(equals + 1));
        }
        if ("1".equals(fields.get("operation_busy"))) return new RouteOverlayStatus(State.BUSY, "Another audio check is running; trying again");
        if (rootDenied(exitCode, output, fields.get("error"))) return new RouteOverlayStatus(State.ERROR, "Grant root access to check the USB output");
        if (!"1".equals(fields.get("usb_eq_supported"))) {
            String error = fields.get("error");
            return new RouteOverlayStatus(State.UNSUPPORTED, "Headphone EQ not available"
                    + (error == null || error.isEmpty() || "none".equals(error) ? "" : ":\n" + error));
        }
        boolean on = "1".equals(fields.get("usb_eq_enabled"));
        String status = fields.get("usb_eq_status");
        if (status == null) status = "";
        String shape = "";
        try {
            int rate = Integer.parseInt(fields.getOrDefault("usb_rate", "0")), format = Integer.parseInt(fields.getOrDefault("usb_format", "0"));
            if (rate > 0) shape = frequency(rate) + " " + sampleSize(format) + "\n";
        } catch (NumberFormatException unread) {
            shape = "";
        }
        String eq = on ? "Headphone EQ on" : "Headphone EQ off";
        switch (status) {
            case "on": return new RouteOverlayStatus(on ? State.SUPPORTED : State.IDLE, shape + eq);
            case "off": return new RouteOverlayStatus(State.IDLE, shape + (on ? usbNothing(fields) ? eq + " · flat curve" : eq + " · follows in a moment" : eq));
            case "idle":
            case "never_used": return new RouteOverlayStatus(State.IDLE, "Nothing playing\n" + eq);
            case "waiting_for_stable_route": return new RouteOverlayStatus(State.CHECKING, "The sound is just starting\n" + eq);
            case "unsupported_bit_width": return new RouteOverlayStatus(State.UNSUPPORTED, shape + "Headphone EQ not heard at 32 bit: restart the device");
            case "unsupported_rate": return new RouteOverlayStatus(State.UNSUPPORTED, shape + "Headphone EQ not heard at this sample rate");
            case "stage_missing":
            case "unsupported_route": return new RouteOverlayStatus(State.UNSUPPORTED, shape + "Headphone EQ not heard on this USB output");
            default: return new RouteOverlayStatus(State.ERROR, "Could not be read");
        }
    }

    /**
     * The same answer for the panel's "i", with the path of what is playing joined to the title:
     * "USB headphones · ULL". The tile keeps the plain title (his word, 2026-12-26). The helper names
     * every stream on the USB end; more than one kind is listed in the order Primary, ULL, Media.
     */
    public static RouteOverlayStatus usbForInfo(int exitCode, String output, boolean timedOut) {
        RouteOverlayStatus plain = usb(exitCode, output, timedOut);
        String paths = timedOut ? "" : usbPaths(output);
        if (paths.isEmpty() || plain.state == State.ERROR || plain.state == State.BUSY || plain.state == State.STALE) return plain;
        return new RouteOverlayStatus(plain.state, USB_TITLE + " · " + paths, plain.detail, true);
    }

    /** "ULL", "Primary + Media", … from the helper's stream lines; empty when it names none it knows. */
    static String usbPaths(String output) {
        if (output == null || output.length() > 128 * 1024) return "";
        boolean[] seen = new boolean[PATH_NAMES.length];
        for (String line : output.split("\\r?\\n")) {
            if (!line.startsWith("usb_route_") || !line.contains("_stream=")) continue;
            String index = line.substring("usb_route_".length(), line.indexOf("_stream="));
            if (index.isEmpty() || index.length() > 2 || !index.chars().allMatch(Character::isDigit)) continue;
            switch (line.substring(line.indexOf('=') + 1)) {
                case "low_latency": seen[0] = true; break;
                case "ultra_low_latency": seen[1] = true; break;
                case "deep_buffer": case "direct_pcm": case "compressed_offload": case "spatial": seen[2] = true; break;
                default: break;
            }
        }
        StringBuilder said = new StringBuilder();
        for (int i = 0; i < seen.length; i++) if (seen[i]) said.append(said.length() == 0 ? "" : " + ").append(PATH_NAMES[i]);
        return said.toString();
    }

    /** The saved setting changes nothing: every band flat and no manual level reduction. */
    private static boolean usbNothing(Map<String, String> fields) {
        return "0,0,0,0,0,0,0,0,0,0".equals(fields.get("usb_eq_gains"))
                && (!"manual".equals(fields.get("usb_eq_mode")) || "0".equals(fields.get("usb_eq_level")));
    }

    /**
     * The path the Speaker EQ panel opens on (0 Primary, 1 ULL, 2 Media), or -1 for the one used
     * last. One supported path open: that one. Several (a paused stream keeps its path for some
     * seconds, and a game may hold ULL under a player): Media when Android says music is playing,
     * otherwise the game's path, ULL before Primary. (His yes, 2026-12-24: the panel opened on
     * "ULL" while Media played.)
     */
    static int opensOn(RouteOverlayStatus status, boolean musicActive) {
        int paths = status == null ? 0 : status.eqPaths;
        if (paths == 0) return -1;
        if ((paths & 4) != 0 && (musicActive || paths == 4)) return 2;
        return (paths & 2) != 0 ? 1 : (paths & 1) != 0 ? 0 : 2;
    }

    /** What the panel says about that choice when it was not plain, or null. */
    static String openedNote(RouteOverlayStatus status, int opened) {
        if (status == null) return COULD_NOT_READ;
        switch (status.state) {
            case IDLE: return null;
            case UNSUPPORTED: return "The route playing has no EQ; path used last shown.";
            case SUPPORTED: case MIXED:
                if (opened < 0 || Integer.bitCount(status.eqPaths) < 2) return null;
                StringBuilder open = new StringBuilder();
                for (int path = 0; path < 3; path++) {
                    if ((status.eqPaths & 1 << path) == 0) continue;
                    if (open.length() > 0) open.append(" and ");
                    open.append(PATH_NAMES[path]);
                }
                return open + " are open; " + PATH_NAMES[opened] + " shown.";
            default: return COULD_NOT_READ;
        }
    }

    /** As the panel names its paths; kept here so this class stands alone. */
    private static final String[] PATH_NAMES = {"Primary", "ULL", "Media"};
    /** Under the panel's state line while the look at opening still runs. */
    static final String CHECKING_NOTE = "Checking what is playing…";

    /** A look that says what is playing, or that nothing is: not one that found the lock taken, was out of date or failed. */
    static boolean answered(RouteOverlayStatus status) {
        return status != null && (status.state == State.SUPPORTED || status.state == State.UNSUPPORTED
                || status.state == State.MIXED || status.state == State.IDLE);
    }

    /**
     * A look worth taking again shortly: the audio lock was taken, or playback was just starting or
     * stopping. Never one that cannot heal by waiting: refused root, a fault, a look that timed out.
     */
    static boolean worthAgain(RouteOverlayStatus status) {
        return status != null && (status.state == State.BUSY || status.state == State.CHECKING);
    }

    static final String COULD_NOT_READ = "What is playing could not be read; path used last shown.";

    public static RouteOverlayStatus checking() {
        return new RouteOverlayStatus(State.CHECKING, "Checking speaker route", "Waiting for a fresh check");
    }

    public static RouteOverlayStatus ready() {
        return new RouteOverlayStatus(State.UNCHECKED, "Speaker route", "Not checked yet");
    }

    public static RouteOverlayStatus stale() {
        return new RouteOverlayStatus(State.STALE, "Route status out of date", "Checking again");
    }

    public static RouteOverlayStatus busy() {
        return new RouteOverlayStatus(State.BUSY, "Checking speaker route", "Another audio check is running; trying again");
    }

    /** Parse the native monitor protocol, with no Android, root, device or UI dependencies. */
    public static RouteOverlayStatus parse(int exitCode, String output, boolean timedOut) {
        if (timedOut) return new RouteOverlayStatus(State.STALE, "Route check timed out",
                "The audio service did not answer in time");
        if (output == null || output.length() > 128 * 1024) return unavailable();
        try {
            Map<String, String> fields = new HashMap<>();
            for (String line : output.split("\\r?\\n")) {
                int equals = line.indexOf('=');
                if (equals <= 0) continue;
                String key = line.substring(0, equals);
                if (!relevant(key)) continue;
                if (fields.put(key, line.substring(equals + 1)) != null) return unavailable();
            }
            if ("1".equals(fields.get("operation_busy"))) return busy();
            String error = fields.get("error");
            if (rootDenied(exitCode, output, error)) {
                return new RouteOverlayStatus(State.ERROR, "Root access required",
                        "Grant root access to check the speaker route");
            }
            if (exitCode != 0 || !"1".equals(fields.get("success"))) {
                return failed(fields.get("eq_status"), error);
            }
            if (!"1".equals(fields.get("eq_monitor"))
                    || !"1".equals(fields.get("eq_supported"))
                    || !"none".equals(error)) return unavailable();
            int count = number(fields, "eq_route_count", 80);
            int accepted = number(fields, "eq_active_count", 16);
            int rejected = number(fields, "eq_unknown_count", 64);
            if (count != accepted + rejected) return unavailable();
            // No hidden or extra indexed row may be omitted from the displayed result.
            for (String key : fields.keySet()) {
                if (!key.startsWith("route_")) continue;
                int end = key.indexOf('_', 6);
                if (end < 0) return unavailable();
                int index = unsigned(key.substring(6, end), 79);
                if (index >= count || !key.startsWith("route_" + index + "_")) return unavailable();
            }
            String status = fields.get("eq_status");
            if (count == 0) {
                if (!"idle".equals(status)) return unavailable();
                return new RouteOverlayStatus(State.IDLE, "No speaker playback", "Start audio to check its route");
            }
            LinkedHashSet<String> paths = new LinkedHashSet<>();
            int supportedPaths = 0;
            LinkedHashSet<String> details = new LinkedHashSet<>();
            Set<Integer> sessions = new LinkedHashSet<>();
            int actualAccepted = 0;
            for (int i = 0; i < count; i++) {
                String prefix = "route_" + i + "_";
                int session = number(fields, prefix + "session", Integer.MAX_VALUE);
                if (!sessions.add(session)) return unavailable();
                String path = fields.get(prefix + "path");
                String family = family(path);
                String label = routeLabel(path);
                if (family == null) return unavailable();
                int supported = number(fields, prefix + "supported", 1);
                int reasons = number(fields, prefix + "reason_flags", 1023);
                int sourceRate = number(fields, prefix + "source_rate", Integer.MAX_VALUE);
                int sourceChannels = number(fields, prefix + "source_channels", Integer.MAX_VALUE);
                int sourceFormat = number(fields, prefix + "source_format", Integer.MAX_VALUE);
                int sourceData = number(fields, prefix + "source_data_format", Integer.MAX_VALUE);
                int deviceRate = number(fields, prefix + "device_rate", Integer.MAX_VALUE);
                int deviceChannels = number(fields, prefix + "device_channels", Integer.MAX_VALUE);
                int deviceFormat = number(fields, prefix + "device_format", Integer.MAX_VALUE);
                int deviceData = number(fields, prefix + "device_data_format", Integer.MAX_VALUE);
                // Direct PCM and compressed offload open in the stream's own rate and channels.
                String streamType = fields.get(prefix + "stream");
                boolean ownShape = "Media".equals(family) && opensOwnShape(streamType);
                String shown = streamLabel(streamType) + stream(sourceFormat, sourceRate, sourceChannels);
                if (supported == 1) {
                    // Reject contradictory records rather than showing a green label.
                    // These mirror the native gates in tools/native/eq_discovery.h.
                    if (reasons != 0 || "unknown".equals(path)
                            || !sourceRateSupported(sourceRate, ownShape)
                            || !sourceChannelsSupported(sourceChannels, ownShape)
                            || !sourceFormatSupported(sourceFormat, sourceData)
                            || deviceRate != DEVICE_RATE || deviceChannels != 2
                            || !devicePcm(deviceFormat) || deviceData != FIXED_POINT)
                        return unavailable();
                    actualAccepted++;
                    int eqPath = eqPath(java.util.Collections.singleton(family));
                    if (eqPath >= 0) supportedPaths |= 1 << eqPath;
                    // The title already says the route is supported: describe the stream instead.
                    // The EQ stage runs after the resampler, at the speaker's 48 kHz.
                    details.add(label + ": " + kind(path) + "\n" + shown
                            + " → speaker " + frequency(deviceRate) + " " + sampleSize(deviceFormat));
                } else {
                    if (reasons == 0) return unavailable();
                    details.add(label + ": " + rejection(reasons, ownShape, sourceRate, sourceChannels,
                            sourceFormat, sourceData, deviceRate, deviceChannels, deviceFormat, deviceData)
                            + "\n" + shown);
                }
                paths.add(family);
            }
            if (actualAccepted != accepted) return unavailable();
            State state;
            String summary;
            if (rejected == 0 && "routes_supported".equals(status)) {
                state = State.SUPPORTED;
                summary = "EQ supported";
            } else if (accepted == 0 && "unsupported_active_route".equals(status)) {
                state = State.UNSUPPORTED;
                summary = "EQ unsupported";
            } else if (accepted > 0 && rejected > 0 && "mixed_routes".equals(status)) {
                state = State.MIXED;
                summary = "Some routes unsupported";
            } else return unavailable();
            return new RouteOverlayStatus(state, join(paths, " + ") + " · " + summary,
                    join(details, "\n"), state == State.SUPPORTED ? eqPath(paths) : -1, supportedPaths);
        } catch (IllegalArgumentException malformed) {
            return unavailable();
        }
    }

    /** One path index for the route families, or -1 when they are on more than one Speaker EQ path. */
    static int eqPath(Set<String> families) {
        int found = -1;
        for (String family : families) {
            int path = "Primary".equals(family) ? 0 : "ULL1".equals(family) || "ULL2".equals(family) ? 1
                    : "Media".equals(family) ? 2 : -1;
            if (path < 0 || (found >= 0 && found != path)) return -1;
            found = path;
        }
        return found;
    }

    private static boolean relevant(String key) {
        return key.startsWith("route_") || key.startsWith("eq_") || "error".equals(key)
                || "success".equals(key) || "operation_busy".equals(key);
    }

    private static final int DEVICE_RATE = 48000;
    private static final int FIXED_POINT = 1;

    /**
     * A source is resampled to the speaker rate before the EQ stage. Hi-res and mono sources
     * reach the speaker only through the two Media stream types that open in the stream's
     * own shape. These mirror the native gates in tools/native/eq_discovery.h.
     */
    private static boolean sourceRateSupported(int rate, boolean ownShape) {
        if (rate == 48000 || rate == 44100) return true;
        return ownShape && (rate == 88200 || rate == 96000 || rate == 176400 || rate == 192000);
    }

    private static boolean sourceChannelsSupported(int channels, boolean ownShape) {
        return channels == 2 || (ownShape && channels == 1);
    }

    private static boolean opensOwnShape(String stream) {
        return "direct_pcm".equals(stream) || "compressed_offload".equals(stream);
    }

    private static boolean pcm(int format) {
        return format >= 2 && format <= 5;
    }

    /** AGM codecs 6 MP3, 7 AAC, 8 FLAC, 9 ALAC, 10 APE, 11/12 WMA, 13 Vorbis. */
    private static boolean musicCodec(int format) {
        return format >= 6 && format <= 13;
    }

    private static boolean sourceFormatSupported(int format, int data) {
        if (pcm(format)) return data == 0;
        return musicCodec(format) && (data == 0 || data == 5 || data == 6);
    }

    private static boolean devicePcm(int format) {
        return pcm(format);
    }

    private static int number(Map<String, String> fields, String key, int maximum) {
        return unsigned(fields.get(key), maximum);
    }

    private static int unsigned(String value, int maximum) {
        if (value == null || value.isEmpty() || value.length() > 10) throw new IllegalArgumentException();
        long result = 0;
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if (c < '0' || c > '9') throw new IllegalArgumentException();
            result = result * 10 + c - '0';
            if (result > maximum) throw new IllegalArgumentException();
        }
        return (int) result;
    }

    private static String family(String path) {
        if ("primary".equals(path)) return "Primary";
        if ("ull1".equals(path)) return "ULL1";
        if ("ull2".equals(path)) return "ULL2";
        if ("media_shared".equals(path) || "media_deep_buffer".equals(path)
                || "media_offload".equals(path)) return "Media";
        if ("unknown".equals(path)) return "Unknown route";
        return null;
    }

    /** What normally plays on a path. App names are examples; the path is chosen by Android. */
    private static String kind(String path) {
        if ("primary".equals(path)) return "game and system audio, low latency";
        if ("ull1".equals(path) || "ull2".equals(path)) return "game audio, ultra-low latency (MMAP)";
        if ("media_offload".equals(path)) return "music, decoded by the audio DSP";
        if ("media_deep_buffer".equals(path)) return "music and video, deep buffer";
        return "music and video";
    }

    /** AGM formats: 1..5 PCM of rising sample size, 6..13 music codecs. */
    private static String formatName(int format) {
        switch (format) {
            case 1: return "8-bit PCM";
            case 2: return "16-bit PCM";
            case 3: return "24-bit PCM";
            case 4: return "24-bit PCM (packed)";
            case 5: return "32-bit PCM";
            case 6: return "MP3";
            case 7: return "AAC";
            case 8: return "FLAC";
            case 9: return "ALAC";
            case 10: return "APE";
            case 11: return "WMA";
            case 12: return "WMA Pro";
            case 13: return "Vorbis";
            default: return "format " + format;
        }
    }

    private static String sampleSize(int format) {
        switch (format) {
            case 2: return "16-bit";
            case 3: case 4: return "24-bit";
            case 5: return "32-bit";
            default: return "format " + format;
        }
    }

    private static String stream(int format, int rate, int channels) {
        return formatName(format) + " · " + (rate == 0 ? "unknown rate" : frequency(rate)) + " · "
                + (channels == 2 ? "stereo" : channels == 1 ? "mono" : channels + " channels");
    }

    /** The stream type the helper read (route_N_stream), as a short prefix; nothing when unknown. */
    static String streamLabel(String stream) {
        if (stream == null) return "";
        switch (stream) {
            case "deep_buffer": return "Deep buffer · ";
            case "direct_pcm": return "Direct PCM · ";
            case "compressed_offload": return "Compressed · ";
            case "low_latency": return "Primary · ";
            case "ultra_low_latency": return "ULL · ";
            case "spatial": return "Spatial · ";
            default: return "";
        }
    }

    private static String routeLabel(String path) {
        if ("media_shared".equals(path)) return "Media";
        if ("media_deep_buffer".equals(path)) return "Media / deep buffer";
        if ("media_offload".equals(path)) return "Media / offload";
        return family(path);
    }

    private static String rejection(int flags, boolean ownShape, int rate, int channels, int format, int data,
                                    int deviceRate, int deviceChannels, int deviceFormat, int deviceData) {
        LinkedHashSet<String> reasons = new LinkedHashSet<>();
        if ((flags & 64) != 0) reasons.add(frequency(rate) + " source; needs "
                + (ownShape ? "44.1, 48, 88.2, 96, 176.4 or 192 kHz" : "48 or 44.1 kHz"));
        if ((flags & 128) != 0) reasons.add(channels + " source channels; needs "
                + (ownShape ? "mono or stereo" : "stereo"));
        if ((flags & 256) != 0) {
            if (format == 1) reasons.add("8-bit source; needs 16/24/32-bit PCM or a music codec");
            else if (pcm(format) || musicCodec(format))
                reasons.add("Unsupported source data format " + data);
            else if (format > 13) reasons.add("Speech or unknown codec source (format " + format + ")");
            else reasons.add("Unknown source format; needs 16/24/32-bit PCM or a music codec");
        }
        if ((flags & 512) != 0) {
            int before = reasons.size();
            if (deviceRate != DEVICE_RATE) reasons.add(frequency(deviceRate) + " speaker path; needs 48 kHz");
            if (deviceChannels != 2) reasons.add(deviceChannels + " speaker channels; needs stereo");
            if (!devicePcm(deviceFormat))
                reasons.add("Speaker path format " + deviceFormat + "; needs 16/24/32-bit PCM");
            if (deviceData != FIXED_POINT) reasons.add("Unsupported speaker data format");
            if (reasons.size() == before) reasons.add("Unsupported speaker format");
        }
        if ((flags & 32) != 0) reasons.add("Unsupported playback mode");
        if ((flags & (4 | 8 | 16)) != 0) reasons.add("Unrecognized speaker configuration");
        if ((flags & 2) != 0) reasons.add("Unsupported speaker output");
        if ((flags & 1) != 0) reasons.add("Speaker route changing or unrecognized");
        return join(reasons, "; ");
    }

    private static String frequency(int rate) {
        if (rate == 0) return "Unknown-rate";
        if (rate % 1000 == 0) return (rate / 1000) + " kHz";
        if (rate % 100 == 0) return String.format(Locale.ROOT, "%.1f kHz", rate / 1000.0);
        return rate + " Hz";
    }

    static boolean rootDenied(int exitCode, String output, String error) {
        if ("root_required".equals(error) || "root_denied".equals(error)) return true;
        if (exitCode == 0) return false;
        String lower = output.toLowerCase(Locale.ROOT);
        return lower.contains("permission denied") || lower.contains("root access denied")
                || lower.contains("su: not found") || lower.contains("su: inaccessible")
                || lower.contains("cannot run program \"su\"");
    }

    private static RouteOverlayStatus failed(String status, String error) {
        if ("busy".equals(status) || "operation_busy".equals(error)) return busy();
        if ("unsupported".equals(status) || "unsupported_device_or_firmware".equals(error)) {
            return new RouteOverlayStatus(State.UNSUPPORTED, "Device / firmware unsupported",
                    "Speaker EQ support is unavailable on this build");
        }
        if ("waiting_for_stable_route".equals(status) || error != null && (error.contains("changed") || error.contains("discovery")
                || error.contains("identity_or_maps"))) {
            return new RouteOverlayStatus(State.CHECKING, "Speaker route changing", "Playback is starting or stopping");
        }
        return unavailable();
    }

    private static RouteOverlayStatus unavailable() {
        return new RouteOverlayStatus(State.ERROR, "Route check unavailable", "No valid route status received");
    }

    private static String join(Iterable<String> values, String separator) {
        StringBuilder text = new StringBuilder();
        for (String value : values) {
            if (text.length() != 0) text.append(separator);
            text.append(value);
        }
        return text.toString();
    }
}
