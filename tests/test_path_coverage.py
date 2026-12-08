"""What the README and the app say each speaker path gets, checked against the path data.

The data side is built here from the project's own tables, not from prose:

* the speaker outputs of the stock policy and the stream key each one becomes
  (diagnostics/precision-test/android-output-path-map.json);
* the complete speaker graph matrix of the stock calibration of the Pocket DMG
  0708 and the Pocket EVO 0708, through the generator's own validated reader
  (tools/patch_factory_dsp.py), cross-checked against
  diagnostics/precision-test/speaker-path-coverage.json for the DMG;
* the expander groups (tools/patch_mbdrc_expander_groups.py, _evo.py), the
  factory DSP scopes (tools/patch_factory_dsp.py), the Speaker EQ route
  tables (tools/native/eq_profiles.h, eq_dmg_profiles.h) and the helper's
  rate and channel gates (tools/native/eq_discovery.h).

Each claim is an exact phrase of README.md, README.txt or the app's sources,
with the paths and value it asserts. Every claim must match the data, and every
coverage the data shows must be claimed somewhere. Known wrong claims are named
in KNOWN_ISSUES and run as expected failures; nothing is skipped silently.
DMG 0303 shares the DMG tables (proved in tools/eq_generate_dmg_fixtures.py) and
has no MMAP output, so it is not repeated here. Offline only.
"""
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_factory_dsp as factory  # noqa: E402
import patch_mbdrc_expander_evo as expander_evo  # noqa: E402
import patch_mbdrc_expander_groups as expander_dmg  # noqa: E402

PATH_MAP = ROOT / 'diagnostics/precision-test/android-output-path-map.json'
DMG_MATRIX = ROOT / 'diagnostics/precision-test/speaker-path-coverage.json'
NATIVE = ROOT / 'tools/native'
JAVA = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
STREAM, DEVICE, INSTANCE, DEVICEPP = 0xa1000000, 0xa2000000, 0xab000000, 0xac000000
SPEAKER, ORDINARY_DEVICEPP = 0xa2000001, 0xac000002
DEVICES = {
    'dmg0708': {'profile': '0708', 'expander': expander_dmg.GROUPS, 'eq': 'eq_dmg_profiles.h',
                'eq_table': 'dmg0708_eq_graph_patterns', 'eq_profiles': 'dmg0708_eq_profiles'},
    'evo0708': {'profile': 'evo0708', 'expander': expander_evo.GROUPS, 'eq': 'eq_profiles.h',
                'eq_table': 'dmg_eq_graph_patterns', 'eq_profiles': 'dmg_eq_profiles'},
}
SPEAKER_PATHS = ('primary output', 'deep_buffer', 'direct_pcm', 'compressed_offload', 'voip_rx',
                 'mmap_no_irq_out', 'haptics output')
MEDIA = ('deep_buffer', 'direct_pcm', 'compressed_offload')
ASPECTS = ('expander', 'factory_gain', 'ull_bass', 'eq', 'rates', 'mono')
NARROW = frozenset({44100, 48000})
HIRES = frozenset({88200, 96000, 176400, 192000})


def eq_group(profile):
    return 'Primary' if profile == 'primary' else 'ULL' if profile.startswith('ull') else 'Media'


def text(name):
    path = {'README.md': ROOT / 'README.md', 'README.txt': ROOT / 'README.txt'}.get(name, JAVA / name)
    return ' '.join(path.read_text(encoding='utf-8').split())


# (source, exact phrase, paths, aspect, value, devices). Whitespace is normalised.
# value None means the phrase says the path does not get it.
CLAIMS = [
    # Expander switches.
    ('README.md', '- Primary low latency (native Android games, RetroArch)', ('primary output',), 'expander', 'll', None),
    ('README.md', '- Ultra-low latency / MMAP (for example GameNative)', ('mmap_no_irq_out',), 'expander', 'ull', None),
    # "offload" covers PAL's PCM offload (direct_pcm) and compressed offload.
    ('README.md', '- Media / deep buffer / offload (music and video players)', MEDIA, 'expander', 'media', None),
    ('README.txt', '- Media / deep buffer / offload: direct PCM, deep buffer and compressed offload.', MEDIA,
     'expander', 'media', None),
    ('MainActivity.java', 'option(dynamics, "Primary low latency"', ('primary output',), 'expander', 'll', None),
    ('MainActivity.java', 'option(dynamics, "Ultra-low latency / MMAP"', ('mmap_no_irq_out',), 'expander', 'ull', None),
    ('MainActivity.java', 'option(dynamics, "Media / deep buffer / offload"', MEDIA, 'expander', 'media', None),
    # Factory DSP.
    ('README.md', '**Remove Media volume reduction:** sets the factory level reductions of the Media path to 0 dB.',
     MEDIA, 'factory_gain', True, None),
    ('README.txt', 'On the DMG one Media stage serves deep buffer, PCM offload and compressed offload.',
     MEDIA, 'factory_gain', True, ('dmg0708',)),
    ('README.txt', 'On the EVO it sets the three separate Media Gain blocks to 0 dB: shared Media originally -10 dB, '
     'deep buffer -4 dB, offload -3 dB.', MEDIA, 'factory_gain', True, ('evo0708',)),
    ('README.md', '**Disable ULL bass cut:** removes the factory bass shelf on both speakers for ultra-low-latency audio.',
     ('mmap_no_irq_out',), 'ull_bass', True, None),
    # Speaker EQ paths.
    ('README.md', 'Primary (most games and system sounds), ULL (ultra-low latency / MMAP) and Media (music and video '
     'players)', ('primary output',), 'eq', 'Primary', None),
    ('README.md', 'Primary (most games and system sounds), ULL (ultra-low latency / MMAP) and Media (music and video '
     'players)', ('mmap_no_irq_out',), 'eq', 'ULL', None),
    ('README.md', 'Primary (most games and system sounds), ULL (ultra-low latency / MMAP) and Media (music and video '
     'players)', MEDIA, 'eq', 'Media', None),
    ('README.txt', '- Media / deep buffer / offload: direct PCM, deep buffer and compressed offload.', MEDIA,
     'eq', 'Media', None),
    # Development plan: every Media output is covered.
    ('README.md', 'The Media switch and the Media curve of the Speaker EQ cover every Media output: deep buffer, '
     'direct PCM (used by the stock Music app, read live on a DMG 0708 on 2026-12-07) and compressed offload.',
     MEDIA, 'expander', 'media', None),
    ('README.md', 'The Media switch and the Media curve of the Speaker EQ cover every Media output: deep buffer, '
     'direct PCM (used by the stock Music app, read live on a DMG 0708 on 2026-12-07) and compressed offload.',
     MEDIA, 'eq', 'Media', None),
    ('README.md', 'Still outside the app: VoIP calls, the haptics output and headphones.',
     ('voip_rx', 'haptics output'), 'expander', None, None),
    ('README.md', 'Still outside the app: VoIP calls, the haptics output and headphones.',
     ('voip_rx', 'haptics output'), 'eq', None, None),
    # Rates and channels.
    ('README.md', 'Accepted routes are speaker routes with a 44.1 or 48 kHz stereo source',
     ('primary output', 'deep_buffer', 'mmap_no_irq_out'), 'rates', NARROW, None),
    ('README.md', 'On the direct PCM and compressed offload outputs of the Media path, 88.2, 96, 176.4 and 192 kHz '
     'sources and mono sources are accepted as well', ('direct_pcm', 'compressed_offload'), 'rates', NARROW | HIRES, None),
    ('README.md', 'Accepted routes are speaker routes with a 44.1 or 48 kHz stereo source',
     ('primary output', 'deep_buffer', 'mmap_no_irq_out'), 'mono', False, None),
    ('README.md', 'On the direct PCM and compressed offload outputs of the Media path, 88.2, 96, 176.4 and 192 kHz '
     'sources and mono sources are accepted as well', ('direct_pcm', 'compressed_offload'), 'mono', True, None),
    ('README.txt', 'a 44.1 kHz or 48 kHz source (on direct PCM and compressed offload also 88.2, 96, 176.4 or 192 kHz',
     ('direct_pcm', 'compressed_offload'), 'rates', NARROW | HIRES, None),
]

# Claims known to be wrong, with the reason. Each runs as an expected failure,
# so the suite names it on every run; once the text is corrected, it shows as
# an unexpected success and the entry must be removed. None at present: the
# README Development plan line on direct PCM was corrected on 2026-12-07 and is
# a normal claim above.
KNOWN_ISSUES = {}


def policy():
    data = json.loads(PATH_MAP.read_text())
    streams = {row['policy_port']: int(row['streamrx_gkv_value'], 16) for row in data['verified_flag_to_stream_map']}
    rates = {row['name']: {int(r) for r in row['sample_rates']} for row in data['policy_output_profiles']}
    return data['speaker_route_sources'], streams, rates


def eq_routes(device):
    """(stream, instance) -> profile name, from the generated helper header."""
    spec = DEVICES[device]
    header = (NATIVE / spec['eq']).read_text()
    names = re.findall(r'\{"([a-z0-9_]+)",0x[0-9a-f]+,0x[0-9a-f]+,[01],',
                       header.split(spec['eq_profiles'] + '[', 1)[1].split('};', 1)[0])
    table = header.split(spec['eq_table'] + '[', 1)[1].split('};', 1)[0]
    routes = {}
    for profile, count, keys, values in re.findall(r'\{(\d+),(\d+),\{([^}]*)\},\{([^}]*)\}\}', table):
        pairs = dict(zip((int(k, 16) for k in keys.split(',')), (int(v, 16) for v in values.split(','))))
        routes[(pairs[STREAM], pairs[INSTANCE])] = names[int(profile)]
    return routes


def helper_gates():
    source = (NATIVE / 'eq_discovery.h').read_text()
    rate = source.split('static int source_rate_supported(', 1)[1].split('\n}', 1)[0]
    narrow, wide = rate.split('return own_shape', 1)
    own = source.split('static int stream_opens_own_shape(u32 stream){', 1)[1].split('}', 1)[0]
    channels = source.split('static int source_channels_supported(', 1)[1].split('}', 1)[0]
    return ({int(r) for r in re.findall(r'rate==(\d+)', narrow)}, {int(r) for r in re.findall(r'rate==(\d+)', wide)},
            {int(s, 16) for s in re.findall(r'stream==(0x[0-9a-f]+)U', own)},
            'channels==2' in channels and 'own_shape && channels==1' in channels)


def coverage(device):
    """path -> aspect -> value, from the calibration matrix and the generator and helper tables."""
    spec = DEVICES[device]
    profile = factory.PROFILES[spec['profile']]
    _, _, graphs = factory.validate_source(profile['source'].read_bytes(), spec['profile'])
    sources, streams, _ = policy()
    routes = eq_routes(device)
    narrow, wide, own, mono = helper_gates()
    ull_subgraphs = {sg for sg, _, _ in profile['ull']}
    if 'media_gain' in profile:
        gain_subgraphs = {factory.MEDIA_SUBGRAPH}
    else:
        gain_subgraphs = {sg for _, sg, *_ in factory.MEDIA_GAINS}
    result = {}
    for path in sources:
        stream = streams.get(path)
        graphs_here = []
        for keys, subgraphs in graphs:
            keys = dict(keys)
            if keys.get(DEVICE) == SPEAKER and stream is not None and keys.get(STREAM) == stream \
                    and keys.get(DEVICEPP, ORDINARY_DEVICEPP) == ORDINARY_DEVICEPP:
                graphs_here.append((keys.get(INSTANCE), set(subgraphs)))
        found = {aspect: set() for aspect in ASPECTS}
        for instance, subgraphs in graphs_here:
            found['expander'] |= {name for name, group in spec['expander'].items()
                                  if any(sg in subgraphs for sg, _ in group['owners'])}
            found['factory_gain'].add(bool(subgraphs & gain_subgraphs))
            found['ull_bass'].add(bool(subgraphs & ull_subgraphs))
            name = routes.get((stream, instance))
            found['eq'].add(eq_group(name) if name else None)
        row = {}
        for aspect, empty in (('expander', None), ('factory_gain', False), ('ull_bass', False), ('eq', None)):
            values = found[aspect]
            # Every instance of one output must agree, or the path is only partly covered.
            assert len(values) <= 1, (device, path, aspect, values)
            row[aspect] = next(iter(values)) if values else empty
        row['graphs'] = len(graphs_here)
        has_eq = row['eq'] is not None
        row['rates'] = (narrow | (wide if stream in own else set())) if has_eq else set()
        row['mono'] = has_eq and mono and stream in own
        result[path] = row
    return result


class PathCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = {device: coverage(device) for device in DEVICES}

    def test_every_speaker_output_of_the_policy_is_in_the_table(self):
        sources, streams, rates = policy()
        self.assertEqual(tuple(sources), SPEAKER_PATHS)
        # voip_rx and the haptics output have no stream key the app knows: nothing covers them.
        self.assertEqual(set(SPEAKER_PATHS) - set(streams), {'voip_rx', 'haptics output'})
        for device, rows in self.data.items():
            for path in ('voip_rx', 'haptics output'):
                with self.subTest(device=device, path=path):
                    self.assertEqual((rows[path]['expander'], rows[path]['factory_gain'], rows[path]['ull_bass'],
                                      rows[path]['eq'], rows[path]['graphs']), (None, False, False, None, 0))
            for path in set(SPEAKER_PATHS) - {'voip_rx', 'haptics output'}:
                with self.subTest(device=device, path=path):
                    self.assertGreaterEqual(rows[path]['graphs'], 1)

    def test_data_tables_agree_with_each_other(self):
        _, streams, rates = policy()
        for device, spec in DEVICES.items():
            rows = self.data[device]
            # The expander groups' declared stream lists are what the graph matrix gives.
            for name, group in spec['expander'].items():
                with self.subTest(device=device, group=name):
                    claimed = {stream for stream, _ in group['streams']}
                    paths = {p for p, row in rows.items() if row['expander'] == name}
                    self.assertTrue({streams[p] for p in paths} <= claimed)
            # The helper's hi-res rates are rates the two outputs that use them can open at.
            for path in ('direct_pcm', 'compressed_offload'):
                self.assertLessEqual(rows[path]['rates'], rates[path])
        # The DMG decode written down before this test exists says the same for the Media stage.
        matrix = json.loads(DMG_MATRIX.read_text())
        media, = [row for row in matrix['summary'] if row['instances'] == ['b0000008:4017']]
        self.assertEqual(media['pal_streams'], ['PAL_STREAM_DEEP_BUFFER instances1/2', 'PAL_STREAM_COMPRESSED instance1',
                                                'PAL_STREAM_PCM_OFFLOAD instance1'])

    def test_route_tile_names_every_eq_profile_by_its_claimed_path(self):
        source = (JAVA / 'RouteOverlayStatus.java').read_text()
        family = source.split('private static String family(String path) {', 1)[1].split('\n    }', 1)[0]
        labels = {}
        for names, label in re.findall(r'if \((.*?)\)\s*return "([^"]+)";', family, re.S):
            for name in re.findall(r'"([a-z0-9_]+)"\.equals\(path\)', names):
                labels[name] = label
        for device in DEVICES:
            for name in set(eq_routes(device).values()):
                with self.subTest(device=device, profile=name):
                    self.assertIn(labels.get(name), {'Primary': {'Primary'}, 'ULL': {'ULL1', 'ULL2'},
                                                     'Media': {'Media'}}[eq_group(name)])

    def test_claims_are_present_where_they_are_said_to_be(self):
        for source, phrase, *_ in CLAIMS:
            with self.subTest(source=source, phrase=phrase[:60]):
                if source == 'README.txt' and not (ROOT / 'README.txt').exists():
                    # The GitHub repository has no README.txt: it is attached to each release instead.
                    self.skipTest('README.txt is not part of the repository export')
                self.assertIn(' '.join(phrase.split()), text(source))

    def test_claims_match_the_data(self):
        for source, phrase, paths, aspect, value, devices in CLAIMS:
            for device in devices or DEVICES:
                for path in paths:
                    with self.subTest(source=source, phrase=phrase[:50], device=device, path=path, aspect=aspect):
                        actual = self.data[device][path][aspect]
                        self.assertEqual(set(actual) if aspect == 'rates' else actual,
                                         set(value) if aspect == 'rates' else value)

    def test_every_covered_path_is_claimed(self):
        claimed = {(path, aspect) for _, _, paths, aspect, value, _ in CLAIMS if value for path in paths}
        for device, rows in self.data.items():
            for path, row in rows.items():
                for aspect in ASPECTS:
                    if row[aspect]:
                        with self.subTest(device=device, path=path, aspect=aspect):
                            self.assertIn((path, aspect), claimed)

    def known_issue(self, name):
        issue = KNOWN_ISSUES[name]
        self.assertIn(' '.join(issue['phrase'].split()), text(issue['source']),
                      'the known-issue text changed: re-check it and update KNOWN_ISSUES')
        for path, aspect, value in issue['claims']:
            for device in DEVICES:
                with self.subTest(device=device, path=path, aspect=aspect):
                    self.assertEqual(self.data[device][path][aspect], value, issue['reason'])

    def test_known_issue_text_is_still_there(self):
        # The expected failure above must fail for the stated reason, not because the phrase moved.
        for name, issue in KNOWN_ISSUES.items():
            with self.subTest(issue=name):
                self.assertIn(' '.join(issue['phrase'].split()), text(issue['source']))
                for path, aspect, value in issue['claims']:
                    self.assertTrue(any(self.data[d][path][aspect] != value for d in DEVICES), issue['reason'])


if __name__ == '__main__':
    unittest.main()
