package dev.dmgaudio.fix;

import android.app.job.JobParameters;
import android.app.job.JobService;
import android.content.SharedPreferences;

/**
 * The daily check behind "Notify me about updates". It asks GitHub for the latest full release and
 * posts one notification per new version. It never downloads or installs anything.
 */
public final class UpdateJobService extends JobService {
    @Override public boolean onStartJob(JobParameters parameters) {
        SharedPreferences prefs = UpdateClient.prefs(this);
        if (!prefs.getBoolean(UpdateClient.NOTIFY, false)) {
            UpdateClient.schedule(this, false);
            return false;
        }
        long now = System.currentTimeMillis();
        if (!Updates.checkDue(prefs.getLong(UpdateClient.LAST_CHECK, 0), now)) return false;
        Thread check = new Thread(() -> {
            boolean retry = false;
            try {
                String installed = UpdateClient.installed(this).versionName;
                Updates.Release release = UpdateClient.latest(installed == null ? "" : installed);
                prefs.edit().putLong(UpdateClient.LAST_CHECK, now).apply();
                if (Updates.shouldNotify(prefs.getBoolean(UpdateClient.NOTIFY, false), release,
                        prefs.getString(UpdateClient.LAST_NOTIFIED, ""))) {
                    UpdateClient.announce(this, release);
                    prefs.edit().putString(UpdateClient.LAST_NOTIFIED, release.version).apply();
                }
            } catch (Exception unavailable) {
                // No network, or GitHub did not answer: the next daily run tries again.
            }
            jobFinished(parameters, retry);
        }, "update-check");
        check.setDaemon(true);
        check.start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters parameters) {
        return false;
    }
}
