"""Spectrum bars: band levels of the echo reference as the root helper reads it, the helper's line format,
the per-device gating run through the backend, and the feature kept as a removable module with its own on/off."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import test_expander_backend as backend

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
SDK = ROOT / '.build/sdk'

HARNESS = r'''
package dev.dmgaudio.fix;
public final class SpectrumHarness {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    /** An echo reference frame: signed 16-bit samples of a sine, at a level in dB of full scale. */
    static short[] tone(double hz, int size, double rate, double db) {
        short[] wave = new short[size];
        double amplitude = 32767 * Math.pow(10, db / 20);
        for (int i = 0; i < size; i++) wave[i] = (short) Math.round(amplitude * Math.sin(2 * Math.PI * hz * i / rate));
        return wave;
    }
    public static void main(String[] args) {
        double rate = EchoTap.RATE;
        for (int band = 0; band < Spectrum.BANDS; band++) {
            double[] levels = Spectrum.levels(tone(EqResponse.FREQUENCIES[band], EchoTap.FRAME, rate, 0), rate);
            if (band > 0) check(Math.abs(levels[band]) < 2, "a full-scale sine reads about 0 dB in its band " + band + ": " + levels[band]);
            double[] quiet = Spectrum.levels(tone(EqResponse.FREQUENCIES[band], EchoTap.FRAME, rate, -30), rate);
            if (band > 0) check(Math.abs(quiet[band] + 30) < 3, "a -30 dB sine reads about -30 dB: " + quiet[band]);
            for (int other = 0; other < Spectrum.BANDS; other++) {
                // About 23 Hz per bin: the lowest bands share bins.
                if (band > 1 && Math.abs(other - band) > 2) {
                    check(levels[other] < -40, "and leaves far bands low: band " + other + " " + levels[other]);
                }
            }
        }
        double[] silent = Spectrum.levels(new short[EchoTap.FRAME], rate);
        for (double level : silent) check(level == Spectrum.MEASURED_FLOOR_DB, "silence is measured as the lowest level");
        for (double level : Spectrum.parseLevels(EchoTap.line(silent, 24))) check(level == Spectrum.FLOOR_DB, "and silence is an empty bar, whatever the lift");
        // The echo reference is quiet. The lift comes before the cut: a band at -60 dB, lifted by 24,
        // is a low bar at -36 and not an empty one (the mids and highs were empty on the EVO).
        double[] faint = Spectrum.levels(tone(1000, EchoTap.FRAME, rate, -60), rate);
        check(Math.abs(faint[5] + 60) < 3, "a -60 dB sine is measured as about -60 dB: " + faint[5]);
        double[] lifted = Spectrum.parseLevels(EchoTap.line(faint, 24));
        check(Math.abs(lifted[5] + 36) < 3, "and shown at about -36 dB with a lift of 24: " + lifted[5]);
        check(lifted[9] == Spectrum.FLOOR_DB, "while a band with nothing in it stays empty: " + lifted[9]);
        check(Spectrum.parseLevels(EchoTap.line(faint, 0))[5] == Spectrum.FLOOR_DB, "without a lift it is below the empty bar");
        check(Spectrum.fraction(Spectrum.FLOOR_DB) == 0 && Spectrum.fraction(0) == 1, "bar heights 0 to 1");
        double[] echo = Spectrum.levels(tone(1000, EchoTap.FRAME, rate, -30), rate);
        String line = EchoTap.line(echo, 24);
        double[] parsed = Spectrum.parseLevels(line);
        check(parsed != null && Math.abs(parsed[5] - (echo[5] + 24)) < 0.11, "the helper's line carries the levels with its offset: " + line);
        double[] loud = Spectrum.parseLevels(EchoTap.line(Spectrum.levels(tone(1000, EchoTap.FRAME, rate, 0), rate), 24));
        check(loud[5] == 0 && loud[0] == Spectrum.FLOOR_DB, "and stays between empty and full: " + loud[5] + " " + loud[0]);
        check(Spectrum.parseLevels("error unavailable") == null && Spectrum.parseLevels("ready") == null
                && Spectrum.parseLevels("levels 1 2") == null && Spectrum.parseLevels("levels a b c d e f g h i j") == null,
                "other lines are ignored");
        int top = Spectrum.BANDS - 1;
        check(Spectrum.tilted(-30, top) > -30 && Spectrum.tilted(-30, 0) < -30, "the highs are lifted on screen, the lows lowered");
        check(Spectrum.tilted(Spectrum.FLOOR_DB, top) == Spectrum.FLOOR_DB, "silence stays empty");
        // The user's bars level: the device lift plus it, so a band under the empty bar can come into view.
        check(Spectrum.clampTrim(0) == 0 && Spectrum.clampTrim(99) == 16 && Spectrum.clampTrim(-99) == -16
                && Spectrum.clampTrim(-7) == -7, "the bars level stays within -16..16 dB");
        check(Spectrum.parseLevels(EchoTap.line(faint, 24 + 16))[5] > lifted[5], "a higher bars level raises a bar");
        check(Spectrum.parseLevels(EchoTap.line(faint, 24 - 16))[5] < lifted[5], "and a lower one lowers it");
        check(Spectrum.parseLevels(EchoTap.line(silent, 24 + 16))[5] == Spectrum.FLOOR_DB, "silence stays empty at the highest level");
        // The running helper takes "add" lines; anything else leaves the value alone.
        check(EchoTap.parseAdd("add 12.5", 0) == 12.5 && EchoTap.parseAdd("add -3", 1) == -3, "an add line is taken");
        check(EchoTap.parseAdd("add 500", 0) == 64 && EchoTap.parseAdd("add -500", 0) == -64, "within its range");
        for (String wrong : new String[] {"", "add", "add x", "add NaN", "add 1 2", "offset 5", "levels 1 2", "curve 1"})
            check(EchoTap.parseAdd(wrong, 7) == 7, "another line changes nothing: " + wrong);
        // The backend's curve line: the reference and the mounted curve's 15 steps.
        String curveLine = "curve -9 -59.00 -54.50 -48.00 -41.75 -37.75 -29.50 -24.25 -21.25 -16.50 -14.00 -11.75 -9.50 -6.50 -4.75 -3.00";
        double[] curve = Spectrum.parseCurve(curveLine);
        check(curve != null && curve.length == 16 && curve[0] == -9 && curve[3] == -48 && curve[15] == -3, "the curve line is read");
        check(Spectrum.parseLevels(curveLine) == null && Spectrum.parseCurve(line) == null, "and is not a levels line, nor the other way round");
        for (String wrong : new String[] {"curve -9 -1 -2", curveLine + " 0", curveLine.replace("-3.00", "3.00"),
                curveLine.replace("-59.00", "-159.00"), curveLine.replace("-9 ", "-90 "), curveLine.replace("-3.00", "x"), "ready"})
            check(Spectrum.parseCurve(wrong) == null, "a damaged curve line is refused: " + wrong);
        // Bars follow volume (the default), or no curve: only the bars level's change since the start.
        for (int step = 0; step <= 15; step++) {
            check(Spectrum.added(0, 0, true, curve, step) == 0, "following the volume adds nothing");
            check(Spectrum.added(5, -2, true, curve, step) == 7, "but the bars level's change");
            check(Spectrum.added(5, -2, false, null, step) == 7, "the same where no curve is named");
        }
        // Not following: the step's attenuation is given back, with the reference, up to the limit.
        check(Spectrum.added(0, 0, false, curve, 7) == -9 + 24.25, "step 7 of the curve is given back");
        check(Spectrum.added(0, 0, false, curve, 15) == -9 + 3, "step 15 too");
        check(Spectrum.added(4, 4, false, curve, 3) == -9 + 40, "a low step only up to the limit");
        check(Spectrum.added(6, 0, false, curve, 11) == 6 - 9 + 11.75, "with the bars level on top");
        check(Spectrum.added(0, 0, false, curve, 0) == 0 && Spectrum.added(0, 0, false, curve, 16) == 0
                && Spectrum.added(0, 0, false, curve, -1) == 0, "mute or an unknown step gives nothing back");
        // Whatever the settings, the total stays inside what the helper takes.
        check(16 + 16 + 40 + 40 <= 2 * EchoTap.ADD_MAX_DB, "the largest change fits the helper's range");
        check(EchoTap.HOP < EchoTap.FRAME && Integer.bitCount(EchoTap.FRAME) == 1, "frames overlap, power of two");
        System.out.println("ok");
    }
}
'''


class SpectrumTests(unittest.TestCase):
    def test_band_levels_and_curve(self):
        if not (SDK / 'platforms/android-35/android.jar').exists():
            self.skipTest('Android SDK not present')
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            source = directory / 'src/dev/dmgaudio/fix'
            source.mkdir(parents=True)
            for name in ('Spectrum.java', 'EqResponse.java', 'EchoTap.java', 'EqPrefs.java'):
                shutil.copy(JAVA / name, source / name)
            # Spectrum asks root whether the helper runs here; only the call's shape matters.
            (source / 'RootClient.java').write_text(
                'package dev.dmgaudio.fix; final class RootClient { static final class Result { int exitCode; boolean timedOut; String output = ""; }'
                ' RootClient(android.content.Context c) {}'
                ' Result spectrumTap() { return new Result(); } Process startSpectrumTap(int trim) throws java.io.IOException { return null; } }')
            (source / 'SpectrumHarness.java').write_text(HARNESS)
            classes = directory / 'classes'
            boot = f"{SDK}/build-tools/android-15/core-lambda-stubs.jar:{SDK}/platforms/android-35/android.jar"
            compiled = subprocess.run(['java', 'com.sun.tools.javac.Main', '-source', '8', '-target', '8', '-Xlint:-options',
                                       '-bootclasspath', boot, '-d', str(classes), *map(str, source.glob('*.java'))],
                                      capture_output=True, text=True)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            run = subprocess.run(['java', '-cp', f"{classes}:{SDK}/platforms/android-35/android.jar",
                                  'dev.dmgaudio.fix.SpectrumHarness'], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('ok', run.stdout)

    def test_feature_is_one_removable_module(self):
        view = (JAVA / 'SpectrumView.java').read_text()
        self.assertIn('static final boolean FEATURE = true;', view)
        for name in ('SystemEqPanel.java', 'OverlayEq.java'):
            panel = (JAVA / name).read_text()
            self.assertIn('SpectrumView.FEATURE ? new SpectrumView(', panel)
            self.assertIn('SpectrumView.behind(', panel)
        self.assertIn('if (spectrum != null) SpectrumView.addSetting(', (JAVA / 'SystemEqPanel.java').read_text())
        # The full-screen EQ editor has the bars too (owner, 2026-12-11), behind the same switch.
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('final SpectrumView editorBars = SpectrumView.FEATURE ? new SpectrumView(this) : null;', activity)
        self.assertIn('SpectrumView.behind(this, editorBars, bank, -1, dp(24), dp(22), true)', activity)
        # Off by default: the helper never starts until the user switches the bars on.
        self.assertIn('getBoolean(PREFERENCE, false)', view)
        self.assertNotIn('getBoolean(PREFERENCE, true)', view)
        self.assertNotIn('Toast', view)

    def test_helper_runs_only_on_screen_with_the_screen_on(self):
        view = (JAVA / 'SpectrumView.java').read_text()
        # Pages switch with GONE in one window: aggregated visibility, not window visibility.
        self.assertIn('public void onVisibilityAggregated(boolean isVisible)', view)
        self.assertNotIn('onWindowVisibilityChanged', view)
        self.assertIn('Spectrum.stop(this);', view)
        # An overlay window stays visible with the screen off: the view follows the screen itself,
        # and the overlay panel closes with it.
        self.assertIn('public void onScreenStateChanged(int screenState)', view)
        self.assertIn('boolean wanted = on && !screenOff && ', view)
        service = (JAVA / 'RouteOverlayService.java').read_text()
        self.assertIn('if (screenState == SCREEN_STATE_OFF) post(RouteOverlayService.this::closeEqPanel);', service)

    def test_app_asks_no_audio_permission(self):
        manifest = (ROOT / 'app/src/main/AndroidManifest.xml').read_text()
        self.assertNotIn('RECORD_AUDIO', manifest)
        # The 0.12.7 trial switch that needed this permission and Android's effect is gone (0.12.8).
        self.assertNotIn('MODIFY_AUDIO_SETTINGS', manifest)
        for source in (ROOT / 'app/src/main/java/dev/dmgaudio/fix').glob('*.java'):
            self.assertNotIn('audiofx', source.read_text(), source.name)
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        self.assertNotIn('spectrum-grant', script)
        self.assertNotIn('RECORD_AUDIO', script)
        for name in ('Spectrum.java', 'SpectrumView.java', 'RootClient.java'):
            source = (JAVA / name).read_text()
            self.assertNotIn('Visualizer', source, name)
            self.assertNotIn('spectrum-grant', source, name)


class OverlayRoundTests(unittest.TestCase):
    def test_overlay_follows_delay_eq_writes(self):
        panel = (JAVA / 'OverlayEq.java').read_text()
        self.assertNotIn('queue(EqPrefs.DEFAULT_WRITE_DELAY_MS)', panel)
        # CHANGED in 0.12.11: four, not two. The manual level's slider in the "Preamp" window follows the same
        # delay as a fader, in the same two places (while moved, and when let go).
        self.assertEqual(panel.count('queue(writeDelay());'), 4)
        self.assertIn('return EqPrefs.writeDelayMs(EqPrefs.writeDelaySeconds(preferences));', panel)

    def test_controller_in_the_panel_is_a_setting_off_by_default(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('Ui.toggle(this, "Controller in the EQ panel")', activity)
        self.assertIn('getBoolean(EqPrefs.OVERLAY_CONTROLLER, false)', activity)
        service = (JAVA / 'RouteOverlayService.java').read_text()
        self.assertIn('if (pad) eqPanel.useController();', service)
        self.assertIn('KEYCODE_BUTTON_B', service)
        # Opened by touch, the window is in touch mode: the first D-pad or A press takes the panel's focus.
        # The focus on the cover itself counts as none: A there was a tap that closed the panel
        # (first D-pad press selected the clickable cover; S Mini, 2026-12-11).
        self.assertIn('View focused = findFocus();', service)
        self.assertIn('if ((focused == null || focused == this) && eqPanel != null && pressesIntoPanel(code)) {', service)
        opened = service.split('private void openEqPanel() {', 1)[1].split('windows.addView(cover, params);', 1)[0]
        click = opened.index('cover.setOnClickListener(view -> closeEqPanel());')
        # A clickable view is focusable by default: both are switched off after they are made clickable.
        self.assertGreater(opened.index('cover.setFocusable(false);'), click)
        self.assertIn('cover.setDescendantFocusability(android.view.ViewGroup.FOCUS_AFTER_DESCENDANTS);', opened)
        panel = (JAVA / 'OverlayEq.java').read_text()
        self.assertGreater(panel.index('panel.setFocusable(false);'), panel.index('panel.setClickable(true);'))
        # Whether the game or the panel gets the controller is unchanged.
        self.assertIn('(pad ? 0 : WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE) | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,', opened)
        self.assertIn('faders[0].requestFocusFromTouch();', (JAVA / 'OverlayEq.java').read_text())
        # 0.8.1: Android uses up the first D-pad press to leave touch mode and gives the focus to the
        # window's default view. That is the 31 Hz fader, not the On switch at the top.
        overlay = (JAVA / 'OverlayEq.java').read_text()
        controller = overlay.split('void useController() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertTrue(controller.lstrip().startswith('if (!padOn() || faders.length == 0) return;'))
        self.assertIn('final View first = faders[0];', controller)
        self.assertIn('first.setFocusedByDefault(true);', controller)
        self.assertIn('if (old != null || now == null || now == first || !first.isEnabled() || !first.isShown()) return;', controller)
        self.assertEqual(overlay.count('setFocusedByDefault'), 1)
        # Measured on a Pocket S mini (2026-12-14): in key state the first focus was given out while the
        # faders were still disabled and fell on the close mark. Once the faders are usable the first one
        # takes it, unless the user moved the focus already; the close mark is touch only (B closes).
        self.assertIn('startOnFirst = true;', controller)
        self.assertIn('if (old != null && now != null) startOnFirst = false;', controller)
        start = overlay.split('private void startFocus() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (!startOnFirst || !usable || faders.length == 0 || faders[0] == null) return;', start)
        self.assertIn('if (!startOnFirst || disposed || closing || !first.isEnabled() || !first.isShown()) return;', start)
        self.assertIn('if (first.isFocused() || first.requestFocus()) startOnFirst = false;', start)
        show = overlay.split('private void show() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(show.index('faders[band].setEnabled(usable);'), show.index('startFocus();'))
        close = overlay.split('close.setOnClickListener(view -> host.close());', 1)[1].split('header.addView(close', 1)[0]
        self.assertIn('close.setFocusable(false);', close)
        # The overlay bars have a fixed height, so the presets below them stay on the panel.
        self.assertIn('SpectrumView.behind(context, spectrum, bank, dp(BANK_DP - 32), dp(16), 0, false)',
                      (JAVA / 'OverlayEq.java').read_text())


class ThemeRoundTests(unittest.TestCase):
    def test_theme_change_keeps_the_sound_path_and_the_eq_read(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        pause = activity.split('    @Override protected void onPause() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (!isChangingConfigurations()) Sfx.onScreen(false);', pause)
        # c1fc5cb3 on the EVO logged known=true and still ran the device check: the branches were inverted.
        self.assertIn('if (!known) perform("inspect");\n        else if (!systemEqPanel.restoreLast()) systemEqPanel.refresh();', activity)
        panel = (JAVA / 'SystemEqPanel.java').read_text()
        self.assertIn('last == null || lastInspectWrites != WRITES.get()) return false;', panel)

    def test_tinted_is_the_default_text_colour(self):
        palette = (JAVA / 'Palette.java').read_text()
        self.assertIn('static final String DEFAULT_TEXT_MODE = "tinted";', palette)
        self.assertIn('static final String[] TEXT_MODE_NAMES = {"Tinted", "White", "High contrast"};', palette)
        ui = (JAVA / 'Ui.java').read_text()
        self.assertIn('look.getString("text", Palette.DEFAULT_TEXT_MODE)', ui)


class FaderLookTests(unittest.TestCase):
    def test_eq_fill_is_dim_and_the_cap_small_with_the_touch_area_unchanged(self):
        # The picture cannot be drawn here; these are the sizes and the one place the fill colour is chosen.
        slider = (JAVA / 'BandSlider.java').read_text()
        self.assertIn('static final int CAP_WIDTH_DP = 18, CAP_HEIGHT_DP = 8;', slider)
        self.assertIn('static final float FILL_LIFT = 0.35f;', slider)
        colour = slider.split('static int litColour(boolean enabled, boolean meter) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (!enabled) return Ui.ACCENT_DIM;', colour)
        self.assertIn('return meter ? Ui.ACCENT : Palette.mix(Ui.ACCENT_DIM, Ui.ACCENT, FILL_LIFT);', colour)
        # The grab area is its own fixed size (26 dp above and below the cap, the whole column wide):
        # it does not shrink with the drawn cap.
        touch = slider.split('public boolean onTouchEvent(MotionEvent event) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (Math.abs(grabOffset) > 26 * density) return false;', touch)
        self.assertNotIn('CAP_', touch)
        self.assertNotIn('CAP_', slider.split('float inset()', 1)[1].split('}', 1)[0])


class ScreenPolishTests(unittest.TestCase):
    """Pins for changes that only a device can show: the sources are read, nothing is drawn here."""

    def test_rail_and_pages_share_their_top_and_bottom_edges(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('static final int RAIL_EDGE_DP = 8;', activity)
        self.assertIn('barParams.setMargins(navigationInset, dp(RAIL_EDGE_DP), 0, dp(RAIL_EDGE_DP));', activity)
        self.assertIn('contentParams.setMargins(0, dp(RAIL_EDGE_DP), 0, dp(RAIL_EDGE_DP));', activity)
        # Beside the rail a page adds no gap of its own above or below; upright screens keep theirs.
        self.assertIn('body.setPadding(dp(16), railLayout ? 0 : dp(16), dp(16), railLayout ? 0 : dp(28));', activity)
        self.assertIn('dock.setPadding(dp(16), dp(12), dp(16), railLayout ? 0 : dp(12));', activity)

    def test_overlay_marks_the_preset_the_faders_match(self):
        overlay = (JAVA / 'OverlayEq.java').read_text()
        match = overlay.split('static int[] matching(EqSpec spec, java.util.List<String> custom) {', 1)[1].split('\n    }\n', 1)[0]
        # The same rule as the Equalizer page: one of the user's presets first, else a built-in one.
        self.assertLess(match.index('spec.sameSound(EqSpec.decode(custom.get(index)))'),
                        match.index('java.util.Arrays.equals(SystemEqPanel.PRESETS[index], spec.gains)'))
        values = overlay.split('private void showValues() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('markPreset();', values)  # every fader move and every read passes here
        self.assertIn('builtInChips[index].setSelected(index == match[1]);', overlay)
        self.assertIn('customChipList.get(index).setSelected(index == match[0]);', overlay)

    def test_a_new_look_picked_by_controller_keeps_the_focus_off_the_rail(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        created = activity.split('public void onCreate(Bundle state) {', 1)[1].split('\n    }\n', 1)[0]
        # Before the first draw, after the page is shown: the rail's first entry never takes it.
        self.assertGreater(created.index('rebuildFocus.requestFocus();'), created.index('showPage(state.getInt("page", PAGE_OVERVIEW));'))
        self.assertIn('if (rebuildFocus != null && page == PAGE_SETTINGS && !rebuildFocus.isInTouchMode()) rebuildFocus.requestFocus();', created)
        # A text colour comes back to its own choice, not to the Theme button.
        self.assertIn('for (RadioButton choice : textChoices) if (choice.isChecked()) back = choice;', activity)

    def test_overview_and_menu_say_when_the_eq_needs_the_user(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        shown = activity.split('private void showEqAttention() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('String said = systemEqPanel == null ? null : systemEqPanel.attention();', shown)
        self.assertIn('eqAttention.setVisibility(said == null ? View.GONE : View.VISIBLE);', shown)
        self.assertIn('new int[]{Ui.WARNING, Ui.WARNING}', shown)
        self.assertIn('showEqAttention();', activity.split('private void renderTiles() {', 1)[1][:80])
        panel = (JAVA / 'SystemEqPanel.java').read_text()
        # Not on a device the app does not support right now: Restore filters is refused there (2026-12-20).
        self.assertIn('boolean needsRestore() { return restoreRequired && !restoreWaiting && supported; }', panel)
        self.assertNotIn('"Restore filters" : "Reset flat"', panel)  # Reset flat no longer changes into it


class EchoTapTests(unittest.TestCase):
    setUp = backend.ExpanderBackendTests.setUp
    run_backend = backend.ExpanderBackendTests.run_backend

    # Build id, model and device type as the device reports them, and whether the helper runs there.
    DEVICES = {
        'evo': ('01.00_20250708_private_user', 'Pocket EVO', 'AR07', True),
        'dmg 0303': ('01.00_20260303_private_user', 'Pocket DMG', 'AR02', True),
        'dmg 0708': ('01.00_20250708_private_user', 'Pocket DMG', 'AR02', True),
        's mini': ('01.00_20260123_private_user', 'Pocket S mini', 'AR16', True),
        'ace': ('01.00_20250728_private_user', 'Pocket ACE', 'AR06', True),
        'fit elite': ('01.00_20260409_private_user', 'Pocket FIT Elite', '', True),
        's2 pro': ('01.00_20251126_private_user', 'Pocket S2 Pro', '', True),
        'ds': ('01.00_20261226_private_user', 'Pocket DS', 'AR11', True),
        'unknown build': ('01.00_20991231_private_user', 'Pocket DMG', 'AR02', False),
        'unknown model': ('01.00_20250708_private_user', 'Other', 'AR99', False),
    }

    def check(self, build, model, kind, root=True):
        return self.run_backend(f'''
is_root() {{ return {0 if root else 1}; }}
getprop() {{
    case "$1" in
        ro.build.display.id) printf '%s\\n' {backend.shlex.quote(build)};;
        ro.product.model) printf '%s\\n' {backend.shlex.quote(model)};;
        ro.product.device.type) printf '%s\\n' {backend.shlex.quote(kind)};;
        *) printf 'FORBIDDEN getprop %s\\n' "$1" >&2; exit 99;;
    esac
}}
pm() {{ printf 'FORBIDDEN pm\\n' >&2; exit 99; }}
app_process() {{ printf 'FORBIDDEN app_process\\n' >&2; exit 99; }}
''', dispatcher=True, arguments=('spectrum-tap', 'check'))

    def test_check_answers_per_device(self):
        for name, (build, model, kind, runs) in self.DEVICES.items():
            with self.subTest(device=name):
                result = self.check(build, model, kind)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f'spectrum_tap={1 if runs else 0}\n', result.stdout)
                self.assertIn('success=1', result.stdout)

    def test_check_needs_root_and_exact_arguments(self):
        build, model, kind, _ = self.DEVICES['evo']
        result = self.check(build, model, kind, root=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('spectrum_tap=1', result.stdout)
        for arguments in (('spectrum-tap',), ('spectrum-tap', 'start'), ('spectrum-tap', 'run', 'x')):
            with self.subTest(arguments=arguments):
                result = self.run_backend('is_root() { return 0; }', dispatcher=True, arguments=arguments)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Usage: spectrum-tap check|run', result.stdout + result.stderr)

    def test_bars_level_is_a_whole_number_of_db_within_its_range(self):
        # On a device without the helper a well-formed run answers spectrum_tap=0; a malformed one is refused first.
        build, model, kind, _ = self.DEVICES['unknown model']
        stubs = f'''
is_root() {{ return 0; }}
getprop() {{
    case "$1" in
        ro.build.display.id) printf '%s\\n' {backend.shlex.quote(build)};;
        ro.product.model) printf '%s\\n' {backend.shlex.quote(model)};;
        ro.product.device.type) printf '%s\\n' {backend.shlex.quote(kind)};;
        *) exit 99;;
    esac
}}
pm() {{ printf 'FORBIDDEN pm\\n' >&2; exit 99; }}
app_process() {{ printf 'FORBIDDEN app_process\\n' >&2; exit 99; }}
'''
        for level in ('0', '1', '9', '10', '16', '-1', '-9', '-10', '-16'):
            with self.subTest(level=level):
                result = self.run_backend(stubs, dispatcher=True, arguments=('spectrum-tap', 'run', level))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('spectrum_tap=0\n', result.stdout)
        for level in ('17', '-17', '100', '05', '+5', '1.5', '', ' 5', '5 ', '-', '-0', '5;id', '$(id)', '1e1', 'x'):
            with self.subTest(level=level):
                result = self.run_backend(stubs, dispatcher=True, arguments=('spectrum-tap', 'run', level))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Usage: spectrum-tap check|run', result.stdout + result.stderr)
        for arguments in (('spectrum-tap', 'check', '5'), ('spectrum-tap', 'run', '5', '5')):
            with self.subTest(arguments=arguments):
                result = self.run_backend(stubs, dispatcher=True, arguments=arguments)
                self.assertNotEqual(result.returncode, 0)
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertIn('dev.dmgaudio.fix.EchoTap "$((SPECTRUM_TAP_GAIN + spectrum_trim))"', block)
        # The device lifts and the range together stay inside what the helper accepts.
        self.assertIn('Math.max(-40, Math.min(40, Double.parseDouble(args[0])))', (JAVA / 'EchoTap.java').read_text())
        lifts = [int(value) for value in __import__('re').findall(r'SPECTRUM_TAP_GAIN=(\d+);;', block)]
        self.assertEqual(sorted(set(lifts)), [12, 20, 24])
        self.assertLessEqual(max(lifts) + 16, 40)

    def test_bars_level_slider_is_saved_and_only_moves_the_bars(self):
        spectrum = (JAVA / 'Spectrum.java').read_text()
        view = (JAVA / 'SpectrumView.java').read_text()
        client = (JAVA / 'RootClient.java').read_text()
        self.assertIn('static final String TRIM_PREFERENCE = "spectrum_bars_level_db";', spectrum)
        self.assertIn('static final int TRIM_MAX_DB = 16;', spectrum)
        self.assertIn('getSharedPreferences(EqPrefs.FILE, 0).getInt(TRIM_PREFERENCE, 0)', spectrum)
        # 2026-12-13: the same saved value, now also kept for the running helper's later changes.
        self.assertIn('final int startedTrim = trim(app);', spectrum)
        self.assertIn('new RootClient(app).startSpectrumTap(startedTrim)', spectrum)
        self.assertIn('" spectrum-tap run "\n                + Math.max(-16, Math.min(16, trim)))', client)
        level = view.split('private static void addLevel(', 1)[1].split('static String levelText', 1)[0]
        self.assertIn('Ui.slider(context, Spectrum.TRIM_MAX_DB * 2, true)', level)
        self.assertIn('preferences.edit().putInt(Spectrum.TRIM_PREFERENCE, decibels).apply();', level)
        # 2026-12-13: the helper is no longer restarted for a new level (it dropped the bars each time);
        # the running helper is told instead, see test_running_helper_is_told_instead_of_restarted.
        self.assertNotIn('retune', level)
        self.assertIn('if (!fromUser) return;', level)
        # No toast, no root command of its own, no EQ write.
        for forbidden in ('Toast', 'RootClient', 'submit', 'EqSpec'):
            self.assertNotIn(forbidden, level)

    def test_running_helper_is_told_instead_of_restarted(self):
        spectrum = (JAVA / 'Spectrum.java').read_text()
        helper = (JAVA / 'EchoTap.java').read_text()
        self.assertNotIn('retune', spectrum)
        loop = spectrum.split('private static void run(', 1)[1].split('process.destroy();\n        boolean byItself', 1)[0]
        self.assertIn('final int startedTrim = trim(app);', loop)
        self.assertIn('new RootClient(app).startSpectrumTap(startedTrim)', loop)
        self.assertIn('double wanted = added(trim(app), startedTrim, followsVolume(app), curve, step);', loop)
        self.assertIn('toHelper.write(("add " + Math.round(wanted * 10) / 10.0 + "\\n")', loop)
        self.assertIn('audio.getStreamVolume(android.media.AudioManager.STREAM_MUSIC)', loop)
        # The app only reads the volume; it never sets it, and asks no permission for it.
        for forbidden in ('setStreamVolume', 'adjustStreamVolume', 'adjustVolume', 'registerReceiver'):
            self.assertNotIn(forbidden, spectrum)
        # Each input line still moves the lift; since the visualiser trial the same loop also reads "pcm 1" / "pcm 0".
        self.assertIn('while ((line = lines.readLine()) != null) {\n                    added = parseAdd(line, added);', helper)
        self.assertIn('write(out, line(levels, offset + added));', helper)
        self.assertIn('input.setDaemon(true);', helper)

    def test_follow_volume_switch_is_off_by_default_and_shown_only_where_the_curve_is_named(self):
        # Off by default since 0.8.1 (owner, 2026-12-14); on until 0.8.0.
        spectrum = (JAVA / 'Spectrum.java').read_text()
        view = (JAVA / 'SpectrumView.java').read_text()
        self.assertIn('getBoolean(FOLLOW_PREFERENCE, false)', spectrum)
        self.assertNotIn('getBoolean(FOLLOW_PREFERENCE, true)', spectrum)
        self.assertIn('volumeSupported = lines.contains("spectrum_volume=1");', spectrum)
        follow = view.split('private static android.widget.Switch addFollow(', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('follow.setChecked(preferences.getBoolean(Spectrum.FOLLOW_PREFERENCE, false));', follow)
        self.assertIn('follow.setVisibility(Boolean.TRUE.equals(Spectrum.volumeKnown()) ? VISIBLE : GONE);', follow)
        for forbidden in ('Toast', 'RootClient', 'submit', 'EqSpec'):
            self.assertNotIn(forbidden, follow)

    ACE = ('01.00_20250728_private_user', 'Pocket ACE', 'AR06')
    ACE_BUILT_IN = ('-45 -38.5 -28.571428571 -20 -13.666666667 -10.428571429 -8.566666667 -7.214285714 '
                    '-5.657142857 -4.531428571 -3.528571429 -2.5625 -1.6 -0.8 0')
    CUSTOM = '-59.00,-54.50,-48.00,-41.75,-37.75,-29.50,-24.25,-21.25,-16.50,-14.00,-11.75,-9.50,-6.50,-4.75,-3.00'

    def mounted_curve(self, device, volume, table, custom):
        build, model, kind = device
        matches = f"CUSTOM_VOLUME_CSV={backend.shlex.quote(custom)}; return 0" if custom is not None else 'return 1'
        return self.run_backend(f'''
select_firmware_profile {backend.shlex.quote(build)} {backend.shlex.quote(model)} {backend.shlex.quote(kind)} || exit 98
file_sha256() {{
    case "$1" in
        /vendor/etc/audio_policy_volumes.xml) printf '%s' "{volume}";;
        /vendor/etc/default_volume_tables.xml) printf '%s' "{table}";;
        *) printf 'FORBIDDEN read %s\\n' "$1" >&2; exit 99;;
    esac
}}
custom_volume_mounted_matches() {{ {matches}; }}
if spectrum_mounted_curve; then printf 'named\\n'; else printf 'none\\n'; fi
''')

    def test_mounted_curve_is_named_only_when_it_is_known(self):
        result = self.mounted_curve(self.ACE, '$VOLUME_ORIGINAL', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, self.ACE_BUILT_IN + '\nnamed\n', result.stderr)
        result = self.mounted_curve(self.ACE, 'other', '$TABLE_ORIGINAL', self.CUSTOM)
        self.assertEqual(result.stdout, self.CUSTOM.replace(',', ' ') + '\nnamed\n', result.stderr)
        # Unknown files, a changed firmware table, a device without a built-in curve, a damaged curve.
        for name, arguments in {
            'unknown policy': (self.ACE, 'other', '$TABLE_ORIGINAL', None),
            'changed table': (self.ACE, '$VOLUME_ORIGINAL', 'other', None),
            # Until 2026-12-14 the EVO's stock policy named nothing; it has its own test now. A policy
            # the profile does not know still names nothing.
            'policy of another profile': (self.DEVICES['s mini'][:3], '$VOLUME_FIXED', '$TABLE_ORIGINAL', None),
            'fourteen steps': (self.ACE, 'other', '$TABLE_ORIGINAL', self.CUSTOM.rsplit(',', 1)[0]),
            'sixteen steps': (self.ACE, 'other', '$TABLE_ORIGINAL', self.CUSTOM + ',0'),
            'above zero': (self.ACE, 'other', '$TABLE_ORIGINAL', self.CUSTOM.replace('-3.00', '3.00')),
            'too low': (self.ACE, 'other', '$TABLE_ORIGINAL', self.CUSTOM.replace('-59.00', '-159.00')),
            'not a number': (self.ACE, 'other', '$TABLE_ORIGINAL', self.CUSTOM.replace('-3.00', 'x')),
            'empty': (self.ACE, 'other', '$TABLE_ORIGINAL', ''),
        }.items():
            with self.subTest(case=name):
                result = self.mounted_curve(*arguments)
                self.assertEqual(result.stdout, 'none\n', result.stderr)

    FIT = ('01.00_20260409_private_user', 'Pocket FIT Elite', '')
    FIT_BUILT_IN = ('-46 -32 -25.142857143 -20 -15.916666667 -12.285714286 -9.833333333 -7.928571429 '
                    '-6.014285714 -4.531428571 -3.471428571 -2.3375 -1.2 -0.5 0')

    def test_fit_elite_bars_use_its_own_line_and_its_firmware_curve(self):
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        # One exact line each, for this firmware only; the ACE's lines stay as they were.
        self.assertEqual(block.count('fitelite0409'), 2)
        self.assertIn('                fitelite:fitelite0409) SPECTRUM_TAP_GAIN=12;;\n', block)
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != fitelite:fitelite0409 ] || SPECTRUM_VOLUME_REFERENCE=-8\n',
                      block)
        self.assertIn('                ace:ace0728) SPECTRUM_TAP_GAIN=12;;\n', block)
        result = self.mounted_curve(self.FIT, '$VOLUME_ORIGINAL', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, self.FIT_BUILT_IN + '\nnamed\n', result.stderr)
        for name, arguments in {'unknown policy': (self.FIT, 'other', '$TABLE_ORIGINAL', None),
                                'changed table': (self.FIT, '$VOLUME_ORIGINAL', 'other', None)}.items():
            with self.subTest(case=name):
                self.assertEqual(self.mounted_curve(*arguments).stdout, 'none\n')
        # Another build of the same model has no bars and no volume line.
        result = self.check('01.00_20991231_private_user', 'Pocket FIT Elite', '')
        self.assertIn('spectrum_tap=0\n', result.stdout)
        self.assertNotIn('spectrum_volume', result.stdout)

    S2PRO = ('01.00_20251126_private_user', 'Pocket S2 Pro', '')

    def test_s2_pro_bars_use_its_own_line_and_follow_a_custom_curve(self):
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        # One exact line each, for this firmware only; the other devices' lines stay as they were.
        self.assertEqual(block.count('s2pro1126'), 2)
        self.assertIn('                s2pro:s2pro1126) SPECTRUM_TAP_GAIN=12;;\n', block)
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != s2pro:s2pro1126 ] || SPECTRUM_VOLUME_REFERENCE=-8\n',
                      block)
        self.assertIn('                fitelite:fitelite0409) SPECTRUM_TAP_GAIN=12;;\n', block)
        self.assertIn('                ace:ace0728) SPECTRUM_TAP_GAIN=12;;\n', block)
        custom = '-46.00,-33.00,-26.75,-21.75,-18.00,-14.75,-12.25,-10.75,-8.75,-7.50,-6.50,-5.50,-4.75,-4.00,-3.25'
        result = self.mounted_curve(self.S2PRO, 'other', 'other', custom)
        self.assertEqual(result.stdout, custom.replace(',', ' ') + '\nnamed\n', result.stderr)
        # A policy file that is neither the firmware's nor this app's names no curve.
        self.assertEqual(self.mounted_curve(self.S2PRO, 'other', 'other', None).stdout, 'none\n')
        # Another build of the same model has no bars and no volume line.
        result = self.check('01.00_20991231_private_user', 'Pocket S2 Pro', '')
        self.assertIn('spectrum_tap=0\n', result.stdout)
        self.assertNotIn('spectrum_volume', result.stdout)

    DMG_0708 = ('01.00_20250708_private_user', 'Pocket DMG', 'AR02')
    DMG_0708_STOCK = '-35.833333333 -30 -15 -13.95 -12.725 -11.5 -10.45 -9.225 -8 -4 -3 -2 -1.5 -1 0'
    DMG_RECOMMENDED = ('-53.263157895 -46.631578947 -40 -36.55 -32.525 -28.5 -25.05 -21.025 -17 -14.45 -11.475 '
                       '-8.5 -5.95 -2.975 0')

    @staticmethod
    def android_curve(table):
        """The speaker media curve of a volume table at steps 1..15, by Android's whole-number mapping."""
        import re
        body = re.search(r'name="DEFAULT_DEVICE_CATEGORY_SPEAKER_VOLUME_CURVE">(.*?)</reference>',
                         table.read_text(), re.S).group(1)
        points = [tuple(map(int, p.split(','))) for p in re.findall(r'<point>([^<]+)</point>', body)]
        steps = 1 + points[-1][0] - points[0][0]
        values = []
        for index in range(1, 16):
            x = steps * index // 15
            if x >= points[-1][0]:
                values.append(points[-1][1] / 100)
                continue
            (a, va), (c, vc) = next(pair for pair in zip(points, points[1:]) if pair[0][0] <= x < pair[1][0])
            values.append((va + (vc - va) * (x - a) / (c - a)) / 100)
        return values

    def test_dmg_0708_names_its_stock_recommended_and_custom_curve(self):
        config = ROOT / 'app/src/main/assets/payload/config'
        # The stock curve is what the firmware's own table gives; the same sum gives the ACE's known curve.
        for table, known in ((config / 'default_volume_tables.xml', self.DMG_0708_STOCK),
                             (config / 'ace0728/default_volume_tables.xml', self.ACE_BUILT_IN)):
            for got, want in zip(self.android_curve(table), known.split(), strict=True):
                self.assertAlmostEqual(got, float(want), places=8)
        result = self.mounted_curve(self.DMG_0708, '$VOLUME_ORIGINAL', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, self.DMG_0708_STOCK + '\nnamed\n', result.stderr)
        result = self.mounted_curve(self.DMG_0708, '$VOLUME_FIXED', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, self.DMG_RECOMMENDED + '\nnamed\n', result.stderr)
        result = self.mounted_curve(self.DMG_0708, 'other', '$TABLE_ORIGINAL', self.CUSTOM)
        self.assertEqual(result.stdout, self.CUSTOM.replace(',', ' ') + '\nnamed\n', result.stderr)
        for name, arguments in {'unknown policy': (self.DMG_0708, 'other', '$TABLE_ORIGINAL', None),
                                'stock policy, changed table': (self.DMG_0708, '$VOLUME_ORIGINAL', 'other', None),
                                # The same files on the other firmware and on the EVO name nothing new.
                                's mini recommended': (self.DEVICES['s mini'][:3], '$VOLUME_FIXED',
                                                       '$TABLE_ORIGINAL', None),
                                'dmg 0303 recommended': (self.DEVICES['dmg 0303'][:3], '$VOLUME_FIXED',
                                                         '$TABLE_ORIGINAL', None)}.items():
            with self.subTest(case=name):
                self.assertEqual(self.mounted_curve(*arguments).stdout, 'none\n')
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != dmg:0708 ] || SPECTRUM_VOLUME_REFERENCE=-14\n', block)
        self.assertIn('                dmg:0708) SPECTRUM_TAP_GAIN=20;;\n', block)

    EVO_STOCK = '-34.736842105 -27.368421053 -20 -18.5 -16.75 -15 -13.5 -11.75 -10 -8.2 -6.1 -4 -2.5 -0.75 0'
    EVO_RECOMMENDED = '-56 -52 -48 -44 -40 -36 -32 -28 -24 -20 -16 -12 -8 -4 0'

    def test_evo_names_its_stock_recommended_and_custom_curve(self):
        evo = self.DEVICES['evo'][:3]
        table = ROOT / 'app/src/main/assets/payload/config/evo0708/default_volume_tables.xml'
        # The firmware's table, step by step; its last step is +1 dB and is written as 0.
        computed = self.android_curve(table)
        self.assertAlmostEqual(computed[-1], 1.0, places=8)
        for got, want in zip(computed[:-1] + [0.0], self.EVO_STOCK.split(), strict=True):
            self.assertAlmostEqual(got, float(want), places=8)
        result = self.mounted_curve(evo, '$VOLUME_ORIGINAL', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, self.EVO_STOCK + '\nnamed\n', result.stderr)
        result = self.mounted_curve(evo, '$VOLUME_FIXED', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, self.EVO_RECOMMENDED + '\nnamed\n', result.stderr)
        result = self.mounted_curve(evo, 'other', '$TABLE_ORIGINAL', self.CUSTOM)
        self.assertEqual(result.stdout, self.CUSTOM.replace(',', ' ') + '\nnamed\n', result.stderr)
        for name, arguments in {'unknown policy': (evo, 'other', '$TABLE_ORIGINAL', None),
                                'stock policy, changed table': (evo, '$VOLUME_ORIGINAL', 'other', None),
                                'dmg 0303 recommended': (self.DEVICES['dmg 0303'][:3], '$VOLUME_FIXED',
                                                         '$TABLE_ORIGINAL', None),
                                's mini recommended': (self.DEVICES['s mini'][:3], '$VOLUME_FIXED',
                                                       '$TABLE_ORIGINAL', None)}.items():
            with self.subTest(case=name):
                self.assertEqual(self.mounted_curve(*arguments).stdout, 'none\n')
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != evo:evo0708 ] || SPECTRUM_VOLUME_REFERENCE=-21\n', block)
        self.assertIn('                evo:*) SPECTRUM_TAP_GAIN=24;;\n', block)

    def test_pocket_ds_bars_follow_its_firmware_curve(self):
        # Measured 2026-12-28 with music at steps 2 and 8; the DS keeps its firmware's curve.
        ds = self.DEVICES['ds'][:3]
        dmg = '-53.263157895 -46.631578947 -40 -36.55 -32.525 -28.5 -25.05 -21.025 -17 -14.45 -11.475 -8.5 -5.95 -2.975 0'
        result = self.mounted_curve(ds, '$VOLUME_ORIGINAL', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, dmg + '\nnamed\n', result.stderr)
        for name, arguments in {'unknown policy': (ds, 'other', '$TABLE_ORIGINAL', None),
                                'changed table': (ds, '$VOLUME_ORIGINAL', 'other', None)}.items():
            with self.subTest(case=name):
                self.assertEqual(self.mounted_curve(*arguments).stdout, 'none\n')
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != ds:ds1226 ] || SPECTRUM_VOLUME_REFERENCE=-14\n', block)
        self.assertIn('                ds:ds1226) SPECTRUM_TAP_GAIN=20;;\n', block)
        result = self.check('01.00_20991231_private_user', 'Pocket DS', 'AR11')
        self.assertIn('spectrum_tap=0\n', result.stdout)

    SMINI_BUILT_IN = '-44 -40 -34 -28 -24 -20 -16 -12 -8 -6 -4.8 -3.6 -1.8 -0.8 0'

    def test_s_mini_bars_follow_its_firmware_or_custom_curve(self):
        smini = self.DEVICES['s mini'][:3]
        result = self.mounted_curve(smini, '$VOLUME_ORIGINAL', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout, self.SMINI_BUILT_IN + '\nnamed\n', result.stderr)
        result = self.mounted_curve(smini, 'other', '$TABLE_ORIGINAL', self.CUSTOM)
        self.assertEqual(result.stdout, self.CUSTOM.replace(',', ' ') + '\nnamed\n', result.stderr)
        for name, arguments in {'unknown policy': (smini, 'other', '$TABLE_ORIGINAL', None),
                                'changed table': (smini, '$VOLUME_ORIGINAL', 'other', None)}.items():
            with self.subTest(case=name):
                self.assertEqual(self.mounted_curve(*arguments).stdout, 'none\n')
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != smini:smini0123 ] || SPECTRUM_VOLUME_REFERENCE=-15\n',
                      block)
        self.assertIn('                smini:*) SPECTRUM_TAP_GAIN=24;;\n', block)
        # Another S mini build has no profile, so neither bars nor a volume line.
        result = self.check('01.00_20991231_private_user', 'Pocket S mini', 'AR16')
        self.assertIn('spectrum_tap=0\n', result.stdout)
        self.assertNotIn('spectrum_volume', result.stdout)

    def test_dmg_0303_bars_follow_its_firmware_or_custom_curve(self):
        dmg = self.DEVICES['dmg 0303'][:3]
        result = self.mounted_curve(dmg, '$VOLUME_ORIGINAL', '$TABLE_ORIGINAL', None)
        self.assertEqual(result.stdout.splitlines()[-1], 'named', result.stderr)
        self.assertEqual(len(result.stdout.split()), 16)
        result = self.mounted_curve(dmg, 'other', '$TABLE_ORIGINAL', self.CUSTOM)
        self.assertEqual(result.stdout, self.CUSTOM.replace(',', ' ') + '\nnamed\n', result.stderr)
        for name, arguments in {'unknown policy': (dmg, 'other', '$TABLE_ORIGINAL', None),
                                'changed table': (dmg, '$VOLUME_ORIGINAL', 'other', None)}.items():
            with self.subTest(case=name):
                self.assertEqual(self.mounted_curve(*arguments).stdout, 'none\n')
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != dmg:0303 ] || SPECTRUM_VOLUME_REFERENCE=-14\n', block)
        self.assertIn('                dmg:0303) SPECTRUM_TAP_GAIN=20;;\n', block)

    def test_only_measured_devices_take_the_volume_out_of_the_bars(self):
        for name, (build, model, kind, runs) in self.DEVICES.items():
            with self.subTest(device=name):
                result = self.check(build, model, kind)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                if name in ('ace', 'fit elite', 'dmg 0708', 'evo', 's mini', 'dmg 0303', 's2 pro', 'ds'):
                    self.assertIn('spectrum_volume=1\n', result.stdout)
                else:
                    self.assertNotIn('spectrum_volume=1', result.stdout)
                    self.assertEqual('spectrum_volume=0\n' in result.stdout, runs)
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertEqual(block.count('SPECTRUM_VOLUME_REFERENCE='), 9)
        self.assertIn('[ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != ace:ace0728 ] || SPECTRUM_VOLUME_REFERENCE=-9\n', block)
        self.assertIn("printf 'curve %s %s\\n' \"$SPECTRUM_VOLUME_REFERENCE\" \"$spectrum_curve\"", block)
        curve = script.split('spectrum_mounted_curve() {', 1)[1].split('\n}\n', 1)[0]
        for forbidden in ('mount', ' rm ', 'cp ', '>', 'settings', 'cmd '):
            self.assertNotIn(forbidden, curve.replace('$i + 0 > 0', '').replace('NF; i++', '')
                             .replace('custom_volume_mounted_matches', ''))

    def test_helper_reads_only_and_ends_with_its_reader(self):
        helper = (JAVA / 'EchoTap.java').read_text()
        self.assertIn('public final class EchoTap', helper)
        self.assertIn('ECHO_REFERENCE = 1997', helper)
        self.assertIn('catch (IOException readerGone)', helper)
        self.assertNotIn('AudioTrack', helper)
        self.assertNotIn('FileOutputStream(new', helper)
        self.assertIn('SystemClock.elapsedRealtime()', helper)
        self.assertNotIn('currentTimeMillis', helper)
        spectrum = (JAVA / 'Spectrum.java').read_text()
        self.assertIn('tap.destroy();', spectrum)
        # Only a clean answer of the backend is remembered, and the helper starts off the main thread.
        self.assertIn('if (result.timedOut || result.exitCode != 0) return false;', spectrum)
        self.assertIn('new Thread(() -> run(app, mine), "spectrum-tap").start();', spectrum)
        script = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        block = script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0]
        self.assertIn('/data/app/*/dev.dmgaudio.fix-*/base.apk)', block)
        self.assertIn('exec app_process /system/bin dev.dmgaudio.fix.EchoTap', block)


if __name__ == '__main__':
    unittest.main()
