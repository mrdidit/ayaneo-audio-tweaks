package dev.dmgaudio.fix;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.widget.Toast;

import java.util.Map;

/**
 * Brings the speaker EQ back after a restart, when the user left it on.
 *
 * A restart gives the audio service a fresh DSP graph at its factory baseline. The
 * user's intent is remembered by the app (see {@link EqPrefs}); the settings
 * themselves stay in the root backend, which re-enables its own saved values at
 * most once per boot.
 *
 * The receiver is not exported: only the system can deliver these broadcasts.
 */
public final class BootReceiver extends BroadcastReceiver {
    // Android allows a background broadcast receiver about a minute. Everything,
    // including waiting for Magisk to answer, has to fit well inside that.
    private static final long BUDGET_MS = 50_000;
    private static final long ATTEMPT_LIMIT_SECONDS = 25;
    private static final long SHORTEST_ATTEMPT_MS = 8_000;
    private static final long[] RETRY_PAUSE_MS = {4000, 8000};

    @Override
    public void onReceive(Context context, Intent intent) {
        String action = intent == null ? null : intent.getAction();
        if (!Intent.ACTION_BOOT_COMPLETED.equals(action)
                && !"android.intent.action.QUICKBOOT_POWERON".equals(action)) return;
        final Context app = context.getApplicationContext();
        try {
            UpdateClient.ensureScheduled(app);
        } catch (RuntimeException refused) {
            // Planned again when the app is next opened.
        }
        final SharedPreferences prefs = app.getSharedPreferences(EqPrefs.FILE, 0);
        // Never ask for root at boot unless the user left EQ on and wants it back.
        final boolean speakers = prefs.getBoolean(EqPrefs.RESTORE_ON_BOOT, true) && prefs.getBoolean(EqPrefs.ON_INTENT, false);
        // The headphone EQ over USB (Pocket DMG trial): its worker is started again when it was left on.
        final boolean headphones = prefs.getBoolean(HeadphoneEqPanel.ON, false);
        if (!speakers && !headphones) return;
        // Keep the process alive until the root command has finished.
        final PendingResult pending = goAsync();
        new Thread(() -> {
            try {
                if (speakers) restore(app, prefs);
                if (headphones) new RootClient(app).bootRestoreUsbEq();
            } finally {
                pending.finish();
            }
        }, "speaker-eq-boot-restore").start();
    }

    private static void restore(Context app, SharedPreferences prefs) {
        RootClient root = new RootClient(app);
        RootClient.Result result = null;
        int attempts = 0;
        long deadline = android.os.SystemClock.elapsedRealtime() + BUDGET_MS;
        try {
            for (int attempt = 0; attempt <= RETRY_PAUSE_MS.length; attempt++) {
                if (attempt > 0) {
                    long left = deadline - android.os.SystemClock.elapsedRealtime() - RETRY_PAUSE_MS[attempt - 1];
                    if (left < SHORTEST_ATTEMPT_MS) break; // Never start an attempt that cannot finish.
                    Thread.sleep(RETRY_PAUSE_MS[attempt - 1]);
                }
                long left = deadline - android.os.SystemClock.elapsedRealtime();
                result = root.bootRestoreSystemEq(Math.min(ATTEMPT_LIMIT_SECONDS, left / 1000));
                attempts++;
                if (!shouldRetry(result)) break;
            }
        } catch (InterruptedException interrupted) {
            Thread.currentThread().interrupt();
        }
        // Nothing else needs root after a restart: do not leave a root shell open in the background.
        RootClient.closeSession();
        final String outcome = result == null ? "interrupted" : outcome(result);
        String detail = result == null ? "" : result.output;
        if (detail.length() > 4000) detail = detail.substring(detail.length() - 4000);
        prefs.edit().putLong(EqPrefs.LAST_TIME, System.currentTimeMillis())
                .putString(EqPrefs.LAST_OUTCOME, outcome)
                .putInt(EqPrefs.LAST_ATTEMPTS, attempts)
                .putString(EqPrefs.LAST_BOOT, EqPrefs.bootId())
                .putString(EqPrefs.LAST_DETAIL, detail).apply();
        // The app may have been opened before this ran, and its Equalizer page then read the EQ as off.
        new Handler(Looper.getMainLooper()).post(SystemEqPanel::bootRestoreEnded);
        if ("applied".equals(outcome)) {
            new Handler(Looper.getMainLooper()).post(() ->
                    Toast.makeText(app, "Speaker EQ restored", Toast.LENGTH_SHORT).show());
        } else if (EqPrefs.bootRestoreNeedsAttention(outcome)) {
            announceOff(app);
        }
    }

    private static final String CHANNEL = "speaker-eq";
    private static final int NOTIFICATION_ID = 3;

    /** One notification: the EQ was on before the restart and could not be switched back on. */
    private static void announceOff(Context context) {
        android.app.NotificationManager manager = context.getSystemService(android.app.NotificationManager.class);
        if (manager == null) return;
        manager.createNotificationChannel(new android.app.NotificationChannel(CHANNEL, "Speaker EQ",
                android.app.NotificationManager.IMPORTANCE_DEFAULT));
        Intent open = new Intent(context, MainActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        android.app.PendingIntent tap = android.app.PendingIntent.getActivity(context, 1, open,
                android.app.PendingIntent.FLAG_UPDATE_CURRENT | android.app.PendingIntent.FLAG_IMMUTABLE);
        android.app.Notification notification = new android.app.Notification.Builder(context, CHANNEL)
                .setSmallIcon(android.R.drawable.stat_notify_error)
                .setContentTitle("Speaker EQ is off")
                .setContentText("It could not be switched back on after the restart. Open "
                        + MainActivity.APP_NAME + " for details.")
                .setStyle(new android.app.Notification.BigTextStyle().bigText("It could not be switched back on "
                        + "after the restart. Open " + MainActivity.APP_NAME + " for details."))
                .setContentIntent(tap)
                .setAutoCancel(true)
                .build();
        try {
            manager.notify(NOTIFICATION_ID, notification);
        } catch (SecurityException notAllowed) {
            // Notifications were switched off for the app: the Equalizer page still says it.
        }
    }

    /** True when the backend script never reported, so root was not obtained and nothing ran. */
    private static boolean neverRan(RootClient.Result result, Map<String, String> fields) {
        return !result.timedOut && result.exitCode != 0 && result.exitCode != 130
                && !fields.containsKey("success") && !fields.containsKey("eq_supported")
                && !fields.containsKey("eq_boot_restore");
    }

    /** Only states in which the backend saved and wrote nothing may be tried again. */
    static boolean shouldRetry(RootClient.Result result) {
        if (result.timedOut) return false;
        Map<String, String> fields = MainActivity.parseStatus(result.output);
        // Magisk may not answer yet this early in the boot.
        if (neverRan(result, fields)) return true;
        return "retry".equals(fields.get("eq_boot_restore"))
                || ("1".equals(fields.get("operation_busy")) && "0".equals(fields.get("success")));
    }

    /** A short machine-readable outcome for the Equalizer and Diagnostics pages. */
    static String outcome(RootClient.Result result) {
        if (result.timedOut) return "timed_out";
        Map<String, String> fields = MainActivity.parseStatus(result.output);
        String reported = fields.get("eq_boot_restore");
        if (result.exitCode == 0 && "1".equals(fields.get("success")) && reported != null
                && !"retry".equals(reported) && !"failed".equals(reported)) return reported;
        if (neverRan(result, fields)) return "root_unavailable";
        if ("retry".equals(reported)) return "not_ready";
        if ("1".equals(fields.get("operation_busy"))) return "busy";
        if ("0".equals(fields.get("eq_supported"))) return "unsupported";
        return "failed";
    }
}
