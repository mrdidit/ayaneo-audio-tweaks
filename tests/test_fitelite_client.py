"""Java texts and choices for the Pocket FIT Elite profile, without a device; other devices keep theirs."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import re
import unittest

import test_factory_dsp_client as client

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''package dev.dmgaudio.fix;
import java.util.*;

public final class FitHarness {
    public static void main(String[] args) {
        Map<String,String> s=new HashMap<>();s.put("device_profile",args[1]);
        for(int i=2;i+1<args.length;i+=2)s.put(args[i],args[i+1]);
        String d=args[1];
        switch(args[0]){
        case "texts":System.out.print(MainActivity.ullBassTitle(d)+"|"+MainActivity.ullBassTileName(d)+"|"+MainActivity.ullBassTileHelp(d)
            +"|"+MainActivity.ullBassSummary(d)+"|"+MainActivity.ullBassHelp(d)+"|"+MainActivity.mediaGainSummary(d)+"|"+MainActivity.mediaGainHelp(d));break;
        case "options":System.out.print(MainActivity.gateSupported(s)+"|"+MainActivity.precisionSupported(s)+"|"+MainActivity.knownDevice(d)+"|"+MainActivity.mediaGainUnitySupported(s));break;
        case "gamepath":System.out.print(MainActivity.gamePathSummary("ull",d)+"|"+MainActivity.gamePathSummary("primary",d)
            +"|"+MainActivity.gamePathSummary("ull")+"|"+MainActivity.gamePathSummary("primary"));break;
        case "curve":System.out.print(MainActivity.recommendedVolumeCurve(d));break;
        case "verifyhelp":System.out.print(MainActivity.verifyHelp(d));break;
        case "eqpath":System.out.print(RouteOverlayStatus.eqPath(new java.util.LinkedHashSet<>(java.util.Arrays.asList(args).subList(2,args.length))));break;
        case "countwrite":{long b=SystemEqPanel.WRITES.get();long one=SystemEqPanel.countWrite(b);SystemEqPanel.WRITES.incrementAndGet();long two=SystemEqPanel.countWrite(one);System.out.print(one-b+"|"+two+"|"+(SystemEqPanel.WRITES.get()-b));break;}
        case "blocked":System.out.print(OverlayEq.blocked(s));break;
        case "verifylines":System.out.print(MainActivity.verifyTweakLines(s,"On","A: x · B: y"));break;
        case "verify":System.out.print(LiveDsp.guidedLine(0,false,args[2].replace("\\n","\n"),d)+"|"+LiveDsp.guidedLine(0,false,args[2].replace("\\n","\n")));break;
        default:throw new IllegalArgumentException("Unknown operation");
        }
    }
}
'''
OTHERS = ('dmg', 'evo', 'smini', '')


class FitEliteClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not client.SDK or not shutil.which('java'):
            raise unittest.SkipTest('JDK and Android API 35 SDK required')
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        resource = directory / 'R.java'
        names = sorted({path.stem for path in (ROOT / 'app/src/main/res').glob('drawable*/*')})
        resource.write_text('package dev.dmgaudio.fix; public class R { public static class drawable { '
                            + ' '.join(f'public static final int {name}={index + 1};' for index, name in enumerate(names))
                            + ' }}')
        sources = list((ROOT / 'app/src/main/java').rglob('*.java')) + [resource]
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-cp', str(client.SDK),
                        '-d', str(directory), *map(str, sources)], check=True, capture_output=True, timeout=60)
        harness = directory / 'FitHarness.java'
        harness.write_text(HARNESS)
        cls.classpath = os.pathsep.join([str(directory), str(client.SDK)])
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-cp', cls.classpath,
                        '-d', str(directory), str(harness)], check=True, capture_output=True, timeout=30)

    def invoke(self, *args):
        result = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.FitHarness', *args],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_bass_switch_is_titled_for_the_primary_path_on_the_fit_elite(self):
        title, tile, tile_help, summary, bass_help, *_ = self.invoke('texts', 'fitelite').split('|')
        self.assertEqual((title, tile), ('Disable Primary bass cut', 'Primary bass cut'))
        self.assertIn('Primary', tile_help)
        self.assertIn('Primary', summary)
        self.assertIn('ultra-low-latency audio, which games use, has no bass cut', bass_help)

    def test_other_devices_keep_the_released_titles_and_texts(self):
        for device in OTHERS:
            with self.subTest(device=device):
                title, tile, tile_help, summary, bass_help, gain, gain_help = self.invoke('texts', device).split('|')
                self.assertEqual((title, tile), ('Disable ULL bass cut', 'ULL bass cut'))
                self.assertEqual(tile_help, 'The factory bass cut on ultra-low-latency audio.')
                for text in (summary, bass_help, gain, gain_help):
                    self.assertNotIn('−3.5 dB', text)
                    self.assertNotIn('has no bass cut', text)

    def test_output_options_are_hidden_on_the_fit_elite_only(self):
        self.assertEqual(self.invoke('options', 'fitelite', 'mixer_supported', '0', 'precision_supported', '0',
                                     'media_gain_unity_supported', '1'), 'false|false|true|true')
        self.assertEqual(self.invoke('options', 'fitelite'), 'true|true|true|false')
        for device in OTHERS:
            with self.subTest(device=device):
                # Another profile keeps both options whatever the keys say.
                out = self.invoke('options', device, 'mixer_supported', '0', 'precision_supported', '0')
                self.assertEqual(out.split('|')[:2], ['true', 'true'])

    def test_game_path_summary_changes_on_the_fit_elite_only(self):
        fit_ull, fit_primary, ull, primary = self.invoke('gamepath', 'fitelite').split('|')
        self.assertIn('Native Android games', fit_ull)
        self.assertNotEqual(fit_ull, ull)
        for device in OTHERS:
            with self.subTest(device=device):
                a, b, c, d = self.invoke('gamepath', device).split('|')
                self.assertEqual((a, b), (c, d))

    def test_shown_curve_is_the_firmware_curve(self):
        curve = self.invoke('curve', 'fitelite').split(',')
        self.assertEqual(len(curve), 15)
        backend = ['-46', '-32', '-25.142857143', '-20', '-15.916666667', '-12.285714286', '-9.833333333',
                   '-7.928571429', '-6.014285714', '-4.531428571', '-3.471428571', '-2.3375', '-1.2', '-0.5', '0']
        for shown, exact in zip(curve, backend):
            self.assertAlmostEqual(float(shown), float(exact), delta=0.005)

    def test_verify_says_the_dsp_is_not_readable_on_the_fit_elite(self):
        unsupported = 'eq_supported=0\\neq_status=unsupported\\nerror=unsupported_profile_or_libraries\\nsuccess=0\\n'
        fit, plain = self.invoke('verify', 'fitelite', unsupported).split('|')
        self.assertEqual(fit, 'Primary: the DSP cannot be read on this device yet.')
        self.assertEqual(plain, 'Primary: no speaker path was found playing. Are headphones plugged in?')
        for device in OTHERS:
            with self.subTest(device=device):
                self.assertEqual(self.invoke('verify', device, unsupported).split('|'), [plain, plain])
        # A supported answer on the FIT Elite reads as on any other device.
        fit, plain = self.invoke('verify', 'fitelite', 'eq_supported=1\\nsuccess=1\\n').split('|')
        self.assertEqual(fit, plain)
        # A helper that stopped before reading routes read nothing; only the FIT Elite says so.
        blocked = 'eq_supported=1\\neq_status=blocked\\nerror=journal_or_lock_unavailable\\nsuccess=0\\n'
        fit, plain = self.invoke('verify', 'fitelite', blocked).split('|')
        self.assertEqual(fit, 'Primary: the DSP read could not start; verify again.')
        self.assertEqual(plain, 'Primary: no speaker path was found playing. Are headphones plugged in?')
        for device in OTHERS:
            with self.subTest(device=device):
                self.assertEqual(self.invoke('verify', device, blocked).split('|'), [plain, plain])

    def test_overlay_is_granted_through_root_on_a_supported_device_only(self):
        backend = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        grant = backend.split('    overlay-grant)\n', 1)[1].split(';;\n', 1)[0]
        self.assertIn('is_root || fail', grant)
        self.assertIn('"$(getprop ro.product.device.type)" ||\n            fail', grant)
        self.assertIn('appops set dev.dmgaudio.fix SYSTEM_ALERT_WINDOW allow', grant)
        self.assertEqual(grant.count('appops'), 1)
        self.assertLess(grant.index('select_firmware_profile'), grant.index('appops'))
        self.assertIn('pm grant dev.dmgaudio.fix android.permission.POST_NOTIFICATIONS', grant)
        self.assertEqual(grant.count('pm grant'), 1)
        self.assertLess(grant.index('appops'), grant.index('pm grant'))
        activity = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        request = activity.split('private void requestRouteOverlay() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if ("1".equals(status.get("supported"))) {', request)
        self.assertIn('root.grantOverlay()', request)
        self.assertIn('else openOverlaySettings();', request)
        self.assertTrue(request.rstrip().endswith('openOverlaySettings();'))

    def test_overview_explanation_is_shown_whenever_it_has_text(self):
        # An empty line is hidden; every later text must make it visible again.
        activity = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertEqual(activity.count('explanation.setText('), 1)
        helper = activity.split('private void setExplanation(CharSequence text) {', 1)[1].split('\n    }', 1)[0]
        self.assertIn('explanation.setText(text);', helper)
        self.assertIn('explanation.setVisibility(text == null || text.length() == 0 ? View.GONE : View.VISIBLE);', helper)
        self.assertNotIn('Listen at low volume', activity)

    def test_verify_lists_every_tweak_and_leaves_out_what_the_elite_lacks(self):
        common = ['exact_volume_supported', '1', 'exact_volume_music_state', 'original',
                  'exact_volume_ull_state', 'original', 'game_path_factory', 'ull', 'game_path_mounted', 'ull',
                  'game_path_state', 'original', 'volume_state', 'original', 'gate_state', 'unsupported',
                  'precision_state', 'unsupported']
        fit = self.invoke('verifylines', 'fitelite', 'mixer_supported', '0', 'precision_supported', '0', *common)
        lines = fit.split('\n')
        self.assertEqual([line.split(':')[0] for line in lines],
                         ['Speaker EQ', 'Volume curve', 'Exact volume', 'Game audio path', 'A', 'B'])
        self.assertNotIn('24-bit', fit)
        self.assertNotIn('Idle detector', fit)
        for device in ('dmg', 'evo', 'smini'):
            with self.subTest(device=device):
                other = self.invoke('verifylines', device, 'mixer_supported', '1', 'precision_supported', '1', *common)
                self.assertEqual([line.split(':')[0] for line in other.split('\n')],
                                 ['Speaker EQ', '24-bit output', 'Idle detector', 'Volume curve', 'Exact volume',
                                  'Game audio path', 'A', 'B'])

    def test_playing_the_sample_reads_the_dsp_once_read_only(self):
        activity = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        named = activity.split('private void nameSamplePath(', 1)[1].split('\n    }\n', 1)[0]
        self.assertEqual(named.count('readSampleDsp(run);'), 1)
        self.assertLess(named.index('State.SUPPORTED'), named.index('readSampleDsp(run);'))
        read = activity.split('private void readSampleDsp(final int run) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('root.inspectSystemEq()', read)
        self.assertNotIn('setSystemEq', read)
        self.assertLess(read.index('if (run != sampleRun || !TunePlayer.playing()) return;\n                liveDsp'),
                        read.index('liveDsp = liveDsp.merge('))

    def test_overlay_route_names_one_eq_path_or_none(self):
        self.assertEqual(self.invoke('eqpath', 'x', 'ULL1'), '1')
        self.assertEqual(self.invoke('eqpath', 'x', 'ULL1', 'ULL2'), '1')
        self.assertEqual(self.invoke('eqpath', 'x', 'Primary'), '0')
        self.assertEqual(self.invoke('eqpath', 'x', 'Media'), '2')
        self.assertEqual(self.invoke('eqpath', 'x', 'Primary', 'Media'), '-1')
        self.assertEqual(self.invoke('eqpath', 'x', 'Unknown route'), '-1')
        self.assertEqual(self.invoke('eqpath', 'x'), '-1')

    def test_a_write_between_two_writers_makes_the_later_one_read_again(self):
        # A write that started on the current count sees its own count; one that another write
        # overtook gets -1 and reads the backend before it writes again.
        self.assertEqual(self.invoke('countwrite', 'x'), '1|-1|3')

    def test_overlay_panel_leaves_recovery_to_the_equalizer_page(self):
        self.assertEqual(self.invoke('blocked', 'x', 'eq_restore_required', '1'),
                         'Some EQ settings still need restoring. Open the Equalizer page in the app.')
        self.assertIn('bass test', self.invoke('blocked', 'x', 'eq_pilot_active', '2'))
        self.assertIn('five-band', self.invoke('blocked', 'x', 'eq_layout', 'legacy5', 'eq_enabled', '1'))
        self.assertEqual(self.invoke('blocked', 'x', 'eq_layout', 'ten_paths', 'eq_enabled', '1'), 'null')

    def test_overlay_panel_is_touch_only_and_writes_like_the_equalizer_page(self):
        panel = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/OverlayEq.java').read_text()
        service = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/RouteOverlayService.java').read_text()
        page = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/SystemEqPanel.java').read_text()
        # The cover and panel never take the focus: the game keeps the controller.
        window = service.split('private void openEqPanel() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT', window)
        self.assertIn('FLAG_NOT_FOCUSABLE', window)
        self.assertIn('new FrameLayout.LayoutParams(dp(560), -2, Gravity.CENTER);', window)
        self.assertNotIn('FLAG_NOT_TOUCH_MODAL', window)
        self.assertIn('cover.setOnClickListener(view -> closeEqPanel());', window)
        self.assertIn('Sfx.mute(true);', window)
        closing = service.split('private void closeEqPanel() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('Sfx.mute(false);', closing)
        # A change let go just before closing is still sent; the panel lets go of its worker after.
        self.assertIn('eqPanel.close();', closing)
        self.assertNotIn('eqPanel.dispose();', closing)
        close = panel.split('    void close() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (usable && (pending || anyDirty() || powerDirty)) {', close)
        self.assertIn('if (!busy) write();', close)
        # The open Equalizer page reads again after a panel write, and the app's sample stays open through one.
        self.assertIn('SystemEqPanel.overlayWrote();', panel)
        self.assertEqual(panel.count('SystemEqPanel.OVERLAY_WRITING.incrementAndGet();'), 1)
        self.assertEqual(panel.count('SystemEqPanel.OVERLAY_WRITING.decrementAndGet();'), 2)
        activity = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        sample = activity.split('private void closeSample() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('|| SystemEqPanel.OVERLAY_WRITING.get() > 0;', sample)
        # Touch only unless Controller in the EQ panel is on (owner, 2026-12-11); off by default.
        self.assertIn('fader.setFocusable(padOn());', panel)
        self.assertIn('return preferences.getBoolean(EqPrefs.OVERLAY_CONTROLLER, false);', panel)
        service = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/RouteOverlayService.java').read_text()
        self.assertIn('(pad ? 0 : WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE)', service)
        # All paths, as on the Equalizer page: every path takes the shown setting whole.
        self.assertIn('index == 0 ? "All paths" : SystemEqPanel.PATH_NAMES[index - 1]', panel)
        edited = panel.split('    private void edited() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('for (int index = 1; index < specs.length; index++) specs[index].set(specs[0]);', edited)
        self.assertIn('dirty[0] = dirty[1] = dirty[2] = true;', edited)
        self.assertNotIn('specs[path]', panel)
        self.assertIn('A change made here sets all three paths.', panel)
        # Since 0.12.10 the panel also has a headphone mode, which has no paths and so never shows the warning.
        self.assertIn('allWarning.setVisibility(!headphones && path == ALL && !linked ? View.VISIBLE : View.GONE);', panel)
        self.assertIn('static final float COVER_DIM = 0.35f;', panel)
        self.assertIn('static final float PANEL_OPACITY = 0.9f;', panel)
        # Only the Equalizer page's own write and read commands; nothing else reaches root.
        calls = set(re.findall(r'root\.(\w+)\(', panel))
        # Since 0.12.10 the panel's headphone mode adds the headphone EQ's own two calls, and nothing else.
        self.assertEqual(calls, {'inspectSystemEq', 'setSystemEqV2', 'setSystemEqV3', 'inspectUsbEq', 'setUsbEq'})
        # It reads before its first write, and again after any write it has not seen.
        self.assertIn('private long seenWrites = -1;', panel)
        self.assertIn('final boolean stale = seenWrites != SystemEqPanel.WRITES.get();', panel)
        self.assertIn('if (!usable) { pending = false; finishedClosing(); return; }', panel)
        # The Equalizer page never writes over a change it has not read.
        dispatch = page.split('private void dispatch(boolean inspect) {', 1)[1]
        self.assertLess(dispatch.index('if (!inspect && seenWrites != WRITES.get()) {'), dispatch.index('worker.execute('))
        self.assertIn('seenWrites = inspect ? writesBefore : countWrite(writesBefore);', page)

    def test_route_tile_retries_a_single_failed_read_but_shows_a_repeated_one(self):
        service = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/RouteOverlayService.java').read_text()
        self.assertIn('private static final int FAIL_LIMIT = 1;', service)
        self.assertIn('boolean held = failed && shown && ++failStreak <= FAIL_LIMIT;', service)
        self.assertIn('&& !"Root access required".equals(status.title);', service)
        self.assertIn('android.util.Log.w("AudioTweaks", "Route check failed: exit "', service)
        self.assertIn('handler.postDelayed(refresher, busy && shown ? SHOWN_BUSY_RETRY_MS\n                        : busy || held ? BUSY_RETRY_MS : REFRESH_MS);', service)

    def test_no_ull_bass_cut_wording_on_the_fit_elite(self):
        fit = self.invoke('verifyhelp', 'fitelite')
        self.assertNotIn('ULL bass', fit)
        self.assertNotIn('24-bit', fit)
        self.assertNotIn('idle detector', fit)
        self.assertIn('Primary bass', fit)
        for device in OTHERS:
            with self.subTest(device=device):
                self.assertIn('the ULL bass and Media volume changes, 24-bit output, the idle detector',
                              self.invoke('verifyhelp', device))

    def test_about_line_is_the_released_text(self):
        source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('for Pocket DMG, Pocket EVO and Pocket S mini with Magisk root.', source)
        self.assertNotIn('FIT Elite with Magisk', source)


if __name__ == '__main__':
    unittest.main()
