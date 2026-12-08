"""Exercise the real route-overlay formatter on a host JVM, without Android or root."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'app/src/main/java/dev/dmgaudio/fix/RouteOverlayStatus.java'


def row(path='primary', supported=True, reasons=0, session=125, **changes):
    result = dict(session=session, path=path, supported=int(supported), reason_flags=reasons,
                  source_rate=48000, source_channels=2, source_format=2, source_data_format=0,
                  device_rate=48000, device_channels=2, device_format=3, device_data_format=1)
    result.update(changes)
    return result


def snapshot(*rows, **changes):
    accepted = sum(r['supported'] == 1 for r in rows)
    rejected = len(rows) - accepted
    status = ('idle' if not rows else 'routes_supported' if not rejected else
              'unsupported_active_route' if not accepted else 'mixed_routes')
    fields = dict(eq_monitor=1, eq_supported=1, eq_route_count=len(rows), eq_active_count=accepted,
                  eq_unknown_count=rejected, eq_status=status, error='none', success=1)
    for i, route in enumerate(rows):
        fields.update({f'route_{i}_{k}': v for k, v in route.items()})
    fields.update(changes)
    return ''.join(f'{k}={v}\n' for k, v in fields.items())


class RouteOverlayStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('java'):
            raise unittest.SkipTest('A host JDK is needed for the route formatter checks')
        cls.compiled = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.compiled.cleanup)
        classes = Path(cls.compiled.name)
        harness = classes / 'RouteStatusHarness.java'
        harness.write_text('''package dev.dmgaudio.fix;
import java.io.*; import java.nio.charset.StandardCharsets;
public final class RouteStatusHarness {
 public static void main(String[] args) throws Exception {
  RouteOverlayStatus status;
  if ("checking".equals(args[0])) status=RouteOverlayStatus.checking();
  else if ("stale".equals(args[0])) status=RouteOverlayStatus.stale();
  else if ("busy".equals(args[0])) status=RouteOverlayStatus.busy();
  else {
   ByteArrayOutputStream bytes=new ByteArrayOutputStream(); byte[] buffer=new byte[4096]; int n;
   while ((n=System.in.read(buffer))!=-1) bytes.write(buffer,0,n);
   status=RouteOverlayStatus.parse(Integer.parseInt(args[0]),new String(bytes.toByteArray(),StandardCharsets.UTF_8),Boolean.parseBoolean(args[1]));
  }
  System.out.println(status.state);System.out.println(status.title);System.out.print(status.detail);
 }
}''', encoding='utf-8')
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-d', str(classes), str(SOURCE), str(harness)],
                       capture_output=True, text=True, check=True, timeout=30)
        cls.classpath = str(classes)

    def parse(self, output='', exit_code=0, timed_out=False, special=None):
        arguments = [special] if special else [str(exit_code), str(timed_out).lower()]
        result = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.RouteStatusHarness',
                                 *arguments], input=output, capture_output=True, text=True,
                                check=True, timeout=10)
        state, title, detail = result.stdout.split('\n', 2)
        self.assertNotIn('EQ applied', result.stdout)
        return state, title, detail

    def test_three_path_families_supported_with_distinct_media_variants(self):
        for path, title, detail in [
            ('primary', 'Primary', 'Primary'), ('ull1', 'ULL1', 'ULL1'), ('ull2', 'ULL2', 'ULL2'),
            ('media_shared', 'Media', 'Media'), ('media_deep_buffer', 'Media', 'Media / deep buffer'),
            ('media_offload', 'Media', 'Media / offload'),
        ]:
            with self.subTest(path=path):
                state, heading, body = self.parse(snapshot(row(path)))
                self.assertEqual(state, 'SUPPORTED')
                self.assertEqual(heading, title + ' · EQ supported')
                # The body describes the stream; it does not repeat the verdict of the title.
                first, second = body.split('\n')
                self.assertTrue(first.startswith(detail + ': '), first)
                self.assertNotIn('supported', body)
                self.assertEqual(second, '16-bit PCM · 48 kHz · stereo → speaker 48 kHz 24-bit')

    def test_multiple_paths_are_preserved(self):
        state, title, body = self.parse(snapshot(row(), row('ull1', session=126),
                                               row('media_deep_buffer', session=127)))
        self.assertEqual(state, 'SUPPORTED')
        self.assertEqual(title, 'Primary + ULL1 + Media · EQ supported')
        self.assertEqual(len(body.splitlines()), 6)
        self.assertEqual([line.split(':')[0] for line in body.splitlines()[::2]],
                         ['Primary', 'ULL1', 'Media / deep buffer'])

    def test_both_ull_instances_are_named_separately(self):
        state, title, body = self.parse(snapshot(row('ull1'), row('ull2', session=126)))
        self.assertEqual((state, title), ('SUPPORTED', 'ULL1 + ULL2 · EQ supported'))
        self.assertEqual([line for line in body.splitlines() if line.startswith('ULL')],
                         ['ULL1: game audio, ultra-low latency (MMAP)', 'ULL2: game audio, ultra-low latency (MMAP)'])

    def test_44k1_source_is_supported_and_labelled_without_a_compensation_claim(self):
        # The EQ stage runs after the device MFC at 48 kHz; nothing is "compensated".
        state, title, body = self.parse(snapshot(row('media_shared', source_rate=44100)))
        self.assertEqual((state, title), ('SUPPORTED', 'Media · EQ supported'))
        self.assertEqual(body, 'Media: music and video\n16-bit PCM · 44.1 kHz · stereo → speaker 48 kHz 24-bit')
        self.assertNotIn('compensated', body)

    def test_observed_stock_music_route_with_16bit_speaker_path_is_supported(self):
        # diagnostics/dmg-music-route-lock/agm-routes.json: 44.1 kHz S16 source, 48 kHz S16 device.
        state, _, body = self.parse(snapshot(row('media_shared', source_rate=44100, source_format=2,
                                                 device_format=2)))
        self.assertEqual(state, 'SUPPORTED')
        self.assertEqual(body, 'Media: music and video\n16-bit PCM · 44.1 kHz · stereo → speaker 48 kHz 16-bit')
        for device_format in (2, 3, 4, 5):
            with self.subTest(device_format=device_format):
                self.assertEqual(self.parse(snapshot(row(device_format=device_format)))[0], 'SUPPORTED')

    def test_pcm_and_music_codec_sources_are_supported(self):
        for source_format in (2, 3, 4, 5):
            with self.subTest(source_format=source_format):
                self.assertEqual(self.parse(snapshot(row(source_format=source_format)))[0], 'SUPPORTED')
        # AGM codecs 6 MP3 .. 13 Vorbis; unset, generic or raw compressed data format.
        for source_format in range(6, 14):
            for data in (0, 5, 6):
                with self.subTest(source_format=source_format, data=data):
                    state, _, body = self.parse(snapshot(row('media_offload', source_format=source_format,
                                                             source_data_format=data)))
                    self.assertEqual(state, 'SUPPORTED')
                    codec = ['MP3', 'AAC', 'FLAC', 'ALAC', 'APE', 'WMA', 'WMA Pro', 'Vorbis'][source_format - 6]
                    self.assertEqual(body, 'Media / offload: music, decoded by the audio DSP\n'
                                     + codec + ' · 48 kHz · stereo → speaker 48 kHz 24-bit')

    def test_mixed_never_hides_rejected_route_or_looks_supported(self):
        state, title, body = self.parse(snapshot(row(), row('media_shared', False, 64,
                                                          session=126, source_rate=96000)))
        self.assertEqual(state, 'MIXED')
        self.assertEqual(title, 'Primary + Media · Some routes unsupported')
        self.assertIn('Primary: game and system audio, low latency', body)
        self.assertIn('Media: 96 kHz source; needs 48 or 44.1 kHz', body)

    def test_source_rate_channels_and_compressed_source_reasons(self):
        state, title, body = self.parse(snapshot(row('media_offload', False, 64 | 128 | 256,
                                                   source_rate=32000, source_channels=1,
                                                   source_format=0, source_data_format=4)))
        self.assertEqual(state, 'UNSUPPORTED')
        self.assertIn('Media · EQ unsupported', title)
        self.assertIn('32 kHz source; needs 48 or 44.1 kHz', body)
        self.assertIn('1 source channels; needs stereo', body)
        self.assertIn('Unknown source format; needs 16/24/32-bit PCM or a music codec', body)

    def test_hires_and_mono_are_supported_only_on_direct_pcm_and_compressed_media(self):
        # Mirrors the native gate: the stream type, not the profile name, widens the rule.
        for path in ('media_shared', 'media_offload'):
            for stream in ('direct_pcm', 'compressed_offload'):
                for rate, text in ((88200, '88.2 kHz'), (96000, '96 kHz'), (176400, '176.4 kHz'), (192000, '192 kHz')):
                    for channels, name in ((1, 'mono'), (2, 'stereo')):
                        with self.subTest(path=path, stream=stream, rate=rate, channels=channels):
                            state, _, body = self.parse(snapshot(row(path, stream=stream, source_rate=rate,
                                                                     source_channels=channels)))
                            self.assertEqual(state, 'SUPPORTED')
                            self.assertIn('16-bit PCM · ' + text + ' · ' + name + ' → speaker 48 kHz 24-bit', body)
        # Elsewhere a supported hi-res or mono row is a contradiction and never green.
        for path, stream in (('media_shared', 'deep_buffer'), ('media_deep_buffer', 'deep_buffer'),
                             ('media_shared', None), ('primary', 'direct_pcm'), ('ull1', 'direct_pcm'),
                             ('media_shared', 'other')):
            for change in ({'source_rate': 96000}, {'source_channels': 1}):
                extra = dict(change) if stream is None else dict(change, stream=stream)
                with self.subTest(path=path, stream=stream, change=change):
                    self.assertEqual(self.parse(snapshot(row(path, **extra)))[0], 'ERROR')
        state, _, body = self.parse(snapshot(row('media_shared', stream='direct_pcm', source_rate=96000,
                                                 source_channels=6)))
        self.assertEqual(state, 'ERROR')

    def test_stream_type_is_shown_before_the_source(self):
        # route_N_stream from the helper, as a short prefix of the source line; nothing when unknown.
        expected = {'deep_buffer': 'Deep buffer · ', 'direct_pcm': 'Direct PCM · ',
                    'compressed_offload': 'Compressed · ', 'low_latency': 'Primary · ',
                    'ultra_low_latency': 'ULL · ', 'spatial': 'Spatial · ', 'other': '', 'none': ''}
        for stream, prefix in expected.items():
            with self.subTest(stream=stream):
                state, _, body = self.parse(snapshot(row('media_shared', stream=stream)))
                self.assertEqual(state, 'SUPPORTED')
                self.assertEqual(body.split('\n')[1], prefix + '16-bit PCM · 48 kHz · stereo → speaker 48 kHz 24-bit')
                state, _, body = self.parse(snapshot(row('media_shared', False, 64, stream=stream, source_rate=32000)))
                self.assertEqual(state, 'UNSUPPORTED')
                self.assertEqual(body.split('\n')[1], prefix + '16-bit PCM · 32 kHz · stereo')
        # An older helper without the field shows the lines as before.
        _, _, body = self.parse(snapshot(row('media_shared')))
        self.assertEqual(body.split('\n')[1], '16-bit PCM · 48 kHz · stereo → speaker 48 kHz 24-bit')
        # Every name the helper can print is one the tile knows (or deliberately leaves out).
        native = (ROOT / 'tools/native/eq_discovery.h').read_text()
        names = set(re.findall(r'return "([a-z_]+)";', native.split('static const char *stream_name(', 1)[1].split('\n}', 1)[0]))
        self.assertEqual(names, set(expected))

    def test_reject_reasons_name_the_wider_rule_where_it_applies(self):
        _, _, body = self.parse(snapshot(row('media_shared', False, 64 | 128, stream='direct_pcm',
                                             source_rate=352800, source_channels=6)))
        self.assertIn('352.8 kHz source; needs 44.1, 48, 88.2, 96, 176.4 or 192 kHz', body)
        self.assertIn('6 source channels; needs mono or stereo', body)
        _, _, body = self.parse(snapshot(row('media_shared', False, 64 | 128, stream='deep_buffer',
                                             source_rate=96000, source_channels=1)))
        self.assertIn('96 kHz source; needs 48 or 44.1 kHz', body)
        self.assertIn('1 source channels; needs stereo', body)

    def test_source_format_reasons_name_the_actual_problem(self):
        for changes, expected in [
            (dict(source_format=1), '8-bit source; needs 16/24/32-bit PCM or a music codec'),
            (dict(source_format=14), 'Speech or unknown codec source (format 14)'),
            (dict(source_format=20), 'Speech or unknown codec source (format 20)'),
            (dict(source_format=2, source_data_format=4), 'Unsupported source data format 4'),
            (dict(source_format=7, source_data_format=2), 'Unsupported source data format 2'),
        ]:
            with self.subTest(changes=changes):
                state, _, body = self.parse(snapshot(row('media_offload', False, 256, **changes)))
                self.assertEqual(state, 'UNSUPPORTED')
                self.assertEqual(body.split('\n')[0], 'Media / offload: ' + expected)

    def test_speaker_path_format_outside_pcm_is_explicit(self):
        state, _, body = self.parse(snapshot(row('media_shared', False, 512, device_format=6)))
        self.assertEqual(state, 'UNSUPPORTED')
        self.assertEqual(body.split('\n')[0], 'Media: Speaker path format 6; needs 16/24/32-bit PCM')

    def test_44k1_speaker_path_is_rejected(self):
        # The filters are designed for the 48 kHz device rate only.
        state, _, body = self.parse(snapshot(row('media_shared', False, 512, source_rate=44100,
                                                   device_rate=44100)))
        self.assertEqual(state, 'UNSUPPORTED')
        self.assertEqual(body, 'Media: 44.1 kHz speaker path; needs 48 kHz\n16-bit PCM · 44.1 kHz · stereo')

    def test_other_backend_restrictions_are_explicit(self):
        state, _, body = self.parse(snapshot(row('ull2', False, 512, device_rate=96000,
                                                   device_channels=1, device_format=1,
                                                   device_data_format=0)))
        self.assertEqual(state, 'UNSUPPORTED')
        for part in ['ULL2: ', '96 kHz speaker path; needs 48 kHz', '1 speaker channels; needs stereo',
                     'Speaker path format 1; needs 16/24/32-bit PCM', 'Unsupported speaker data format']:
            self.assertIn(part, body)
        # A flagged row whose fields all look valid still shows a reason.
        _, _, body = self.parse(snapshot(row('primary', False, 512)))
        self.assertEqual(body.split('\n')[0], 'Primary: Unsupported speaker format')

    def test_topology_and_mode_reasons_do_not_disappear(self):
        state, _, body = self.parse(snapshot(row('unknown', False, 1 | 2 | 4 | 8 | 16 | 32)))
        self.assertEqual(state, 'UNSUPPORTED')
        self.assertIn('Unknown route', body)
        self.assertIn('Unrecognized speaker configuration', body)
        self.assertIn('Unsupported playback mode', body)
        self.assertIn('Speaker route changing', body)

    def test_idle_has_no_support_claim(self):
        state, title, _ = self.parse(snapshot())
        self.assertEqual((state, title), ('IDLE', 'No speaker playback'))

    def test_busy_timeout_checking_and_stale_never_retain_green(self):
        self.assertEqual(self.parse(snapshot(row()), timed_out=True)[0], 'STALE')
        self.assertEqual(self.parse('operation_busy=1\nerror=operation_busy\nsuccess=0\n', 1)[0], 'BUSY')
        for special in ['busy', 'checking', 'stale']:
            self.assertEqual(self.parse(special=special)[0], special.upper())
        self.assertEqual(self.parse('eq_status=waiting_for_stable_route\nerror=session_list\nsuccess=0\n', 1)[0], 'CHECKING')

    def test_root_denial_is_distinct_from_unsupported_route(self):
        for output in ['su: Permission denied\n', 'error=root_denied\nsuccess=0\n',
                       'su: not found\n', 'Cannot run program "su": error=2\n']:
            with self.subTest(output=output):
                state, title, _ = self.parse(output, 1)
                self.assertEqual((state, title), ('ERROR', 'Root access required'))

    def test_unsupported_device_has_no_claim_about_current_path(self):
        result = self.parse('eq_monitor=1\neq_supported=0\neq_status=unsupported\n'
                            'error=unsupported_profile_or_libraries\nsuccess=0\n', 1)
        self.assertEqual(result[:2], ('UNSUPPORTED', 'Device / firmware unsupported'))

    def test_malformed_or_conflicting_success_never_green(self):
        valid = snapshot(row())
        broken = [
            '', 'success=1\n', valid + 'success=1\n', valid + 'route_0_path=ull1\n',
            valid.replace('eq_monitor=1\n', ''), valid.replace('eq_supported=1', 'eq_supported=0'),
            valid.replace('eq_active_count=1', 'eq_active_count=0'),
            valid.replace('eq_route_count=1', 'eq_route_count=2'),
            valid.replace('eq_status=routes_supported', 'eq_status=idle'),
            valid.replace('route_0_reason_flags=0', 'route_0_reason_flags=64'),
            valid.replace('route_0_source_rate=48000\n', ''),
            valid.replace('route_0_source_rate=48000', 'route_0_source_rate=-1'),
            valid.replace('route_0_source_rate=48000', 'route_0_source_rate=99999999999'),
            # A "supported" row that the native gates could never have accepted.
            valid.replace('route_0_source_rate=48000', 'route_0_source_rate=96000'),
            valid.replace('route_0_source_rate=48000', 'route_0_source_rate=32000'),
            valid.replace('route_0_source_channels=2', 'route_0_source_channels=1'),
            valid.replace('route_0_source_format=2', 'route_0_source_format=1'),
            valid.replace('route_0_source_format=2', 'route_0_source_format=14'),
            valid.replace('route_0_source_data_format=0', 'route_0_source_data_format=1'),
            valid.replace('route_0_source_format=2', 'route_0_source_format=6')
                 .replace('route_0_source_data_format=0', 'route_0_source_data_format=2'),
            valid.replace('route_0_device_rate=48000', 'route_0_device_rate=44100'),
            valid.replace('route_0_device_channels=2', 'route_0_device_channels=1'),
            valid.replace('route_0_device_format=3', 'route_0_device_format=1'),
            valid.replace('route_0_device_format=3', 'route_0_device_format=6'),
            valid.replace('route_0_device_data_format=1', 'route_0_device_data_format=0'),
            valid.replace('route_0_path=primary', 'route_0_path=unknown'),
            valid.replace('route_0_path=primary', 'route_0_path=new_route'),
            valid.replace('error=none', 'error=discovery_failed'),
            valid + 'route_1_path=ull1\n', valid + 'route_bad_path=ull1\n',
            valid + 'route_00_path=ull1\n', valid + 'route_99999999999_path=ull1\n',
            snapshot(row(), row('ull1')),  # duplicate session IDs
            snapshot(row('unknown', False, 1024)),  # unknown reject bit
        ]
        for output in broken:
            with self.subTest(output=output):
                self.assertEqual(self.parse(output)[0], 'ERROR')
        self.assertEqual(self.parse(valid, exit_code=1)[0], 'ERROR')


if __name__ == '__main__':
    unittest.main()
