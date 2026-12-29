"""Themed volume bar (optional, Pocket S2 Pro only): key handling, caption, the service list and the switch.

Host only: the logic class runs on a JDK, the backend command runs with a mocked `settings`.
"""
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / 'app/src/main'
JAVA = MAIN / 'java/dev/dmgaudio/fix'
BACKEND = MAIN / 'assets/payload/dmgaudio.sh'
ANDROID = '{http://schemas.android.com/apk/res/android}'
OURS = 'dev.dmgaudio.fix/dev.dmgaudio.fix.VolumeBarService'
GAMEWINDOW = 'com.ayaneo.gamewindow/com.ayaneo.gamewindow.service.WindowKeyEventService'

HARNESS = r'''
package dev.dmgaudio.fix;
public final class VolumeBarHarness {
    public static void main(String[] a) {
        if (a[0].equals("action")) System.out.println(VolumeBar.action(Integer.parseInt(a[1]), Integer.parseInt(a[2]), Integer.parseInt(a[3]), a[4].equals("1"), a[5].equals("1")));
        else if (a[0].equals("length")) System.out.println(VolumeBar.exactLength(Integer.parseInt(a[1]), Integer.parseInt(a[2]), Integer.parseInt(a[3])));
        else if (a[0].equals("number")) System.out.println(VolumeBar.numberedBlock(Integer.parseInt(a[1]), Integer.parseInt(a[2])) + ":" + VolumeBar.blockNumber(Integer.parseInt(a[1]), Integer.parseInt(a[2])));
        else if (a[0].equals("repeats")) System.out.println(VolumeBar.repeats(Integer.parseInt(a[1]), Integer.parseInt(a[2]), Integer.parseInt(a[3]), Integer.parseInt(a[4]), a[5].equals("1"), a.length > 6 ? Integer.parseInt(a[6]) : Integer.parseInt(a[2])));
        else if (a[0].equals("combo")) System.out.println(VolumeBar.combo(a[1].equals("1"), Long.parseLong(a[2]), Integer.parseInt(a[3])) + " " + VolumeBar.COMBO_MS + " " + VolumeBar.SHOWN_MS + " " + VolumeBar.REPEAT_FIRST_MS);
        else if (a[0].equals("eqoffset")) System.out.println(VolumeBar.eqOffset(Integer.parseInt(a[1]), Integer.parseInt(a[2]), Integer.parseInt(a[3])) + " " + VolumeBar.barOffset(Integer.parseInt(a[2]), Integer.parseInt(a[3])));
        else if (a[0].equals("dial")) System.out.println(VolumeBar.dial(a[1].equals("null") ? null : a[1]) + " " + VolumeBar.DIAL_THICK_DP + " " + VolumeBar.DIAL_EDGE_DP + " " + VolumeBar.blockSize(735, 5, 15) + " " + VolumeBar.dialBlockLong(735, 5, 15));
        else if (a[0].equals("fit")) System.out.println(VolumeBar.fitLong(Integer.parseInt(a[1]), Integer.parseInt(a[2]), Integer.parseInt(a[3]), Integer.parseInt(a[4]), Integer.parseInt(a[5])));
        else if (a[0].equals("position")) System.out.println(VolumeBar.validPosition(a[1].equals("null") ? null : a[1]) + " " + VolumeBar.upright(a[1]));
        else System.out.println(VolumeBar.listed(a[1].equals("null") ? null : a[1], a[2]));
    }
}
'''


class VolumeBarLogicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('A host JDK is needed for the volume bar checks')
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        harness = Path(cls.folder.name) / 'VolumeBarHarness.java'
        harness.write_text(HARNESS)
        cls.classes = Path(cls.folder.name) / 'classes'
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(cls.classes), str(JAVA / 'VolumeBar.java'),
                        str(harness)], check=True, capture_output=True)

    def call(self, *arguments):
        return subprocess.run(['java', '-cp', str(self.classes), 'dev.dmgaudio.fix.VolumeBarHarness',
                               *map(str, arguments)], capture_output=True, text=True, check=True).stdout.rstrip('\n')

    def test_only_the_two_volume_keys_are_taken_and_only_for_media_volume(self):
        ignore, raise_, lower, swallow = '0', '1', '2', '3'
        # action key, key action, repeat count, media volume is the target, this key's press was taken
        self.assertEqual(self.call('action', 24, 0, 0, 1, 0), raise_)
        self.assertEqual(self.call('action', 25, 0, 0, 1, 0), lower)
        # During a call or while ringing the keys are Android's.
        for key in (24, 25):
            self.assertEqual(self.call('action', key, 0, 0, 0, 0), ignore)
        # Mute, power, back, gamepad buttons, media keys: never touched, whatever the state.
        for key in (164, 26, 4, 96, 97, 85, 3, 82, 0, 23, 66):
            for action in (0, 1, 2):
                for taken in (0, 1):
                    self.assertEqual(self.call('action', key, action, 0, 1, taken), ignore, key)
        self.assertEqual(self.call('action', 24, 2, 0, 1, 1), ignore)

    def test_both_volume_keys_together_are_one_press_for_the_eq_panel(self):
        # other key held, milliseconds since that key went down, repeats of that key so far
        answer, window, shown, first_repeat = self.call('combo', 1, 0, 0).split()
        self.assertEqual((answer, window, shown), ('true', '300', '3000'))
        # The window ends before the first repeat of a held key, so a hold is never taken for it.
        self.assertLess(int(window), int(first_repeat))
        for held, since, repeats, expected in ((1, 300, 0, 'true'), (1, 150, 0, 'true'), (1, 301, 0, 'false'),
                                              (0, 0, 0, 'false'), (0, 100, 0, 'false'), (1, 100, 1, 'false'),
                                              (1, -1, 0, 'false'), (1, 5000, 0, 'false')):
            self.assertEqual(self.call('combo', held, since, repeats).split()[0], expected, (held, since, repeats))
        # Bar, gap and EQ block are centred as one piece: the two outer ends are equally far from the centre.
        for bar, gap, block in ((660, 12, 104), (660, 8, 72), (866, 8, 104), (330, 4, 36), (990, 12, 108)):
            eq, shift = map(int, self.call('eqoffset', bar, gap, block).split())
            self.assertLess(shift, 0)
            left_end, right_end = shift - bar // 2, eq + block // 2
            self.assertLessEqual(abs(left_end + right_end), 1, (bar, gap, block))
            # The block starts one gap after the bar ends: never on it.
            self.assertEqual((eq - block // 2) - (shift + bar // 2), gap, (bar, gap, block))
        # A screen too small for bar, gap and block shortens the bar; a large one leaves it alone.
        self.assertEqual(self.call('fit', 660, 2000, 8, 72, 16), '660')
        self.assertEqual(self.call('fit', 660, 700, 8, 72, 16), '588')
        self.assertEqual(self.call('fit', 660, 100, 8, 72, 16), '72')

    def test_a_release_or_repeat_is_swallowed_only_when_its_press_was_taken(self):
        ignore, swallow = '0', '3'
        for key in (24, 25):
            # Taken press: the release and Android's own repeats go with it, also if a call started meanwhile.
            for media in (0, 1):
                self.assertEqual(self.call('action', key, 1, 0, media, 1), swallow)
                self.assertEqual(self.call('action', key, 0, 3, media, 1), swallow)
            # The press went to Android (a call, a refusal, a key held when the service started):
            # so do its repeats and its release, whole.
            for media in (0, 1):
                self.assertEqual(self.call('action', key, 1, 0, media, 0), ignore)
                self.assertEqual(self.call('action', key, 0, 1, media, 0), ignore)

    def test_a_held_key_keeps_stepping_until_the_end_of_the_range(self):
        raise_, lower = 1, 2
        self.assertEqual(self.call('repeats', raise_, 7, 15, 0, 1), 'true')
        self.assertEqual(self.call('repeats', raise_, 15, 15, 0, 1), 'false')
        self.assertEqual(self.call('repeats', lower, 1, 15, 0, 1), 'true')
        self.assertEqual(self.call('repeats', lower, 0, 15, 0, 1), 'false')
        # Never without limit, and never for anything that is not a held volume key.
        self.assertEqual(self.call('repeats', raise_, 7, 15, 29, 1), 'true')
        self.assertEqual(self.call('repeats', raise_, 7, 15, 30, 1), 'false')
        self.assertEqual(self.call('repeats', 0, 7, 15, 0, 1), 'false')
        self.assertEqual(self.call('repeats', 3, 7, 15, 0, 1), 'false')
        # Something else changed the volume since the bar's own last step: the hold ends.
        self.assertEqual(self.call('repeats', raise_, 7, 15, 3, 1, 7), 'true')
        for elsewhere in (6, 8, 0, 15):
            self.assertEqual(self.call('repeats', raise_, 7, 15, 3, 1, elsewhere), 'false')
            self.assertEqual(self.call('repeats', lower, 7, 15, 3, 1, elsewhere), 'false')
        # Screen off: the release would never arrive, so not one more step, in either direction.
        for direction in (raise_, lower):
            for step in (1, 7, 14):
                self.assertEqual(self.call('repeats', direction, step, 15, 0, 0), 'false')
        source = (JAVA / 'VolumeBarService.java').read_text()
        self.assertIn('handler.postDelayed(repeat, VolumeBar.REPEAT_FIRST_MS);', source)
        self.assertIn('handler.postDelayed(repeat, VolumeBar.REPEAT_MS);', source)
        # The screen is asked before each repeated step, and "unknown" stops the hold.
        tick = source.split('private void repeatStep() {', 1)[1].split('repeats++;', 1)[0]
        self.assertIn('screenInteractive(), leftAt)', tick)
        self.assertLess(tick.index('screenInteractive(), leftAt)'), tick.index('!step(held)'))
        one_step = source.split('private boolean step(int direction) {', 1)[1].split('showBar();', 1)[0]
        self.assertIn('leftAt = audio.getStreamVolume(AudioManager.STREAM_MUSIC);', one_step)
        asked = source.split('private boolean screenInteractive() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('return power != null && power.isInteractive();', asked)
        self.assertIn('return false;', asked)
        # The release, a call and the service going away all stop it.
        self.assertIn('if (held == (up ? VolumeBar.RAISE : VolumeBar.LOWER)) stopRepeat();', source)
        self.assertIn('audio.getMode() != AudioManager.MODE_NORMAL', source)
        unbind = source.split('public boolean onUnbind', 1)[1].split('}', 1)[0]
        self.assertIn('stopRepeat();', unbind)

    def test_the_only_text_is_the_step_number_inside_its_own_block(self):
        # Step 1 in the first block, 2 in the second, ... the top step in the last one.
        for step in range(1, 16):
            self.assertEqual(self.call('number', step, 15), f'{step - 1}:{step}')
        # Muted: no block carries a number, so the bar is empty. Out-of-range values never leave the bar.
        self.assertEqual(self.call('number', 0, 15).split(':')[0], '-1')
        self.assertEqual(self.call('number', -3, 15).split(':')[0], '-1')
        self.assertEqual(self.call('number', 99, 15), '14:15')
        logic = (JAVA / 'VolumeBar.java').read_text()
        service = (JAVA / 'VolumeBarService.java').read_text()
        # No "VOL x/15" and no dB anywhere any more.
        for gone in ('VOL ', ' dB', 'MUTED', 'getStreamVolumeDb', 'stepText', 'levelText', 'caption('):
            self.assertNotIn(gone, logic)
            self.assertNotIn(gone, service)
        draw = service.split('protected void onDraw(Canvas canvas) {', 1)[1].split('private static final class EqBlockView', 1)[0]
        self.assertEqual(draw.count('canvas.drawText('), 1)
        self.assertIn('canvas.drawText(VolumeBar.blockNumber(step, max)', draw)
        # The number is in the theme's accent colour, on the dark of an unlit block so it reads in every theme.
        number = draw.split('canvas.drawText(', 1)[0].rsplit('paint.setColor(', 1)[1]
        self.assertTrue(number.startswith('theme.accent);'))
        # (2026-12-24: a seasonal theme draws a picture in a lit block instead, Festive.block, which is
        # null for each of the eight ordinary themes; for those the line is the one it was.)
        self.assertIn('paint.setColor(art == null && index < step && !current ? theme.accent : theme.well);', draw)
        self.assertIn('Festive.Art art = pictured && index < step ? Festive.block(theme, index, step, max) : null;', draw)
        self.assertIn('boolean pictured = theme.seasonal();', draw)
        # A seasonal theme's bar shows no step number (his word, 2026-12-24); an ordinary theme's is where it was.
        self.assertIn('int numbered = pictured ? -1 : VolumeBar.numberedBlock(step, max);', draw)
        self.assertNotIn('Color.WHITE', service)
        self.assertNotIn('theme.text', draw)
        # Upright is as slim as flat: the same two sizes, swapped.
        self.assertIn('static final int LONG_DP = 330, THICK_DP = 36;', service)
        # The same slim bar everywhere but on the dial device (the Pocket DMG, 2026-12-20).
        self.assertIn('upright ? thick() : longSide,\n'
                      '                    upright ? longSide : thick(),', service)
        self.assertIn('return Ui.dp(this, covers() ? VolumeBar.DIAL_THICK_DP : BarView.THICK_DP);', service)

    def test_only_the_dmg_is_the_dial_device_and_its_bar_covers_gamewindows_strip(self):
        for profile, expected in (('dmg', 'true'), ('s2pro', 'false'), ('smini', 'false'), ('ace', 'false'),
                                  ('evo', 'false'), ('fitelite', 'false'), ('unknown', 'false'), ('null', 'false')):
            dial, thick, edge, block, eq = self.call('dial', profile).split()
            self.assertEqual(dial, expected, profile)
        # GameWindow's strip on the DMG: x 1089..1223 of 1240 px, at 2.25 px per dp (read 2026-12-20).
        # Pixels as Android rounds them. The solid part ends one 2 dp unit (5 px) before the shadow's edge.
        px = lambda dp: int(dp * 2.25 + 0.5)
        ours_right = 1240 - px(int(edge))
        ours_left = ours_right - px(int(thick))
        solid_right = ours_right - px(2)
        # 2026-12-21: just as wide as the strip, no wider.
        self.assertEqual(ours_left, 1089)
        self.assertGreaterEqual(solid_right, 1223)
        self.assertLessEqual(solid_right, 1223 + 2)
        # 2026-12-21: the EQ block's face is one block of the bar tall (it was as tall as the bar is thick).
        self.assertEqual(int(self.call('length', px(330), px(2), 15)), 735)
        self.assertEqual((int(block), int(eq)), (42, 42 + 3 * px(2)))
        # Bar and EQ block with no gap, centred on the 1080 px side: they span the strip's 238..842,
        # and the joint between the two lies above the strip.
        total = 735 + int(eq)
        self.assertLessEqual(540 - total / 2, 238)
        self.assertGreaterEqual(540 + total / 2, 842)
        self.assertLess(540 - total / 2 + int(eq), 238)
        # On screen longer than the strip, which goes 2 s after the last step.
        self.assertGreater(int(self.call('combo', 0, 0, 0).split()[2]), 2000)

    def test_spacing_is_uniform_the_bar_fits_its_blocks_exactly(self):
        # For every pixel density (2 dp = 2..8 px) and range: the long side leaves no rest after the
        # last block, so the space after it equals the space before the first one.
        for unit in (2, 3, 4, 5, 6, 7, 8):
            for wanted in (330 * unit // 2, 660, 866, 990, 1155):
                for steps in (15, 25, 30, 7, 1):
                    length = int(self.call('length', wanted, unit, steps))
                    inner = length - 7 * unit
                    block = (inner - unit * (steps - 1)) // steps
                    self.assertEqual(block * steps + unit * (steps - 1), inner, (unit, wanted, steps))
                    self.assertLessEqual(length, max(wanted, 7 * unit + unit * steps + unit * (steps - 1)))
                    self.assertGreater(length, wanted - steps)
        service = (JAVA / 'VolumeBarService.java').read_text()
        self.assertIn('int wanted = VolumeBar.fitLong(Ui.dp(this, BarView.LONG_DP), screenLong(upright), gap, blockLong, Ui.dp(this, 8));', service)
        self.assertIn('int longSide = VolumeBar.exactLength(wanted, Ui.dp(this, 2), max);', service)
        draw = service.split('protected void onDraw(Canvas canvas) {', 1)[1].split('private static final class EqBlockView', 1)[0]
        # The same edges on both axes: frame + two units near, the same and the shadow far.
        self.assertIn('left = VolumeBar.NEAR * unit, top = VolumeBar.NEAR * unit;', draw)
        self.assertIn('right = width - VolumeBar.FAR * unit, bottom = height - VolumeBar.FAR * unit;', draw)
        self.assertIn('static final int NEAR = 3, FAR = 4, EDGES = NEAR + FAR;', (JAVA / 'VolumeBar.java').read_text())

    def test_position_is_one_of_four_and_top_by_default(self):
        self.assertEqual(self.call('position', 'null'), 'top false')
        self.assertEqual(self.call('position', 'top'), 'top false')
        self.assertEqual(self.call('position', 'bottom'), 'bottom false')
        self.assertEqual(self.call('position', 'left'), 'left true')
        self.assertEqual(self.call('position', 'right'), 'right true')
        self.assertEqual(self.call('position', 'middle'), 'top false')
        logic = (JAVA / 'VolumeBar.java').read_text()
        self.assertIn('POSITIONS = {"top", "bottom", "left", "right"}', logic)
        self.assertIn('POSITION_LABELS = {"Top", "Bottom", "Left", "Right"}', logic)
        service = (JAVA / 'VolumeBarService.java').read_text()
        # Read at each showing, so a change needs no restart; a changed place rebuilds the window.
        show = service.split('private void showBar() {', 1)[1].split('private void hideBar()', 1)[0]
        self.assertIn('getString(VolumeBar.POSITION, null)', show)
        self.assertIn('if (bar != null && !position.equals(barPosition)) hideBar();', show)
        for gravity in ('Gravity.TOP | Gravity.CENTER_HORIZONTAL', 'Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL',
                        'Gravity.LEFT | Gravity.CENTER_VERTICAL', 'Gravity.RIGHT | Gravity.CENTER_VERTICAL'):
            self.assertIn(gravity, show)
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('volumeBarPosition = new Segmented(this, VolumeBar.POSITION_LABELS);', activity)
        self.assertIn('.putString(VolumeBar.POSITION, VolumeBar.POSITIONS[position]).apply()', activity)

    def test_the_app_reads_whether_the_service_is_listed(self):
        self.assertEqual(self.call('list', 'null', OURS), 'false')
        self.assertEqual(self.call('list', GAMEWINDOW, OURS), 'false')
        self.assertEqual(self.call('list', f'{GAMEWINDOW}:{OURS}', OURS), 'true')
        self.assertEqual(self.call('list', f'{OURS}x:x{OURS}', OURS), 'false')


class VolumeBarBackendTests(unittest.TestCase):
    def block(self):
        source = BACKEND.read_text()
        return source.split('    volume-bar)\n', 1)[1].split('\n    spectrum-tap)\n', 1)[0]

    def helpers(self):
        source = BACKEND.read_text()
        return ('VOLUME_BAR_COMPONENT=' + source.split('\nVOLUME_BAR_COMPONENT=', 1)[1]).split('\nis_root() {', 1)[0]

    def run_command(self, action, stored, *, device='s2pro', profile='s2pro1126', root=1, known=1, extra=(),
                    android='keeps', appops_ok=1):
        with tempfile.TemporaryDirectory(prefix='volume-bar-') as directory:
            store = Path(directory) / 'list'
            if stored is not None:
                store.write_text(stored)
            log = Path(directory) / 'log'
            arguments = ' '.join(shlex.quote(a) for a in ('volume-bar', action, *extra) if a is not None)
            script = f'''
fail() {{ printf 'error=%s\\n' "$1"; exit 1; }}
kv() {{ printf '%s=%s\\n' "$1" "$2"; }}
is_root() {{ [ {root} = 1 ]; }}
getprop() {{ :; }}
select_firmware_profile() {{ DEVICE_PROFILE={device}; FIRMWARE_PROFILE={profile}; [ {known} = 1 ]; }}
settings() {{
    printf '%s\\n' "$*" >> {shlex.quote(str(log))}
    case "$1 $2 $3" in
        'get secure enabled_accessibility_services') if [ -f {shlex.quote(str(store))} ]; then cat {shlex.quote(str(store))}; echo; else echo null; fi;;
        'put secure enabled_accessibility_services')
            case {android} in
                keeps) printf '%s' "$4" > {shlex.quote(str(store))};;
                # Android refuses ours and removes it again (restricted settings).
                refuses) printf '%s' "$4" | sed 's|:*{OURS}||' > {shlex.quote(str(store))};;
                # What the S2 Pro did 2026-12-14: ours refused and the whole list emptied with it.
                empties) case "$4" in *{OURS}*) : > {shlex.quote(str(store))};; *) printf '%s' "$4" > {shlex.quote(str(store))};; esac;;
                # Android's removal of another entry in the same moment, seen on the S2 Pro: once.
                drops_other) if [ -f {shlex.quote(str(store))}.once ]; then printf '%s' "$4" > {shlex.quote(str(store))};
                    else : > {shlex.quote(str(store))}.once; printf '%s' "{OURS}" > {shlex.quote(str(store))}; fi;;
            esac;;
        'delete secure enabled_accessibility_services') rm -f {shlex.quote(str(store))};;
        'put secure accessibility_enabled') [ "$4" = 1 ] || exit 9;;
        *) echo unexpected >&2; exit 9;;
    esac
}}
appops() {{ printf 'appops %s\\n' "$*" >> {shlex.quote(str(log))}; [ {appops_ok} = 1 ]; }}
sleep() {{ :; }}
{self.helpers()}
set -- {arguments}
case "$1" in
    volume-bar)
{self.block()}
esac
'''
            result = subprocess.run(['sh', '-c', script], capture_output=True, text=True)
            after = store.read_text() if store.exists() else None
            writes = [line for line in (log.read_text().splitlines() if log.exists() else []) if not line.startswith('get ')]
            return result, after, writes

    def test_on_appends_our_service_and_keeps_gamewindows(self):
        result, after, writes = self.run_command('on', GAMEWINDOW)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(after, f'{GAMEWINDOW}:{OURS}')
        self.assertIn('volume_bar=1', result.stdout)
        # "Allow restricted settings" for this app comes first, always before the entry is written.
        self.assertEqual(writes, [self.ALLOW, self.OVERLAY, f'put secure enabled_accessibility_services {GAMEWINDOW}:{OURS}',
                                  'put secure accessibility_enabled 1'])
        # No list at all yet.
        result, after, _ = self.run_command('on', None)
        self.assertEqual((result.returncode, after), (0, OURS))
        # Already on: the list is not written.
        result, after, writes = self.run_command('on', f'{OURS}:{GAMEWINDOW}')
        self.assertEqual((result.returncode, after, writes), (0, f'{OURS}:{GAMEWINDOW}', [self.ALLOW, self.OVERLAY]))

    ALLOW = 'appops set dev.dmgaudio.fix ACCESS_RESTRICTED_SETTINGS allow'
    # 2026-12-24: switching on also gives "display over other apps", for the bar's "EQ" (one more write, his yes).
    OVERLAY = 'appops set dev.dmgaudio.fix SYSTEM_ALERT_WINDOW allow'

    def test_on_reports_what_android_kept_after_an_install_from_a_file(self):
        # Android 14 takes a refused service out of the list again: then the switch must not say on.
        result, after, writes = self.run_command('on', GAMEWINDOW, android='refuses')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('volume_bar=1', result.stdout)
        self.assertIn('Android did not keep the volume bar service', result.stdout)
        self.assertEqual(after, GAMEWINDOW)
        # The permission could not be set: nothing is written to the list at all.
        result, after, writes = self.run_command('on', GAMEWINDOW, appops_ok=0)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((after, writes), (GAMEWINDOW, [self.ALLOW]))
        source = BACKEND.read_text()
        on = source.split('            on)\n', 1)[1].split('            off) volume_bar_remove', 1)[0]
        self.assertLess(on.index('ACCESS_RESTRICTED_SETTINGS allow'), on.index('settings put secure enabled_accessibility_services'))
        self.assertEqual(source.count('ACCESS_RESTRICTED_SETTINGS'), 1)

    def test_a_refusal_that_empties_the_list_gives_the_other_services_back(self):
        # The case measured on the device: Android refuses ours and takes every entry out.
        other = 'a.b/a.b.C'
        result, after, writes = self.run_command('on', f'{GAMEWINDOW}:{other}', android='empties')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('volume_bar=1', result.stdout)
        self.assertIn('Android did not keep the volume bar service', result.stdout)
        self.assertEqual(after, f'{GAMEWINDOW}:{other}')
        self.assertEqual(writes[-1], f'put secure enabled_accessibility_services {GAMEWINDOW}:{other}')
        # Nothing of ours is written back with them, and nothing at all where no other was lost.
        result, after, writes = self.run_command('on', GAMEWINDOW, android='refuses')
        self.assertEqual(sum('enabled_accessibility_services' in line for line in writes), 1)
        result, after, writes = self.run_command('on', None, android='empties')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(sum('enabled_accessibility_services' in line for line in writes), 1)

    def test_a_refusal_by_android_is_not_blamed_on_root(self):
        source = (JAVA / 'MainActivity.java').read_text()
        flow = source.split('    private void volumeBar(String action) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('final boolean refused = !ok && error != null && error.startsWith("Android ");', flow)
        self.assertIn(': refused ? VOLUME_BAR_REFUSED\n', flow)
        note = source.split('static final String VOLUME_BAR_REFUSED = ', 1)[1].split(';', 1)[0]
        self.assertIn('Android refused the volume bar service.', note)
        self.assertIn('Allow restricted settings', note)
        self.assertNotIn('root', note)
        # Every refusal the backend can report on switching on starts the way the app looks for.
        backend = BACKEND.read_text()
        on = backend.split('            on)\n', 1)[1].split('            off) volume_bar_remove', 1)[0]
        import re
        messages = re.findall(r"fail '([^']+)'", on)
        self.assertGreaterEqual(len(messages), 5)
        self.assertEqual([m for m in messages if not m.startswith('Android ')], ['Cannot keep the other accessibility services'])
        result, _, _ = self.run_command('on', GAMEWINDOW, android='refuses')
        self.assertIn('error=Android did not keep the volume bar service', result.stdout)

    def test_the_entry_is_written_only_once_android_knows_the_service(self):
        # S2 Pro 2026-12-15: Android 14 learns of a newly enabled service about a second later and
        # removes an entry that arrives before. The root command must wait for Android's own list.
        source = (JAVA / 'MainActivity.java').read_text()
        flow = source.split('    private void volumeBar(String action) {', 1)[1].split('\n    }\n', 1)[0]
        wait = 'final boolean unknown = "on".equals(action) && !VolumeBarService.awaitKnown(MainActivity.this);'
        self.assertIn(wait, flow)
        self.assertIn('RootClient.Result result = unknown ? null : root.volumeBar(action);', flow)
        self.assertEqual(flow.count('root.volumeBar('), 1)
        # Waited for off the main thread; then the root command.
        self.assertLess(flow.index('new Thread('), flow.index(wait))
        self.assertLess(flow.index(wait), flow.index('root.volumeBar(action)'))
        self.assertIn('boolean ok = !unknown && ', flow)
        self.assertIn(': unknown ? VOLUME_BAR_UNKNOWN\n', flow)
        # Never known: nothing was written, and the note says what helps.
        self.assertIn('Restart the device once, then switch the bar on.', source)
        note = source.split('static final String VOLUME_BAR_UNKNOWN = ', 1)[1].split(';', 1)[0]
        self.assertIn('Nothing was changed.', note)
        service = (JAVA / 'VolumeBarService.java').read_text()
        known = service.split('static boolean known(Context context) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('manager.getInstalledAccessibilityServiceList()', known)
        self.assertIn('context.getPackageName().equals(resolved.serviceInfo.packageName)', known)
        self.assertIn('VolumeBarService.class.getName().equals(resolved.serviceInfo.name)', known)
        awaiting = service.split('static boolean awaitKnown(Context context) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (known(context)) return true;', awaiting)
        self.assertIn('if (waited >= VolumeBar.KNOWN_LIMIT_MS) return false;', awaiting)
        self.assertLess(awaiting.index('if (known(context)) return true;'), awaiting.index('Thread.sleep'))
        logic = (JAVA / 'VolumeBar.java').read_text()
        self.assertIn('static final long KNOWN_POLL_MS = 100;', logic)
        self.assertIn('static final long KNOWN_LIMIT_MS = 3000;', logic)

    def test_a_refused_automatic_switch_on_is_not_tried_again(self):
        source = (JAVA / 'MainActivity.java').read_text()
        flow = source.split('    private void volumeBar(String action) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('final boolean automatic = volumeBarAutomatic;\n        volumeBarAutomatic = false;', flow)
        retry = flow.split('!volumeBarRetried', 1)[1].split('return;', 1)[0]
        self.assertIn('volumeBarAutomatic = true;\n                    volumeBar("on");', retry)
        self.assertIn('if (automatic && !(ok && listed)) prefs.edit().putBoolean(VolumeBar.WANTED, false).apply();', flow)
        self.assertEqual(source.count('volumeBarAutomatic = true;'), 1)
        # Before the branch that would remember "wanted" again.
        self.assertLess(flow.index('if (automatic && !(ok && listed))'), flow.index('if (ok) {'))

    def test_on_never_costs_another_service_its_entry(self):
        # Seen on the S2 Pro 2026-12-14: Android's own removal took AYA GameWindow's entry along.
        # Should another entry be gone a moment after the write, it is put back, in its place.
        other = 'a.b/a.b.C'
        result, after, writes = self.run_command('on', f'{GAMEWINDOW}:{other}', android='drops_other')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(after, f'{GAMEWINDOW}:{other}:{OURS}')
        self.assertIn('volume_bar=1', result.stdout)

    def test_off_removes_only_our_service(self):
        result, after, writes = self.run_command('off', f'{GAMEWINDOW}:{OURS}')
        self.assertEqual((result.returncode, after), (0, GAMEWINDOW))
        self.assertEqual(writes, [f'put secure enabled_accessibility_services {GAMEWINDOW}'])
        self.assertIn('volume_bar=0', result.stdout)
        result, after, _ = self.run_command('off', f'a.b/.C:{OURS}:{GAMEWINDOW}')
        self.assertEqual(after, f'a.b/.C:{GAMEWINDOW}')
        # Ours was the only one: the list is removed, nothing else is switched off.
        result, after, writes = self.run_command('off', OURS)
        self.assertEqual((result.returncode, after, writes), (0, None, ['delete secure enabled_accessibility_services']))
        # Already off: nothing is written.
        result, after, writes = self.run_command('off', GAMEWINDOW)
        self.assertEqual((result.returncode, after, writes), (0, GAMEWINDOW, []))

    def test_status_reads_and_never_writes(self):
        for stored, expected in ((GAMEWINDOW, '0'), (f'{GAMEWINDOW}:{OURS}', '1'), (None, '0'),
                                 (OURS + 'x', '0'), ('x' + OURS, '0')):
            result, after, writes = self.run_command('status', stored)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f'volume_bar={expected}', result.stdout)
            self.assertEqual((after, writes), (stored, []))

    OTHER_DEVICES = [dict(device='dmg', profile='evo0708'), dict(device='dmg', profile='smini0123'),
                     dict(device='evo', profile='0708'), dict(device='evo', profile='0303'),
                     dict(device='fitelite', profile='s2pro1126'), dict(device='s2pro', profile='fitelite0409'),
                     dict(device='evo', profile='fitelite0409'), dict(device='ace', profile='0708'),
                     dict(device='ace', profile='smini0123'), dict(device='smini', profile='ace0728'),
                     dict(device='evo', profile='smini0123'), dict(device='s2pro', profile='0708'),
                     dict(device='smini', profile='s2pro1126'), dict(device='s2pro', profile='smini0123'),
                     dict(device='smini', profile='0708'), dict(device='ds', profile='smini0123'),
                     dict(device='smini', profile='ds1226'), dict(known=0)]

    def test_on_works_on_the_s_mini_as_on_the_s2_pro(self):
        # Opened for the Pocket S mini on 2026-12-15, with its one firmware only.
        # Opened for the Pocket ACE on 2026-12-20, with its one firmware only.
        for device in (dict(device='s2pro', profile='s2pro1126'), dict(device='smini', profile='smini0123'),
                       dict(device='ace', profile='ace0728'),
                       # Opened for the Pocket DMG on 2026-12-20, on each of its two firmwares.
                       dict(device='dmg', profile='0708'), dict(device='dmg', profile='0303'),
                       # The Pocket EVO and the Pocket FIT Elite (Android 16) on 2026-12-20.
                       dict(device='evo', profile='evo0708'), dict(device='fitelite', profile='fitelite0409'),
                       # The Pocket DS on 2026-12-28, with its one firmware only.
                       dict(device='ds', profile='ds1226')):
            with self.subTest(device=device):
                result, after, writes = self.run_command('on', GAMEWINDOW, **device)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(after, f'{GAMEWINDOW}:{OURS}')
        backend = BACKEND.read_text()
        gate = backend.split("fail 'The themed volume bar is only offered on a supported device'", 1)[1].split('esac', 1)[0]
        self.assertIn('s2pro:s2pro1126|smini:smini0123|ace:ace0728|dmg:0708|dmg:0303|evo:evo0708|fitelite:fitelite0409|ds:ds1226) ;;', gate)
        self.assertEqual(gate.count(') ;;'), 1)
        offered = (JAVA / 'VolumeBar.java').read_text().split('static boolean offeredOn(String deviceProfile) {', 1)[1].split('}', 1)[0]
        self.assertEqual(' '.join(offered.split()), 'return "s2pro".equals(deviceProfile) || "smini".equals(deviceProfile) || "ace".equals(deviceProfile) || "dmg".equals(deviceProfile) || "evo".equals(deviceProfile) || "fitelite".equals(deviceProfile) || "ds".equals(deviceProfile);')

    def test_on_is_refused_off_the_s2_pro_without_root_and_on_bad_input(self):
        for refusal in self.OTHER_DEVICES + [dict(root=0)]:
            with self.subTest(refusal=refusal):
                result, after, writes = self.run_command('on', GAMEWINDOW, **refusal)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual((after, writes), (GAMEWINDOW, []))
        for action, extra in (('toggle', ()), ('', ()), ('on', ('again',)), (None, ())):
            with self.subTest(action=action, extra=extra):
                result, after, writes = self.run_command(action, GAMEWINDOW, extra=extra)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual((after, writes), (GAMEWINDOW, []))
        # A list with anything but component names is left alone.
        for stored in (f'{GAMEWINDOW}; rm -rf /', f'{GAMEWINDOW} {OURS}', '$(id)'):
            for action in ('on', 'off'):
                result, after, writes = self.run_command(action, stored)
                self.assertNotEqual(result.returncode, 0, stored)
                self.assertEqual((after, writes), (stored, []))

    def test_off_and_status_work_on_any_device_and_firmware(self):
        # After a firmware or GameWindow update the device is unknown: the bar must still go off.
        for device in self.OTHER_DEVICES:
            with self.subTest(device=device):
                result, after, writes = self.run_command('off', f'{GAMEWINDOW}:{OURS}', **device)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(after, GAMEWINDOW)
                self.assertIn('volume_bar=0', result.stdout)
                result, after, writes = self.run_command('status', f'{GAMEWINDOW}:{OURS}', **device)
                self.assertEqual((result.returncode, after, writes), (0, f'{GAMEWINDOW}:{OURS}', []))
                self.assertIn('volume_bar=1', result.stdout)
        result, after, writes = self.run_command('off', f'{GAMEWINDOW}:{OURS}', root=0)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual((after, writes), (f'{GAMEWINDOW}:{OURS}', []))

    def run_restore_step(self, stored, *, settings_exists=True):
        with tempfile.TemporaryDirectory(prefix='volume-bar-') as directory:
            store = Path(directory) / 'list'
            if stored is not None:
                store.write_text(stored)
            mock = f'''
settings() {{
    case "$1 $2 $3" in
        'get secure enabled_accessibility_services') if [ -f {shlex.quote(str(store))} ]; then cat {shlex.quote(str(store))}; echo; else echo null; fi;;
        'put secure enabled_accessibility_services') printf '%s' "$4" > {shlex.quote(str(store))};;
        'delete secure enabled_accessibility_services') rm -f {shlex.quote(str(store))};;
        *) exit 9;;
    esac
}}
''' if settings_exists else 'PATH=/nonexistent\n'
            script = mock + self.helpers() + '\nvolume_bar_restore; echo "rc=$?"\n'
            result = subprocess.run(['/bin/sh', '-c', script], capture_output=True, text=True)
            return result, (store.read_text() if store.exists() else None)

    def test_restore_and_remove_everything_switch_the_bar_off(self):
        result, after = self.run_restore_step(f'{GAMEWINDOW}:{OURS}')
        self.assertEqual((result.stdout.strip(), after), ('rc=0', GAMEWINDOW))
        result, after = self.run_restore_step(OURS)
        self.assertEqual((result.stdout.strip(), after), ('rc=0', None))
        # Nothing of ours in the list: untouched. A list it cannot read, or no settings command
        # at all, never stops Restore.
        result, after = self.run_restore_step(GAMEWINDOW)
        self.assertEqual((result.stdout.strip(), after), ('rc=0', GAMEWINDOW))
        result, after = self.run_restore_step(f'{GAMEWINDOW} {OURS}')
        self.assertEqual((result.stdout.strip(), after), ('rc=0', f'{GAMEWINDOW} {OURS}'))
        result, after = self.run_restore_step(f'{GAMEWINDOW}:{OURS}', settings_exists=False)
        self.assertEqual((result.stdout.strip(), after), ('rc=0', f'{GAMEWINDOW}:{OURS}'))
        source = BACKEND.read_text()
        restore = source.split('\n    restore)\n', 1)[1].split('\n    remove-all)\n', 1)[0]
        self.assertIn('        restore_stock\n        volume_bar_restore\n', restore)
        remove = source.split('\n    remove-all)\n', 1)[1].split('\n    reboot)\n', 1)[0]
        self.assertIn('volume_bar_restore', remove.split('restore_stock', 1)[0])
        # The app then stops a service still running itself, which needs no root.
        activity = (JAVA / 'MainActivity.java').read_text()
        handler = activity.split('if (succeeded && restoring) {', 1)[1].split('EqPrefs.ON_INTENT', 1)[0]
        self.assertIn('VolumeBarService.stopRunning();', handler)
        self.assertIn('.putBoolean(VolumeBar.WANTED, false).apply();', handler)


class VolumeBarAppTests(unittest.TestCase):
    def test_service_sees_keys_only_and_is_not_exported(self):
        app = ET.parse(MAIN / 'AndroidManifest.xml').getroot().find('application')
        service, = [node for node in app.findall('service') if node.attrib[ANDROID + 'name'] == '.VolumeBarService']
        self.assertEqual(service.attrib[ANDROID + 'exported'], 'false')
        # Enabled in the manifest: Android's accessibility manager learns of services only at an
        # install, an update and at boot, never when an app enables its own component (S2 Pro,
        # 2026-12-15), so a service that starts out disabled could not be switched on.
        self.assertEqual(service.attrib[ANDROID + 'enabled'], 'true')
        self.assertEqual(service.attrib[ANDROID + 'permission'], 'android.permission.BIND_ACCESSIBILITY_SERVICE')
        config = ET.parse(MAIN / 'res/xml/volume_bar_service.xml').getroot()
        self.assertEqual(config.attrib[ANDROID + 'accessibilityFlags'], 'flagRequestFilterKeyEvents')
        self.assertEqual(config.attrib[ANDROID + 'canRequestFilterKeyEvents'], 'true')
        self.assertEqual(config.attrib[ANDROID + 'canRetrieveWindowContent'], 'false')
        self.assertNotIn(ANDROID + 'accessibilityEventTypes', config.attrib)
        for forbidden in ('canPerformGestures', 'canRequestTouchExplorationMode', 'canTakeScreenshot',
                          'canControlMagnification', 'canRequestFingerprintGestures'):
            self.assertNotIn(ANDROID + forbidden, config.attrib)
        source = (JAVA / 'VolumeBarService.java').read_text()
        self.assertIn('public void onAccessibilityEvent(AccessibilityEvent event) { }', source)
        for forbidden in ('getRootInActiveWindow', 'getWindows(', 'performGlobalAction', 'dispatchGesture',
                          'FLAG_SHOW_UI', 'Toast'):
            self.assertNotIn(forbidden, source)
        self.assertIn('TYPE_ACCESSIBILITY_OVERLAY', source)
        self.assertIn('FLAG_NOT_TOUCHABLE', source)
        # The app never disables or enables the component: it only puts a state stored by an
        # earlier build back to the manifest's, and never with a command that would stop the app.
        self.assertNotIn('COMPONENT_ENABLED_STATE_DISABLED', source)
        self.assertNotIn('COMPONENT_ENABLED_STATE_ENABLED', source)
        self.assertEqual(source.count('setComponentEnabledSetting('), 1)
        self.assertIn('PackageManager.COMPONENT_ENABLED_STATE_DEFAULT,\n                    PackageManager.DONT_KILL_APP);', source)
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertNotIn('setComponent(', activity)
        self.assertNotIn('componentEnabled(', activity)
        self.assertNotIn('setComponentEnabledSetting', activity)
        self.assertNotIn('pm enable', BACKEND.read_text())
        self.assertNotIn('pm disable', BACKEND.read_text())

    def test_the_dial_device_shows_the_bar_on_a_volume_change_over_gamewindows_own_indicator(self):
        # 2026-12-20, the Pocket DMG only: its dial is GameWindow's, which sets the volume itself and
        # draws a strip of 134 x 604 px at 17 px from the right edge of the 1240 x 1080 screen (2.25 px per dp).
        service = (JAVA / 'VolumeBarService.java').read_text()
        connected = service.split('protected void onServiceConnected() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('dial = getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE).getBoolean(VolumeBar.DIAL, false);', connected)
        self.assertLess(connected.index('disableSelf();'), connected.index('followVolume();'))
        follow = service.split('private void followVolume() {', 1)[1].split('\n    }\n', 1)[0]
        # Nothing is registered anywhere else, and only the media stream shows the bar.
        self.assertTrue(follow.lstrip().startswith('if (!dial || volumeChanged != null) return;'))
        self.assertIn('if (intent.getIntExtra(VolumeBar.VOLUME_STREAM, -1) != AudioManager.STREAM_MUSIC) return;', follow)
        self.assertIn('showBar();', follow)
        self.assertNotIn('setStreamVolume', follow)
        self.assertEqual(service.count('registerReceiver(volumeChanged'), 2)  # register and unregister
        for end in ('public void onDestroy() {', 'public boolean onUnbind(android.content.Intent intent) {'):
            self.assertIn('stopFollowing();', service.split(end, 1)[1].split('\n    }\n', 1)[0])
        bar = service.split('private void showBar() {', 1)[1].split('\n    }\n', 1)[0]
        # Always right, no gap to the EQ block, close to the edge: each only on the dial device.
        # "cover" = the dial device (2026-12-22; "Volume from the wheel", which had its own shape, came out the same day).
        self.assertIn('boolean cover = covers();', bar)
        self.assertIn('if (cover) position = "right";', bar)
        self.assertIn('if (cover) gap = 0;', bar)
        self.assertIn('if (cover) margin = Ui.dp(this, VolumeBar.DIAL_EDGE_DP);', bar)
        self.assertIn('if (cover) blockLong = VolumeBar.dialBlockLong(longSide, Ui.dp(this, 2), max);', bar)
        self.assertEqual(service.count('if (cover) '), 4)
        self.assertNotIn('if (dial) ', service)
        self.assertIn('private boolean covers() {\n        return dial;\n    }', service)
        # Longer on screen than GameWindow's indicator, which goes 2 s after the last step.
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('boolean dial = device && VolumeBar.dial(status.get("device_profile"));', activity)
        self.assertIn('volumeBarPosition.setVisibility(volumeBarDial ? View.GONE : View.VISIBLE);', activity)

    def test_volume_from_the_wheel_is_gone_and_the_wheels_keys_are_nobodys_but_gamewindows(self):
        # 2026-12-22: taken out once GameWindow's own strip had the retro look ("we don't want both routes").
        service = (JAVA / 'VolumeBarService.java').read_text()
        activity = (JAVA / 'MainActivity.java').read_text()
        logic = (JAVA / 'VolumeBar.java').read_text()
        for source in (service, activity, logic):
            for gone in ('Volume from the wheel', 'VolumeBar.WHEEL', 'wheelKey', 'wheelCode', 'WHEEL_RESTORE', 'muteTarget',
                         'volumeBarWheel', 'VOLUME_WHEEL_HELP'):
                self.assertNotIn(gone, source, gone)
        self.assertNotIn('"wheel"', logic)
        # The wheel's three keys (F13, F14, F15: 183, 184, 185) are named nowhere and no scan code is read.
        for source in (service, logic):
            self.assertIsNone(re.search(r'\b18[345]\b|KEYCODE_F1[345]|getScanCode', source))
        # The service looks at the two volume keys first, as on every other device.
        keys = service.split('protected boolean onKeyEvent(KeyEvent event) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertTrue(keys.lstrip().startswith('if (audio == null) return false;\n        int key = event.getKeyCode();\n'
                                                 '        boolean up = key == KeyEvent.KEYCODE_VOLUME_UP;'))
        # On the dial device a volume change shows the strip's touch area or the covering bar; nothing sets the volume there.
        follow = service.split('private void followVolume() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (strip()) showStripTap(); else showBar();', follow)
        self.assertNotIn('setStreamVolume', follow)
        # No Position on the DMG, where GameWindow places the strip; everywhere else as before.
        shown = activity.split('private void showVolumeBarPosition() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertEqual(shown.count('volumeBarDial ? View.GONE : View.VISIBLE'), 2)

    def test_the_panel_opened_from_the_bar_offers_one_read_of_what_is_playing(self):
        # 2026-12-20: an "i" beside On, only where no route tile is beside the panel.
        service = (JAVA / 'RouteOverlayService.java').read_text()
        opened = service.split('private void openEqPanel() {', 1)[1]
        # Since 0.12.11 (his word, 2026-12-26) the Headphone EQ's panel has it too, with the headphone look.
        offer = opened.split('if (panelOnly && tile == null) {', 1)[1].split('\n        }\n', 1)[0]
        # The same read-only look the tile takes, handed to the panel by the service. Since 0.12.6 (his plan,
        # 2026-12-25) it is taken again while the audio side is busy; since 0.12.11 for 10 s at most.
        self.assertIn('eqPanel.showRouteInfo(phones ? this::lookAtHeadphonesUntilAnswered : this::lookUntilAnswered);', offer)
        self.assertIn('private RouteOverlayStatus lookUntilAnswered() { return lookUntilAnswered(this::lookAtRoute); }', service)
        patient = service.split('private RouteOverlayStatus lookUntilAnswered(java.util.function.Supplier<RouteOverlayStatus> look) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertEqual(patient.count('look.get()'), 2)
        self.assertNotIn('root.', patient)  # Nothing but that look.
        phones = service.split('private RouteOverlayStatus lookAtHeadphonesUntilAnswered() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('root.inspectUsbEqOverlay();', phones)  # The tile's own read-only headphone look, nothing else.
        self.assertEqual(phones.count('root.'), 1)
        look = service.split('private RouteOverlayStatus lookAtRoute() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('RootClient.Result result = root.inspectRouteOverlay();', look)
        self.assertIn('return RouteOverlayStatus.parse(result.exitCode, result.output, result.timedOut);', look)
        self.assertEqual(service.count('showRouteInfo('), 1)
        panel = (JAVA / 'OverlayEq.java').read_text()
        build = panel.split('View build(int routePath) {', 1)[1]
        # Hidden until asked for, and placed before On.
        self.assertIn('infoChip = quiet(Ui.chip(context, "i"));', build)
        self.assertIn('infoChip.setVisibility(View.GONE);', build)
        self.assertLess(build.index('header.addView(infoChip, infoParams);'), build.index('header.addView(power,'))
        self.assertIn('routeInfo.setVisibility(View.GONE);', build)
        tap = panel.split('private void toggleRouteInfo() {', 1)[1].split('\n    }\n', 1)[0]
        # A second tap hides. Since 0.12.6 (his plan, 2026-12-25) the "i" shows what the look at opening found
        # and takes no look of its own for that; while that look runs it waits for it.
        self.assertLess(tap.index('routeInfo.setVisibility(View.GONE);'), tap.index('routeInfo.setVisibility(View.VISIBLE);'))
        self.assertNotIn('routeReader.get()', tap)
        self.assertIn('if (routeAnswer != null) routeInfo.setText(routeAnswer + "\\n" + ROUTE_AGAIN);\n'
                      '        else if (routeChecking) routeInfo.setText(routeReading());\n        else readRoute();', tap)
        # Reading again is the user's own tap on the lines, and nothing else: one read at a time, the same
        # read-only look, nothing repeats, nothing in the background.
        read = panel.split('private void readRoute() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('if (routeReading || routeChecking || routeReader == null) return;', read)
        self.assertEqual(read.count('routeReader.get()'), 1)
        self.assertEqual(panel.count('routeReader.get()'), 1)
        # Since 0.12.11 the two texts are the speakers' or, on the Headphone EQ's panel, the USB output's.
        self.assertIn('final String unread = routeUnread();', read)
        self.assertIn('said = RouteOverlayStatus.answered(found) ? routeSaid(found) : unread;', read)
        self.assertIn('private String routeUnread() { return headphones ? USB_UNREAD : ROUTE_UNREAD; }', (JAVA / 'OverlayEq.java').read_text())
        self.assertIn('new Thread(', read)
        self.assertNotIn('postDelayed', read)
        self.assertNotIn('worker.', read)
        self.assertIn('if (!disposed) routeInfo.setText(shown + "\\n" + ROUTE_AGAIN);', read)
        self.assertEqual(panel.count('readRoute()'), 3)  # Its definition, the tap on the lines, and a panel that had no look at opening.
        self.assertIn('routeInfo.setOnClickListener(view -> readRoute());', build)
        # Reading only: the panel's own root calls stay the EQ's.
        self.assertNotIn('inspectRouteOverlay', panel)
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('There, a tap on i beside On shows what is playing.', activity)

    def test_the_eq_block_and_the_two_key_press_open_the_speaker_eq_panel(self):
        service = (JAVA / 'VolumeBarService.java').read_text()
        # The bar itself still takes no touch; the EQ block is a window of its own that does.
        bar = service.split('private void showBar() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE', bar)
        self.assertIn('showEqBlock(blockParams);', bar)
        # Centred together: flat, the bar moves left; upright, it moves down and the block sits on top.
        self.assertIn('if (upright) params.y = -VolumeBar.barOffset(gap, blockLong); else params.x = VolumeBar.barOffset(gap, blockLong);', bar)
        place = service.split('private WindowManager.LayoutParams blockParams(', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('TYPE_ACCESSIBILITY_OVERLAY', place)
        self.assertIn('FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL', place)
        self.assertNotIn('FLAG_NOT_TOUCHABLE', place)
        self.assertNotIn('MATCH_PARENT', place)
        self.assertIn('int offset = VolumeBar.eqOffset(barLong, gap, blockLong);', place)
        self.assertIn('if (upright) params.y = -offset; else params.x = offset;', place)
        block = service.split('private void showEqBlock(', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('block.setOnClickListener(view -> openEq());', block)
        # A frame and the letters in the accent colour: no bright fill.
        drawn = service.split('private static final class EqBlockView extends View {', 1)[1]
        self.assertIn('canvas.drawText("EQ"', drawn)
        self.assertEqual(drawn.count('paint.setColor(theme.accent);'), 1)
        self.assertLess(drawn.index('paint.setColor(theme.surface);'), drawn.index('paint.setColor(theme.accent);'))
        self.assertLess(drawn.index('paint.setColor(theme.accent);'), drawn.index('canvas.drawText("EQ"'))
        self.assertNotIn('ON_ACCENT', service)
        self.assertNotIn('Ui.ACCENT', service)
        # It goes with the bar.
        hide = service.split('private void hideBar() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('windows.removeViewImmediate(eqBlock);', hide)
        self.assertLess(hide.index('removeViewImmediate(eqBlock)'), hide.index('if (bar == null) return;'))
        # Opening: the panel needs "display over other apps"; without it the app is opened, and
        # nothing else is started. No toast.
        opening = service.split('private void openEq() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(opening.index('hideBar();'), opening.index('Settings.canDrawOverlays(this)'))
        self.assertLess(opening.index('if (!Settings.canDrawOverlays(this)) {'), opening.index('startForegroundService('))
        self.assertIn('new android.content.Intent(this, MainActivity.class)', opening)
        self.assertIn('.setAction(RouteOverlayService.OPEN_EQ)', opening)
        # Until 0.12.4 this was the service's only start. 0.12.5 (his word, 2026-12-25) adds one more and no
        # other: the visualiser by the user's own buttons, from watchShortcut, behind its own gates.
        watch = service.split('private void watchShortcut(KeyEvent event, int key) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertEqual(opening.count('startForegroundService('), 1)
        self.assertEqual(watch.count('startForegroundService('), 1)
        self.assertLess(watch.index('if (!preferences.getBoolean(VisualiserEngine.TRIAL, false)) return;'), watch.index('startForegroundService('))
        self.assertLess(watch.index('if (!Settings.canDrawOverlays(this)) return;'), watch.index('startForegroundService('))
        self.assertEqual(service.count('startForegroundService('), 2)
        self.assertEqual(service.count('startActivity('), 1)
        # 2026-12-24, a FIT Elite where the floating tile was never on: "EQ" opened nothing. The app now gives
        # itself the permission through root first, once per tap, and only then falls back to opening the app.
        self.assertLess(opening.index('if (!overlayAsked) {'), opening.index('startActivity('))
        self.assertIn('overlayAsked = true;\n                    grantOverlayThenOpenEq();\n                    return;', opening)
        self.assertEqual(opening.count('overlayAsked = false;'), 3)   # before the app, before the panel, on a refusal
        grant = service.split('private void grantOverlayThenOpenEq() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('new Thread(() -> {', grant)
        self.assertIn('new RootClient(getApplicationContext()).grantOverlay();', grant)
        self.assertIn('handler.post(() -> { if (audio != null) openEq(); else overlayAsked = false; });', grant)
        self.assertEqual(service.count('grantOverlay()'), 1)
        self.assertEqual(service.count('grantOverlayThenOpenEq();'), 1)
        # Switching the bar on gives it too, on a supported device only (the switch's own check), and never stops the switch.
        backend = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        on = backend.split('\n    volume-bar)\n', 1)[1].split('            off) volume_bar_remove', 1)[0]
        self.assertIn("appops set dev.dmgaudio.fix SYSTEM_ALERT_WINDOW allow || :", on)
        self.assertLess(on.index("fail 'The themed volume bar is not offered on this device yet'"), on.index('SYSTEM_ALERT_WINDOW'))
        self.assertEqual(backend.count('SYSTEM_ALERT_WINDOW allow'), 2)
        # The answer is the state read before the strip's sync, which reads it once more.
        end = backend.split('            off) volume_bar_remove', 1)[1].split(';;\n    ', 2)[1]
        self.assertIn('volume_bar_answer=$VOLUME_BAR_ON\n        [ "$2" = status ] || wheel_strip_sync || :\n'
                      '        kv volume_bar "$volume_bar_answer"; kv success 1', end)
        # Two keys: checked on a first press only, before that press steps; the first key's step is
        # taken back, both releases are swallowed, and no hold runs on.
        key = service.split('protected boolean onKeyEvent(KeyEvent event) {', 1)[1].split('\n    }\n', 1)[0]
        combo = 'if (VolumeBar.combo(up ? downTaken : upTaken, event.getEventTime() - pressedAt, repeats)) {'
        self.assertIn(combo, key)
        self.assertLess(key.index('if (action == VolumeBar.SWALLOW) {'), key.index(combo))
        self.assertLess(key.index(combo), key.index('if (!step(action)) return false;'))
        taken = key.split(combo, 1)[1].split('return true;', 1)[0]
        for line in ('stopRepeat();', 'undoStep();', 'pressedAt = 0;', 'if (up) upTaken = true; else downTaken = true;', 'openEq();'):
            self.assertIn(line, taken)
        undo = service.split('private void undoStep() {', 1)[1].split('\n    }\n', 1)[0]
        # Only the bar's own step is taken back, and only when nothing else moved the volume since.
        self.assertIn('audio.getStreamVolume(AudioManager.STREAM_MUSIC) == leftAt && leftAt != steppedFrom', undo)
        self.assertIn('audio.setStreamVolume(AudioManager.STREAM_MUSIC, steppedFrom, 0);', undo)
        # The route overlay's side: the panel alone, and the service ends with it.
        overlay = (JAVA / 'RouteOverlayService.java').read_text()
        self.assertIn('static final String OPEN_EQ = "dev.dmgaudio.fix.OPEN_EQ_PANEL";', overlay)
        start = overlay.split('public int onStartCommand(Intent intent, int flags, int startId) {', 1)[1].split('\n    }\n', 1)[0]
        # The permission check comes first, as for the tile.
        self.assertLess(start.index('!Settings.canDrawOverlays(this)'), start.index('OPEN_EQ.equals(intent.getAction())'))
        asked = start.split('if (intent != null && OPEN_EQ.equals(intent.getAction())) {', 1)[1].split('\n        }\n', 1)[0]
        self.assertTrue(asked.lstrip().startswith('if (cover != null || opening) return START_NOT_STICKY;'))
        self.assertNotIn('showTile', asked)
        rest = start.split('if (intent != null && OPEN_EQ.equals(intent.getAction())) {', 1)[1].split('if (panelOnly) {', 1)[0]
        self.assertLess(rest.index('if (tile != null) {'), rest.index('panelOnly = true;'))
        self.assertLess(rest.index('panelOnly = true;'), rest.index('openOnPlayingPath();'))
        # Without the tile, since 0.12.6 (his plan, 2026-12-25): the panel opens at once on the path used last and
        # says it is checking; the look goes on behind it and its answer moves the panel to the path that is playing.
        playing = overlay.split('private void openOnPlayingPath() {', 1)[1].split('\n    }\n', 1)[0]
        # Since 0.12.10 a first branch opens the Headphone EQ's panel at once while USB headphones are in use;
        # what follows it is the speakers' way, unchanged, and is what is checked here.
        headphones, playing = playing.split('            return;\n        }\n', 1)
        self.assertIn('if (phones()) {', headphones)
        self.assertNotIn('worker.execute', headphones)
        self.assertLess(playing.index('lastEqNote = RouteOverlayStatus.CHECKING_NOTE;'), playing.index('openEqPanel();'))
        self.assertLess(playing.index('openEqPanel();'), playing.index('worker.execute(() -> {'))
        self.assertIn('lastEqPath = -1;', playing)
        self.assertIn('asked.routeChecking();', playing)
        self.assertIn('RouteOverlayStatus status = null;', playing)
        self.assertIn('status = lookUntilAnswered();', playing)
        self.assertIn('root.inspectRouteOverlay();', overlay.split('private RouteOverlayStatus lookAtRoute() {', 1)[1].split('\n    }\n', 1)[0])
        # 2026-12-24 (his yes): one supported path is still that path; with several open the choice is
        # RouteOverlayStatus.opensOn (tests in test_route_overlay_status), no longer "none".
        self.assertIn('path = RouteOverlayStatus.opensOn(status, musicActive());', playing)
        # No real answer (the audio side busy) is looked at again every 0.4 s on the worker thread, then it stops
        # for good. CHANGED in 0.12.11 (his yes, 2026-12-26): for 10 s instead of nine tries (3.6 s). Seen on
        # his DMG: the panel's own first read held the app's audio commands for 5.5 s, so the look never ran.
        patient = overlay.split('private RouteOverlayStatus lookUntilAnswered(java.util.function.Supplier<RouteOverlayStatus> look) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('long until = android.os.SystemClock.uptimeMillis() + OPEN_WAIT_MS;', patient)
        self.assertIn('while (RouteOverlayStatus.worthAgain(status) && !stopped && android.os.SystemClock.uptimeMillis() < until) {\n'
                      '            android.os.SystemClock.sleep(OPEN_BUSY_WAIT_MS);\n'
                      '            status = look.get();', patient)
        self.assertIn('static final long OPEN_WAIT_MS = 10000;', overlay)
        self.assertNotIn('OPEN_BUSY_RETRIES', overlay)
        self.assertIn('static final long OPEN_BUSY_WAIT_MS = 400;', overlay)
        self.assertNotIn('SystemClock.sleep(', playing.split('worker.execute(() -> {', 1)[0])  # Never on the main thread.
        self.assertNotIn('postDelayed', playing)
        self.assertEqual(overlay.count('lookUntilAnswered()'), 2)  # Its definition and this opening; the "i" gets it by name.
        # Audit 80, LK1 (his yes 2026-12-25): only a look that can heal by waiting is repeated, never refused root,
        # a fault or a look that timed out.
        self.assertIn('return status != null && (status.state == State.BUSY || status.state == State.CHECKING);',
                      (JAVA / 'RouteOverlayStatus.java').read_text())
        # Audit 80, TM1 (his yes 2026-12-25): a fader, a preset or On/Off used before the answer keeps the tab too.
        eq = (JAVA / 'OverlayEq.java').read_text()
        self.assertIn('pathPicked = true;', eq.split('private void edited() {', 1)[1].split('\n    }\n', 1)[0])
        self.assertIn('pathPicked = true;', eq.split('power.setOnClickListener(view -> {', 1)[1].split('queue(0);', 1)[0])
        self.assertEqual(eq.count('pathPicked = true;'), 3)
        # A look that still has no answer counts as not read.
        self.assertIn('if (!RouteOverlayStatus.answered(status)) status = null;', playing)
        status = (JAVA / 'RouteOverlayStatus.java').read_text()
        self.assertIn('return status != null && (status.state == State.SUPPORTED || status.state == State.UNSUPPORTED\n'
                      '                || status.state == State.MIXED || status.state == State.IDLE);', status)
        # The panel is told when it fell back or had to choose, and says so under its state line.
        self.assertIn('final String note = RouteOverlayStatus.openedNote(status, path);', playing)
        self.assertIn('if (tile == null) lastEqNote = note;', playing)
        # Since 0.12.10: the Headphone EQ's panel while USB headphones are in use, else the speakers' as before.
        self.assertIn('View panel = eqPanel.build(phones ? OverlayEq.HEADPHONES : lastEqPath);\n        if (!phones) eqPanel.noteOpening(lastEqNote);', overlay)
        panel = (JAVA / 'OverlayEq.java').read_text()
        self.assertIn('if (openingNote != null && !failed && supported && why == null && loaded) text += "\\n" + openingNote;', panel)
        self.assertIn('openingNote = null;', panel.split('pathChips[index].setOnClickListener(view -> {', 1)[1].split('show();', 1)[0])
        # The answer moves the panel only where no path was picked by hand, and only the panel that asked.
        self.assertIn('if (eqPanel == asked) asked.routeFound(found, playing, note);', playing)
        self.assertIn('pathPicked = true;', panel.split('pathChips[index].setOnClickListener(view -> {', 1)[1].split('show();', 1)[0])
        found = panel.split('void routeFound(RouteOverlayStatus status, int playing, String note) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('openingNote = pathPicked ? null : note;', found)
        self.assertIn('if (!pathPicked && playing >= 0 && playing <= 2 && playing != path) {', found)
        self.assertIn('routeAnswer = routeSaid(status);', found)
        self.assertNotIn('LAST_PATH', found)  # The path that plays is not stored as the user's choice.
        # Whether music plays is Android's own word, read only; a refusal counts as no.
        music = overlay.split('private boolean musicActive() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('return audio != null && audio.isMusicActive();', music)
        self.assertIn('return false;', music)
        # The tile's own looks choose the same way.
        self.assertIn('lastEqPath = RouteOverlayStatus.opensOn(status, musicActive());\n'
                      '                    lastEqNote = RouteOverlayStatus.openedNote(status, lastEqPath);', overlay)
        self.assertIn('int path = -1;', playing)
        posted = playing.split('handler.post(() -> {', 1)[1]
        for line in ('if (stopped) return;', 'if (tile == null) lastEqPath = playing;'):
            self.assertIn(line, posted)
        self.assertLess(posted.index('if (stopped) return;'), posted.index('asked.routeFound('))
        # A panel that could not be shown ends the service that was started for it alone.
        self.assertIn('if (cover == null && panelOnly && tile == null) stopSelf();', playing)
        # CHANGED in 0.12.11: three, not two. The third is the tile's read of the speakers in the same look
        # where the headphone backend said the Headphone EQ is not there (audit 84, RD1).
        self.assertEqual(overlay.count('inspectRouteOverlay()'), 3)
        closing = overlay.split('private void closeEqPanel() {', 1)[1].split('\n    }\n', 1)[0]
        # CHANGED in 0.12.11: not while the panel only turns to the other output (plugged in or pulled).
        self.assertTrue(closing.rstrip().endswith('if (panelOnly && tile == null && !turning) stopSelf();'))
        self.assertIn('service android:name=".RouteOverlayService" android:exported="false"', (MAIN / 'AndroidManifest.xml').read_text())
        self.assertIn('A tap on the EQ block at the end of the bar', (JAVA / 'MainActivity.java').read_text())

    def test_the_service_switches_itself_off_where_the_bar_is_not_offered(self):
        # Every device lists the service under Accessibility now. Switched on by hand on a device
        # the bar is not offered on, or before the app has seen the device, it handles no key and
        # takes itself out of Android's list.
        service = (JAVA / 'VolumeBarService.java').read_text()
        connected = service.split('protected void onServiceConnected() {', 1)[1].split('\n    }\n', 1)[0]
        gate = ('if (!getSharedPreferences(VolumeBar.PREFS, MODE_PRIVATE).getBoolean(VolumeBar.OFFERED, false)) {\n'
                '            disableSelf();\n            return;\n        }')
        self.assertIn(gate, connected)
        for later in ('audio = ', 'windows = ', 'running = this;'):
            self.assertLess(connected.index(gate), connected.index(later))
        # Without the audio manager no key is taken.
        key = service.split('protected boolean onKeyEvent(KeyEvent event) {', 1)[1]
        self.assertTrue(key.lstrip().startswith('if (audio == null) return false;'))
        self.assertIn('static final String OFFERED = "offered";', (JAVA / 'VolumeBar.java').read_text())
        # Only the app sets the mark, from the backend's own report of the device, S2 Pro only.
        activity = (JAVA / 'MainActivity.java').read_text()
        self.assertEqual(activity.count('VolumeBar.OFFERED'), 2)
        device = activity.split('static boolean volumeBarDevice(Map<String, String> status) {', 1)[1].split('}', 1)[0]
        self.assertIn('"1".equals(status.get("supported")) && VolumeBar.offeredOn(status.get("device_profile"))', device)
        self.assertNotIn('||', device)
        mark = activity.split('if (status.get("device_profile") != null) {', 1)[1].split('\n        }\n', 1)[0]
        self.assertIn('boolean device = volumeBarDevice(status);', mark)
        self.assertIn('putBoolean(VolumeBar.OFFERED, device)', mark)
        for name in ('BootReceiver.java', 'RouteOverlayService.java', 'RootClient.java'):
            self.assertNotIn('OFFERED', (JAVA / name).read_text())
        # The switch can stop the running service without root.
        stop = service.split('static void stopRunning() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('service.disableSelf();', stop)
        self.assertIn('if (running == this) running = null;', service)

    def test_restore_and_remove_everything_wait_for_a_running_switch(self):
        # A switch-on still running would put the bar back after Restore had taken it out.
        source = (JAVA / 'MainActivity.java').read_text()
        buttons = source.split('private void updateRecoveryButtons() {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('restoreButton.setEnabled(!busy && !volumeBarBusy && ', buttons)
        self.assertIn('removeAllButton.setEnabled(!busy && !volumeBarBusy && ', buttons)
        self.assertEqual(source.count('restoreButton.setEnabled('), 1)
        self.assertEqual(source.count('removeAllButton.setEnabled('), 1)
        flow = source.split('    private void volumeBar(String action) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('volumeBarBusy = true;\n        volumeBarSwitch.setEnabled(false);\n        updateRecoveryButtons();', flow)
        self.assertIn('volumeBarBusy = false;\n                if (isFinishing() || isDestroyed()) return;\n'
                      '                updateRecoveryButtons();', flow)
        # And the confirmation that was already open does nothing meanwhile.
        for action in ('perform("restore");', 'perform("remove-all");'):
            listener = source.split(action, 1)[0].rsplit('setOnClickListener(v -> {', 1)[1]
            self.assertTrue(listener.lstrip().startswith('if (volumeBarBusy) return;'), action)

    def test_off_without_root_leaves_no_wrong_note(self):
        # The service takes its own entry out; the note about a left-over entry shows only if one is left.
        source = (JAVA / 'MainActivity.java').read_text()
        flow = source.split('    private void volumeBar(String action) {', 1)[1].split('\n    }\n', 1)[0]
        gone = '} else if ("off".equals(action) && !VolumeBarService.listed(this)) {'
        self.assertIn(gone, flow)
        self.assertIn('volumeBarNote.setVisibility(View.GONE);', flow.split(gone, 1)[1].split('} else {', 1)[0])
        self.assertLess(flow.index(gone), flow.index('could not be removed'))

    def test_wording_says_what_the_service_really_receives(self):
        activity = (JAVA / 'MainActivity.java').read_text()
        help_text = activity.split('static final String VOLUME_BAR_HELP = ', 1)[1].split('";\n', 1)[0] + '"'
        help_text = ''.join(__import__('re').findall(r'"([^"]*)"', help_text))
        strings = (MAIN / 'res/values/strings.xml').read_text()
        self.assertIn('Before installing an update from a file, switch the bar off.', help_text)
        for text in (help_text, strings):
            self.assertIn('Android hands th', text)
            self.assertIn('every key press', text)
            self.assertIn('passes every other key on unchanged and stores nothing', text)
            self.assertNotIn('nothing else', text)
            self.assertNotIn('those two keys', text)

    def test_switch_is_offered_on_the_s2_pro_only_and_is_off_by_default(self):
        source = (JAVA / 'MainActivity.java').read_text()
        offered = source.split('static boolean volumeBarOffered(Map<String, String> status) {', 1)[1].split('}', 1)[0]
        self.assertIn('VolumeBar.offeredOn(status.get("device_profile"))', offered)
        self.assertIn('"1".equals(status.get("supported"))', offered)
        self.assertNotIn('||', offered)
        self.assertIn('volumeBarCard.setVisibility(View.GONE);', source)
        # Anywhere else the card shows only while the service is still listed, and only to switch it off.
        self.assertIn('static boolean volumeBarShown(boolean offered, boolean listed) {\n        return offered || listed;', source)
        self.assertIn('(volumeBarOffered ? volumeBarKnown : volumeBarSwitch.isChecked())', source)
        self.assertIn('volumeBarPosition.setEnabled(volumeBarOffered);', source)
        flow = source.split('private void volumeBar(String action) {', 1)[1].split('new Thread(', 1)[0]
        # Off stops the service before root is asked, so it works without root and on any firmware.
        self.assertIn('VolumeBarService.stopRunning();', flow.split('if ("off".equals(action)) {', 1)[1])
        self.assertIn('VolumeBarService.restoreComponent(this);', flow)
        # Nothing switches the service on but the user's own press: boot, Apply and restore do not.
        backend = BACKEND.read_text()
        self.assertEqual(backend.count('VolumeBarService'), 1)
        self.assertEqual(backend.count('accessibility_enabled 1'), 1)
        # After an update Android may have dropped the service: the app switches it on again, once,
        # only where the user had it on and only where it is offered.
        retry = source.split('if (ok && "status".equals(action) && !listed && !volumeBarRetried', 1)[1].split('return;', 1)[0]
        self.assertIn('prefs.getBoolean(VolumeBar.WANTED, false) && volumeBarOffered(status)', retry)
        self.assertIn('volumeBarRetried = true;', retry)
        self.assertIn('volumeBar("on");', retry)
        for name in ('BootReceiver.java', 'RouteOverlayService.java'):
            self.assertNotIn('volumeBar', (JAVA / name).read_text())
            self.assertNotIn('VolumeBarService', (JAVA / name).read_text())
        self.assertEqual(source.count('volumeBar("on")'), 1)
        client = (JAVA / 'RootClient.java').read_text()
        self.assertIn('"volume-bar " + action', client)
        self.assertIn('arguments.startsWith("volume-bar ")', client)

if __name__ == '__main__':
    unittest.main()
