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
                                     str(SOURCES / 'Library.java'), str(SOURCES / 'PresetFile.java'), str(harness)],
                                    capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run(['java', '-cp', str(directory), 'dev.dmgaudio.fix.PresetHarness'],
                                    capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(result.stdout, 'PRESET_FILE_CHECKS_PASSED\n')


if __name__ == '__main__':
    unittest.main()
