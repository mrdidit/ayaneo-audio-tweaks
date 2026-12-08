"""Java texts and choices for the Pocket S mini profile, without a device."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import test_factory_dsp_client as client

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r'''package dev.dmgaudio.fix;
import java.util.*;

public final class SminiHarness {
    public static void main(String[] args) {
        Map<String,String> s=new HashMap<>();s.put("device_profile",args[1]);s.put("media_gain_unity_supported","1");
        switch(args[0]){
        case "supported":System.out.print(MainActivity.mediaGainUnitySupported(s)+"|"+MainActivity.knownDevice(args[1]));break;
        case "summary":System.out.print(MainActivity.mediaGainSummary(args[1]));break;
        case "help":System.out.print(MainActivity.mediaGainHelp(args[1]));break;
        case "bass":System.out.print(MainActivity.ullBassSummary(args[1])+"|"+MainActivity.ullBassHelp(args[1]));break;
        case "gamepath":if(!args[2].isEmpty())s.put("game_path_factory",args[2]);s.put("game_path_requested",args[3]);s.put("game_path_state",args[4]);
            System.out.print(MainActivity.gamePathNote(s,args[5])+"|"+(MainActivity.gamePathFactory(s)==null?"none":MainActivity.gamePathSummary(MainActivity.gamePathFactory(s)))
                +"|"+MainActivity.GAME_PATH_HELP.contains("Pocket DMG 0708"));break;
        case "curve":System.out.print(MainActivity.recommendedVolumeCurve(args[1]));break;
        default:throw new IllegalArgumentException("Unknown operation");
        }
    }
}
'''


class SminiClientTests(unittest.TestCase):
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
        harness = directory / 'SminiHarness.java'
        harness.write_text(HARNESS)
        cls.classpath = os.pathsep.join([str(directory), str(client.SDK)])
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-cp', cls.classpath,
                        '-d', str(directory), str(harness)], check=True, capture_output=True, timeout=30)

    def invoke(self, *args):
        result = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.SminiHarness', *args],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_media_level_option_is_offered_on_the_s_mini_only_with_backend_support(self):
        for device, expected in [('smini', 'true|true'), ('dmg', 'true|true'), ('evo', 'true|true'),
                                 ('unknown', 'false|false'), ('', 'false|false')]:
            with self.subTest(device=device):
                self.assertEqual(self.invoke('supported', device), expected)

    def test_media_level_texts_name_the_s_mini_reduction(self):
        self.assertEqual(self.invoke('summary', 'smini'),
                         'Removes the factory −3 dB reduction of the Media path and −6 dB of the game path.')
        self.assertIn('−3 dB gain block', self.invoke('help', 'smini'))
        self.assertIn('−6 dB filter pregain', self.invoke('help', 'smini'))
        # The other devices keep their texts.
        self.assertEqual(self.invoke('summary', 'dmg'), 'Removes the factory −4 dB and −6 dB reductions of the Media path.')
        self.assertEqual(self.invoke('summary', 'evo'), 'Removes the factory −10 / −4 / −3 dB overall reductions.')

    def test_bass_switch_names_the_game_path_on_the_s_mini_only(self):
        self.assertIn('ultra-low-latency audio and on the game path.|', self.invoke('bass', 'smini'))
        self.assertIn('below 300 Hz', self.invoke('bass', 'smini'))
        for device in ('dmg', 'evo'):
            with self.subTest(device=device):
                self.assertTrue(self.invoke('bass', device).startswith(
                    'Removes the factory bass cut on both speakers for ultra-low-latency audio.|'))
                self.assertNotIn('game', self.invoke('bass', device))

    def test_game_path_note_and_summary(self):
        primary = 'GameNative and other MMAP games · This firmware: Low latency (Primary).'
        ull = 'GameNative and other MMAP games · This firmware: Ultra low latency.'
        self.assertEqual(self.invoke('gamepath', 'smini', 'primary', 'primary', 'original', 'ull'),
                         f'Game path change selected. Tap Apply selections, then restart.|{primary}|true')
        self.assertEqual(self.invoke('gamepath', 'smini', 'primary', 'ull', 'pending', 'ull'),
                         f'Restart to load the game path change.|{primary}|true')
        self.assertEqual(self.invoke('gamepath', 'smini', 'primary', 'ull', 'configured', 'ull'), f'|{primary}|true')
        self.assertEqual(self.invoke('gamepath', 'dmg', 'ull', 'ull', 'original', 'ull'), f'|{ull}|true')
        self.assertEqual(self.invoke('gamepath', 'evo', 'ull', 'primary', 'unknown', 'primary'),
                         f'The audio policy file is not one this app knows.|{ull}|true')
        # An older backend sends no factory path: no card, no note.
        self.assertEqual(self.invoke('gamepath', 'dmg', '', 'ull', 'original', 'primary'), '|none|true')

    def test_shown_curve_is_the_firmware_curve(self):
        self.assertEqual(self.invoke('curve', 'smini'), '-44,-40,-34,-28,-24,-20,-16,-12,-8,-6,-4.8,-3.6,-1.8,-0.8,0')
        self.assertEqual(self.invoke('curve', 'evo'), '-56,-52,-48,-44,-40,-36,-32,-28,-24,-20,-16,-12,-8,-4,0')
        self.assertTrue(self.invoke('curve', 'dmg').startswith('-53.26,'))

    def test_about_line_names_the_s_mini(self):
        source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('for Pocket DMG, Pocket EVO and Pocket S mini with Magisk root.', source)


if __name__ == '__main__':
    unittest.main()
