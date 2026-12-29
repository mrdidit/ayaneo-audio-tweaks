"""Java texts and choices for the Pocket DS profile, without a device."""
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

public final class DsHarness {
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


class DsClientTests(unittest.TestCase):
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
        harness = directory / 'DsHarness.java'
        harness.write_text(HARNESS)
        cls.classpath = os.pathsep.join([str(directory), str(client.SDK)])
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-cp', cls.classpath,
                        '-d', str(directory), str(harness)], check=True, capture_output=True, timeout=30)

    def invoke(self, *args):
        result = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.DsHarness', *args],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_media_level_option_is_offered_on_the_pocket_ds(self):
        for device, expected in [('ds', 'true|true'), ('smini', 'true|true'), ('unknown', 'false|false'), ('DS', 'false|false')]:
            with self.subTest(device=device):
                self.assertEqual(self.invoke('supported', device), expected)

    def test_media_level_texts_name_the_pocket_ds_reduction(self):
        self.assertEqual(self.invoke('summary', 'ds'), 'Removes the factory −5.5 dB reduction of the Media path.')
        text = self.invoke('help', 'ds')
        self.assertIn('−5.5 dB gain block', text)
        self.assertIn('Games are not changed.', text)
        self.assertNotIn('pregain', text)
        # The S mini and the S2 Pro keep their texts.
        self.assertEqual(self.invoke('summary', 'smini'),
                         'Removes the factory −3 dB reduction of the Media path and −6 dB of the game path.')
        self.assertEqual(self.invoke('summary', 's2pro'), 'Removes the factory −4.5 dB reduction of the Media path.')

    def test_bass_switch_names_ull_only_on_the_pocket_ds(self):
        # No bass cut on its game (Primary) path: the plain ULL texts, as on the DMG.
        self.assertEqual(self.invoke('bass', 'ds'), self.invoke('bass', 'dmg'))
        self.assertNotIn('game', self.invoke('bass', 'ds'))

    def test_game_path_note_and_summary(self):
        primary = 'GameNative and other MMAP games · This firmware: Low latency (Primary).'
        self.assertEqual(self.invoke('gamepath', 'ds', 'primary', 'primary', 'original', 'ull'),
                         f'Game path change selected. Tap Apply selections, then restart.|{primary}|true')
        self.assertEqual(self.invoke('gamepath', 'ds', 'primary', 'ull', 'configured', 'ull'), f'|{primary}|true')

    def test_shown_curve_is_the_dmg_0303_firmware_curve(self):
        # The Pocket DS's volume policy and table are the DMG 0303's files.
        self.assertEqual(self.invoke('curve', 'ds'), self.invoke('curve', 'dmg'))


if __name__ == '__main__':
    unittest.main()
