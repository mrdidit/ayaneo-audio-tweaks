"""The user's named EQ and volume settings: storage format and distrust of stored text."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'

HARNESS = r'''
package dev.dmgaudio.fix;
public final class LibraryHarness {
    static void check(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    public static void main(String[] args) {
        Library.Check eq = value -> { EqSpec spec = EqSpec.decode(value); return spec == null ? null : spec.encode(); };

        // EqSpec round trip and strictness.
        EqSpec spec = new EqSpec();
        spec.gains[0] = -12; spec.gains[9] = 12; spec.manual = true; spec.preamp = -48;
        check(spec.encode().equals("manual;-48;-12,0,0,0,0,0,0,0,0,12"), "encode");
        check(spec.equals(EqSpec.decode(spec.encode())) && spec.copy().equals(spec), "round trip");
        check(!spec.isFlat() && new EqSpec().isFlat(), "flat");
        EqSpec level = new EqSpec(); level.manual = true; level.preamp = -2;
        check(!level.isFlat(), "manual reduction alone is not flat");
        level.manual = false;
        check(level.isFlat() && !level.equals(new EqSpec()), "auto ignores the kept manual level but still differs");
        for (String bad : new String[]{null, "", "auto;0", "auto;0;0,0,0,0,0,0,0,0,0", "auto;0;0,0,0,0,0,0,0,0,0,0,0",
                "loud;0;0,0,0,0,0,0,0,0,0,0", "auto;1;0,0,0,0,0,0,0,0,0,0", "auto;-49;0,0,0,0,0,0,0,0,0,0",
                "auto;0;13,0,0,0,0,0,0,0,0,0", "auto;0;-13,0,0,0,0,0,0,0,0,0", "auto;0;+1,0,0,0,0,0,0,0,0,0",
                "auto;0;01,0,0,0,0,0,0,0,0,0", "auto;-0;0,0,0,0,0,0,0,0,0,0", "auto;0; 1,0,0,0,0,0,0,0,0,0",
                "auto;0;1.5,0,0,0,0,0,0,0,0,0", "auto;0;0,0,0,0,0,0,0,0,0,0;x"}) {
            check(EqSpec.decode(bad) == null, "rejects " + bad);
        }

        // Names.
        check(Library.cleanName("  Bass \t Custom\n").equals("Bass Custom"), "trims and single-spaces");
        check(Library.cleanName("\t\n ").isEmpty() && Library.cleanName(null).isEmpty(), "empty names");
        check(Library.cleanName("abcdefghijklmnopqrstuvwxyz").equals("abcdefghijklmnopqr"), "length limit");
        check(Library.cleanName("a\u0000b\u0007c").equals("abc"), "control characters");
        check(Library.cleanName("Mé 😀").equals("Mé 😀"), "keeps letters and emoji whole");

        // Saving, replacing, renaming, removing.
        Library library = new Library(eq);
        String flat = new EqSpec().encode();
        check(library.put("Bass Custom", spec.encode()) && library.size() == 1, "put");
        check(!library.put("", flat) && !library.put("x", "nonsense") && library.size() == 1, "refuses bad input");
        check(library.put("bass custom", flat) && library.size() == 1 && library.value(0).equals(flat)
                && library.name(0).equals("bass custom"), "same name replaces, ignoring case");
        check(library.put("Second", spec.encode()) && library.indexOf("SECOND") == 1 && library.find(spec.encode()) == 1
                && library.find(flat) == 0 && library.find("x") == -1, "lookup");
        check(!library.rename(1, "Bass Custom") && library.rename(1, "Third") && library.rename(1, "THIRD")
                && !library.rename(5, "x") && !library.rename(0, " "), "rename");
        String stored = library.encode();
        check(stored.equals("bass custom\t" + flat + "\nTHIRD\t" + spec.encode()), "stored form: " + stored);
        Library again = Library.parse(stored, eq);
        check(again.encode().equals(stored), "parse round trip");
        library.remove(0); library.remove(7);
        check(library.size() == 1 && library.name(0).equals("THIRD"), "remove");

        // Stored text is not trusted.
        Library dirty = Library.parse("ok\t" + flat + "\n\t" + flat + "\nno tab\nbad\tvalue\n two  spaces\t" + flat
                + "\nok\t" + spec.encode() + "\nx\t" + flat + "\textra\n" + "waytoolongnameforthelibrary\t" + flat, eq);
        check(dirty.size() == 1 && dirty.name(0).equals("ok") && dirty.value(0).equals(spec.encode()),
                "malformed lines are dropped: " + dirty.encode());
        check(Library.parse(null, eq).size() == 0 && Library.parse("", eq).size() == 0, "empty");
        StringBuilder many = new StringBuilder();
        for (int index = 0; index < 40; index++) many.append("n").append(index).append('\t').append(flat).append('\n');
        Library full = Library.parse(many.toString(), eq);
        check(full.size() == Library.MAX_ENTRIES && !full.put("one more", flat) && full.put("n3", spec.encode()),
                "full list takes no new names but still replaces");
        System.out.print("ok");
    }
}
'''


class LibraryTests(unittest.TestCase):
    def test_named_settings_storage(self):
        if not shutil.which('java'):
            self.skipTest('JDK required')
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            harness = directory / 'LibraryHarness.java'
            harness.write_text(HARNESS, encoding='utf-8')
            subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-d', str(directory / 'classes'),
                            str(JAVA / 'Library.java'), str(JAVA / 'EqSpec.java'), str(JAVA / 'EqResponse.java'), str(harness)],
                           check=True, capture_output=True, text=True, timeout=60)
            done = subprocess.run(['java', '-cp', str(directory / 'classes'), 'dev.dmgaudio.fix.LibraryHarness'],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual((done.returncode, done.stdout), (0, 'ok'), done.stderr)


if __name__ == '__main__':
    unittest.main()
