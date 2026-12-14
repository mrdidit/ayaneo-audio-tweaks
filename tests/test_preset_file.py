"""The preset file that carries EQ presets and volume curves between devices.

Compiles the real PresetFile and Library (plain Java) and drives them through a small harness.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
HARNESS = r"""package dev.dmgaudio.fix;
public final class PresetHarness {
 static void check(boolean ok,String what){if(!ok)throw new AssertionError(what);}
 // A stand-in value check: digits and commas only, as a volume curve or gain list would be.
 static final Library.Check CHECK=value->value!=null&&value.matches("[0-9,]+")?value:null;
 public static void main(String[] a){
  Library eq=new Library(CHECK),volume=new Library(CHECK);
  eq.put("Night","1,2,3");eq.put("Loud","9,9,9");volume.put("Soft","4,5");
  String text=PresetFile.write(eq,volume);
  check(text.equals("Ayaneo Audio Tweaks presets 1\n[eq]\nNight\t1,2,3\nLoud\t9,9,9\n[volume]\nSoft\t4,5\n"),"written form: "+text);
  String[] read=PresetFile.read(text);
  check(read!=null&&read[0].equals("Night\t1,2,3\nLoud\t9,9,9\n")&&read[1].equals("Soft\t4,5\n"),"a written file reads back");
  // Windows line ends and a byte-order mark, as a file passed around by hand may have.
  read=PresetFile.read("﻿"+text.replace("\n","\r\n"));
  check(read!=null&&Library.parse(read[0],CHECK).size()==2&&Library.parse(read[1],CHECK).size()==1,"line ends and a mark are tolerated");
  check(PresetFile.read(null)==null&&PresetFile.read("")==null&&PresetFile.read("hello\n[eq]\nA\t1\n")==null,"a file without the first line is refused");
  check(PresetFile.read("Ayaneo Audio Tweaks presets 2\n[eq]\n")==null,"a later format is refused, not guessed at");
  StringBuilder huge=new StringBuilder(PresetFile.HEADER+"\n[eq]\n");while(huge.length()<=PresetFile.MAX_LENGTH)huge.append("A\t1\n");
  check(PresetFile.read(huge.toString())==null,"an oversized file is refused");
  read=PresetFile.read(PresetFile.HEADER+"\nStray\t1\n[eq]\n[volume]\n");
  check(read!=null&&read[0].isEmpty()&&read[1].isEmpty(),"lines outside a section are ignored");
  check(PresetFile.write(new Library(CHECK),new Library(CHECK)).equals(PresetFile.HEADER+"\n[eq]\n[volume]\n"),"empty lists write an empty file");
  // Merging: nothing the user has is replaced.
  Library mine=new Library(CHECK);mine.put("Night","7,7,7");mine.put("Same","9,9,9");
  Library incoming=Library.parse("Night\t1,2,3\nLoud\t9,9,9\nNew\t5\nBad\tx\n",CHECK);
  check(incoming.size()==3,"a value that fails the check never gets in");
  int[] counts=PresetFile.merge(mine,incoming);
  check(counts[0]==2&&counts[1]==1&&counts[2]==0,"two added, one already there: "+counts[0]+","+counts[1]+","+counts[2]);
  check(mine.value(mine.indexOf("Night")).equals("7,7,7"),"the user's own Night is kept");
  check(mine.indexOf("Night 2")>=0&&mine.value(mine.indexOf("Night 2")).equals("1,2,3"),"a taken name gets a number");
  check(mine.indexOf("Loud")<0&&mine.size()==4,"the same setting under another name is not added twice");
  counts=PresetFile.merge(mine,incoming);check(counts[0]==0&&counts[1]==3&&mine.size()==4,"merging twice adds nothing");
  // A long name still gets its number within the length limit.
  Library longNames=new Library(CHECK);longNames.put("123456789012345678","1");
  Library other=new Library(CHECK);other.put("123456789012345678","2");
  counts=PresetFile.merge(longNames,other);
  check(counts[0]==1&&longNames.name(1).equals("1234567890123456 2"),"numbered within the limit: "+longNames.name(1));
  // A full list says so and loses nothing.
  Library full=new Library(CHECK);for(int i=0;i<Library.MAX_ENTRIES;i++)full.put("P"+i,String.valueOf(i));
  Library extra=new Library(CHECK);extra.put("One more","999");
  counts=PresetFile.merge(full,extra);check(counts[0]==0&&counts[2]==1&&full.size()==Library.MAX_ENTRIES,"a full list refuses and keeps its entries");
  // The device and firmware a file was made on: one line before the first section.
  String from=PresetFile.write(eq,volume,"Pocket FIT Elite","01.00_20260409_private_user");
  check(from.equals("Ayaneo Audio Tweaks presets 1\nFrom\tPocket FIT Elite\t01.00_20260409_private_user\n[eq]\nNight\t1,2,3\nLoud\t9,9,9\n[volume]\nSoft\t4,5\n"),"source line: "+from);
  read=PresetFile.read(from);
  check(read!=null&&read[0].equals("Night\t1,2,3\nLoud\t9,9,9\n")&&read[1].equals("Soft\t4,5\n"),"the source line is not a preset");
  String[] src=PresetFile.source(from);
  check(src!=null&&src[0].equals("Pocket FIT Elite")&&src[1].equals("01.00_20260409_private_user"),"source reads back");
  check(PresetFile.source(text)==null,"an older file names no source");
  check(PresetFile.source(PresetFile.HEADER+"\n[eq]\nFrom\tX\tY\n")==null,"a From line inside a section is a preset name, not a source");
  check(PresetFile.source("hello\nFrom\tX\tY\n")==null,"not a preset file");
  check(PresetFile.write(eq,volume,null,"1").equals(text)&&PresetFile.write(eq,volume,"\t\n","1").equals(text),"no line without both values");
  String odd=PresetFile.write(new Library(CHECK),new Library(CHECK),"A\tB\nC","f\u00e9"+"x".repeat(100));
  src=PresetFile.source(odd);
  check(src!=null&&src[0].equals("A B C")&&src[1].length()==PresetFile.MAX_SOURCE&&src[1].startsWith("f x"),"cleaned: "+odd);
  // The import message.
  String[] elite={"Pocket FIT Elite","01.00_20260409_private_user"};
  check(PresetFile.importSource(null,"Pocket DMG","0708").equals("."),"no source, plain end");
  check(PresetFile.importSource(elite,"Pocket FIT Elite","01.00_20260409_private_user").equals(" from a Pocket FIT Elite (firmware 01.00_20260409_private_user)."),"same device");
  check(PresetFile.importSource(elite,"Pocket FIT Elite","01.00_20260501").endsWith("It was made on other firmware."),"other firmware");
  check(PresetFile.importSource(elite,"Pocket DMG","x").endsWith("It was made on another device: the same curve can sound different here."),"other device");
  // The app's settings: a part before the two lists, where versions up to 0.8.0 ignore every line.
  java.util.Map<String,String> mine2=new java.util.LinkedHashMap<>();
  mine2.put("update_check_hour","7");mine2.put("theme",Palette.ALL[1].id);mine2.put("navigation_sounds","0");mine2.put("bars_level_db","-16");
  mine2.put("unknown","1");mine2.put("eq_write_delay_s","11");
  String lines=AppSettings.encode(mine2);
  check(lines.equals("theme\t"+Palette.ALL[1].id+"\nnavigation_sounds\t0\nbars_level_db\t-16\nupdate_check_hour\t7\n"),"only valid entries, in the fixed order: "+lines);
  String withSettings=PresetFile.write(eq,volume,"Pocket DMG","0708",lines);
  check(withSettings.equals(PresetFile.HEADER+"\nFrom\tPocket DMG\t0708\n[settings]\n"+lines+"[eq]\nNight\t1,2,3\nLoud\t9,9,9\n[volume]\nSoft\t4,5\n"),"written form with settings: "+withSettings);
  read=PresetFile.read(withSettings);
  check(read.length==4&&read[3].isEmpty()&&read[0].equals("Night\t1,2,3\nLoud\t9,9,9\n")&&read[1].equals("Soft\t4,5\n")&&read[2].equals(lines),"lists and settings read back");
  check(AppSettings.parse(read[2]).equals(AppSettings.parse(lines))&&AppSettings.parse(lines).size()==4,"settings parse back");
  src=PresetFile.source(withSettings);check(src!=null&&src[0].equals("Pocket DMG"),"the source still reads");
  check(PresetFile.write(eq,volume,"Pocket DMG","0708","").equals(PresetFile.write(eq,volume,"Pocket DMG","0708"))&&PresetFile.write(eq,volume,"Pocket DMG","0708",null).equals(PresetFile.write(eq,volume,"Pocket DMG","0708")),"no settings, no part");
  check(PresetFile.read(text)[2].isEmpty(),"an older file has no settings");
  // What a version up to 0.8.0 does with the new file: every line before [eq] is outside a section.
  String old=withSettings.substring(0,withSettings.indexOf("[eq]"));
  for(String line:old.split("\n"))check(!line.equals("[eq]")&&!line.equals("[volume]"),"nothing before the lists opens a list");
  // A settings part after a list is not one: its lines stay in that list, where the list's own check drops them.
  read=PresetFile.read(PresetFile.HEADER+"\n[eq]\nA\t1\n[settings]\ntheme\tx\n[volume]\n");
  check(read[2].isEmpty()&&Library.parse(read[0],CHECK).size()==1,"settings count only before the lists");
  check(PresetFile.source(PresetFile.HEADER+"\n[settings]\nFrom\tX\tY\n[eq]\n")==null,"a From line inside the settings is not a source");
  // Nothing from a file is trusted.
  String[][] bad={{"theme","no-such-theme"},{"theme",""},{"text","purple"},{"navigation_sounds","2"},{"navigation_sounds","true"},{"navigation_sounds",""},
   {"eq_write_delay_s","-1"},{"eq_write_delay_s","11"},{"eq_write_delay_s","05"},{"eq_write_delay_s","5.0"},{"eq_write_delay_s","+5"},{"eq_write_delay_s"," 5"},
   {"bars_level_db","17"},{"bars_level_db","-17"},{"bars_level_db","-0"},{"update_check_hour","24"},{"update_check_hour","-1"},{"update_check_hour","99999999999"},
   {"spectrum_bars","1"},{"eq_on_intent","1"},{"volume","1"},{"gate","1"},{"",""},{"Theme","x"}};
  for(String[] pair:bad)check(!AppSettings.valid(pair[0],pair[1]),"refused: "+pair[0]+"="+pair[1]);
  check(!AppSettings.valid(null,"1")&&!AppSettings.valid("theme",null),"null refused");
  String[][] good={{"theme",Palette.ALL[0].id},{"text","tinted"},{"text","theme"},{"text","contrast"},{"navigation_sounds","1"},{"explain_with_y","0"},{"free_navigation","1"},
   {"eq_write_delay_s","0"},{"eq_write_delay_s","10"},{"eq_restore_after_restart","0"},{"eq_panel_controller","1"},{"bars_level_db","16"},{"bars_level_db","-16"},{"bars_level_db","0"},
   {"bars_follow_volume","0"},{"update_notify","1"},{"update_check_hour","0"},{"update_check_hour","23"}};
  for(String[] pair:good)check(AppSettings.valid(pair[0],pair[1]),"accepted: "+pair[0]+"="+pair[1]);
  java.util.Set<String> seen=new java.util.HashSet<>();for(String[] pair:good)seen.add(pair[0]);
  check(seen.size()==AppSettings.KEYS.length&&seen.containsAll(java.util.Arrays.asList(AppSettings.KEYS)),"every key has an accepted value above");
  java.util.Map<String,String> parsed=AppSettings.parse("theme\t"+Palette.ALL[2].id+"\r\nnavigation_sounds\t1\nnavigation_sounds\t0\nbad line\nupdate_check_hour\t7\textra\nbars_level_db\t3\n\nfree_navigation\t9\n");
  check(parsed.size()==2&&Palette.ALL[2].id.equals(parsed.get("theme"))&&"3".equals(parsed.get("bars_level_db")),"a key given twice, a line with three parts and a bad value are left out: "+parsed);
  check(AppSettings.parse(null).isEmpty()&&AppSettings.parse("").isEmpty(),"nothing in, nothing out");
  StringBuilder many=new StringBuilder();for(int i=0;i<AppSettings.MAX_LINES;i++)many.append("x\ty\n");many.append("free_navigation\t1\n");
  check(AppSettings.parse(many.toString()).isEmpty(),"lines past the limit are not read");
  // The Tweaks page's choices: one device and firmware only, and all or nothing.
  java.util.Map<String,String> tw=new java.util.LinkedHashMap<>();
  tw.put("game_path","primary");tw.put("volume_curve_on","1");tw.put("volume_mode","custom");tw.put("volume_curve","1,2,3");tw.put("expander_ull","1");tw.put("exact_volume_ull","0");tw.put("aya_eq","off");
  tw.put("bogus","1");tw.put("precision","2");
  String tweakLines=AppSettings.encodeTweaks(tw,CHECK);
  check(tweakLines.equals("volume_curve_on\t1\nvolume_mode\tcustom\nvolume_curve\t1,2,3\naya_eq\toff\nexpander_ull\t1\nexact_volume_ull\t0\ngame_path\tprimary\n"),"tweaks written in the fixed order, bad entries out: "+tweakLines);
  String whole=PresetFile.write(eq,volume,"Pocket DMG","0708",lines,tweakLines);
  check(whole.equals(PresetFile.HEADER+"\nFrom\tPocket DMG\t0708\n[settings]\n"+lines+"[tweaks]\n"+tweakLines+"[eq]\nNight\t1,2,3\nLoud\t9,9,9\n[volume]\nSoft\t4,5\n"),"written form with tweaks: "+whole);
  read=PresetFile.read(whole);
  check(read.length==4&&read[2].equals(lines)&&read[3].equals(tweakLines)&&read[0].equals("Night\t1,2,3\nLoud\t9,9,9\n"),"all four parts read back");
  check(AppSettings.parseTweaks(read[3],CHECK).size()==7&&"primary".equals(AppSettings.parseTweaks(read[3],CHECK).get("game_path")),"tweaks parse back");
  check(PresetFile.read(withSettings)[3].isEmpty()&&PresetFile.read(text)[3].isEmpty(),"files without the part have none");
  // Without the device line the choices would belong to no device: they are not written.
  check(PresetFile.write(eq,volume,null,"0708",lines,tweakLines).indexOf("[tweaks]")<0&&PresetFile.write(eq,volume,"Pocket DMG","",lines,tweakLines).indexOf("[tweaks]")<0,"no device line, no tweaks");
  check(PresetFile.write(eq,volume,"Pocket DMG","0708",lines,"").equals(withSettings)&&PresetFile.write(eq,volume,"Pocket DMG","0708",lines,null).equals(withSettings),"no tweaks, no part");
  read=PresetFile.read(PresetFile.HEADER+"\n[eq]\nA\t1\n[tweaks]\nprecision\t1\n[volume]\n");
  check(read[3].isEmpty(),"tweaks count only before the lists");
  check(PresetFile.source(PresetFile.HEADER+"\n[tweaks]\nFrom\tX\tY\n[eq]\n")==null,"a From line inside the tweaks is not a source");
  // The same device and firmware, letter for letter.
  String[] dmg={"Pocket DMG","01.00_20250708_private_user"};
  check(AppSettings.sameDevice(dmg,"Pocket DMG","01.00_20250708_private_user"),"same device and firmware");
  check(!AppSettings.sameDevice(dmg,"Pocket DMG","01.00_20260303_private_user"),"other firmware refused");
  check(!AppSettings.sameDevice(dmg,"Pocket EVO","01.00_20250708_private_user"),"other device refused");
  check(!AppSettings.sameDevice(dmg,"pocket dmg","01.00_20250708_private_user"),"case counts");
  check(!AppSettings.sameDevice(null,"Pocket DMG","01.00_20250708_private_user")&&!AppSettings.sameDevice(dmg,null,"x")&&!AppSettings.sameDevice(dmg,"Pocket DMG",null)&&!AppSettings.sameDevice(new String[]{"Pocket DMG"},"Pocket DMG","x"),"a file or device without both names is refused");
  check(!AppSettings.sameDevice(new String[]{"",""},"","")&&!AppSettings.sameDevice(new String[]{"Pocket DMG","01.00_20250708_private_user "},"Pocket DMG","01.00_20250708_private_user"),"empty names and near misses refused");
  // All or nothing: one bad line, one unknown key or one key twice, and none of the choices is used.
  check(AppSettings.parseTweaks(tweakLines+"precision\t2\n",CHECK).isEmpty(),"a bad value drops the part");
  check(AppSettings.parseTweaks(tweakLines+"theme\ttinted\n",CHECK).isEmpty(),"a key of another part drops the part");
  check(AppSettings.parseTweaks(tweakLines+"expander_ull\t1\n",CHECK).isEmpty(),"a key given twice drops the part");
  check(AppSettings.parseTweaks(tweakLines+"stray\n",CHECK).isEmpty(),"a line without a value drops the part");
  check(AppSettings.parseTweaks("volume_mode\tcustom\n",CHECK).isEmpty(),"a custom mode without its curve drops the part");
  check(AppSettings.parseTweaks("volume_mode\tcustom\nvolume_curve\tx\n",CHECK).isEmpty(),"a curve that fails the curve check drops the part");
  check(AppSettings.parseTweaks("volume_curve\t1,2\n",null).isEmpty(),"no curve check, no curve");
  check(AppSettings.parseTweaks("volume_mode\trecommended\ngame_path\tull\n",CHECK).size()==2,"a small whole part is fine");
  check(AppSettings.parseTweaks(null,CHECK).isEmpty()&&AppSettings.parseTweaks("",CHECK).isEmpty(),"nothing in, nothing out");
  String[][] badTweaks={{"game_path","speaker"},{"aya_eq","on"},{"volume_mode","stock"},{"expander_ll","true"},{"exact_volume_ull",""},{"eq","aya"},{"quiet","1"},{"enabled","1"}};
  for(String[] pair:badTweaks)check(!AppSettings.validTweak(pair[0],pair[1],CHECK),"tweak refused: "+pair[0]+"="+pair[1]);
  for(String key:AppSettings.TWEAK_KEYS)check(!AppSettings.valid(key,"1")&&!AppSettings.valid(key,"0"),"a tweak key is never an app setting: "+key);
  for(String key:AppSettings.KEYS)check(!AppSettings.validTweak(key,"1",CHECK)&&!AppSettings.validTweak(key,"0",CHECK),"an app setting is never a tweak: "+key);
  System.out.println("PRESET_FILE_CHECKS_PASSED");
 }
}
"""


class PresetFileTests(unittest.TestCase):
    def test_write_read_and_merge(self):
        if not shutil.which('java'):
            self.skipTest('JDK required')
        with tempfile.TemporaryDirectory(prefix='preset-file-test-') as tmp:
            directory = Path(tmp)
            harness = directory / 'dev/dmgaudio/fix/PresetHarness.java'
            harness.parent.mkdir(parents=True)
            harness.write_text(HARNESS)
            result = subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-d', str(directory),
                                     str(SOURCES / 'Library.java'), str(SOURCES / 'PresetFile.java'),
                                     str(SOURCES / 'AppSettings.java'), str(SOURCES / 'Palette.java'), str(harness)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run(['java', '-cp', str(directory), 'dev.dmgaudio.fix.PresetHarness'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout, 'PRESET_FILE_CHECKS_PASSED\n')

    def test_app_settings_limits_match_the_app_and_stay_clear_of_the_tweaks(self):
        settings = (SOURCES / 'AppSettings.java').read_text()
        self.assertIn('static final int WRITE_DELAY_MAX_S = 10, BARS_LEVEL_MAX_DB = 16;', settings)
        self.assertIn('static final int WRITE_DELAY_MAX_S = 10;', (SOURCES / 'EqPrefs.java').read_text())
        self.assertIn('static final int TRIM_MAX_DB = 16;', (SOURCES / 'Spectrum.java').read_text())
        self.assertNotIn('import android', settings)
        main = (SOURCES / 'MainActivity.java').read_text()
        apply = main.split('private void applySettings(Map<String, String> settings) {', 1)[1].split('\n    }\n', 1)[0]
        # Imported settings never reach the Tweaks page's choices, the Speaker EQ switch, the bars' on/off or root.
        for forbidden in ('perform(', 'root.', 'RootClient', 'ON_INTENT', 'SpectrumView.PREFERENCE', '"state"',
                          'expander', 'exact_volume', 'game_path', 'getSharedPreferences("volume_curves"'):
            self.assertNotIn(forbidden, apply, forbidden)
        # They are used only after a yes, and only what passed the checks.
        self.assertIn('final Map<String, String> settings = AppSettings.parse(sections[2]);', main)
        self.assertIn('else askImportedSettings(lists, settings, tweaks);', main)
        ask = main.split('private void askImportedSettings(', 1)[1].split('\n    }\n', 1)[0]
        self.assertEqual(ask.count('applySettings(settings);'), 1)
        self.assertIn('if (!settings.isEmpty()) applySettings(settings);', ask)
        self.assertIn('keep.setOnClickListener(v -> dialog.dismiss());', ask)
        self.assertEqual(main.count('applySettings('), 2)  # the definition and that one call
        # Tweaks choices: refused on another device or firmware, never applied by the import, never to root.
        self.assertIn('!AppSettings.sameDevice(origin, Build.MODEL, Build.DISPLAY)', main)
        self.assertIn('final Map<String, String> tweaks = fileTweaks;', main)
        show = main.split('private void showTweaks(Map<String, String> tweaks) {', 1)[1].split('\n    }\n', 1)[0]
        for forbidden in ('perform(', 'root.', 'RootClient', 'getSharedPreferences', 'worker.'):
            self.assertNotIn(forbidden, show, forbidden)
        self.assertEqual(main.count('showTweaks('), 2)  # the definition and the one call after the yes
        self.assertIn('if (!tweaks.isEmpty()) showTweaks(tweaks);', ask)
        refuse = main.split('Map<String, String> fileTweaks = AppSettings.parseTweaks(', 1)[1].split('final Map<String, String> tweaks = fileTweaks;', 1)[0]
        self.assertEqual(refuse.count('fileTweaks = new LinkedHashMap<>();'), 2)
        self.assertIn('busy || !configurationLoaded || !"1".equals(status.get("supported"))', refuse)
        tweak_keys = ('VOLUME', 'VOLUME_MODE', 'VOLUME_CURVE', 'GATE', 'PRECISION', 'AYA_EQ', 'EQ_PERIODIC', 'EXPANDER_LL',
                      'EXPANDER_ULL', 'EXPANDER_MEDIA', 'ULL_BASS', 'MEDIA_GAIN', 'EXACT_MUSIC', 'EXACT_ULL', 'GAME_PATH')
        for key in tweak_keys:
            self.assertIn(f'tweaks.put(AppSettings.{key}, ', main)
            self.assertIn(f'case AppSettings.{key}:', show)
        self.assertEqual(len(tweak_keys), settings.split('TWEAK_KEYS = {', 1)[1].split('}', 1)[0].count(',') + 1)
        # Every key that is written is also read back.
        for key in ('THEME', 'TEXT', 'SOUNDS', 'HINTS', 'FREE_NAVIGATION', 'WRITE_DELAY', 'RESTORE_ON_BOOT',
                    'OVERLAY_CONTROLLER', 'BARS_LEVEL', 'BARS_FOLLOW', 'UPDATE_NOTIFY', 'UPDATE_HOUR'):
            self.assertIn(f'settings.put(AppSettings.{key}, ', main)
            self.assertIn(f'AppSettings.{key}', apply)
        # The file holds nothing about the person or the device beyond the model and firmware line.
        current = main.split('private Map<String, String> currentSettings() {', 1)[1].split('\n    }\n', 1)[0]
        for forbidden in ('SERIAL', 'getSerial', 'Build.', 'account', 'ANDROID_ID'):
            self.assertNotIn(forbidden, current)


if __name__ == '__main__':
    unittest.main()
