package dev.dmgaudio.fix;

/**
 * Names of the app-side speaker EQ preferences, shared by the EQ page and the
 * boot receiver. The EQ settings themselves are owned by the root backend; the
 * app keeps only the user's intent and a record of the last restart restore.
 */
final class EqPrefs {
    static final String FILE = "experimental_system_eq_v2";
    /** True once the user has EQ switched on; false after they switch it off. */
    static final String ON_INTENT = "eq_on_intent";
    /** Whether EQ should be switched back on after a restart. Defaults to true. */
    static final String RESTORE_ON_BOOT = "restore_on_boot";
    /** Seconds to wait after the last fader change before writing, 0..10; 0 is the short delay. */
    static final String WRITE_DELAY = "write_delay_s";
    /** The overlay EQ panel takes the controller while it is open (off: touch only, the game keeps it). */
    static final String OVERLAY_CONTROLLER = "overlay_controller";
    static final int WRITE_DELAY_MAX_S = 10;
    static final long DEFAULT_WRITE_DELAY_MS = 350;
    /** What the slider shows until the person moves it. */
    static final int DEFAULT_WRITE_DELAY_S = 2;

    static int writeDelaySeconds(android.content.SharedPreferences preferences) {
        return Math.max(0, Math.min(WRITE_DELAY_MAX_S, preferences.getInt(WRITE_DELAY, DEFAULT_WRITE_DELAY_S)));
    }

    static long writeDelayMs(int seconds) {
        return seconds <= 0 ? DEFAULT_WRITE_DELAY_MS : Math.min(WRITE_DELAY_MAX_S, seconds) * 1000L;
    }
    static final String LAST_TIME = "boot_restore_time";
    static final String LAST_OUTCOME = "boot_restore_outcome";
    /** The kernel's boot id when the restore ran: a clock change cannot move it, unlike LAST_TIME. */
    static final String LAST_BOOT = "boot_restore_boot_id";

    /** This boot's id, or "" if it cannot be read. */
    static String bootId() {
        try (java.io.BufferedReader reader = new java.io.BufferedReader(
                new java.io.FileReader("/proc/sys/kernel/random/boot_id"))) {
            String line = reader.readLine();
            return line == null ? "" : line.trim();
        } catch (java.io.IOException | RuntimeException unreadable) {
            return "";
        }
    }
    static final String LAST_DETAIL = "boot_restore_detail";
    static final String LAST_ATTEMPTS = "boot_restore_attempts";

    private EqPrefs() { }

    /** Plain-language result of a restart restore; never claims more than the outcome. */
    static String describeBootRestore(String outcome) {
        if (outcome == null || outcome.isEmpty()) return "No restart restore has run yet";
        switch (outcome) {
            case "applied": return "Speaker EQ was switched back on";
            case "failed": return "Not restored: the EQ could not be applied. Open Equalizer to check";
            case "already_decided": return "Skipped: EQ had already been set in that boot";
            case "nothing_saved": return "Skipped: no saved EQ settings";
            case "not_ready": return "Not restored: audio or Ayaneo Equalizer was not ready";
            case "busy": return "Not restored: another audio operation was running";
            case "unsupported": return "Not restored: device or firmware unsupported";
            case "root_unavailable": return "Not restored: root access was unavailable";
            case "timed_out": return "Not confirmed: the restore timed out";
            case "interrupted": return "Not restored: interrupted";
            default: return "Not restored: see the saved details";
        }
    }

    /** How long after a restart the switch-back may still be on its way, in milliseconds since the start. */
    static final long BOOT_RESTORE_TIME_MS = 120_000;

    /**
     * True while the EQ that was left on is still off only because the switch-back of this start has
     * not run yet: Android reports the end of start-up some seconds after the home screen can be used.
     */
    static boolean comingBack(boolean leftOn, boolean restoreAfterRestart, boolean reportedThisStart, long uptimeMs) {
        return leftOn && restoreAfterRestart && !reportedThisStart && uptimeMs < BOOT_RESTORE_TIME_MS;
    }

    /** Whether the outcome is one the user should look at. */
    static boolean bootRestoreNeedsAttention(String outcome) {
        return outcome != null && !outcome.isEmpty() && !"applied".equals(outcome)
                && !"already_decided".equals(outcome) && !"nothing_saved".equals(outcome);
    }
}
