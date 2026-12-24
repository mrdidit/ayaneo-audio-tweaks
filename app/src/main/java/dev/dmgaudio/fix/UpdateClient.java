package dev.dmgaudio.fix;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobScheduler;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.content.pm.Signature;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * The Android side of updates: the GitHub request, the download and its checks, Android's own
 * installer as the fallback to the root install, and the optional daily check.
 *
 * The only host contacted is GitHub, and only when the person taps Check for updates, or once a
 * day while "Notify me about updates" is on. Nothing about the device or the person is sent: the
 * request carries a fixed user agent and no query.
 */
final class UpdateClient {
    static final String PREFS = "updates";
    static final String NOTIFY = "notify";
    static final String LAST_CHECK = "last_check";
    static final String CHECK_HOUR = "check_hour";
    static final String LAST_NOTIFIED = "last_notified";
    /** The hidden "Test builds" switch: off unless switched on by a long press on the installed version. */
    static final String TEST_BUILDS = "test_builds", TEST_BUILDS_SHOWN = "test_builds_shown";
    static final String OPEN_UPDATES = "dev.dmgaudio.fix.OPEN_UPDATES";
    static final int JOB_ID = 7301;
    private static final String CHANNEL = "updates";
    private static final int NOTIFICATION_ID = 7302;
    private static final int TIMEOUT_MS = 20_000;

    /** Told what Android's installer answered, while the app is open. */
    interface Listener { void installResult(boolean success, String message); }
    static volatile Listener listener;

    interface Progress { void downloaded(long bytes, long total); }

    /** An APK that passed every check, ready to install. */
    static final class Verified {
        final File apk;
        final String sha256;
        final String version;

        Verified(File apk, String sha256, String version) {
            this.apk = apk;
            this.sha256 = sha256;
            this.version = version;
        }
    }

    private UpdateClient() { }

    static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    /** Off unless the person switched it on. */
    static boolean notifyEnabled(Context context) {
        return prefs(context).getBoolean(NOTIFY, false);
    }

    static PackageInfo installed(Context context) throws PackageManager.NameNotFoundException {
        int flags = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        return context.getPackageManager().getPackageInfo(context.getPackageName(), flags);
    }

    static long versionCode(PackageInfo info) {
        return Build.VERSION.SDK_INT >= 28 ? info.getLongVersionCode() : info.versionCode;
    }

    /** Whether the "Test builds" switch has been revealed on this device. */
    static boolean testBuildsShown(Context context) {
        return prefs(context).getBoolean(TEST_BUILDS_SHOWN, false);
    }

    static boolean testBuilds(Context context) {
        return testBuildsShown(context) && prefs(context).getBoolean(TEST_BUILDS, false);
    }

    /**
     * The update the latest full release offers, or null when there is none. With test builds on,
     * the test pre-release is looked at too and the higher of the two is offered; a test pre-release
     * that is missing or cannot be read changes nothing.
     */
    static Updates.Release latest(String installedVersion, boolean testBuilds) throws IOException {
        Updates.Release full = release(Updates.LATEST_RELEASE, installedVersion, false);
        if (!testBuilds) return full;
        Updates.Release test = null;
        try {
            test = release(Updates.TEST_RELEASE, installedVersion, true);
        } catch (IOException noTestBuild) {
            // No test pre-release now.
        }
        return Updates.higher(full, test);
    }

    private static Updates.Release release(String address, String installedVersion, boolean test) throws IOException {
        String text = new String(get(address, "application/vnd.github+json", Updates.MAX_TEXT_BYTES),
                StandardCharsets.UTF_8);
        try {
            JSONObject release = new JSONObject(text);
            JSONArray assets = release.optJSONArray("assets");
            List<String> names = new ArrayList<>(), urls = new ArrayList<>();
            for (int i = 0; assets != null && i < assets.length(); i++) {
                JSONObject asset = assets.getJSONObject(i);
                names.add(asset.optString("name", ""));
                urls.add(asset.optString("browser_download_url", ""));
            }
            if (test) {
                return Updates.pickTest(release.optString("tag_name", ""), release.optBoolean("draft", true),
                        release.optBoolean("prerelease", false), names, urls, installedVersion);
            }
            return Updates.pick(release.optString("tag_name", ""), release.optString("name", ""),
                    release.optString("body", ""), release.optBoolean("draft", true),
                    release.optBoolean("prerelease", true), names, urls, installedVersion);
        } catch (JSONException broken) {
            throw new IOException("GitHub sent an answer this app cannot read.", broken);
        }
    }

    /** Downloads the release's APK and SHA256SUMS and checks them; throws with the reason when a check fails. */
    static Verified download(Context context, Updates.Release release, Progress progress) throws IOException {
        File folder = new File(context.getCacheDir(), "update");
        clear(context);
        if (!folder.mkdirs() && !folder.isDirectory()) throw new IOException("Cannot prepare the download folder.");
        String sums = new String(get(release.sumsUrl, "application/octet-stream", Updates.MAX_TEXT_BYTES),
                StandardCharsets.UTF_8);
        String listed = Updates.checksumFor(sums, Updates.apkName(release.version));
        if (listed == null) throw new IOException("The release's SHA256SUMS does not list the APK.");
        File apk = new File(folder, Updates.apkName(release.version));
        fetchFile(release.apkUrl, apk, progress);
        String actual;
        try (InputStream input = new FileInputStream(apk)) {
            actual = Updates.sha256(input);
        }
        PackageManager manager = context.getPackageManager();
        int flags = Build.VERSION.SDK_INT >= 28 ? PackageManager.GET_SIGNING_CERTIFICATES : PackageManager.GET_SIGNATURES;
        PackageInfo candidate = actual.equals(listed) ? manager.getPackageArchiveInfo(apk.getPath(), flags) : null;
        String refusal;
        try {
            PackageInfo current = installed(context);
            refusal = Updates.refusal(actual, listed, candidate == null ? null : candidate.packageName,
                    candidate == null ? null : candidate.versionName, candidate == null ? 0 : versionCode(candidate),
                    release.version, versionCode(current),
                    candidate != null && Updates.sameSigners(signers(current), signers(candidate)));
            if (candidate == null && refusal == null) refusal = "Android cannot read the downloaded APK.";
        } catch (PackageManager.NameNotFoundException missing) {
            refusal = "Cannot read the installed app's signature.";
        }
        if (refusal != null) {
            clear(context);
            throw new IOException(refusal);
        }
        return new Verified(apk, actual, release.version);
    }

    /** The certificates the APK itself is signed with; past certificates of a rotated key do not count. */
    static List<byte[]> signers(PackageInfo info) {
        List<byte[]> result = new ArrayList<>();
        Signature[] signatures;
        if (Build.VERSION.SDK_INT >= 28) {
            signatures = info.signingInfo == null ? null : info.signingInfo.getApkContentsSigners();
        } else {
            signatures = info.signatures;
        }
        if (signatures != null) for (Signature signature : signatures) result.add(signature.toByteArray());
        return result;
    }

    /** Removes downloaded files. */
    static void clear(Context context) {
        File[] files = new File(context.getCacheDir(), "update").listFiles();
        if (files != null) for (File file : files) file.delete();
    }

    /**
     * Hands the APK to Android's installer through a session the app writes itself. Unlike opening
     * the file with a viewer intent, no other app has to be able to read it, which is where opening a
     * downloaded APK from some file managers fails. Android asks the person to confirm, and may first
     * ask to allow installs from this app.
     */
    static void installWithAndroid(Context context, File apk) throws IOException {
        PackageInstaller installer = context.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params = new PackageInstaller.SessionParams(
                PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(Updates.PACKAGE);
        params.setSize(apk.length());
        int id = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (InputStream input = new FileInputStream(apk);
                 OutputStream output = session.openWrite("base.apk", 0, apk.length())) {
                byte[] buffer = new byte[64 * 1024];
                for (int read; (read = input.read(buffer)) > 0; ) output.write(buffer, 0, read);
                session.fsync(output);
            }
            Intent result = new Intent(context, UpdateReceiver.class);
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            session.commit(PendingIntent.getBroadcast(context, id, result, flags).getIntentSender());
        } catch (IOException | RuntimeException failed) {
            try { installer.abandonSession(id); } catch (RuntimeException ignored) { }
            throw failed instanceof IOException ? (IOException) failed : new IOException(failed.getMessage(), failed);
        }
    }

    /** The hour of the day, 0 to 23, the person chose for the daily check. */
    static int checkHour(Context context) {
        return Updates.clampHour(prefs(context).getInt(CHECK_HOUR, Updates.DEFAULT_CHECK_HOUR));
    }

    /**
     * Starts or stops the daily check. On, one run is planned for the next start of the chosen hour
     * (Android starts it once the device is awake and online after that); each run plans the next.
     * A plan made earlier is replaced, so a new hour takes effect at once.
     */
    static void schedule(Context context, boolean enabled) {
        JobScheduler scheduler = context.getSystemService(JobScheduler.class);
        if (scheduler == null) return;
        scheduler.cancel(JOB_ID);
        if (!enabled) return;
        java.util.Calendar now = java.util.Calendar.getInstance();
        long intoDay = ((now.get(java.util.Calendar.HOUR_OF_DAY) * 60L + now.get(java.util.Calendar.MINUTE)) * 60
                + now.get(java.util.Calendar.SECOND)) * 1000;
        long wait = Updates.untilHour(checkHour(context), intoDay);
        scheduler.schedule(new JobInfo.Builder(JOB_ID, new ComponentName(context, UpdateJobService.class))
                // No deadline: a deadline would start the run without a network (Wi-Fi still coming up after
                // wake), the check would fail and wait a day. Without one it runs at the first moment after the
                // hour at which there is a network.
                .setMinimumLatency(wait)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                .setPersisted(true)
                .build());
    }

    /**
     * Plans the daily check when it is switched on and nothing is planned, or when the plan is the
     * every-24-hours one of versions up to 0.8.0, which had no hour. Called when the app opens and
     * after a restart.
     */
    static void ensureScheduled(Context context) {
        if (!notifyEnabled(context)) return;
        JobScheduler scheduler = context.getSystemService(JobScheduler.class);
        if (scheduler == null) return;
        for (JobInfo pending : scheduler.getAllPendingJobs()) {
            if (pending.getId() == JOB_ID && !pending.isPeriodic()) return;
        }
        schedule(context, true);
    }

    /** One notification for a new version. Opening it shows the Updates card; nothing is downloaded. */
    static void announce(Context context, Updates.Release release) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (manager == null) return;
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, "App updates",
                NotificationManager.IMPORTANCE_DEFAULT));
        Intent open = new Intent(context, MainActivity.class).setAction(OPEN_UPDATES)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent tap = PendingIntent.getActivity(context, 0, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new Notification.Builder(context, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_sys_download_done)
                .setContentTitle(MainActivity.APP_NAME + " " + release.version + " is available")
                .setContentText("Open Settings, Updates, to install it.")
                .setContentIntent(tap)
                .setAutoCancel(true)
                .build();
        try {
            manager.notify(NOTIFICATION_ID, notification);
        } catch (SecurityException notAllowed) {
            // Notifications were switched off for the app: the check stays silent.
        }
    }

    private static HttpURLConnection open(String address, String accept) throws IOException {
        if (!address.startsWith("https://")) throw new IOException("Only HTTPS is used.");
        HttpURLConnection connection = (HttpURLConnection) new URL(address).openConnection();
        connection.setConnectTimeout(TIMEOUT_MS);
        connection.setReadTimeout(TIMEOUT_MS);
        connection.setInstanceFollowRedirects(true);
        connection.setUseCaches(false);
        connection.setRequestProperty("User-Agent", Updates.USER_AGENT);
        connection.setRequestProperty("Accept", accept);
        int code = connection.getResponseCode();
        if (!connection.getURL().getProtocol().equals("https")) {
            connection.disconnect();
            throw new IOException("Only HTTPS is used.");
        }
        if (code == 404) {
            connection.disconnect();
            throw new IOException("No release was found on GitHub.");
        }
        if (code == 403 || code == 429) {
            connection.disconnect();
            throw new IOException("GitHub is limiting requests. Try again in an hour.");
        }
        if (code != 200) {
            connection.disconnect();
            throw new IOException("GitHub answered " + code + ".");
        }
        return connection;
    }

    private static byte[] get(String address, String accept, int limit) throws IOException {
        HttpURLConnection connection = open(address, accept);
        try (InputStream input = connection.getInputStream()) {
            ByteArrayOutputStream bytes = new ByteArrayOutputStream();
            byte[] buffer = new byte[16 * 1024];
            for (int read; (read = input.read(buffer)) > 0; ) {
                if (bytes.size() + read > limit) throw new IOException("GitHub sent more than expected.");
                bytes.write(buffer, 0, read);
            }
            return bytes.toByteArray();
        } finally {
            connection.disconnect();
        }
    }

    private static void fetchFile(String address, File target, Progress progress) throws IOException {
        HttpURLConnection connection = open(address, "application/octet-stream");
        long total = connection.getContentLengthLong();
        if (total > Updates.MAX_APK_BYTES) {
            connection.disconnect();
            throw new IOException("The APK is larger than expected.");
        }
        try (InputStream input = connection.getInputStream(); OutputStream output = new FileOutputStream(target)) {
            byte[] buffer = new byte[64 * 1024];
            long done = 0, shown = 0;
            for (int read; (read = input.read(buffer)) > 0; ) {
                done += read;
                if (done > Updates.MAX_APK_BYTES) throw new IOException("The APK is larger than expected.");
                output.write(buffer, 0, read);
                if (progress != null && done - shown >= 256 * 1024) {
                    shown = done;
                    progress.downloaded(done, total);
                }
            }
            if (total > 0 && done != total) throw new IOException("The download was cut off. Try again.");
        } catch (IOException failed) {
            target.delete();
            throw failed;
        } finally {
            connection.disconnect();
        }
    }
}
