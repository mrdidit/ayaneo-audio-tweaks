package dev.dmgaudio.fix;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;

/** Android's installer reports here: it asks the person to confirm, or tells how the install ended. */
public final class UpdateReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent confirm = intent.getParcelableExtra(Intent.EXTRA_INTENT);
            if (confirm != null) {
                confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                try {
                    context.startActivity(confirm);
                    return;
                } catch (RuntimeException refused) {
                    report(false, "Android's installer could not be opened.");
                    return;
                }
            }
        }
        if (status == PackageInstaller.STATUS_SUCCESS) {
            // Normally not seen: replacing the app stops it first.
            report(true, "Update installed.");
            return;
        }
        UpdateClient.clear(context);
        String message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        report(false, status == PackageInstaller.STATUS_FAILURE_ABORTED ? "The install was cancelled."
                : "Android's installer refused the update" + (message == null || message.isEmpty() ? "." : ": " + message));
    }

    private static void report(boolean success, String message) {
        UpdateClient.Listener listener = UpdateClient.listener;
        if (listener != null) listener.installResult(success, message);
    }
}
