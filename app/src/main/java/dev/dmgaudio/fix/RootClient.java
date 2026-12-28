package dev.dmgaudio.fix;

import android.content.Context;
import android.content.res.AssetManager;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.math.BigDecimal;
import java.nio.charset.StandardCharsets;
import java.nio.file.FileVisitResult;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.SimpleFileVisitor;
import java.nio.file.attribute.BasicFileAttributes;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.locks.ReentrantLock;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Runs the bundled, fixed-command backend. Call only from a worker thread. */
public final class RootClient {
    private static final long TIMEOUT_SECONDS = 120;
    private static final int MAX_OUTPUT_BYTES = 512 * 1024;
    private static final long MAX_ARCHIVE_BYTES = 256L * 1024 * 1024;
    private static final int MAX_ARCHIVE_FILES = 512;
    private static final ReentrantLock COMMAND_LOCK = new ReentrantLock();
    private final Context context;

    public RootClient(Context context) {
        this.context = context.getApplicationContext();
    }

    public static final class Result {
        public final int exitCode;
        public final String output;
        public final boolean timedOut;

        Result(int exitCode, String output, boolean timedOut) {
            this.exitCode = exitCode;
            this.output = output;
            this.timedOut = timedOut;
        }
    }

    public static final class CollectionResult {
        public final Result result;
        public final File archive;

        CollectionResult(Result result, File archive) {
            this.result = result;
            this.archive = archive;
        }
    }

    /**
     * Collects the compatibility report. {@code extras} are the app's own text files, by name;
     * they are added under app/ and to the list of hashes after the root collector has finished.
     */
    public CollectionResult collectCompatibility(java.util.Map<String, String> extras) {
        COMMAND_LOCK.lock();
        try {
            File directory = new File(context.getFilesDir(), "compatibility-" + UUID.randomUUID());
            File archive = null;
            Result result = null;
            try {
                if (!directory.mkdir()) throw new IOException("Cannot create collection directory");
                result = executeLocked("collect_compatibility.sh", shellQuote(directory.getAbsolutePath()));
                boolean success = false;
                for (String line : result.output.split("\\r?\\n")) {
                    if ("success=1".equals(line)) success = true;
                }
                if (result.exitCode != 0 || !success) return new CollectionResult(result, null);
                if (!new File(directory, "report.txt").isFile()
                        || !new File(directory, "SHA256SUMS").isFile()) {
                    throw new IOException("The compatibility report is incomplete");
                }
                addExtras(directory, extras);
                archive = File.createTempFile("dmg-audio-compatibility-", ".zip", context.getCacheDir());
                zipCompatibility(directory, archive);
                return new CollectionResult(result, archive);
            } catch (IOException error) {
                if (archive != null) archive.delete();
                String output = result == null ? "" : result.output + "\n";
                return new CollectionResult(new Result(1, output
                        + "success=0\nerror=Could not prepare the compatibility ZIP.\n"
                        + "details=" + error.toString() + "\n", false), null);
            } finally {
                removeCollectionDirectory(directory);
            }
        } finally { COMMAND_LOCK.unlock(); }
    }

    static void addExtras(File directory, java.util.Map<String, String> extras) throws IOException {
        if (extras == null || extras.isEmpty()) return;
        File folder = new File(directory, "app");
        if (!folder.mkdir()) throw new IOException("Cannot create the app folder of the report");
        StringBuilder sums = new StringBuilder();
        for (java.util.Map.Entry<String, String> extra : extras.entrySet()) {
            String name = extra.getKey();
            if (!name.matches("[a-z][a-z0-9-]{0,40}\\.txt")) throw new IOException("Unexpected report file name");
            byte[] bytes = extra.getValue().getBytes(java.nio.charset.StandardCharsets.UTF_8);
            Files.write(new File(folder, name).toPath(), bytes);
            try {
                StringBuilder digest = new StringBuilder();
                for (byte part : java.security.MessageDigest.getInstance("SHA-256").digest(bytes)) {
                    digest.append(String.format(java.util.Locale.ROOT, "%02x", part & 0xFF));
                }
                // The same form the collector's sha256sum writes.
                sums.append(digest).append("  ./app/").append(name).append('\n');
            } catch (java.security.NoSuchAlgorithmException impossible) {
                throw new IOException(impossible);
            }
        }
        Files.write(new File(directory, "SHA256SUMS").toPath(),
                sums.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8),
                java.nio.file.StandardOpenOption.APPEND);
    }

    private static void zipCompatibility(File directory, File archive) throws IOException {
        final Path base = directory.toPath();
        final long[] total = {0};
        final int[] count = {0};
        try (ZipOutputStream output = new ZipOutputStream(new FileOutputStream(archive))) {
            Files.walkFileTree(base, new SimpleFileVisitor<Path>() {
                @Override public FileVisitResult visitFile(Path path, BasicFileAttributes attributes)
                        throws IOException {
                    if (!attributes.isRegularFile() || attributes.isSymbolicLink()) {
                        throw new IOException("Unexpected entry in compatibility report");
                    }
                    if (++count[0] > MAX_ARCHIVE_FILES) throw new IOException("Too many report files");
                    String name = base.relativize(path).toString().replace(File.separatorChar, '/');
                    output.putNextEntry(new ZipEntry(name));
                    try (InputStream input = Files.newInputStream(path)) {
                        byte[] buffer = new byte[16384];
                        int length;
                        while ((length = input.read(buffer)) != -1) {
                            total[0] += length;
                            if (total[0] > MAX_ARCHIVE_BYTES) throw new IOException("Report exceeds 256 MiB");
                            output.write(buffer, 0, length);
                        }
                    }
                    output.closeEntry();
                    return FileVisitResult.CONTINUE;
                }
            });
        }
    }

    private static void removeCollectionDirectory(File directory) {
        try {
            Files.walkFileTree(directory.toPath(), new SimpleFileVisitor<Path>() {
                @Override public FileVisitResult visitFile(Path path, BasicFileAttributes attributes)
                        throws IOException {
                    Files.delete(path);
                    return FileVisitResult.CONTINUE;
                }
                @Override public FileVisitResult postVisitDirectory(Path path, IOException error)
                        throws IOException {
                    if (error != null) throw error;
                    Files.delete(path);
                    return FileVisitResult.CONTINUE;
                }
            });
        } catch (IOException ignored) {
            // Only this newly created collection directory is eligible for cleanup.
        }
    }

    public Result run(String action) {
        if (!"inspect".equals(action) && !"verify".equals(action)
                && !"restore".equals(action) && !"reboot".equals(action) && !"remove-all".equals(action)) {
            throw new IllegalArgumentException("Unsupported backend action");
        }
        return execute(action);
    }

    public Result inspectSystemEq() {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("system_eq.sh", "inspect");
        } finally { COMMAND_LOCK.unlock(); }
    }

    /**
     * Installs a downloaded update that {@link UpdateClient#download} has checked. The backend checks the
     * checksum again on its own copy. On success Android stops this app before the result arrives.
     */
    public Result installUpdate(File apk, String sha256) {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("update.sh", updateArguments(apk.getAbsolutePath(), sha256), 200);
        } finally { COMMAND_LOCK.unlock(); }
    }

    static String updateArguments(String path, String sha256) {
        if (!sha256.matches("[0-9a-f]{64}") || !path.matches("/[A-Za-z0-9_./-]+\\.apk") || path.contains("..")) {
            throw new IllegalArgumentException("Invalid update file");
        }
        return "install " + shellQuote(path) + " " + sha256;
    }

    /** FIT Elite only: allows this app's own overlay through root, where Android blocks the setting. */
    public Result grantOverlay() {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("dmgaudio.sh", "overlay-grant", 20);
        } finally { COMMAND_LOCK.unlock(); }
    }

    /** Pocket DMG: names the app's theme, so the wheel strip and picker overlay of that theme is switched on. */
    public Result wheelStripTheme(String theme) {
        if (theme == null || !theme.matches("[a-z]{1,16}")) throw new IllegalArgumentException("Invalid theme");
        COMMAND_LOCK.lock();
        try {
            return executeLocked("dmgaudio.sh", "wheel-strip-theme " + theme, 20);
        } finally { COMMAND_LOCK.unlock(); }
    }

    /** Themed volume bar (S2 Pro): "on", "off" or "status". Only this app's own service entry changes. */
    public Result volumeBar(String action) {
        if (!"on".equals(action) && !"off".equals(action) && !"status".equals(action)) {
            throw new IllegalArgumentException("Invalid volume bar action");
        }
        COMMAND_LOCK.lock();
        try {
            return executeLocked("dmgaudio.sh", "volume-bar " + action, 20);
        } finally { COMMAND_LOCK.unlock(); }
    }

    /** Spectrum bars: whether this device's profile reads them from the DSP's echo reference. */
    public Result spectrumTap() {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("dmgaudio.sh", "spectrum-tap check", 20);
        } finally { COMMAND_LOCK.unlock(); }
    }

    /**
     * Starts the echo reference helper ({@link EchoTap}) in its own root process, outside the shared
     * session, since it keeps running: its output is one line of band levels per frame. The caller
     * ends it with {@link Process#destroy}; the helper also ends when its output is no longer read.
     * {@code trim} is the user's sensitivity for the bars in dB, added to the device's own lift.
     */
    public Process startSpectrumTap(int trim) throws IOException {
        if (removed) throw new IOException("Everything was removed");
        File payload = new File(context.getFilesDir(), "payload");
        for (String name : assetsForCommand("dmgaudio.sh", "spectrum-tap run")) {
            copyAssetTree(context.getAssets(), "payload/" + name, new File(payload, name));
        }
        File script = new File(payload, "dmgaudio.sh");
        return new ProcessBuilder("su", "-mm", "-c", "sh " + shellQuote(script.getAbsolutePath()) + " spectrum-tap run "
                + Math.max(-16, Math.min(16, trim)))
                .redirectErrorStream(false).start();
    }

    /** A missed overlay update must never queue behind an audio operation. */
    public Result inspectRouteOverlay() {
        if (!COMMAND_LOCK.tryLock()) {
            return new Result(0, "eq_monitor=1\noperation_busy=1\nsuccess=0\n", false);
        }
        try {
            return executeLocked("system_eq.sh", "monitor", 10);
        } finally { COMMAND_LOCK.unlock(); }
    }

    /** The same read-only look at the speaker route, for a check the user asked for: it waits its turn. */
    public Result inspectRoute() {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("system_eq.sh", "monitor", 10);
        } finally { COMMAND_LOCK.unlock(); }
    }

    public Result setSystemEq(boolean enabled, int[] gains) {
        String arguments = systemEqArguments(enabled, gains);
        COMMAND_LOCK.lock();
        try {
            return executeLocked("system_eq.sh", arguments);
        } finally { COMMAND_LOCK.unlock(); }
    }

    static String systemEqArguments(boolean enabled, int[] gains) {
        if (gains == null || gains.length != 5) {
            throw new IllegalArgumentException("Five EQ bands are required.");
        }
        StringBuilder arguments = new StringBuilder("set ").append(enabled ? "1" : "0");
        for (int gain : gains) {
            if (gain < -6 || gain > 6) {
                throw new IllegalArgumentException("EQ bands must be between −6 and +6 dB.");
            }
            arguments.append(' ').append(gain);
        }
        return arguments.toString();
    }

    public Result setSystemEqV2(boolean enabled, String headroomMode, int preampHalfDb, int[] gainsHalfDb) {
        String arguments = systemEqArgumentsV2(enabled, headroomMode, preampHalfDb, gainsHalfDb);
        COMMAND_LOCK.lock();
        try {
            return executeLocked("system_eq.sh", arguments);
        } finally { COMMAND_LOCK.unlock(); }
    }

    static String systemEqArgumentsV2(boolean enabled, String headroomMode, int preampHalfDb, int[] gainsHalfDb) {
        if (!"auto".equals(headroomMode) && !"manual".equals(headroomMode) && !"peak".equals(headroomMode)) {
            throw new IllegalArgumentException("Preamp mode must be Auto, Manual or Curve peak.");
        }
        if (preampHalfDb < -48 || preampHalfDb > 0) {
            throw new IllegalArgumentException("Manual preamp must be between −24 and 0 dB.");
        }
        if (gainsHalfDb == null || gainsHalfDb.length != 10) {
            throw new IllegalArgumentException("Ten EQ bands are required.");
        }
        StringBuilder arguments = new StringBuilder("set-v2 ").append(enabled ? "1" : "0")
                .append(' ').append(headroomMode).append(' ').append(preampHalfDb);
        for (int gain : gainsHalfDb) {
            if (gain < -12 || gain > 12) {
                throw new IllegalArgumentException("EQ bands must be between −6 and +6 dB.");
            }
            arguments.append(' ').append(gain);
        }
        return arguments.toString();
    }

    /**
     * Separate ten-band settings for the three audio path groups, always in the
     * order Primary, ULL (both instances), Media (shared, deep buffer, offload).
     */
    public Result setSystemEqV3(boolean enabled, String[] modes, int[] preampsHalfDb, int[][] gainsHalfDb) {
        String arguments = systemEqArgumentsV3(enabled, modes, preampsHalfDb, gainsHalfDb);
        COMMAND_LOCK.lock();
        try {
            return executeLocked("system_eq.sh", arguments);
        } finally { COMMAND_LOCK.unlock(); }
    }

    static String systemEqArgumentsV3(boolean enabled, String[] modes, int[] preampsHalfDb, int[][] gainsHalfDb) {
        if (modes == null || modes.length != 3 || preampsHalfDb == null || preampsHalfDb.length != 3
                || gainsHalfDb == null || gainsHalfDb.length != 3) {
            throw new IllegalArgumentException("Settings for Primary, ULL and Media are required.");
        }
        StringBuilder arguments = new StringBuilder("set-v3 ").append(enabled ? "1" : "0");
        for (int path = 0; path < 3; path++) {
            if (!"auto".equals(modes[path]) && !"manual".equals(modes[path]) && !"peak".equals(modes[path])) {
                throw new IllegalArgumentException("Preamp mode must be Auto, Manual or Curve peak.");
            }
            if (preampsHalfDb[path] < -48 || preampsHalfDb[path] > 0) {
                throw new IllegalArgumentException("Manual preamp must be between −24 and 0 dB.");
            }
            if (gainsHalfDb[path] == null || gainsHalfDb[path].length != 10) {
                throw new IllegalArgumentException("Ten EQ bands are required.");
            }
            arguments.append(' ').append(modes[path]).append(' ').append(preampsHalfDb[path]);
            for (int gain : gainsHalfDb[path]) {
                if (gain < -12 || gain > 12) {
                    throw new IllegalArgumentException("EQ bands must be between −6 and +6 dB.");
                }
                arguments.append(' ').append(gain);
            }
        }
        return arguments.toString();
    }

    /**
     * Asks the backend to enable its own saved speaker EQ settings again after a restart.
     *
     * No gains are passed: the root-owned settings saved by the last explicit request are
     * the only source. The backend acts at most once per boot and reports
     * eq_boot_restore=applied, already_decided, nothing_saved, retry or failed.
     */
    public Result bootRestoreSystemEq(long timeoutSeconds) {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("system_eq.sh", "boot-restore", Math.max(5, Math.min(30, timeoutSeconds)));
        } finally { COMMAND_LOCK.unlock(); }
    }

    public Result apply(boolean calmerVolume, boolean disableGate, String eqMode, boolean improveQuietAudio,
                        boolean disablePrimaryExpander, boolean disableUllExpander,
                        boolean disableMediaExpander, boolean periodicEq) {
        return execute(applyArguments(calmerVolume, disableGate, eqMode, improveQuietAudio,
                disablePrimaryExpander, disableUllExpander, disableMediaExpander, periodicEq));
    }

    public Result apply(boolean calmerVolume, boolean disableGate, String eqMode, boolean improveQuietAudio,
                        boolean disablePrimaryExpander, boolean disableUllExpander,
                        boolean disableMediaExpander, boolean periodicEq,
                        String volumeMode, String customCurve) {
        return execute(applyArguments(calmerVolume, disableGate, eqMode, improveQuietAudio,
                disablePrimaryExpander, disableUllExpander, disableMediaExpander, periodicEq)
                + volumeCurveArguments(volumeMode, customCurve));
    }

    public Result apply(boolean calmerVolume, boolean disableGate, String eqMode, boolean improveQuietAudio,
                        boolean disablePrimaryExpander, boolean disableUllExpander,
                        boolean disableMediaExpander, boolean periodicEq,
                        String volumeMode, String customCurve,
                        boolean disableUllBassCut, boolean removeMediaGainReduction) {
        return execute(applyArguments(calmerVolume, disableGate, eqMode, improveQuietAudio,
                disablePrimaryExpander, disableUllExpander, disableMediaExpander, periodicEq)
                + volumeCurveArguments(volumeMode, customCurve)
                + factoryDspArguments(disableUllBassCut, removeMediaGainReduction));
    }

    public Result apply(boolean calmerVolume, boolean disableGate, String eqMode, boolean improveQuietAudio,
                        boolean disablePrimaryExpander, boolean disableUllExpander,
                        boolean disableMediaExpander, boolean periodicEq,
                        String volumeMode, String customCurve,
                        boolean disableUllBassCut, boolean removeMediaGainReduction,
                        boolean exactMusicVolume, boolean exactUllVolume) {
        return execute(applyArguments(calmerVolume, disableGate, eqMode, improveQuietAudio,
                disablePrimaryExpander, disableUllExpander, disableMediaExpander, periodicEq)
                + volumeCurveArguments(volumeMode, customCurve)
                + factoryDspArguments(disableUllBassCut, removeMediaGainReduction)
                + exactVolumeArguments(exactMusicVolume, exactUllVolume));
    }

    /** As above, plus the game audio path, "ull" or "primary"; null keeps the saved or firmware path. */
    public Result apply(boolean calmerVolume, boolean disableGate, String eqMode, boolean improveQuietAudio,
                        boolean disablePrimaryExpander, boolean disableUllExpander,
                        boolean disableMediaExpander, boolean periodicEq,
                        String volumeMode, String customCurve,
                        boolean disableUllBassCut, boolean removeMediaGainReduction,
                        boolean exactMusicVolume, boolean exactUllVolume, String gamePath) {
        return execute(applyArguments(calmerVolume, disableGate, eqMode, improveQuietAudio,
                disablePrimaryExpander, disableUllExpander, disableMediaExpander, periodicEq)
                + volumeCurveArguments(volumeMode, customCurve)
                + factoryDspArguments(disableUllBassCut, removeMediaGainReduction)
                + exactVolumeArguments(exactMusicVolume, exactUllVolume)
                + (gamePath == null ? "" : gamePathArgument(gamePath)));
    }

    /** As above, plus the headphone EQ over USB option (Pocket DMG 0708); it travels only with a game path. */
    public Result apply(boolean calmerVolume, boolean disableGate, String eqMode, boolean improveQuietAudio,
                        boolean disablePrimaryExpander, boolean disableUllExpander,
                        boolean disableMediaExpander, boolean periodicEq,
                        String volumeMode, String customCurve,
                        boolean disableUllBassCut, boolean removeMediaGainReduction,
                        boolean exactMusicVolume, boolean exactUllVolume, String gamePath, boolean usbEq) {
        return execute(applyArguments(calmerVolume, disableGate, eqMode, improveQuietAudio,
                disablePrimaryExpander, disableUllExpander, disableMediaExpander, periodicEq)
                + volumeCurveArguments(volumeMode, customCurve)
                + factoryDspArguments(disableUllBassCut, removeMediaGainReduction)
                + exactVolumeArguments(exactMusicVolume, exactUllVolume)
                + (gamePath == null ? "" : gamePathArgument(gamePath) + usbEqArgument(usbEq)));
    }

    static String usbEqArgument(boolean usbEq) { return usbEq ? " 1" : " 0"; }

    /**
     * "set 1 auto 0 0 0 -4 …": the headphone EQ's switch, its level choice ("manual" with the level
     * in half decibels, which is also how Curve peak goes out, or "auto") and its ten gains in half decibels.
     */
    static String usbEqArguments(boolean enabled, boolean manual, int levelHalfDb, int[] gainsHalfDb) {
        if (gainsHalfDb == null || gainsHalfDb.length != 10) throw new IllegalArgumentException("Ten EQ bands are required.");
        int level = manual ? levelHalfDb : 0;
        if (level < -48 || level > 0) throw new IllegalArgumentException("The preamp must be between −24 and 0 dB.");
        StringBuilder arguments = new StringBuilder("set ").append(enabled ? "1" : "0")
                .append(manual ? " manual " : " auto ").append(level);
        for (int gain : gainsHalfDb) {
            if (gain < -12 || gain > 12) throw new IllegalArgumentException("EQ bands must be between −6 and +6 dB.");
            arguments.append(' ').append(gain);
        }
        return arguments.toString();
    }

    public Result inspectUsbEq() {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("usb_system_eq.sh", "inspect");
        } finally { COMMAND_LOCK.unlock(); }
    }

    /** The same read-only look for the route tile: it never waits behind another command of this app. */
    public Result inspectUsbEqOverlay() {
        if (!COMMAND_LOCK.tryLock()) {
            return new Result(0, "usb_eq=1\noperation_busy=1\nsuccess=0\n", false);
        }
        try {
            return executeLocked("usb_system_eq.sh", "inspect", 10);
        } finally { COMMAND_LOCK.unlock(); }
    }

    public Result setUsbEq(boolean enabled, boolean manual, int levelHalfDb, int[] gainsHalfDb) {
        String arguments = usbEqArguments(enabled, manual, levelHalfDb, gainsHalfDb);
        COMMAND_LOCK.lock();
        try {
            return executeLocked("usb_system_eq.sh", arguments);
        } finally { COMMAND_LOCK.unlock(); }
    }

    /** Switches a headphone EQ that was left on back on after a restart, from the root-owned settings. */
    public Result bootRestoreUsbEq() {
        COMMAND_LOCK.lock();
        try {
            return executeLocked("usb_system_eq.sh", "boot-restore", 30);
        } finally { COMMAND_LOCK.unlock(); }
    }

    static String gamePathArgument(String gamePath) {
        if (!"ull".equals(gamePath) && !"primary".equals(gamePath)) {
            throw new IllegalArgumentException("Game audio path must be ull or primary.");
        }
        return " " + gamePath;
    }

    /** Exact volume: direct PCM and compressed offload (music), and ULL/MMAP. Off sends "0 0". */
    static String exactVolumeArguments(boolean music, boolean ull) {
        return " " + (music ? "1" : "0") + " " + (ull ? "1" : "0");
    }

    static String factoryDspArguments(boolean disableUllBassCut, boolean removeMediaGainReduction) {
        return " " + (disableUllBassCut ? "1" : "0") + " " + (removeMediaGainReduction ? "1" : "0");
    }

    private static String applyArguments(boolean calmerVolume, boolean disableGate, String eqMode,
                                         boolean improveQuietAudio, boolean disablePrimaryExpander,
                                         boolean disableUllExpander, boolean disableMediaExpander,
                                         boolean periodicEq) {
        if (!"off".equals(eqMode) && !"aya".equals(eqMode)) {
            throw new IllegalArgumentException("Unsupported EQ mode");
        }
        return "apply " + (calmerVolume ? "1" : "0") + " "
                + (disableGate ? "1" : "0") + " " + eqMode + " " + (improveQuietAudio ? "1" : "0")
                + " 0 " + (disablePrimaryExpander ? "1" : "0")
                + " " + (disableUllExpander ? "1" : "0") + " " + (disableMediaExpander ? "1" : "0")
                + " " + (periodicEq ? "1" : "0");
    }

    static String volumeCurveArguments(String mode, String curve) {
        if (!"recommended".equals(mode) && !"custom".equals(mode)) {
            throw new IllegalArgumentException("Unsupported volume curve mode");
        }
        if (curve == null) throw new IllegalArgumentException("Missing custom volume curve");
        String normalized = curve.isEmpty() && "recommended".equals(mode)
                ? "" : validateVolumeCurve(curve);
        return " " + shellQuote(mode) + " " + shellQuote(normalized);
    }

    static String validateVolumeCurve(String curve) {
        if (curve == null || curve.length() > 160) {
            throw new IllegalArgumentException("Enter all 15 volume levels.");
        }
        String[] levels = curve.split(",", -1);
        if (levels.length != 15) throw new IllegalArgumentException("Enter all 15 volume levels.");
        BigDecimal previous = null;
        StringBuilder normalized = new StringBuilder();
        for (int index = 0; index < levels.length; index++) {
            String level = levels[index].trim();
            if (!level.matches("-?[0-9]{1,2}(\\.[0-9]{1,2})?")) {
                throw new IllegalArgumentException("Step " + (index + 1) + ": use a number with up to two decimal places.");
            }
            BigDecimal value = new BigDecimal(level);
            if (value.compareTo(BigDecimal.valueOf(-96)) < 0 || value.compareTo(BigDecimal.ZERO) > 0) {
                throw new IllegalArgumentException("Step " + (index + 1) + ": enter a value from −96 to 0 dB.");
            }
            if (previous != null && value.compareTo(previous) <= 0) {
                throw new IllegalArgumentException("Step " + (index + 1) + " must be louder than step " + index + ".");
            }
            if (index > 0) normalized.append(',');
            normalized.append(value.stripTrailingZeros().toPlainString());
            previous = value;
        }
        return normalized.toString();
    }

    private Result execute(String arguments) {
        // An Activity can be recreated while its previous worker is still finishing.
        COMMAND_LOCK.lock();
        try {
            return executeLocked(arguments);
        } finally { COMMAND_LOCK.unlock(); }
    }

    private Result executeLocked(String arguments) {
        return executeLocked("dmgaudio.sh", arguments);
    }

    static String[] assetsForCommand(String scriptName, String arguments) {
        if ("system_eq.sh".equals(scriptName)) {
            if ("monitor".equals(arguments)) {
                return new String[]{"system_eq.sh", "dmgaudio.sh", "system-eq-native",
                        "factory_dsp_profiles.sh", "SHA256SUMS"};
            }
            return new String[]{"system_eq.sh", "dmgaudio.sh", "system-eq-native",
                    "factory_dsp_profiles.sh", "SHA256SUMS", "config/audio_policy_volumes.original.xml"};
        }
        if ("usb_system_eq.sh".equals(scriptName)) {
            return new String[]{"usb_system_eq.sh", "dmgaudio.sh", "usb-eq-native", "factory_dsp_profiles.sh",
                    "SHA256SUMS"};
        }
        if ("update.sh".equals(scriptName)) return new String[]{"update.sh"};
        if ("dmgaudio.sh".equals(scriptName)) {
            if ("verify".equals(arguments)) {
                return new String[]{"dmgaudio.sh", "factory_dsp_profiles.sh",
                        "config/audio_policy_volumes.original.xml", "probe.dex", "module/post-fs-data.sh",
                        "module/service.sh"};
            }
            if ("overlay-grant".equals(arguments) || arguments.startsWith("spectrum-tap ")
                    || arguments.startsWith("volume-bar ") || arguments.startsWith("wheel-strip-theme ")) {
                return new String[]{"dmgaudio.sh", "factory_dsp_profiles.sh"};
            }
            if ("inspect".equals(arguments) || "restore".equals(arguments) || "reboot".equals(arguments)
                    || "remove-all".equals(arguments)) {
                // Restore uses the protected EQ runtime already on the device, when present.
                if ("inspect".equals(arguments)) {
                    // The checksum list tells a check whether the DMG's strip pictures in the module are this build's.
                    return new String[]{"dmgaudio.sh", "factory_dsp_profiles.sh",
                            "config/audio_policy_volumes.original.xml", "module/post-fs-data.sh", "module/service.sh",
                            "SHA256SUMS"};
                }
                return new String[]{"dmgaudio.sh", "factory_dsp_profiles.sh",
                        "config/audio_policy_volumes.original.xml", "module/post-fs-data.sh", "module/service.sh"};
            }
        }
        // Applying and compatibility collection retain their complete payload.
        return null;
    }

    private Result executeLocked(String scriptName, String arguments) {
        return executeLocked(scriptName, arguments, TIMEOUT_SECONDS);
    }

    /**
     * Set once Remove everything has deleted the app's root folders: any later command (the
     * Equalizer page's refresh, a check) would create the state folder and the EQ helper again.
     * The app clears its own data and closes next, which ends the process.
     */
    private static volatile boolean removed;

    static boolean removedEverything() { return removed; }

    /** Speaker EQ writes under way in this process; the route tile waits for them instead of counting a miss. */
    private static final java.util.concurrent.atomic.AtomicInteger WRITING = new java.util.concurrent.atomic.AtomicInteger();

    static boolean writing() { return WRITING.get() > 0; }

    private Result executeLocked(String scriptName, String arguments, long timeoutSeconds) {
        if (!"system_eq.sh".equals(scriptName) || !arguments.startsWith("set")) {
            return executeUnmarked(scriptName, arguments, timeoutSeconds);
        }
        WRITING.incrementAndGet();
        try {
            return executeUnmarked(scriptName, arguments, timeoutSeconds);
        } finally { WRITING.decrementAndGet(); }
    }

    private Result executeUnmarked(String scriptName, String arguments, long timeoutSeconds) {
        if (removed) return new Result(1, "error=Everything was removed. Close the app.\nsuccess=0\n", false);
        try {
            File payload = new File(context.getFilesDir(), "payload");
            String[] assets = assetsForCommand(scriptName, arguments);
            if (assets != null) {
                // Checks and slider updates never unpack the calibration overlays.
                for (String name : assets) {
                    copyAssetTree(context.getAssets(), "payload/" + name, new File(payload, name));
                }
            } else {
                copyAssetTree(context.getAssets(), "payload", payload);
            }
            if ("system_eq.sh".equals(scriptName) && "monitor".equals(arguments)
                    && !new File(payload, "system-eq-native").setExecutable(true, true)) {
                throw new IOException("Cannot prepare route monitor");
            }
            File script = new File(payload, scriptName);
            if (!script.isFile()) {
                return new Result(127, "error=The bundled audio backend is missing.\n", false);
            }
            String command = "sh " + shellQuote(script.getAbsolutePath()) + " " + arguments;
            if (command.indexOf('\n') >= 0 || command.indexOf('\r') >= 0) {
                return new Result(127, "error=Invalid backend arguments.\n", false);
            }
            Result result = runInSession(command, timeoutSeconds);
            // Set before the command lock is released, so no queued command runs after the removal.
            if ("remove-all".equals(arguments) && result.exitCode == 0
                    && java.util.Arrays.asList(result.output.split("\\r?\\n")).contains("removed=1")) {
                removed = true;
                return result;
            }
            hideRootNoticeLocked();
            return result;
        } catch (IOException error) {
            closeSessionLocked();
            return new Result(127, "error=Could not start the root backend. Magisk root is required.\n"
                    + "details=" + error.toString() + "\n", false);
        } catch (InterruptedException error) {
            // The command may still be running: never reuse a shell in an unknown state.
            closeSessionLocked();
            Thread.currentThread().interrupt();
            return new Result(130, "error=The operation was interrupted. Refresh before retrying.\n", false);
        }
    }

    // One root shell serves every command of this app process. Magisk then asks
    // for, and announces, root once per session instead of once per action.
    private static Process session; // Guarded by COMMAND_LOCK.

    private static boolean rootNoticeChecked; // Guarded by COMMAND_LOCK.

    /**
     * Magisk shows "granted Superuser rights" each time this app opens a root shell.
     * Once root has been granted, switch that notice off for this app only, one time.
     * Magisk still logs every grant, and its Superuser page can switch the notice back on.
     */
    private void hideRootNoticeLocked() {
        if (rootNoticeChecked || session == null || !session.isAlive()) return;
        rootNoticeChecked = true;
        android.content.SharedPreferences preferences =
                context.getSharedPreferences("root_session", Context.MODE_PRIVATE);
        if (preferences.getBoolean("magisk_notice_hidden", false)) return;
        try {
            Result done = runInSession("magisk --sqlite 'UPDATE policies SET notification=0 WHERE uid="
                    + android.os.Process.myUid() + "' >/dev/null 2>&1", 10);
            if (done.exitCode == 0 && !done.timedOut) {
                preferences.edit().putBoolean("magisk_notice_hidden", true).apply();
            }
        } catch (IOException unavailable) {
            closeSessionLocked();
        } catch (InterruptedException interrupted) {
            closeSessionLocked();
            Thread.currentThread().interrupt();
        }
    }

    /** Ends the root shell, if one is open and idle. The next command opens a new one. */
    public static void closeSession() {
        if (!COMMAND_LOCK.tryLock()) return; // A running command keeps its shell.
        try {
            closeSessionLocked();
        } finally { COMMAND_LOCK.unlock(); }
    }

    private static void closeSessionLocked() {
        Process process = session;
        session = null;
        if (process == null) return;
        process.destroy();
        try { process.getOutputStream().close(); } catch (IOException ignored) { }
        try { process.getInputStream().close(); } catch (IOException ignored) { }
        try { process.getErrorStream().close(); } catch (IOException ignored) { }
    }

    private static Result runInSession(String command, long timeoutSeconds)
            throws IOException, InterruptedException {
        // The command runs in a subshell, so nothing it does can end or alter the
        // shared shell, and it reads nothing from that shell's input. Its exit status
        // is reported on a line of its own that no backend output can imitate.
        String marker = "__audio_tweaks_" + UUID.randomUUID().toString().replace("-", "") + "__";
        byte[] request = ("( " + command + " ) </dev/null; audio_tweaks_status=$?; echo; echo " + marker
                + "$audio_tweaks_status\n").getBytes(StandardCharsets.UTF_8);
        boolean reused = session != null && session.isAlive();
        if (!reused) openSession();
        try {
            session.getOutputStream().write(request);
            session.getOutputStream().flush();
        } catch (IOException closed) {
            if (reused) {
                // The old shell had ended, so nothing ran. Start again once.
                openSession();
                try {
                    session.getOutputStream().write(request);
                    session.getOutputStream().flush();
                } catch (IOException refused) {
                    // Root was refused; the reason is read below.
                }
            }
        }
        Process process = session;
        SessionCapture capture = new SessionCapture(process.getInputStream(), marker);
        Thread reader = new Thread(capture, "audio-root-output");
        reader.setDaemon(true);
        reader.start();
        if (!capture.finished.await(timeoutSeconds, TimeUnit.SECONDS)) {
            closeSessionLocked();
            reader.join(1000);
            return new Result(124, capture.text()
                    + "\nerror=The operation timed out. Refresh to check its state before retrying.\n", true);
        }
        if (capture.status != null) return new Result(capture.status, capture.text(), false);
        // The shell ended without reporting: root was refused, or the shell was killed.
        int code = process.waitFor(2, TimeUnit.SECONDS) ? process.exitValue() : 1;
        closeSessionLocked();
        return new Result(code == 0 ? 1 : code, capture.text(), false);
    }

    private static void openSession() throws IOException {
        closeSessionLocked();
        // Magisk mount-master sees the same vendor mounts as the audio service.
        session = new ProcessBuilder("su", "-mm").redirectErrorStream(true).start();
    }

    private static String shellQuote(String value) {
        return "'" + value.replace("'", "'\\''") + "'";
    }

    private static void copyAssetTree(AssetManager assets, String assetPath, File destination)
            throws IOException {
        String[] children = assets.list(assetPath);
        if (children != null && children.length > 0) {
            if (!destination.isDirectory() && !destination.mkdirs()) {
                throw new IOException("Cannot create private payload directory");
            }
            for (String child : children) {
                copyAssetTree(assets, assetPath + "/" + child, new File(destination, child));
            }
            return;
        }
        File parent = destination.getParentFile();
        if (parent != null && !parent.isDirectory() && !parent.mkdirs()) {
            throw new IOException("Cannot create private payload directory");
        }
        // Atomic replacement also protects a surviving root shell after app process death.
        File temporary = File.createTempFile("payload-", ".tmp", parent);
        try {
            try (InputStream input = assets.open(assetPath);
                 FileOutputStream output = new FileOutputStream(temporary)) {
                byte[] buffer = new byte[16384];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    output.write(buffer, 0, count);
                }
            }
            if (!temporary.renameTo(destination)) throw new IOException("Cannot publish private payload file");
        } finally {
            if (temporary.exists()) temporary.delete();
        }
    }

    /** Collects one command's output from the shared shell, up to its status line. */
    private static final class SessionCapture implements Runnable {
        final java.util.concurrent.CountDownLatch finished = new java.util.concurrent.CountDownLatch(1);
        volatile Integer status;
        private final InputStream input;
        private final byte[] marker;
        private final ByteArrayOutputStream output = new ByteArrayOutputStream();
        private final ByteArrayOutputStream line = new ByteArrayOutputStream();
        private boolean passing; // Inside a line too long to be the status line.
        private boolean truncated;

        SessionCapture(InputStream input, String marker) {
            this.input = input;
            this.marker = marker.getBytes(StandardCharsets.UTF_8);
        }

        @Override public void run() {
            byte[] buffer = new byte[4096];
            try {
                int count;
                while ((count = input.read(buffer)) != -1) {
                    for (int index = 0; index < count; index++) {
                        if (accept(buffer[index])) return;
                    }
                }
                keep(line.toByteArray());
            } catch (IOException ignored) {
                // Closing the shell after a timeout ends the read.
            } finally {
                finished.countDown();
            }
        }

        /** True once the status line has been read. */
        private boolean accept(byte value) {
            if (value != '\n') {
                if (passing) {
                    keep(new byte[]{value});
                } else {
                    line.write(value);
                    if (line.size() > marker.length + 12) {
                        keep(line.toByteArray());
                        line.reset();
                        passing = true;
                    }
                }
                return false;
            }
            if (!passing && statusLine()) return true;
            keep(line.toByteArray());
            keep(new byte[]{'\n'});
            line.reset();
            passing = false;
            return false;
        }

        private boolean statusLine() {
            byte[] text = line.toByteArray();
            if (text.length <= marker.length) return false;
            for (int index = 0; index < marker.length; index++) {
                if (text[index] != marker[index]) return false;
            }
            try {
                status = Integer.parseInt(new String(text, marker.length, text.length - marker.length,
                        StandardCharsets.US_ASCII).trim());
                return true;
            } catch (NumberFormatException notStatus) {
                return false;
            }
        }

        private synchronized void keep(byte[] bytes) {
            int room = Math.min(bytes.length, MAX_OUTPUT_BYTES - output.size());
            if (room > 0) output.write(bytes, 0, room);
            if (room < bytes.length) truncated = true;
        }

        synchronized String text() {
            byte[] bytes = output.toByteArray();
            int length = bytes.length;
            // Drop the line break added in front of the status line.
            if (status != null && !truncated && length > 0 && bytes[length - 1] == '\n') length--;
            return new String(bytes, 0, length, StandardCharsets.UTF_8)
                    + (truncated ? "\n[Diagnostic output truncated]\n" : "");
        }
    }
}
