package dev.dmgaudio.fix;

import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Locale;

/**
 * The rules of the update check, in plain Java so that they can be tested on a PC.
 *
 * Only full releases of the project's own GitHub repository count. A release offers an update when its
 * tag is a higher version than the installed one, and its files are used only when the APK is named
 * for that version and SHA256SUMS lists it. The download is then installed only when its checksum,
 * package name, version and signing certificates all match (see {@link #refusal}).
 */
final class Updates {
    static final String PACKAGE = "dev.dmgaudio.fix";
    static final String REPOSITORY = "mrdidit/ayaneo-audio-tweaks";
    static final String LATEST_RELEASE = "https://api.github.com/repos/" + REPOSITORY + "/releases/latest";
    /**
     * Test builds (2026-12-24): one pre-release with this tag, whose two files are replaced for each
     * build. Looked at only on a device where the hidden "Test builds" switch is on; see {@link #pickTest}.
     */
    static final String TEST_TAG = "test";
    static final String TEST_RELEASE = "https://api.github.com/repos/" + REPOSITORY + "/releases/tags/" + TEST_TAG;
    /** Release files must come from the repository's own release downloads. */
    static final String DOWNLOAD_PREFIX = "https://github.com/" + REPOSITORY + "/releases/download/";
    /** Sent with every request instead of a device or person: GitHub refuses requests without one. */
    static final String USER_AGENT = "AyaneoAudioTweaks-update-check";
    static final String SUMS = "SHA256SUMS";
    static final long MAX_APK_BYTES = 160L * 1024 * 1024;
    static final int MAX_TEXT_BYTES = 1024 * 1024;
    static final long DAY_MS = 24L * 60 * 60 * 1000;

    private Updates() { }

    /** What the latest release offers, once its files have been found. */
    static final class Release {
        final String version;
        final String title;
        final String notes;
        final String apkUrl;
        final String sumsUrl;

        Release(String version, String title, String notes, String apkUrl, String sumsUrl) {
            this.version = version;
            this.title = title;
            this.notes = notes;
            this.apkUrl = apkUrl;
            this.sumsUrl = sumsUrl;
        }
    }

    /** "v0.6.2" or "0.6.2" as numbers; null for anything else, such as "0.6.3-beta". */
    static int[] version(String text) {
        if (text == null) return null;
        String plain = text.trim();
        if (plain.startsWith("v") || plain.startsWith("V")) plain = plain.substring(1);
        if (!plain.matches("[0-9]{1,6}(\\.[0-9]{1,6}){0,3}")) return null;
        String[] parts = plain.split("\\.");
        int[] numbers = new int[parts.length];
        for (int i = 0; i < parts.length; i++) numbers[i] = Integer.parseInt(parts[i]);
        return numbers;
    }

    /** The version without a leading v, or null when it is not a plain version. */
    static String plainVersion(String text) {
        int[] numbers = version(text);
        if (numbers == null) return null;
        StringBuilder out = new StringBuilder();
        for (int number : numbers) out.append(out.length() == 0 ? "" : ".").append(number);
        return out.toString();
    }

    /** Negative, zero or positive as {@code a} is lower than, equal to or higher than {@code b}; 0.6 equals 0.6.0. */
    static int compare(int[] a, int[] b) {
        for (int i = 0; i < Math.max(a.length, b.length); i++) {
            int x = i < a.length ? a[i] : 0, y = i < b.length ? b[i] : 0;
            if (x != y) return x < y ? -1 : 1;
        }
        return 0;
    }

    /** Whether a release tag is a higher version than the installed version name. */
    static boolean isNewer(String tag, String installed) {
        int[] offered = version(tag), current = version(installed);
        return offered != null && current != null && compare(offered, current) > 0;
    }

    static String apkName(String version) {
        return "Ayaneo-Audio-Tweaks-" + version + ".apk";
    }

    /**
     * Picks the update out of the latest release, or returns null when it offers none: a draft, a
     * pre-release, a tag that is not a higher plain version, or missing files.
     *
     * @param assetNames the release's files, with their download links in {@code assetUrls}
     */
    static Release pick(String tag, String title, String notes, boolean draft, boolean prerelease,
                        List<String> assetNames, List<String> assetUrls, String installed) {
        if (draft || prerelease || !isNewer(tag, installed)) return null;
        String version = plainVersion(tag);
        String apk = null, sums = null;
        for (int i = 0; i < assetNames.size() && i < assetUrls.size(); i++) {
            String name = assetNames.get(i), url = assetUrls.get(i);
            if (url == null || !url.startsWith(DOWNLOAD_PREFIX)) continue;
            if (apkName(version).equals(name)) apk = url;
            else if (SUMS.equals(name)) sums = url;
        }
        if (apk == null || sums == null) return null;
        return new Release(version, title == null || title.trim().isEmpty() ? "Version " + version : title.trim(),
                notes == null ? "" : notes.trim(), apk, sums);
    }

    /**
     * Picks the update out of the test pre-release, or returns null when it offers none. It must be
     * the pre-release with the test tag, not a draft, and hold SHA256SUMS and exactly one APK named
     * for a plain version higher than the installed one, both from that release's own downloads.
     * The download then passes the same checks as any update ({@link #refusal}).
     */
    static Release pickTest(String tag, boolean draft, boolean prerelease,
                            List<String> assetNames, List<String> assetUrls, String installed) {
        if (draft || !prerelease || !TEST_TAG.equals(tag)) return null;
        String version = null, apk = null, sums = null;
        for (int i = 0; i < assetNames.size() && i < assetUrls.size(); i++) {
            String name = assetNames.get(i), url = assetUrls.get(i);
            if (name == null || url == null || !url.startsWith(DOWNLOAD_PREFIX + TEST_TAG + "/")) continue;
            if (SUMS.equals(name)) { sums = url; continue; }
            if (!name.startsWith("Ayaneo-Audio-Tweaks-") || !name.endsWith(".apk")) continue;
            String named = plainVersion(name.substring("Ayaneo-Audio-Tweaks-".length(), name.length() - ".apk".length()));
            if (named == null || !apkName(named).equals(name)) continue;
            if (apk != null) return null; // Two APKs: not the one rolling build.
            version = named;
            apk = url;
        }
        if (apk == null || sums == null || !isNewer(version, installed)) return null;
        return new Release(version, "Test build " + version, "Development build. Install at your own risk.", apk, sums);
    }

    /** The higher of a full release and a test build; the full release at the same version. Either may be null. */
    static Release higher(Release full, Release test) {
        if (full == null || test == null) return full != null ? full : test;
        return isNewer(test.version, full.version) ? test : full;
    }

    /** The checksum SHA256SUMS gives for a file, in lower case; null when the file is not listed once. */
    static String checksumFor(String sums, String name) {
        String found = null;
        for (String line : sums.split("\r?\n")) {
            String[] parts = line.trim().split("\\s+", 2);
            if (parts.length != 2) continue;
            String listed = parts[1].startsWith("*") ? parts[1].substring(1) : parts[1];
            if (!listed.equals(name)) continue;
            if (found != null || !parts[0].matches("[0-9a-fA-F]{64}")) return null;
            found = parts[0].toLowerCase(Locale.ROOT);
        }
        return found;
    }

    static String sha256(InputStream input) throws IOException {
        MessageDigest digest;
        try {
            digest = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException missing) {
            throw new IOException("SHA-256 is not available", missing);
        }
        byte[] buffer = new byte[64 * 1024];
        for (int read; (read = input.read(buffer)) > 0; ) digest.update(buffer, 0, read);
        StringBuilder hex = new StringBuilder();
        for (byte value : digest.digest()) hex.append(String.format(Locale.ROOT, "%02x", value & 0xff));
        return hex.toString();
    }

    /** Whether both sets hold the same certificates. An empty set never matches. */
    static boolean sameSigners(List<byte[]> installed, List<byte[]> candidate) {
        if (installed == null || candidate == null || installed.isEmpty() || installed.size() != candidate.size()) {
            return false;
        }
        List<byte[]> left = new ArrayList<>(candidate);
        for (byte[] certificate : installed) {
            boolean matched = false;
            for (int i = 0; i < left.size(); i++) {
                if (Arrays.equals(certificate, left.get(i))) {
                    left.remove(i);
                    matched = true;
                    break;
                }
            }
            if (!matched) return false;
        }
        return true;
    }

    /**
     * Why a downloaded APK must not be installed, or null when it may be. {@code actualSha} is the
     * download's checksum, {@code listedSha} the one SHA256SUMS gives for it.
     */
    static String refusal(String actualSha, String listedSha, String packageName, String version,
                          long versionCode, String expectedVersion, long installedCode, boolean signersMatch) {
        if (listedSha == null) return "The release's SHA256SUMS does not list the APK.";
        if (actualSha == null || !actualSha.equalsIgnoreCase(listedSha)) {
            return "The download does not match the release's checksum.";
        }
        if (!PACKAGE.equals(packageName)) return "The download is not this app.";
        if (!signersMatch) return "The download is not signed by the same developer as this app.";
        if (versionCode <= installedCode) return "The download is not newer than the installed app.";
        if (expectedVersion == null || !expectedVersion.equals(version)) {
            return "The download's version does not match the release.";
        }
        return null;
    }

    /** Whether the daily check is due: never run, more than a day ago, or a clock that went back. */
    static boolean checkDue(long lastCheck, long now) {
        return lastCheck <= 0 || now < lastCheck || now - lastCheck >= DAY_MS - 60_000;
    }

    /** The hour of the day the daily check runs at until the person picks another: noon. */
    static final int DEFAULT_CHECK_HOUR = 12;
    /** How long after the chosen hour Android may still start the check. */
    static final long CHECK_WINDOW_MS = 60L * 60 * 1000;

    static int clampHour(int hour) {
        return Math.max(0, Math.min(23, hour));
    }

    /**
     * Milliseconds from a time of day (milliseconds since local midnight) to the next start of
     * the chosen hour. Less than a minute away counts as passed: the check then waits a day.
     */
    static long untilHour(int hour, long millisIntoDay) {
        long into = ((millisIntoDay % DAY_MS) + DAY_MS) % DAY_MS;
        long wait = clampHour(hour) * 60L * 60 * 1000 - into;
        if (wait < 0) wait += DAY_MS;
        return wait < 60_000 ? wait + DAY_MS : wait;
    }

    /** Whether a check ran within the last hour: a second start of the daily job then does nothing. */
    static boolean checkedLately(long lastCheck, long now) {
        return lastCheck > 0 && now >= lastCheck && now - lastCheck < CHECK_WINDOW_MS;
    }

    /** "07:00", the chosen hour as the Settings page shows it. */
    static String hourLabel(int hour) {
        int clamped = clampHour(hour);
        return (clamped < 10 ? "0" : "") + clamped + ":00";
    }

    /** Whether a release found by the daily check should be announced: once per version. */
    static boolean shouldNotify(boolean enabled, Release release, String lastNotified) {
        return enabled && release != null && !release.version.equals(lastNotified);
    }

    /** At most {@code limit} characters of the release notes, cut at a line, without Markdown marks. */
    static String shortNotes(String notes, int limit) {
        String text = notes == null ? "" : notes.replace("\r", "").replace("**", "").replace("`", "")
                .replaceAll("(?m)^#{1,6}\\s+", "").replaceAll("(?m)^[-*]\\s+", "• ").replaceAll("\n{3,}", "\n\n").trim();
        if (text.length() <= limit) return text;
        int cut = text.lastIndexOf('\n', limit);
        return text.substring(0, cut > limit / 2 ? cut : limit).trim() + "\n…";
    }
}
