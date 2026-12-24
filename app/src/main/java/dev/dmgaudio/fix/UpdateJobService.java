package dev.dmgaudio.fix;

import android.app.job.JobParameters;
import android.app.job.JobService;
import android.content.SharedPreferences;

/**
 * The daily check behind "Notify me about updates", at the hour chosen on the Settings page. It asks
 * GitHub for the latest full release and posts one notification per new version. It never downloads
 * or installs anything. Each run plans the next day's.
 */
public final class UpdateJobService extends JobService {
    @Override public boolean onStartJob(JobParameters parameters) {
        SharedPreferences prefs = UpdateClient.prefs(this);
        Thread check = new Thread(() -> {
            boolean wanted = prefs.getBoolean(UpdateClient.NOTIFY, false);
            long now = System.currentTimeMillis();
            if (wanted && !Updates.checkedLately(prefs.getLong(UpdateClient.LAST_CHECK, 0), now)) {
                try {
                    String installed = UpdateClient.installed(this).versionName;
                    Updates.Release release = UpdateClient.latest(installed == null ? "" : installed, UpdateClient.testBuilds(this));
                    prefs.edit().putLong(UpdateClient.LAST_CHECK, now).apply();
                    if (Updates.shouldNotify(prefs.getBoolean(UpdateClient.NOTIFY, false), release,
                            prefs.getString(UpdateClient.LAST_NOTIFIED, ""))) {
                        UpdateClient.announce(this, release);
                        prefs.edit().putString(UpdateClient.LAST_NOTIFIED, release.version).apply();
                    }
                } catch (Exception unavailable) {
                    // No network, or GitHub did not answer: the next daily run tries again.
                }
            }
            jobFinished(parameters, false);
            // Only now: planning a job under the same id while this one runs would stop it.
            try {
                UpdateClient.schedule(this, prefs.getBoolean(UpdateClient.NOTIFY, false));
            } catch (RuntimeException refused) {
                // The app plans it again when it is next opened.
            }
        }, "update-check");
        check.setDaemon(true);
        check.start();
        return true;
    }

    @Override public boolean onStopJob(JobParameters parameters) {
        return false;
    }
}
