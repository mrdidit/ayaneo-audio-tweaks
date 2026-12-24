"""The update check: version rules, release picking, checksum and signature refusal, the root install
script with mocked Android tools, and the parts of the interface that must stay as agreed."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
PAYLOAD = ROOT / 'app/src/main/assets/payload'
SHA = 'ab' * 32
PREFIX = 'https://github.com/mrdidit/ayaneo-audio-tweaks/releases/download/'

HARNESS = r'''package dev.dmgaudio.fix;
import java.util.*;
public class UpdateHarness {
    static List<String> list(String text) { return text.isEmpty() ? new ArrayList<>() : Arrays.asList(text.split(",", -1)); }
    public static void main(String[] a) throws Exception {
        switch (a[0]) {
        case "newer": System.out.print(Updates.isNewer(a[1], a[2])); break;
        case "plain": System.out.print(Updates.plainVersion(a[1])); break;
        case "pick": {
            Updates.Release r = Updates.pick(a[1], a[2], a[3], "1".equals(a[4]), "1".equals(a[5]), list(a[6]), list(a[7]), a[8]);
            System.out.print(r == null ? "none" : r.version + "|" + r.title + "|" + r.apkUrl + "|" + r.sumsUrl);
            break;
        }
        case "picktest": {
            Updates.Release r = Updates.pickTest(a[1], "1".equals(a[2]), "1".equals(a[3]), list(a[4]), list(a[5]), a[6]);
            System.out.print(r == null ? "none" : r.version + "|" + r.title + "|" + r.apkUrl + "|" + r.sumsUrl);
            break;
        }
        case "higher": {
            Updates.Release full = a[1].isEmpty() ? null : new Updates.Release(a[1], "f", "", "u", "s");
            Updates.Release test = a[2].isEmpty() ? null : new Updates.Release(a[2], "t", "", "u", "s");
            Updates.Release r = Updates.higher(full, test);
            System.out.print(r == null ? "none" : r.title + r.version);
            break;
        }
        case "sum": System.out.print(Updates.checksumFor(a[1].replace("\\n", "\n"), a[2])); break;
        case "sha": System.out.print(Updates.sha256(new java.io.ByteArrayInputStream(a[1].getBytes("UTF-8")))); break;
        case "signers": {
            List<byte[]> x = new ArrayList<>(), y = new ArrayList<>();
            for (String s : list(a[1])) x.add(s.getBytes("UTF-8"));
            for (String s : list(a[2])) y.add(s.getBytes("UTF-8"));
            System.out.print(Updates.sameSigners(x, y));
            break;
        }
        case "refusal":
            System.out.print(Updates.refusal(a[1].isEmpty() ? null : a[1], a[2].isEmpty() ? null : a[2], a[3], a[4],
                    Long.parseLong(a[5]), a[6], Long.parseLong(a[7]), "1".equals(a[8])));
            break;
        case "due": System.out.print(Updates.checkDue(Long.parseLong(a[1]), Long.parseLong(a[2]))); break;
        case "until": System.out.print(Updates.untilHour(Integer.parseInt(a[1]), Long.parseLong(a[2]))); break;
        case "lately": System.out.print(Updates.checkedLately(Long.parseLong(a[1]), Long.parseLong(a[2]))); break;
        case "hour": System.out.print(Updates.hourLabel(Integer.parseInt(a[1])) + " " + Updates.clampHour(Integer.parseInt(a[1]))); break;
        case "notify": {
            Updates.Release r = a[2].isEmpty() ? null : new Updates.Release(a[2], "", "", "", "");
            System.out.print(Updates.shouldNotify("1".equals(a[1]), r, a[3]));
            break;
        }
        case "notes": System.out.print(Updates.shortNotes(a[1].replace("\\n", "\n"), Integer.parseInt(a[2]))); break;
        default: throw new IllegalArgumentException(a[0]);
        }
    }
}
'''


class UpdateRulesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('java is required')
        cls.temp = tempfile.TemporaryDirectory()
        directory = Path(cls.temp.name)
        (directory / 'UpdateHarness.java').write_text(HARNESS)
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-d', str(directory),
                        str(JAVA / 'Updates.java'), str(directory / 'UpdateHarness.java')], check=True)
        cls.directory = directory

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def invoke(self, *args):
        result = subprocess.run(['java', '-cp', str(self.directory), 'dev.dmgaudio.fix.UpdateHarness', *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_version_compare(self):
        cases = [('v0.6.3', '0.6.2', 'true'), ('v0.6.2', '0.6.2', 'false'), ('v0.6.1', '0.6.2', 'false'),
                 ('v0.10.0', '0.9.9', 'true'), ('v1.0', '0.6.2', 'true'), ('v0.6.2.1', '0.6.2', 'true'),
                 ('0.6.2', '0.6.2.0', 'false'), ('v0.6.3-beta', '0.6.2', 'false'), ('latest', '0.6.2', 'false'),
                 ('v0.6.3', '', 'false'), ('v0.6.3', 'unknown', 'false')]
        for tag, installed, expected in cases:
            with self.subTest(tag=tag, installed=installed):
                self.assertEqual(self.invoke('newer', tag, installed), expected)
        self.assertEqual(self.invoke('plain', 'v0.6.3'), '0.6.3')
        self.assertEqual(self.invoke('plain', 'v0.6.3-rc1'), 'null')

    def test_only_full_releases_with_both_files_from_the_repository(self):
        names = 'Ayaneo-Audio-Tweaks-0.6.3-Magisk.zip,Ayaneo-Audio-Tweaks-0.6.3.apk,README.txt,SHA256SUMS'
        urls = ','.join(PREFIX + 'v0.6.3/' + name for name in names.split(','))
        base = ['v0.6.3', 'Ayaneo Audio Tweaks 0.6.3', 'notes', '0', '0', names, urls, '0.6.2']
        self.assertEqual(self.invoke('pick', *base),
                         f'0.6.3|Ayaneo Audio Tweaks 0.6.3|{PREFIX}v0.6.3/Ayaneo-Audio-Tweaks-0.6.3.apk|{PREFIX}v0.6.3/SHA256SUMS')
        for index, value in ((3, '1'), (4, '1'), (7, '0.6.3'), (0, 'v0.6.2')):
            changed = list(base)
            changed[index] = value
            with self.subTest(index=index, value=value):
                self.assertEqual(self.invoke('pick', *changed), 'none')
        # Without SHA256SUMS, with an APK named for another version, or files from elsewhere: no update.
        self.assertEqual(self.invoke('pick', *base[:5], names.replace(',SHA256SUMS', ''),
                                     urls.rsplit(',', 1)[0], '0.6.2'), 'none')
        self.assertEqual(self.invoke('pick', *base[:5], names.replace('0.6.3.apk', '0.6.2.apk'), urls, '0.6.2'), 'none')
        self.assertEqual(self.invoke('pick', *base[:5], names, urls.replace('mrdidit/ayaneo-audio-tweaks',
                                                                            'someone/ayaneo-audio-tweaks'), '0.6.2'), 'none')
        self.assertEqual(self.invoke('pick', 'v0.6.3', '', '', '0', '0', names, urls, '0.6.2').split('|')[1], 'Version 0.6.3')

    def test_sha256sums_parsing_and_hashing(self):
        sums = f'{SHA}  Ayaneo-Audio-Tweaks-0.6.3.apk\\n{"cd" * 32} *README.txt\\n'
        self.assertEqual(self.invoke('sum', sums, 'Ayaneo-Audio-Tweaks-0.6.3.apk'), SHA)
        self.assertEqual(self.invoke('sum', sums, 'README.txt'), 'cd' * 32)
        self.assertEqual(self.invoke('sum', sums, 'Ayaneo-Audio-Tweaks-0.6.3-Magisk.zip'), 'null')
        self.assertEqual(self.invoke('sum', sums + f'{"ef" * 32}  Ayaneo-Audio-Tweaks-0.6.3.apk', 'Ayaneo-Audio-Tweaks-0.6.3.apk'), 'null')
        self.assertEqual(self.invoke('sum', 'xyz  Ayaneo-Audio-Tweaks-0.6.3.apk', 'Ayaneo-Audio-Tweaks-0.6.3.apk'), 'null')
        self.assertEqual(self.invoke('sha', 'hello'), hashlib.sha256(b'hello').hexdigest())
        # The real release format, as package_release.py writes it.
        release = (ROOT / 'tools/package_release.py').read_text()
        self.assertIn('apk = destination / f"Ayaneo-Audio-Tweaks-{version}.apk"', release)
        self.assertIn('f"{digest(path.read_bytes())}  {path.name}\\n" for path in release_files', release)

    def test_signature_and_checksum_mismatch_are_refused(self):
        self.assertEqual(self.invoke('signers', 'a,b', 'b,a'), 'true')
        self.assertEqual(self.invoke('signers', 'a', 'b'), 'false')
        self.assertEqual(self.invoke('signers', 'a', 'a,b'), 'false')
        self.assertEqual(self.invoke('signers', '', ''), 'false')
        good = [SHA, SHA, 'dev.dmgaudio.fix', '0.6.3', '30', '0.6.3', '29', '1']
        self.assertEqual(self.invoke('refusal', *good), 'null')
        expected = {
            (1, ''): "The release's SHA256SUMS does not list the APK.",
            (0, 'cd' * 32): "The download does not match the release's checksum.",
            (0, ''): "The download does not match the release's checksum.",
            (2, 'dev.other.app'): 'The download is not this app.',
            (7, '0'): 'The download is not signed by the same developer as this app.',
            (4, '29'): 'The download is not newer than the installed app.',
            (3, '0.6.4'): "The download's version does not match the release.",
        }
        for (index, value), message in expected.items():
            changed = list(good)
            changed[index] = value
            with self.subTest(index=index, value=value):
                self.assertEqual(self.invoke('refusal', *changed), message)

    def test_daily_notice_is_off_by_default_and_once_per_version(self):
        day = 24 * 3600 * 1000
        self.assertEqual(self.invoke('due', '0', str(day)), 'true')
        self.assertEqual(self.invoke('due', str(day), str(day + 3600 * 1000)), 'false')
        self.assertEqual(self.invoke('due', str(day), str(2 * day)), 'true')
        self.assertEqual(self.invoke('due', str(2 * day), str(day)), 'true')
        self.assertEqual(self.invoke('notify', '1', '0.6.3', ''), 'true')
        self.assertEqual(self.invoke('notify', '1', '0.6.3', '0.6.3'), 'false')
        self.assertEqual(self.invoke('notify', '0', '0.6.3', ''), 'false')
        self.assertEqual(self.invoke('notify', '1', '', ''), 'false')
        client = (JAVA / 'UpdateClient.java').read_text()
        self.assertIn('return prefs(context).getBoolean(NOTIFY, false);', client)
        job = (JAVA / 'UpdateJobService.java').read_text()
        self.assertIn('prefs.getBoolean(UpdateClient.NOTIFY, false)', job)
        # The job only announces: it never downloads or installs.
        for word in ('download(', 'installWithAndroid', 'installUpdate'):
            self.assertNotIn(word, job)
        self.assertEqual(self.invoke('notes', 'a\\nb\\nc', '10'), 'a\nb\nc')
        self.assertEqual(self.invoke('notes', '## Title\\n\\n\\n\\n- **Bold:** `code` text', '100'), 'Title\n\n• Bold: code text')
        self.assertTrue(self.invoke('notes', 'line one\\nline two\\nline three', '15').endswith('\n…'))

    def test_daily_check_runs_at_the_chosen_hour(self):
        hour, minute, day = 3600 * 1000, 60 * 1000, 24 * 3600 * 1000
        # From 09:30 to 12:00 is two and a half hours; to 07:00 it is tomorrow.
        self.assertEqual(self.invoke('until', '12', str(9 * hour + 30 * minute)), str(2 * hour + 30 * minute))
        self.assertEqual(self.invoke('until', '7', str(9 * hour + 30 * minute)), str(day - 2 * hour - 30 * minute))
        # The hour just reached, or under a minute away, waits a whole day: the run that plans the next one
        # starts at that hour.
        self.assertEqual(self.invoke('until', '12', str(12 * hour)), str(day))
        self.assertEqual(self.invoke('until', '12', str(12 * hour + 5 * minute)), str(day - 5 * minute))
        self.assertEqual(self.invoke('until', '12', str(12 * hour - 30 * 1000)), str(day + 30 * 1000))
        self.assertEqual(self.invoke('until', '12', str(12 * hour - 61 * 1000)), str(61 * 1000))
        self.assertEqual(self.invoke('until', '0', str(23 * hour)), str(hour))
        self.assertEqual(self.invoke('until', '23', '0'), str(23 * hour))
        # Out-of-range values cannot plan a run in the past or days ahead.
        self.assertEqual(self.invoke('until', '99', '0'), str(23 * hour))
        self.assertEqual(self.invoke('until', '-5', str(hour)), str(day - hour))
        for arguments in (('12', '0'), ('0', str(day - 1)), ('23', str(23 * hour)), ('5', str(-hour))):
            wait = int(self.invoke('until', *arguments))
            self.assertTrue(minute <= wait <= day + minute, arguments)
        self.assertEqual(self.invoke('hour', '7'), '07:00 7')
        self.assertEqual(self.invoke('hour', '23'), '23:00 23')
        self.assertEqual(self.invoke('hour', '24'), '23:00 23')
        self.assertEqual(self.invoke('hour', '-1'), '00:00 0')
        # A second start within the hour does nothing; a clock set back does not block the check.
        self.assertEqual(self.invoke('lately', '0', str(day)), 'false')
        self.assertEqual(self.invoke('lately', str(day), str(day + 59 * minute)), 'true')
        self.assertEqual(self.invoke('lately', str(day), str(day + hour)), 'false')
        self.assertEqual(self.invoke('lately', str(2 * day), str(day)), 'false')
        client = (JAVA / 'UpdateClient.java').read_text()
        schedule = client.split('static void schedule(Context context, boolean enabled) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertIn('scheduler.cancel(JOB_ID);\n        if (!enabled) return;', schedule)
        self.assertIn('long wait = Updates.untilHour(checkHour(context), intoDay);', schedule)
        self.assertIn('.setMinimumLatency(wait)', schedule)
        # No deadline: the run waits for a network after the hour, never starts without one and loses the day.
        self.assertNotIn('setOverrideDeadline', client)
        self.assertIn('.setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)', schedule)
        self.assertIn('.setPersisted(true)', schedule)
        self.assertNotIn('setPeriodic', client)
        self.assertIn('prefs(context).getInt(CHECK_HOUR, Updates.DEFAULT_CHECK_HOUR)', client)
        # The every-24-hours plan of versions up to 0.8.0 is replaced; nothing is planned while the switch is off.
        ensure = client.split('static void ensureScheduled(Context context) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertTrue(ensure.lstrip().startswith('if (!notifyEnabled(context)) return;'))
        self.assertIn('if (pending.getId() == JOB_ID && !pending.isPeriodic()) return;', ensure)
        job = (JAVA / 'UpdateJobService.java').read_text()
        self.assertLess(job.index('jobFinished(parameters, false);'), job.index('UpdateClient.schedule(this, prefs.getBoolean(UpdateClient.NOTIFY, false));'))
        self.assertIn('wanted && !Updates.checkedLately(prefs.getLong(UpdateClient.LAST_CHECK, 0), now)', job)
        main = (JAVA / 'MainActivity.java').read_text()
        self.assertIn('final SeekBar hour = Ui.slider(this, 23, false);', main)
        self.assertIn('UpdateClient.prefs(MainActivity.this).edit().putInt(UpdateClient.CHECK_HOUR, progress).apply();', main)
        self.assertIn('if (!UpdateClient.notifyEnabled(MainActivity.this)) return;', main)
        self.assertIn('UpdateClient.ensureScheduled(app);', (JAVA / 'BootReceiver.java').read_text())


    def test_the_test_pre_release_is_picked_only_as_the_one_rolling_build(self):
        # 2026-12-24: one pre-release tagged "test" holding SHA256SUMS and one APK named for its version.
        names = 'Ayaneo-Audio-Tweaks-0.11.3.apk,SHA256SUMS'
        urls = ','.join(PREFIX + 'test/' + name for name in names.split(','))
        base = ['test', '0', '1', names, urls, '0.11.0']
        self.assertEqual(self.invoke('picktest', *base),
                         f'0.11.3|Test build 0.11.3|{PREFIX}test/Ayaneo-Audio-Tweaks-0.11.3.apk|{PREFIX}test/SHA256SUMS')
        # A draft, a full release, another tag, an installed version that is as high or higher: nothing.
        for index, value in ((1, '1'), (2, '0'), (0, 'v0.11.3'), (0, 'Test'), (5, '0.11.3'), (5, '0.12.0'), (5, ''), (5, 'unknown')):
            changed = list(base)
            changed[index] = value
            with self.subTest(index=index, value=value):
                self.assertEqual(self.invoke('picktest', *changed), 'none')
        def with_files(names, urls=None):
            return self.invoke('picktest', 'test', '0', '1', names,
                               urls or ','.join(PREFIX + 'test/' + name for name in names.split(',')), '0.11.0')
        # No checksum list, no APK, two APKs, an APK not named for a plain version, a name with something added.
        for files in ('Ayaneo-Audio-Tweaks-0.11.3.apk', 'SHA256SUMS',
                      'Ayaneo-Audio-Tweaks-0.11.3.apk,Ayaneo-Audio-Tweaks-0.11.4.apk,SHA256SUMS',
                      'Ayaneo-Audio-Tweaks-0.11.3-beta.apk,SHA256SUMS', 'Ayaneo-Audio-Tweaks-v0.11.3.apk,SHA256SUMS',
                      'Ayaneo-Audio-Tweaks-00.11.3.apk,SHA256SUMS', 'Other-0.11.3.apk,SHA256SUMS'):
            with self.subTest(files=files):
                self.assertEqual(with_files(files), 'none')
        # A file that does not belong to the app's name is passed over, not counted as a second APK.
        self.assertTrue(with_files('notes.txt,' + names).startswith('0.11.3|'))
        # Files from another repository, or from another release of this one: nothing.
        self.assertEqual(with_files(names, urls.replace('mrdidit/ayaneo-audio-tweaks', 'someone/ayaneo-audio-tweaks')), 'none')
        self.assertEqual(with_files(names, urls.replace('/download/test/', '/download/v0.11.3/')), 'none')
        self.assertEqual(with_files(names, urls.replace('/download/test/', '/download/testing/')), 'none')

    def test_the_higher_of_full_release_and_test_build_is_offered_and_the_full_one_at_a_tie(self):
        for full, test, expected in (('0.12.0', '0.11.3', 'f0.12.0'), ('0.11.0', '0.11.3', 't0.11.3'), ('0.12.0', '0.12.0', 'f0.12.0'),
                                     ('', '0.11.3', 't0.11.3'), ('0.12.0', '', 'f0.12.0'), ('', '', 'none')):
            with self.subTest(full=full, test=test):
                self.assertEqual(self.invoke('higher', full, test), expected)


class TestBuildSwitchTests(unittest.TestCase):
    def test_test_builds_are_off_until_the_revealed_switch_is_turned_on(self):
        sources = {path.name: path.read_text() for path in JAVA.glob('*.java')}
        client, activity, job = sources['UpdateClient.java'], sources['MainActivity.java'], sources['UpdateJobService.java']
        # Off unless the switch has been revealed and turned on; both are off on a new install.
        self.assertIn('return prefs(context).getBoolean(TEST_BUILDS_SHOWN, false);', client)
        self.assertIn('return testBuildsShown(context) && prefs(context).getBoolean(TEST_BUILDS, false);', client)
        card = activity.split('private void buildUpdates(LinearLayout body) {', 1)[1].split('\n    }\n', 1)[0]
        # (his words, 2026-12-24) The long press is on the installed version line of the Updates card
        # alone and only reveals the switch; a second one hides it and turns test builds off.
        self.assertEqual(activity.count('setOnLongClickListener(view -> {\n            boolean shown = !UpdateClient.testBuildsShown(this);'), 1)
        self.assertIn('updateStatus.setOnLongClickListener(view -> {', card)
        self.assertNotIn('testBuildsOnLongPress', activity)
        overview = activity.split('private View buildOverview() {', 1)[1].split('private void buildUpdates', 1)[0]
        self.assertNotIn('TEST_BUILDS', overview)
        self.assertNotIn('testBuilds', overview)
        press = card.split('updateStatus.setOnLongClickListener(view -> {', 1)[1].split('\n        });\n', 1)[0]
        self.assertIn('putBoolean(UpdateClient.TEST_BUILDS_SHOWN, shown)', press)
        # Off when hidden again, and off whenever it comes into view (test build 0.11.1 stored 'on' by the
        # long press alone, and the revealed switch was drawn off over it): both presses write it.
        self.assertIn('            testBuildsSwitch.setChecked(false);\n            UpdateClient.prefs(this).edit().putBoolean(UpdateClient.TEST_BUILDS, false).apply();', press)
        self.assertNotIn('if (!shown) testBuildsSwitch', press)
        self.assertLess(press.index('putBoolean(UpdateClient.TEST_BUILDS, false)'), press.index('testBuilds.setVisibility('))
        self.assertNotIn('TEST_BUILDS, true', press)
        self.assertIn('testBuilds.setVisibility(shown ? View.VISIBLE : View.GONE);', press)
        self.assertIn('"Brilliant, you found the hidden switch. It turns on development builds, which may have faults. Not recommended."', press)
        self.assertIn('"Development builds are now disabled and the switch is hidden again."', press)
        # Text in the card, never a toast.
        self.assertNotIn('Toast', press)
        self.assertNotIn('notice(', press)
        # The switch: hidden unless revealed, showing the stored choice, and the one place that turns test builds on.
        self.assertIn('testBuilds.setVisibility(UpdateClient.testBuildsShown(this) ? View.VISIBLE : View.GONE);', card)
        self.assertIn('testBuildsSwitch.setChecked(UpdateClient.testBuilds(this));', card)
        self.assertIn('UpdateClient.prefs(this).edit().putBoolean(UpdateClient.TEST_BUILDS, checked).apply();', card)
        self.assertEqual(sum(text.count('putBoolean(UpdateClient.TEST_BUILDS,') for text in sources.values()), 2)
        self.assertEqual(sum(text.count('putBoolean(UpdateClient.TEST_BUILDS_SHOWN,') for text in sources.values()), 1)
        self.assertEqual(activity.count('"Test builds"'), 2)   # the switch and its help
        for name, text in sources.items():
            if name not in ('UpdateClient.java', 'MainActivity.java', 'UpdateJobService.java', 'Updates.java'):
                self.assertNotIn('TEST_BUILDS', text, name)
                self.assertNotIn('testBuilds', text, name)
        # With the switch off the test pre-release is not even asked for.
        latest = client.split('static Updates.Release latest(String installedVersion, boolean testBuilds)', 1)[1].split('\n    }\n', 1)[0]
        self.assertLess(latest.index('if (!testBuilds) return full;'), latest.index('Updates.TEST_RELEASE'))
        self.assertEqual(client.count('Updates.TEST_RELEASE'), 1)
        # A missing or unreadable test pre-release never stops the ordinary check.
        self.assertIn('} catch (IOException noTestBuild) {', latest)
        self.assertIn('return Updates.higher(full, test);', latest)
        # Both callers pass the device's own switch.
        self.assertIn('UpdateClient.latest(installed, UpdateClient.testBuilds(this));', activity)
        self.assertIn('UpdateClient.latest(installed == null ? "" : installed, UpdateClient.testBuilds(this));', job)
        self.assertEqual(sum(text.count('UpdateClient.latest(') for text in sources.values()), 2)
        # The download of a test build goes through the same checks: one download path, one refusal rule.
        self.assertEqual(client.count('Updates.refusal('), 1)
        self.assertEqual(client.count('static Verified download('), 1)


class UpdateSurfaceTests(unittest.TestCase):
    def test_network_is_used_only_for_github_updates(self):
        sources = {path.name: path.read_text() for path in JAVA.glob('*.java')}
        users = sorted(name for name, text in sources.items()
                       if 'HttpURLConnection' in text or 'openConnection' in text or 'java.net.Socket' in text)
        self.assertEqual(users, ['UpdateClient.java'])
        updates = sources['Updates.java']
        self.assertIn('"https://api.github.com/repos/" + REPOSITORY + "/releases/latest"', updates)
        self.assertIn('static final String USER_AGENT = "AyaneoAudioTweaks-update-check";', updates)
        client = sources['UpdateClient.java']
        self.assertIn('connection.setRequestProperty("User-Agent", Updates.USER_AGENT);', client)
        self.assertEqual(client.count('setRequestProperty('), 2)
        self.assertIn('if (!address.startsWith("https://"))', client)
        # Android's installer through a session, not a viewer intent another app would have to read.
        self.assertIn('getPackageInstaller()', client)
        self.assertNotIn('ACTION_VIEW', client)
        self.assertNotIn('ACTION_INSTALL_PACKAGE', client)

    def test_settings_card_asks_before_install_and_only_asks_for_notifications_when_switched_on(self):
        source = (JAVA / 'MainActivity.java').read_text()
        settings = source[source.index('private View buildSettings()'):source.index('private Switch option(')]
        self.assertLess(settings.index('"Share presets and settings"'), settings.index('buildUpdates(body);'))
        self.assertLess(settings.index('buildUpdates(body);'), settings.index('new KofiView(this)'))
        card = source[source.index('private void buildUpdates('):source.index('private String updateIdleText()')]
        self.assertIn('Ui.caption(this, "Updates")', card)
        self.assertIn('Ui.button(this, "Check for updates", Ui.BUTTON_TONAL)', card)
        self.assertIn('"Notify me about updates"', card)
        self.assertIn('Help.set(updateButton,', card)
        self.assertIn('Help.set(updateNotifySwitch,', card)
        # The notification permission is asked for in one place: when the switch is turned on.
        self.assertEqual(source.count('UPDATE_NOTIFICATION_PERMISSION);'), 1)
        notify = source[source.index('private void setUpdateNotify('):source.index('private final UpdateClient.Listener')]
        self.assertIn('if (enabled && Build.VERSION.SDK_INT >= 33', notify)
        # Download → confirm dialog → install; main action left, the way out right.
        offer = source[source.index('private void offerUpdate('):source.index('private void downloadUpdate(')]
        self.assertIn('dialogActions(download, later)', offer)
        self.assertNotIn('installUpdate(', offer)
        download = source[source.index('private void downloadUpdate('):source.index('private void confirmUpdate(')]
        self.assertIn('confirmUpdate(verified)', download)
        self.assertNotIn('installUpdate(', download)
        confirm = source[source.index('private void confirmUpdate('):source.index('private void installUpdate(')]
        self.assertIn('dialogActions(install, cancel)', confirm)
        self.assertIn('install.setOnClickListener', confirm[:confirm.index('installUpdate(verified)')])
        install = source[source.index('private void installUpdate('):source.index('/** The question behind the coffee')]
        self.assertLess(install.index('root.installUpdate('), install.index('UpdateClient.installWithAndroid('))
        self.assertNotIn('Toast', install)

    def test_manifest_components(self):
        manifest = (ROOT / 'app/src/main/AndroidManifest.xml').read_text()
        self.assertIn('<receiver android:name=".UpdateReceiver" android:exported="false" />', manifest)
        self.assertIn('android:name=".UpdateJobService"', manifest)
        self.assertIn('android:permission="android.permission.BIND_JOB_SERVICE"', manifest)

    def test_root_install_arguments_are_checked(self):
        source = (JAVA / 'RootClient.java').read_text()
        self.assertIn('if ("update.sh".equals(scriptName)) return new String[]{"update.sh"};', source)
        self.assertIn('return "install " + shellQuote(path) + " " + sha256;', source)


class UpdateScriptTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.base = Path(self.temp.name)
        self.cache = self.base / 'data/user/0/dev.dmgaudio.fix/cache/update'
        self.cache.mkdir(parents=True)
        self.bin = self.base / 'bin'
        self.bin.mkdir()
        self.log = self.base / 'calls'
        script = (PAYLOAD / 'update.sh').read_text()
        # The root-only staging folder, and the old shell-writable one it cleans up.
        self.legacy = self.base / 'legacy'
        self.legacy.mkdir()
        # No app state folder: an update can come before the first Apply.
        (self.base / 'adb').mkdir()
        script = script.replace('/data/adb', str(self.base / 'adb'))
        script = script.replace('/data/local/tmp', str(self.legacy))
        self.tmp = self.base / 'adb/dmg_audio_fix_update'
        script = script.replace('/data/user/[0-9]*/', str(self.base) + '/data/user/[0-9]*/')
        script = script.replace('/data/data/', str(self.base) + '/data/data/')
        self.script = self.base / 'update.sh'
        self.script.write_text(script)
        for name, body in {
            'pm': 'echo "pm $*" >> "$LOG"; cat > "$LOG.stdin"; cat "$PM_OUT"; exit "$PM_CODE"',
            'am': 'echo "am $*" >> "$LOG"',
            'chcon': 'exit 0',
            'setsid': '"$@"',
            'sleep': 'exit 0',
        }.items():
            path = self.bin / name
            path.write_text('#!/bin/sh\n' + body + '\n')
            path.chmod(0o755)

    def tearDown(self):
        self.temp.cleanup()

    def run_script(self, *args, pm_out='Success', pm_code=0):
        (self.base / 'pm_out').write_text(pm_out + '\n')
        env = dict(os.environ, PATH=f'{self.bin}:{os.environ["PATH"]}', LOG=str(self.log),
                   PM_OUT=str(self.base / 'pm_out'), PM_CODE=str(pm_code))
        result = subprocess.run(['sh', str(self.script), *args], capture_output=True, text=True, env=env, timeout=30)
        # The detached part runs in the background; give it a moment to finish writing.
        for _ in range(50):
            if not self.tmp.exists() or not any(self.tmp.iterdir()):
                break
            time.sleep(0.05)
        return result

    def apk(self, content=b'apk bytes'):
        path = self.cache / 'Ayaneo-Audio-Tweaks-0.6.3.apk'
        path.write_bytes(content)
        return path, hashlib.sha256(content).hexdigest()

    def test_install_runs_pm_and_reopens_the_app(self):
        path, sha = self.apk()
        result = self.run_script('install', str(path), sha)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('install=ok', result.stdout)
        # The detached part opens the app after it has written the result: wait for it.
        for _ in range(100):
            if 'am start' in self.log.read_text():
                break
            time.sleep(0.05)
        calls = self.log.read_text()
        # Streamed through stdin, with its size; pm never opens the root-only file.
        self.assertIn('pm install -r -S 9', calls)
        self.assertEqual((self.base / 'calls.stdin').read_bytes(), b'apk bytes')
        self.assertEqual(self.tmp.stat().st_mode & 0o777, 0o700)
        self.assertIn('am start -n dev.dmgaudio.fix/.MainActivity', calls)
        self.assertFalse(self.tmp.exists() and list(self.tmp.iterdir()))

    def test_failed_install_is_reported_and_cleaned_up(self):
        path, sha = self.apk()
        result = self.run_script('install', str(path), sha, pm_out='Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE]', pm_code=1)
        self.assertEqual(result.returncode, 4, result.stdout + result.stderr)
        self.assertIn('install=failed', result.stdout)
        self.assertIn('error=Failure [INSTALL_FAILED_UPDATE_INCOMPATIBLE]', result.stdout)
        self.assertNotIn('am start', self.log.read_text())
        self.assertFalse(self.tmp.exists() and list(self.tmp.iterdir()))

    def test_bad_files_and_checksums_are_refused_before_pm(self):
        path, sha = self.apk()
        other = self.base / 'elsewhere.apk'
        other.write_bytes(b'apk bytes')
        cases = [(['install', str(other), sha], 2), (['install', str(path), 'ABC'], 2),
                 (['install', str(path), sha.upper()], 2), (['install', str(path), 'cd' * 32], 3),
                 (['install', str(self.cache / '../update/Ayaneo-Audio-Tweaks-0.6.3.apk'), sha], 2),
                 (['install', str(path)], 2), (['remove', str(path), sha], 2)]
        for args, code in cases:
            with self.subTest(args=args[0:1] + [a[-30:] for a in args[1:]]):
                result = self.run_script(*args)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertIn('error=', result.stdout)
        self.assertFalse(self.log.exists())
        self.assertFalse(self.tmp.exists() and list(self.tmp.iterdir()))

    def test_update_before_the_first_apply_leaves_no_state_folder(self):
        # prepare_state refuses a state folder without its owner file, so the update must never create it.
        path, sha = self.apk()
        self.assertEqual(self.run_script('install', str(path), sha).returncode, 0)
        self.assertFalse((self.base / 'adb/dmg_audio_fix').exists())
        self.assertTrue(self.tmp.is_dir())

    def test_old_shell_writable_staging_is_removed(self):
        (self.legacy / 'dmgaudio-update.apk').write_bytes(b'old')
        (self.legacy / 'dmgaudio-update.result').write_text('ok')
        path, sha = self.apk()
        self.assertEqual(self.run_script('install', str(path), sha).returncode, 0)
        self.assertEqual(list(self.legacy.iterdir()), [])
        self.assertNotIn('/data/local/tmp', (PAYLOAD / 'update.sh').read_text().split('# Old builds staged here', 1)[0])


if __name__ == '__main__':
    unittest.main()
