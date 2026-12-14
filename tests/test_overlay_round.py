"""Source rules for the overlay round: quiet app sounds beside other playback, the route tile's
busy handling, and the overlay panel's Save chip. Offline; plain source and JVM checks."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / 'app/src/main/java/dev/dmgaudio/fix'


class OverlayRoundTests(unittest.TestCase):
    def test_app_sounds_never_start_beside_other_playback(self):
        sfx = (SRC / 'Sfx.java').read_text()
        hold = sfx.split('private static void hold() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(hold.index('wanted && holdStream == 0 && otherPlayback()'),
                        hold.index('holdStream = pool.play(loaded[HOLD]'))
        self.assertIn('MAIN.postDelayed(RECHECK, OTHER_PLAYBACK_RECHECK_MS);', hold)
        other = sfx.split('private static boolean otherPlayback() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('audio.isMusicActive()', other)
        self.assertIn('return true;', other)  # unknown: stay silent
        play = sfx.split('static void play(int sound) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (holdStream == 0) return;', play)

    def test_tile_keeps_its_answer_while_the_lock_is_busy(self):
        service = (SRC / 'RouteOverlayService.java').read_text()
        self.assertIn('if (SystemEqPanel.OVERLAY_WRITING.get() > 0 || RootClient.writing()) {', service)
        self.assertIn('if (busy && shown) {', service)
        self.assertIn('if (now - answeredAt > STALE_AFTER_MS) {', service)
        self.assertIn('STALE_AFTER_MS = 30_000', service)
        self.assertIn('SHOWN_BUSY_RETRY_MS = 1300', service)
        client = (SRC / 'RootClient.java').read_text()
        locked = client.split('private Result executeLocked(String scriptName, String arguments, long timeoutSeconds) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('!"system_eq.sh".equals(scriptName) || !arguments.startsWith("set")', locked)
        self.assertIn('finally { WRITING.decrementAndGet(); }', locked)

    def test_overlay_save_names_and_never_duplicates(self):
        panel = (SRC / 'SystemEqPanel.java').read_text()
        save = panel.split('static String saveFromOverlay(', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(save.index('saved.find(value)'), save.index('saved.put(name, value)'))
        self.assertIn('"Custom " + number', save)
        self.assertIn('LIBRARY_CHANGES.incrementAndGet();', save)
        activity = (SRC / 'MainActivity.java').read_text()
        self.assertLess(activity.index('systemEqPanel.reloadLibraryIfChanged();'),
                        activity.index('systemEqPanel.resyncIfChanged();'))
        overlay = (SRC / 'OverlayEq.java').read_text()
        self.assertIn('SystemEqPanel.saveFromOverlay(preferences, shown())', overlay)
        self.assertIn('Button save = quiet(Ui.chip(context, "Save"));', overlay)

    def test_sample_stops_off_its_page_and_the_report_shows_progress_where_pressed(self):
        activity = (SRC / 'MainActivity.java').read_text()
        page = activity.split('private void showPage(int target) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (target != PAGE_EQUALIZER && systemEqPanel != null', page)
        self.assertIn('stopSample("");', page)
        report = activity.split('private void collectCompatibilityReport() {', 1)[1]
        self.assertLess(report.index('compatibilityButton.setText("Collecting… about a minute");'),
                        report.index('worker.execute('))
        self.assertIn('compatibilityButton.setText("Export compatibility report");', report)

    def test_overview_asks_for_apply_after_an_update(self):
        activity = (SRC / 'MainActivity.java').read_text()
        self.assertIn('} else if ("0".equals(status.get("module_current"))) {', activity)
        self.assertIn('|| precisionMismatch || "0".equals(status.get("module_current"));', activity)

    def test_import_result_is_a_dialog_to_read(self):
        activity = (SRC / 'MainActivity.java').read_text()
        imported = activity.split('private void finishPresetImport(final Uri source) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertNotIn('notice(', imported)
        self.assertEqual(imported.count('showResult('), 3)
        result = activity.split('private void showResult(String title, String text) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('Ui.label(this, text, 15, Ui.TEXT)', result)
        self.assertIn('"OK"', result)

    def test_overlay_save_reaches_the_open_page_and_a_long_write_goes_stale(self):
        panel = (SRC / 'SystemEqPanel.java').read_text()
        save = panel.split('static String saveFromOverlay(', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(save.index('LIBRARY_CHANGES.incrementAndGet();'), save.index('page.reloadLibraryIfChanged();'))
        tile = (SRC / 'RouteOverlayService.java').read_text()
        wait = tile.split('if (SystemEqPanel.OVERLAY_WRITING.get() > 0 || RootClient.writing()) {', 1)[1].split('return;', 1)[0]
        self.assertIn('answeredAt > STALE_AFTER_MS', wait)
        self.assertIn('RouteOverlayStatus.stale()', wait)

    def test_owner_round_after_41e5af61(self):
        activity = (SRC / 'MainActivity.java').read_text()
        # After an update the Overview card applies, and Apply then offers the restart.
        # In the status block, in place of Refresh (owner, 2026-12-10), not in a card of its own.
        # 0.8.1 (owner, 2026-12-14): one box and one button. The status block's button is the next step
        # (Apply and restart, Apply selections, Restart device now) in place of Refresh; no second card.
        self.assertIn('inspectButton.setText("apply_restart".equals(next) ? "Apply and restart" : "apply".equals(next) ? "Apply selections"', activity)
        self.assertIn(': "reboot".equals(next) ? "Restart device now" : "Refresh");', activity)
        self.assertIn('perform("apply_restart".equals(action) ? "apply" : action);', activity)
        for gone in ('pendingCard', 'pendingTitle', 'pendingText', 'rebootButton', 'PENDING_APPLY', 'PENDING_RESTART'):
            self.assertNotIn(gone, activity)
        # After an update the update is the reason shown, before "Saved tweaks are not loaded".
        self.assertLess(activity.index('message = "The app was updated. Apply and restart.";'),
                        activity.index('message = "Saved tweaks are not loaded";'))
        # Remove everything: the short name, and the uninstall offered at the end.
        self.assertIn('Ui.button(this, "Remove everything", Ui.BUTTON_DANGER)', activity)
        self.assertNotIn('"Remove everything from this device"', activity)
        finish = activity.split('private void finishRemoveAll() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('Intent.ACTION_DELETE', finish)
        self.assertIn('clearOwnData();', finish)
        resume = activity.split('protected void onResume() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (clearDataOnReturn || getSharedPreferences(EqPrefs.FILE, 0).getBoolean(CLEAR_ON_RETURN, false)) {', resume)
        self.assertIn('.putBoolean(CLEAR_ON_RETURN, true).commit();', finish)
        overlay = (SRC / 'OverlayEq.java').read_text()
        # Save beside the path chips; the user's curves before the built-in ones.
        self.assertLess(overlay.index('paths.addView(save, saveParams);'), overlay.index('Ui.add(panel, paths, 4);'))
        self.assertLess(overlay.index('addCustom(presets, library.name(index), library.value(index));'),
                        overlay.index('addPreset(presets, -1, SystemEqPanel.PRESET_NAMES[index]'))
        self.assertIn('addPreset(row, customChips++, name', overlay)
        # The moving mark of the Equalizer page, driven by the panel's busy state.
        self.assertIn('mark.setWorking(value);', overlay)
        self.assertNotIn('busy = true;', overlay)
        self.assertNotIn('busy = false;', overlay)

    def test_eq_that_could_not_be_switched_back_on_is_said_three_ways(self):
        panel = (SRC / 'SystemEqPanel.java').read_text()
        check = panel.split('private String notSwitchedBackOn(', 1)[1].split('\n    }\n', 1)[0]
        # Only when the user left it on and wants it back; never shortly after a restart.
        self.assertIn('!preferences.getBoolean(EqPrefs.ON_INTENT, false)) return null;', check)
        self.assertIn('if (!preferences.getBoolean(EqPrefs.RESTORE_ON_BOOT, true)) return null;', check)
        self.assertIn('SystemClock.elapsedRealtime() < 120_000', check)
        self.assertIn('Ayaneo updated GameWindow to a version this app does not know yet', check)
        self.assertIn('if (off != null) setState(off, LEVEL_ATTENTION);', panel)
        activity = (SRC / 'MainActivity.java').read_text()
        self.assertIn('setTile(TILE_SPEAKER_EQ, systemEqPanel.tileText(), eqLevel', activity)
        boot = (SRC / 'BootReceiver.java').read_text()
        self.assertIn('} else if (EqPrefs.bootRestoreNeedsAttention(outcome)) {\n            announceOff(app);', boot)
        self.assertIn('.setContentTitle("Speaker EQ is off")', boot)
        # Still the one toast.
        self.assertEqual(boot.count('Toast.makeText('), 1)


if __name__ == '__main__':
    unittest.main()
