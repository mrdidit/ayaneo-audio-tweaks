"""The path the Speaker EQ panel opens on, and what it says when the choice was not plain.

2026-12-24: on the DMG the panel, opened from the bar's "EQ" block, showed "ULL" while Media
played. With more than one path open the look gave no path and the panel fell back to the tab
tapped last. The real class runs here on a host JVM.
"""
from pathlib import Path
import subprocess
import tempfile
import unittest

from test_route_overlay_status import SOURCE, row, snapshot

HARNESS = '''package dev.dmgaudio.fix;
import java.io.*; import java.nio.charset.StandardCharsets;
public final class PanelPathHarness {
 public static void main(String[] args) throws Exception {
  RouteOverlayStatus status = null;
  if (!"null".equals(args[0])) {
   ByteArrayOutputStream bytes=new ByteArrayOutputStream(); byte[] buffer=new byte[4096]; int n;
   while ((n=System.in.read(buffer))!=-1) bytes.write(buffer,0,n);
   status=RouteOverlayStatus.parse(Integer.parseInt(args[0]),new String(bytes.toByteArray(),StandardCharsets.UTF_8),Boolean.parseBoolean(args[1]));
  }
  int music = RouteOverlayStatus.opensOn(status, true), quiet = RouteOverlayStatus.opensOn(status, false);
  System.out.println((status == null ? "NONE" : status.state) + "|" + (status == null ? -1 : status.eqPath) + "|" + (status == null ? 0 : status.eqPaths)
    + "|" + music + "|" + quiet + "|" + RouteOverlayStatus.openedNote(status, music) + "|" + RouteOverlayStatus.openedNote(status, quiet));
 }
}'''

READ = 'What is playing could not be read; path used last shown.'


class PanelPathTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.compiled = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.compiled.cleanup)
        classes = Path(cls.compiled.name)
        harness = classes / 'PanelPathHarness.java'
        harness.write_text(HARNESS, encoding='utf-8')
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(classes), str(SOURCE), str(harness)],
                       capture_output=True, text=True, check=True, timeout=30)
        cls.classpath = str(classes)

    def look(self, output='', exit_code=0, timed_out=False, none=False):
        arguments = ['null'] if none else [str(exit_code), str(timed_out).lower()]
        done = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.PanelPathHarness', *arguments],
                              input=output, capture_output=True, text=True, check=True, timeout=10)
        state, one, paths, music, quiet, said_music, said_quiet = done.stdout.rstrip('\n').split('|')
        return state, int(one), int(paths), int(music), int(quiet), said_music, said_quiet

    def test_one_supported_path_is_that_path_whatever_android_says_about_music(self):
        for path, index in (('primary', 0), ('ull1', 1), ('ull2', 1), ('media_shared', 2), ('media_deep_buffer', 2)):
            self.assertEqual(self.look(snapshot(row(path))), ('SUPPORTED', index, 1 << index, index, index, 'null', 'null'), path)
        # Both ULL instances are one path.
        self.assertEqual(self.look(snapshot(row('ull1'), row('ull2', session=126)))[1:5], (1, 2, 1, 1))

    def test_media_wins_while_music_plays_and_the_games_path_otherwise(self):
        # His case: Media playing while a game still holds ULL (a paused stream keeps its path for some seconds).
        both = self.look(snapshot(row('ull1'), row('media_deep_buffer', session=126)))
        self.assertEqual(both[:5], ('SUPPORTED', -1, 6, 2, 1))
        self.assertEqual(both[5:], ('ULL and Media are open; Media shown.', 'ULL and Media are open; ULL shown.'))
        primary = self.look(snapshot(row(), row('media_shared', session=126)))
        self.assertEqual(primary[:5], ('SUPPORTED', -1, 5, 2, 0))
        self.assertEqual(primary[6], 'Primary and Media are open; Primary shown.')
        # No Media among them: the game's path, ULL before Primary, with or without music.
        games = self.look(snapshot(row(), row('ull1', session=126)))
        self.assertEqual(games[:5], ('SUPPORTED', -1, 3, 1, 1))
        self.assertEqual(games[5], 'Primary and ULL are open; ULL shown.')
        three = self.look(snapshot(row(), row('ull1', session=126), row('media_deep_buffer', session=127)))
        self.assertEqual(three[:5], ('SUPPORTED', -1, 7, 2, 1))
        self.assertEqual(three[5], 'Primary and ULL and Media are open; Media shown.')

    def test_an_unsupported_route_beside_a_supported_one_does_not_hide_the_supported_path(self):
        mixed = self.look(snapshot(row(), row('media_shared', False, 64, session=126, source_rate=96000)))
        self.assertEqual(mixed, ('MIXED', -1, 1, 0, 0, 'null', 'null'))
        mixed = self.look(snapshot(row('media_shared'), row('ull1', False, 64, session=126, source_rate=96000)))
        self.assertEqual(mixed[:5], ('MIXED', -1, 4, 2, 2))

    def test_no_supported_path_opens_on_the_one_used_last_and_says_why(self):
        only = self.look(snapshot(row('media_shared', False, 64, source_rate=96000)))
        self.assertEqual(only, ('UNSUPPORTED', -1, 0, -1, -1) + ('The route playing has no EQ; path used last shown.',) * 2)
        # Nothing playing is the ordinary case and needs no line.
        self.assertEqual(self.look(snapshot()), ('IDLE', -1, 0, -1, -1, 'null', 'null'))
        # Busy, timed out, failed, refused, or no answer at all: never a path, always the line.
        for answer in (self.look('operation_busy=1\nerror=operation_busy\nsuccess=0\n', 1),
                       self.look(snapshot(row()), timed_out=True),
                       self.look('eq_status=waiting_for_stable_route\nerror=session_list\nsuccess=0\n', 1),
                       self.look('garbage'), self.look(none=True)):
            self.assertEqual(answer[1:], (-1, 0, -1, -1, READ, READ), answer[0])

    def test_the_lines_fit_under_the_state_line(self):
        # The state line has two lines of the panel's width; the note is its second.
        for said in (READ, 'The route playing has no EQ; path used last shown.', 'Primary and ULL and Media are open; Media shown.'):
            self.assertLessEqual(len(said), 60, said)
            self.assertNotIn('\n', said)


if __name__ == '__main__':
    unittest.main()
