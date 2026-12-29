"""The factory DSP tiles' live readback, parsed from real helper output lines on a host JVM.

Active is claimed only from a "state" line, which the helper prints when the
filter parameters it read from the running DSP equal a state built on the
mounted calibration's factory baseline (tools/native/eq_engine.h). Nothing is
read without playback on the path, without root, or on a failed check, and the
Pocket EVO's Media switch is never readable this way.
"""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [ROOT / 'app/src/main/java/dev/dmgaudio/fix/LiveDsp.java',
           ROOT / 'app/src/main/java/dev/dmgaudio/fix/RouteOverlayStatus.java']
ENGINE = ROOT / 'tools/native/eq_engine.h'
SYSTEM_EQ = ROOT / 'tools/native/system_eq.c'


def get(session, profile):
    return (f'json={{"op":"get","session":{session},"profile":"{profile}","miid":17142,"pid":134221862,'
            f'"rc":0,"valid":true,"payload_hex":"01000000"}}\n')


def state(session, path, kind=0):
    return (f'json={{"op":"state","session":{session},"path":"{path}","known":1,"kind":{kind},'
            f'"modified":false,"pending":false}}\n')


def answer(*lines, device='dmg0708', flags=0, supported=1, error='none', success=1, active=None):
    body = ''.join(lines)
    count = body.count('"op":"state"') if active is None else active
    return (body + f'eq_supported={supported}\neq_active_count={count}\neq_changed_count=0\neq_unknown_count=0\n'
            f'eq_paths=\neq_device_profile={device}\neq_factory_flags={flags}\neq_status=checked\n'
            f'error={error}\nsuccess={success}\neq_enabled=1\n')


class LiveDspTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('A host JDK is needed for the live readback checks')
        cls.compiled = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.compiled.cleanup)
        classes = Path(cls.compiled.name)
        harness = classes / 'LiveDspHarness.java'
        # Each argument pair is one answer (exit code, file of output); answers merge in order.
        harness.write_text('''package dev.dmgaudio.fix;
import java.nio.file.*;
public final class LiveDspHarness {
 public static void main(String[] args) throws Exception {
  if(args.length>0&&args[0].equals("guided")){
   String out=new String(Files.readAllBytes(Paths.get(args[2])),"UTF-8");
   System.out.print(LiveDsp.guidedLine(Integer.parseInt(args[1]),Boolean.parseBoolean(args[3]),out));
   return;
  }
  LiveDsp live=LiveDsp.none();
  for(int i=0;i+2<args.length+1;i+=3){
   String out=new String(Files.readAllBytes(Paths.get(args[i+1])),"UTF-8");
   live=live.merge(LiveDsp.parse(Integer.parseInt(args[i]),out,Boolean.parseBoolean(args[i+2])));
  }
  System.out.print(live.ullBass()+" "+live.ullWhy()+" "+live.mediaGain()+" "+live.mediaWhy()+"\\n"+live.summary());
 }
}''', encoding='utf-8')
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(classes), *map(str, SOURCES), str(harness)],
                       capture_output=True, text=True, check=True, timeout=30)
        cls.classpath = str(classes)
        cls.files = classes

    def read(self, *answers):
        arguments = []
        for index, item in enumerate(answers):
            exit_code, output, timed_out = item if isinstance(item, tuple) else (0, item, False)
            path = self.files / f'answer{index}.txt'
            path.write_text(output, encoding='utf-8')
            arguments += [str(exit_code), str(path), str(timed_out).lower()]
        result = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.LiveDspHarness', *arguments],
                                capture_output=True, text=True, check=True, timeout=10)
        first, summary = result.stdout.split('\n', 1)
        return tuple(first.split()), summary

    def guided(self, group, output, timed_out=False):
        path = self.files / 'guided.txt'
        path.write_text(output, encoding='utf-8')
        return subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.LiveDspHarness', 'guided',
                               str(group), str(path), str(timed_out).lower()],
                              capture_output=True, text=True, check=True, timeout=10).stdout

    def test_guided_verify_names_each_path_the_muted_sample_reached(self):
        self.assertEqual(self.guided(0, answer(state(1, 'primary'), get(1, 'primary'))), 'Primary: read from DSP.')
        self.assertEqual(self.guided(1, answer(get(1, 'primary'), get(2, 'ull1'))), 'ULL: read from DSP.')
        self.assertEqual(self.guided(2, answer(state(3, 'media_deep_buffer'))), 'Media: read from DSP.')
        # The 0303 and the S mini with games on Primary have no ULL path open to read.
        self.assertIn('games use the Primary path', self.guided(1, answer(get(1, 'primary'))))
        self.assertIn('headphones', self.guided(0, answer()))
        self.assertIn('played the sample on Primary instead', self.guided(2, answer(get(1, 'primary'))))
        self.assertIn('busy', self.guided(0, 'eq_supported=1\noperation_busy=1\nsuccess=0\n'))
        self.assertIn('too long', self.guided(2, '', timed_out=True))

    def test_nothing_is_read_before_a_check(self):
        self.assertEqual(self.read()[0], ('NOT_READ', 'NOT_CHECKED', 'NOT_READ', 'NOT_CHECKED'))

    def test_state_lines_are_readbacks_of_the_flags_the_helper_selected(self):
        ull = get(125, 'ull1') + state(125, 'ull1')
        media = get(126, 'media_shared') + state(126, 'media_shared')
        for flags, expected in [(0, ('FACTORY', 'NONE', 'FACTORY', 'NONE')),
                                (8, ('ACTIVE', 'NONE', 'FACTORY', 'NONE')),
                                (16, ('FACTORY', 'NONE', 'ACTIVE', 'NONE')),
                                (24 | 4, ('ACTIVE', 'NONE', 'ACTIVE', 'NONE'))]:
            for device in ('dmg0708', 'dmg0303'):
                with self.subTest(flags=flags, device=device):
                    self.assertEqual(self.read(answer(ull, media, device=device, flags=flags))[0], expected)
        self.assertEqual(self.read(answer(get(9, 'ull2') + state(9, 'ull2', 4), flags=8))[0][:2], ('ACTIVE', 'NONE'))
        _, summary = self.read(answer(ull, media, flags=24))
        self.assertTrue(summary.startswith('ULL bass cut: bypass, read from DSP · Media gain: 0 dB (part read), read from DSP'),
                        summary)

    def test_no_playback_on_a_path_is_not_a_readback(self):
        self.assertEqual(self.read(answer(flags=24, active=0))[0], ('NOT_READ', 'NO_PLAYBACK', 'NOT_READ', 'NO_PLAYBACK'))
        reading, summary = self.read(answer(get(1, 'primary') + state(1, 'primary'), flags=24))
        self.assertEqual(reading, ('NOT_READ', 'NO_PLAYBACK', 'NOT_READ', 'NO_PLAYBACK'))
        self.assertIn('not read, no ULL playback during the last check', summary)
        self.assertIn('not read, no Media playback during the last check', summary)

    def test_a_read_that_did_not_match_any_known_state_is_a_failed_check(self):
        # Four valid reads but no state line: the live filters are not what the loaded file says.
        out = answer(get(125, 'ull1') * 4 + get(126, 'media_shared') * 4, flags=24, error='unknown_parameter_state',
                     success=0, active=2)
        self.assertEqual(self.read((7, out, False))[0], ('NOT_READ', 'FAILED', 'NOT_READ', 'FAILED'))

    def test_smini_game_stage_reads_both_switches(self):
        game = get(40, 'primary') + state(40, 'primary')
        for flags, expected in [(0, ('FACTORY', 'NONE', 'FACTORY', 'NONE')),
                                (8, ('ACTIVE', 'NONE', 'FACTORY', 'NONE')),
                                (16, ('FACTORY', 'NONE', 'ACTIVE', 'NONE')),
                                (31, ('ACTIVE', 'NONE', 'ACTIVE', 'NONE'))]:
            with self.subTest(flags=flags):
                self.assertEqual(self.read(answer(game, device='smini0123', flags=flags))[0], expected)
        # A ULL route alone reads the bass switch; the S mini's Media stage is not its Media switch.
        reading, summary = self.read(answer(get(2, 'ull1') + state(2, 'ull1') + get(3, 'media_shared')
                                            + state(3, 'media_shared'), device='smini0123', flags=24))
        self.assertEqual(reading, ('ACTIVE', 'NONE', 'NOT_READ', 'FAILED'))
        _, summary = self.read(answer(game, device='smini0123', flags=24))
        self.assertTrue(summary.startswith('ULL bass cut: bypass, read from DSP · Media gain: 0 dB (part read), read from DSP'),
                        summary)
        idle = self.read(answer(device='smini0123', flags=24, active=0))[1]
        self.assertIn('not read, no ULL or game playback during the last check', idle)

    def test_fit_elite_reads_both_switches_on_primary_only(self):
        game = get(40, 'primary') + state(40, 'primary')
        for flags, expected in [(0, ('FACTORY', 'NONE', 'FACTORY', 'NONE')),
                                (8, ('ACTIVE', 'NONE', 'FACTORY', 'NONE')),
                                (16, ('FACTORY', 'NONE', 'ACTIVE', 'NONE')),
                                (24, ('ACTIVE', 'NONE', 'ACTIVE', 'NONE'))]:
            with self.subTest(flags=flags):
                self.assertEqual(self.read(answer(game, device='fitelite0409', flags=flags))[0], expected)
        # Its ULL stage carries neither switch.
        reading, summary = self.read(answer(get(126, 'ull1') + state(126, 'ull1'), device='fitelite0409', flags=24))
        self.assertEqual(reading[0], 'NOT_READ')
        self.assertIn('Primary bass cut: not read, no Primary playback during the last check', summary)

    def test_factory_lines_read_the_expanders_and_the_media_gain_block(self):
        def factory(session, path, expander, gain=-1):
            return (f'json={{"op":"factory","session":{session},"path":"{path}","expander":{expander},'
                    f'"gain_q13":{gain}}}\n')
        # The S mini's music player read of 2026-12-09: Media expander neutral, Gain at unity.
        media = get(117, 'media_shared') + state(117, 'media_shared', 4) + factory(117, 'media_shared', 1, 8192)
        result = self.read(answer(media, device='smini0123', flags=24))
        self.assertEqual(result[0][2:], ('ACTIVE', 'NONE'))
        self.assertIn('Media gain: 0 dB (part read), read from DSP', result[1])
        self.assertIn('Media expander: off, read from DSP', result[1])
        self.assertIn('Primary expander: not read, no Primary playback', result[1])
        # The EVO's Media switch is now read through its Gain modules; one factory value is enough to say so.
        evo = (get(1, 'media_offload') + state(1, 'media_offload') + factory(1, 'media_offload', 0, 5799)
               + get(2, 'media_deep_buffer') + state(2, 'media_deep_buffer') + factory(2, 'media_deep_buffer', 1, 8192))
        reading, summary = self.read(answer(evo, device='evo0708', flags=16))
        self.assertEqual(reading[2:], ('FACTORY', 'NONE'))
        self.assertIn('Media expander: factory, read from DSP', summary)
        unity = get(1, 'media_shared') + state(1, 'media_shared') + factory(1, 'media_shared', 1, 8192)
        reading, summary = self.read(answer(unity, device='evo0708', flags=16))
        self.assertEqual(reading[2:], ('ACTIVE', 'NONE'))
        self.assertIn('Media gain: 0 dB, read from DSP', summary)
        # The DMG needs both its Gain block and its pregain to agree.
        self.assertEqual(self.read(answer(unity, device='dmg0708', flags=0))[0][2], 'FACTORY')
        self.assertEqual(self.read(answer(unity, device='dmg0708', flags=16))[0][2], 'ACTIVE')
        # Primary and ULL expanders, and an unreadable layout.
        lines = (get(5, 'primary') + state(5, 'primary') + factory(5, 'primary', 1)
                 + get(6, 'ull1') + state(6, 'ull1') + factory(6, 'ull1', -1))
        _, summary = self.read(answer(lines, device='dmg0708', flags=0))
        self.assertIn('Primary expander: off, read from DSP', summary)
        self.assertIn('ULL expander: not read, the last check failed', summary)
        # A look-alike line is not a readback.
        fake = get(5, 'primary') + state(5, 'primary') + 'json={"op":"factory","session":5,"path":"primary","expander":1}\n'
        self.assertIn('Primary expander: not read, the last check failed', self.read(answer(fake, flags=0))[1])
        # An earlier read survives a later check without that path.
        first = answer(media, device='smini0123', flags=24)
        later = answer(device='smini0123', flags=24, active=0)
        self.assertIn('Media expander: off, read from DSP', self.read(first, later)[1])

    def test_pocket_ds_reads_bass_on_ull_only_and_media_level_on_the_gain_block(self):
        def factory(session, path, expander, gain=-1):
            return (f'json={{"op":"factory","session":{session},"path":"{path}","expander":{expander},'
                    f'"gain_q13":{gain}}}\n')
        # Its game (Primary) stage is off at the factory and no switch changes it: a game on the
        # Primary path reads nothing about the bass switch, only its expander.
        game = get(125, 'primary') + state(125, 'primary') + factory(125, 'primary', 1)
        reading, summary = self.read(answer(game, device='ds1226', flags=24))
        self.assertEqual(reading[0], 'NOT_READ')
        self.assertIn('ULL bass cut: not read, no ULL playback', summary)
        for path in ('ull1', 'ull2'):
            ull = get(5, path) + state(5, path) + factory(5, path, 1)
            self.assertEqual(self.read(answer(ull, device='ds1226', flags=8))[0][0], 'ACTIVE', path)
            self.assertEqual(self.read(answer(ull, device='ds1226', flags=0))[0][0], 'FACTORY', path)
        # Media level: the one Gain block, 0 dB or the factory -5.5 dB (4349 in Q13). No pregain part.
        media = get(126, 'media_shared') + state(126, 'media_shared') + factory(126, 'media_shared', 1, 8192)
        reading, summary = self.read(answer(media, device='ds1226', flags=16))
        self.assertEqual(reading[2], 'ACTIVE')
        self.assertIn('Media gain: 0 dB, read from DSP', summary)
        self.assertNotIn('part read', summary)
        stock = get(126, 'media_shared') + state(126, 'media_shared') + factory(126, 'media_shared', 0, 4349)
        self.assertEqual(self.read(answer(stock, device='ds1226', flags=0))[0][2], 'FACTORY')
        # An unknown device name stays refused.
        self.assertEqual(self.read(answer(media, device='ds0822', flags=16))[0][2], 'NOT_READ')

    def test_s2pro_cut_switch_is_read_on_games_and_on_the_media_tuning_filter(self):
        def factory(session, path, expander, gain=-1, tuning=None):
            extra = '' if tuning is None else f',"tuning":{tuning}'
            return (f'json={{"op":"factory","session":{session},"path":"{path}","expander":{expander},'
                    f'"gain_q13":{gain}{extra}}}\n')
        def media(tuning, gain=8192):
            return get(126, 'media_shared') + state(126, 'media_shared', 4) + factory(126, 'media_shared', 1, gain, tuning)
        # Switch on, Media filter flat: the switch is read from the Media path alone.
        reading, summary = self.read(answer(media(1), device='s2pro1126', flags=24))
        self.assertEqual(reading[0], 'ACTIVE')
        self.assertIn('ULL bass cut: bypass, read from DSP', summary)
        self.assertIn('Media gain: 0 dB, read from DSP', summary)
        # Switch off, factory filter: read as factory.
        self.assertEqual(self.read(answer(media(0, 4879), device='s2pro1126', flags=0))[0][0], 'FACTORY')
        # The filter disagrees with the calibration's flag, either way, or is neither: not read, failed.
        for flags, tuning in ((24, 0), (0, 1), (24, -1), (0, -1)):
            reading, summary = self.read(answer(media(tuning), device='s2pro1126', flags=flags))
            self.assertEqual(reading[0], 'NOT_READ', (flags, tuning))
            self.assertIn('ULL bass cut: not read, the last check failed', summary)
        # A disagreeing Media filter outweighs a game path read in the same answer.
        both = get(5, 'primary') + state(5, 'primary') + media(0)
        self.assertEqual(self.read(answer(both, device='s2pro1126', flags=8))[0][0], 'NOT_READ')
        # Games alone read the switch too: the game (Primary) path or a ULL path.
        for path in ('primary', 'ull1', 'ull2'):
            game = get(5, path) + state(5, path) + factory(5, path, 1)
            self.assertEqual(self.read(answer(game, device='s2pro1126', flags=8))[0][0], 'ACTIVE', path)
        # No playback at all: named with all three paths.
        _, summary = self.read(answer(device='s2pro1126', flags=8, active=0))
        self.assertIn('ULL bass cut: not read, no ULL, game or Media playback', summary)
        # The field means nothing on another device.
        reading, _ = self.read(answer(media(1), device='smini0123', flags=8))
        self.assertEqual(reading[0], 'NOT_READ')

    def test_a_later_step_on_another_path_keeps_the_reason_of_the_step_that_read_a_path(self):
        def factory(session, path, expander):
            return (f'json={{"op":"factory","session":{session},"path":"{path}","expander":{expander},'
                    f'"gain_q13":-1}}\n')
        # Verify on the FIT Elite: the Primary step reached Primary but its layout was not read,
        # then the Media step played on Media only. Primary stays "failed", not "no playback".
        primary = answer(get(126, 'primary') + state(126, 'primary', 4) + factory(126, 'primary', -1),
                         device='fitelite0409', flags=31)
        media = answer(get(127, 'media_shared') + state(127, 'media_shared', 4) + factory(127, 'media_shared', 1),
                       device='fitelite0409', flags=31)
        _, summary = self.read(primary, media)
        self.assertIn('Primary expander: not read, the last check failed', summary)
        self.assertIn('ULL expander: not read, no ULL playback', summary)
        self.assertIn('Media expander: off, read from DSP', summary)
        # A read clears the kept reason; another calibration drops it.
        read = answer(get(126, 'primary') + state(126, 'primary', 4) + factory(126, 'primary', 1),
                      device='fitelite0409', flags=31)
        self.assertIn('Primary expander: off, read from DSP', self.read(primary, read, media)[1])
        other = answer(device='fitelite0409', flags=24, active=0)
        self.assertIn('Primary expander: not read, no Primary playback', self.read(primary, other)[1])

    def test_the_helper_reads_the_factory_modules_only(self):
        engine = ENGINE.read_text()
        reader = engine.split('static int read_module(', 1)[1].split('\nstatic ', 1)[0]
        printer = engine.split('static void print_factory_modules(', 1)[1].split('\nstatic ', 1)[0]
        for code in (reader, printer):
            self.assertIsNone(re.search(r'(?<![a-z_])set\(|eq_set_fn|set_one', code))
        self.assertIn('print_factory_modules(&snapshot->id,&snapshot->routes[i],get)', SYSTEM_EQ.read_text())

    def test_evo_media_switch_is_gain_blocks_only_and_never_read(self):
        out = answer(get(1, 'media_shared') + state(1, 'media_shared') + get(2, 'ull1') + state(2, 'ull1'),
                     device='evo0708', flags=24)
        reading, summary = self.read(out)
        self.assertEqual(reading, ('ACTIVE', 'NONE', 'NOT_READ', 'NOT_READABLE'))
        self.assertIn('Media gain: not readable here', summary)

    def test_root_unsupported_timeout_and_untrustworthy_answers_read_nothing(self):
        good = answer(get(125, 'ull1') + state(125, 'ull1'), flags=8)
        for item, why in [
            ((1, 'su: not found\n', False), 'NO_ROOT'),
            ((1, 'error=root_denied\nsuccess=0\n', False), 'NO_ROOT'),
            # RootClient when su cannot start, and system_eq.sh without root.
            ((127, 'error=Could not start the root backend. Magisk root is required.\ndetails=x\n', False), 'NO_ROOT'),
            ((1, 'error=Root is required for speaker EQ\nsuccess=0\n', False), 'NO_ROOT'),
            ((3, answer(supported=0, error='unsupported_profile_or_libraries', success=0), False), 'UNSUPPORTED'),
            ((0, good, True), 'FAILED'),
            ((0, good.replace('eq_device_profile=dmg0708', 'eq_device_profile=other'), False), 'FAILED'),
            ((0, good.replace('eq_factory_flags=8', 'eq_factory_flags=x'), False), 'FAILED'),
            ((0, good.replace('eq_factory_flags=8', 'eq_factory_flags=64'), False), 'FAILED'),
            ((0, good.replace('eq_factory_flags=8\n', ''), False), 'FAILED'),
            ((7, good.replace('error=none', 'error=memory_canary_state_uncertain'), False), 'FAILED'),
            ((7, good.replace('error=none', 'error=profile_or_libraries_changed'), False), 'FAILED'),
        ]:
            with self.subTest(why=why, output=item[1][:60]):
                self.assertEqual(self.read(item)[0], ('NOT_READ', why, 'NOT_READ', why))
        # A state line must be the helper's exact form; a look-alike is not a readback.
        fake = answer('json={"op":"state","session":1,"path":"ull1","known":0,"kind":0}\n', flags=8)
        self.assertEqual(self.read(fake)[0][0], 'NOT_READ')

    def test_an_earlier_readback_survives_a_check_without_that_path_in_the_same_calibration(self):
        first = answer(get(125, 'ull1') + state(125, 'ull1') + get(126, 'media_shared') + state(126, 'media_shared'),
                       flags=24)
        idle = answer(flags=24, active=0)
        self.assertEqual(self.read(first, idle)[0], ('ACTIVE', 'NONE', 'ACTIVE', 'NONE'))
        # Root lost later: nothing is claimed from the earlier read.
        self.assertEqual(self.read(first, (1, 'su: not found\n', False))[0][0], 'NOT_READ')
        # Another calibration (other flags) or device drops it.
        self.assertEqual(self.read(first, answer(flags=8, active=0))[0], ('NOT_READ', 'NO_PLAYBACK', 'NOT_READ', 'NO_PLAYBACK'))
        self.assertEqual(self.read(first, answer(flags=24, device='dmg0303', active=0))[0][0], 'NOT_READ')
        # A newer readback replaces an older one.
        later = answer(get(3, 'ull2') + state(3, 'ull2'), flags=24)
        self.assertEqual(self.read(first, later)[0], ('ACTIVE', 'NONE', 'ACTIVE', 'NONE'))

    def test_the_helper_prints_state_only_after_a_known_state_and_prints_the_flags(self):
        # These are the facts LiveDsp rests on; if the helper changes, this must be revisited.
        source = SYSTEM_EQ.read_text()
        run = source.split('static int run_route(', 1)[1].split('\nstatic ', 1)[0]
        self.assertLess(run.index('if(!known){unknown_count++;return fail_route("unknown_parameter_state");}'),
                        run.index('printf("json={\\"op\\":\\"state\\"'))
        self.assertIn('\\"known\\":%d', run)
        self.assertIn('eq_factory_flags=%u', source)
        engine = ENGINE.read_text()
        known = engine.split('static int known_state(', 1)[1].split('\nstatic ', 1)[0]
        self.assertIn('if(record && record->reserved!=eq_factory_flags)return 0;', known)
        build = engine.split('static int build_state(', 1)[1].split('\nstatic ', 1)[0]
        # The baseline carries the ULL bypass and the selected Media pregain.
        self.assertIn('eq_factory_ull_bypass_config', build)
        self.assertIn('eq_baseline_pregain(profile)', build)
        profiles = (ROOT / 'tools/native/eq_device_profiles.h').read_text()
        self.assertIn('if(profile==EQ_DMG_PROFILE_BASE+3 && (eq_factory_flags&EQ_FACTORY_MEDIA_GAIN_UNITY)){', profiles)
        flags = (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text()
        self.assertIn('#define EQ_FACTORY_ULL_BASS_BYPASS 8u', flags)
        self.assertIn('#define EQ_FACTORY_MEDIA_GAIN_UNITY 16u', flags)


if __name__ == '__main__':
    unittest.main()
