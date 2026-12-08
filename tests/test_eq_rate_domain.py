"""Pin the offline evidence for the sample rate the speaker EQ filters run at.

The ten-band coefficients are designed for 48 kHz and are used for every
accepted route, including 44.1 kHz streams. That is only correct if each
target MSIIR runs at the speaker device rate rather than the stream rate.
These checks keep that assumption tied to the exact stock calibration files
and the saved PAL reference source instead of a comment:

* every MFC in the nine speaker graphs stores a native (unset) output format,
  so its rate is whatever PAL configures at run time;
* PAL configures the PSPD and device-PP MFC tags from the device attributes;
* a so-tagged MFC is upstream of each target MSIIR inside its own subgraph,
  and every non-ULL graph also carries a separate PSPD MFC subgraph.

Limits: this is static evidence. The PAL files are an open-source reference,
not the device's own binary, and the stream -> PSPD -> device-PP ordering of
whole subgraphs follows the AudioReach convention; it is not parsed here.
No device call is made and nothing here is a live or listening result.
"""
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import eq_generate_dmg_fixtures as dmg
import eq_generate_fixtures as evo
from patch_mbdrc_expander import Acdb
from patch_mbdrc_expander_groups import module_inventory

MODULE_MFC = 0x07001015
MODULE_MSIIR = 0x07001014
PARAM_MFC_OUTPUT_MEDIA_FORMAT = 0x08001024
TAG_STREAM_MFC = 0xc000000b
TAG_DEVICE_PP_MFC = 0xc0000011
TAG_PSPD_MFC = 0xc0000019
DEVICE_TAGS = {TAG_DEVICE_PP_MFC, TAG_PSPD_MFC}
SPEAKER_KEY = (0xa2000000, 0xa2000001)
COMMON_SPEAKER_SUBGRAPH = 0xb0000002
ULL = {'ull1', 'ull2'}
DEVICES = {
    'dmg0708': (dmg.SOURCE, dmg.SOURCE_SHA, dmg.PROFILES),
    'evo0708': (evo.SOURCE, evo.SOURCE_SHA, evo.PROFILES),
}
REFERENCE = ROOT / 'diagnostics/precision-test/reference-source'
PAL = ROOT / 'diagnostics/system-eq-investigation/eq-hal-pal'
ORDER = ROOT / 'diagnostics/system-eq-investigation/factory-processing-order.json'


class Calibration:
    def __init__(self, name):
        path, digest, profiles = DEVICES[name]
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        self.digest = digest
        self.db = Acdb(raw)
        self.targets = {sg: (profile, miid) for profile, sg, miid, _ in profiles}
        self.modules = {}
        for sg, _domain, module, instance in module_inventory(self.db):
            self.modules.setdefault(sg, {})[instance] = module
        self.tags = {}
        for sg, tag, module, instance in self.db.tagged_modules():
            if module == MODULE_MFC:
                self.tags.setdefault((sg, instance), set()).add(tag)
        # The nine speaker graphs that reach one of the app's target subgraphs.
        self.graphs = [(dict(keys), subgraphs) for keys, subgraphs in self.db.graphs()
                       if SPEAKER_KEY in keys and any(sg in self.targets for sg in subgraphs)]

    def mfcs(self, sg):
        return {instance for instance, module in self.modules[sg].items() if module == MODULE_MFC}

    def device_mfcs(self, sg):
        return {instance for instance in self.mfcs(sg) if self.tags.get((sg, instance), set()) & DEVICE_TAGS}


class RateDomainEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.devices = {name: Calibration(name) for name in DEVICES}
        cls.order = json.loads(ORDER.read_text())

    def test_reference_pal_sets_pspd_and_device_pp_mfc_from_device_attributes(self):
        header = (PAL / 'session/inc/kvh2xml.h').read_text()
        self.assertRegex(header, r'#define TAG_DEVICE_PP_MFC\s+0xC0000011\b')
        self.assertRegex(header, r'#define TAG_PSPD_MFC\s+0xc0000019\b')
        builder = (PAL / 'session/inc/PayloadBuilder.h').read_text()
        self.assertRegex(builder, r'#define TAG_DEVICE_MFC_SR\s+PER_STREAM_PER_DEVICE_MFC\b')
        source = (REFERENCE / 'Session.cpp').read_text()
        body = source.split('int Session::configureMFC(', 1)[1].split('\nint Session::', 1)[0]
        device_pp, pspd = body.split('/* Prepare PSPD MFC payload */', 1)
        self.assertIn('TAG_DEVICE_PP_MFC, &miid', device_pp)
        self.assertIn('TAG_DEVICE_MFC_SR, &miid', pspd)
        self.assertIn('configure to match to device config', pspd)
        # Every assigned rate is a device, group-device or device-codec rate.
        assigned = re.findall(r'mfcData\.sampleRate\s*=\s*([^;]+);', body)
        self.assertEqual(sorted(set(assigned)),
                         ['codecConfig.sample_rate', 'dAttr.config.sample_rate',
                          'rm->activeGroupDevConfig->devpp_mfc_cfg.sample_rate'])
        self.assertEqual(assigned.count('dAttr.config.sample_rate'), 2)
        for stream_rate in ('in_media_config', 'out_media_config', 'sAttr.config'):
            self.assertNotIn(stream_rate, body)

    def test_nine_speaker_graphs_per_device_cover_every_target_profile(self):
        for name, device in self.devices.items():
            with self.subTest(device=name):
                self.assertEqual(len(device.graphs), 9)
                reached = {sg for _, subgraphs in device.graphs for sg in subgraphs if sg in device.targets}
                self.assertEqual(reached, set(device.targets))
                for sg, (_profile, miid) in device.targets.items():
                    self.assertEqual(device.modules[sg].get(miid), MODULE_MSIIR)

    def test_every_speaker_graph_mfc_stores_a_native_output_format(self):
        for name, device in self.devices.items():
            rows = {}
            for row in device.db.calibrations():
                if row.parameter == PARAM_MFC_OUTPUT_MEDIA_FORMAT:
                    rows.setdefault((row.subgraph, row.instance), []).append(row)
            checked = 0
            for sg in sorted({sg for _, subgraphs in device.graphs for sg in subgraphs}):
                for instance in sorted(device.mfcs(sg)):
                    with self.subTest(device=name, subgraph=hex(sg), instance=hex(instance)):
                        found = rows.get((sg, instance), [])
                        # One unkeyed default. param_id_mfc_output_media_fmt_t is
                        # int32 sampling_rate, int16 bit_width, int16 num_channels,
                        # then a channel map; -1 means native (follow the input
                        # until PAL sets it). A fixed channel map is allowed, a
                        # stored rate or bit width is not.
                        self.assertEqual(len(found), 1)
                        self.assertEqual(found[0].keys, ())
                        rate, width, channels = struct.unpack_from('<ihh', found[0].payload)
                        self.assertEqual((rate, width), (-1, -1))
                        self.assertEqual(len(found[0].payload), 8 + 2 * max(channels, 0)
                                         + (2 * max(channels, 0)) % 4)
                        if sg in device.targets:
                            self.assertEqual(found[0].payload, b'\xff' * 8)
                        checked += 1
            self.assertGreaterEqual(checked, 14, name)

    def test_target_subgraphs_carry_device_configured_mfc_tags_only(self):
        for name, device in self.devices.items():
            for sg, (profile, _miid) in device.targets.items():
                with self.subTest(device=name, profile=profile):
                    tags = set().union(*(device.tags.get((sg, instance), set())
                                         for instance in device.mfcs(sg)))
                    self.assertIn(TAG_PSPD_MFC if profile in ULL else TAG_DEVICE_PP_MFC, tags)
                    self.assertNotIn(TAG_PSPD_MFC if profile not in ULL else TAG_DEVICE_PP_MFC, tags)
                    self.assertNotIn(TAG_STREAM_MFC, tags)
            for keys, subgraphs in device.graphs:
                target = next(sg for sg in subgraphs if sg in device.targets)
                profile = device.targets[target][0]
                others = [sg for sg in subgraphs if sg not in (target, COMMON_SPEAKER_SUBGRAPH)
                          and any(TAG_PSPD_MFC in device.tags.get((sg, instance), set())
                                  for instance in device.mfcs(sg))]
                with self.subTest(device=name, graph=sorted(keys.items())):
                    # Primary/media: one separate per-stream-per-device MFC subgraph.
                    # ULL: that MFC lives inside the target subgraph itself.
                    self.assertEqual(len(others), 0 if profile in ULL else 1)
                    if others:
                        self.assertEqual(set(device.modules[others[0]].values()) & {MODULE_MSIIR}, set())

    def test_device_configured_mfc_is_upstream_of_each_target_msiir(self):
        for name, device in self.devices.items():
            recorded = self.order['profiles'][name]
            self.assertEqual(recorded['sha256'], device.digest)
            self.assertEqual(len(recorded['graphs']), 9)
            actual = {(tuple(sorted(keys.items())), subgraphs) for keys, subgraphs in device.graphs}
            for graph in recorded['graphs']:
                keys = tuple(sorted((int(k, 16), int(v, 16)) for k, v in graph['keys']))
                subgraphs = tuple(int(sg, 16) for sg in graph['subgraphs'])
                with self.subTest(device=name, graph=graph['keys']):
                    # The stored connection audit describes exactly this ACDB graph.
                    self.assertIn((keys, subgraphs), actual)
                    target = next(sg for sg in subgraphs if sg in device.targets)
                    profile, miid = device.targets[target]
                    self.assertEqual(graph['app_profile'], profile)
                    self.assertEqual(int(graph['app_msiir'], 16), miid)
                    upstream = {}
                    for owner, source, _sp, destination, _dp in graph['connections']:
                        if int(owner, 16) == target:
                            self.assertIn(int(source, 16), device.modules[target])
                            self.assertIn(int(destination, 16), device.modules[target])
                            upstream.setdefault(int(destination, 16), set()).add(int(source, 16))
                    seen, pending = set(), [miid]
                    while pending:
                        for source in upstream.get(pending.pop(), ()):
                            if source not in seen:
                                seen.add(source)
                                pending.append(source)
                    self.assertNotIn(miid, seen)
                    feeding = seen & device.device_mfcs(target)
                    self.assertEqual(len(feeding), 1, [hex(i) for i in sorted(seen)])
                    # No other rate converter sits between that MFC and the filter.
                    between = set()
                    pending = [miid]
                    while pending:
                        for source in upstream.get(pending.pop(), ()):
                            if source not in between and source not in feeding:
                                between.add(source)
                                pending.append(source)
                    self.assertEqual({i for i in between if device.modules[target][i] == MODULE_MFC}, set())

    def test_generated_tables_and_native_gates_are_single_rate(self):
        self.assertEqual(evo.SAMPLE_RATE, 48000)
        header = (ROOT / 'tools/native/eq_coefficients_v2.h').read_text()
        self.assertEqual(len(re.findall(r'static const struct dmg_eq_biquad \w+\[10\]\[25\]', header)), 1)
        self.assertIn('static const struct dmg_eq_biquad dmg_eq_v2_coefficients[10][25]={', header)
        for stale in ('44100', '44.1', 'for_rate', 'RATE_'):
            self.assertNotIn(stale, header)
        engine = (ROOT / 'tools/native/eq_engine.h').read_text()
        self.assertIn('static int build_state(u32 profile,const struct eq_spec *spec,struct eq_state *out){', engine)
        self.assertNotIn('media[0]', engine)
        for name in ('eq_engine.h', 'system_eq.c'):
            calls = re.findall(r'build_state\(([^;{]*?)\)', (ROOT / 'tools/native' / name).read_text())
            self.assertGreaterEqual(len(calls), 2, name)
            for call in calls:
                self.assertEqual(call.count(','), 2, (name, call))
                self.assertNotIn('media', call)
        discovery = (ROOT / 'tools/native/eq_discovery.h').read_text()
        # Coefficients are valid for a 48 kHz speaker device only.
        self.assertIn('if(r.device_media[0]!=48000 || r.device_media[1]!=2 ||', discovery)
        self.assertEqual(discovery.count('device_media[0]!='), 1)
        # Stream side: 44.1/48 kHz everywhere; hi-res only where the stream opens in its own shape.
        self.assertIn('if(rate==48000 || rate==44100)return 1;', discovery)
        self.assertIn('return own_shape && (rate==88200 || rate==96000 || rate==176400 || rate==192000);', discovery)
        self.assertIn('static int stream_opens_own_shape(u32 stream){return stream==0xa100000fU || stream==0xa100000aU;}',
                      discovery)
        self.assertIn('if(!source_rate_supported(r.media[0],own_shape))reasons|=EQ_REJECT_RATE;', discovery)
        self.assertEqual(discovery.count('r.media[0]'), 1)

    def test_reference_pal_sets_mfc_channels_with_the_rate_from_device_attributes(self):
        # Mono and hi-res direct/compressed sources rest on the same evidence: every place
        # configureMFC sets an MFC's rate, it sets its channel count from the same device,
        # group-device or codec configuration, never from the stream.
        source = (REFERENCE / 'Session.cpp').read_text()
        body = source.split('int Session::configureMFC(', 1)[1].split('\nint Session::', 1)[0]
        channels = re.findall(r'mfcData\.numChannel\s*=\s*([^;]+);', body)
        rates = re.findall(r'mfcData\.sampleRate\s*=\s*([^;]+);', body)
        self.assertEqual(len(channels), len(rates))
        self.assertEqual(sorted(set(channels)),
                         ['codecConfig.ch_info.channels', 'dAttr.config.ch_info.channels',
                          'rm->activeGroupDevConfig->devpp_mfc_cfg.channels'])
        builder = (REFERENCE / 'PayloadBuilder.cpp').read_text()
        mfc = builder.split('PayloadBuilder::payloadMFCConfig(', 1)[1].split('\nint PayloadBuilder::', 1)[0]
        self.assertIn('mfcConf->num_channels = data->numChannel;', mfc)
        self.assertIn('mfcConf->sampling_rate = data->sampleRate;', mfc)
        # The MFC is a channel mixer as well as a resampler.
        self.assertIn('channel mixer', (REFERENCE / 'engine-mfc_api.h').read_text())
        discovery = (ROOT / 'tools/native/eq_discovery.h').read_text()
        self.assertIn('static int source_channels_supported(u32 channels,int own_shape){return channels==2 || (own_shape && channels==1);}',
                      discovery)
        self.assertIn('if(!source_channels_supported(r.media[1],own_shape))reasons|=EQ_REJECT_CHANNELS;', discovery)


if __name__ == '__main__':
    unittest.main()
