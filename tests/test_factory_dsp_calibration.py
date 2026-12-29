"""Independent byte accounting for optional factory DSP calibration assets."""
from pathlib import Path
import hashlib
import json
import re
import shlex
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import patch_factory_dsp as factory
from patch_mbdrc_expander import Acdb

# Offsets and bodies independently decoded from the stock calibration images.
# The expander-only images are already covered by their independent suites.
SLOTS = {
    '0708': {'ull': (0x1b206, 0x1b232), 'gain': (0x19762,), 'pregain': (0x1974a,)},
    '0303': {'ull': (0x1b09a, 0x1b0c6), 'gain': (0x1977e,), 'pregain': (0x19766,)},
    'evo0708': {'ull': (0x1b7e2, 0x1b81a), 'gain': (0x19d32, 0x1c616, 0x1c6d2), 'pregain': ()},
    # Both S mini ULL filter stages read one CDDO slot; its Media stage is off, so no pregain.
    # Its Media stage is off, so no Media pregain; the Primary stage (0x40E6) is cut by both flags.
    'smini0123': {'ull': (0x1b0b6,), 'gain': (0x19716,), 'pregain': (), 'primary_config': (0x1a4b2,),
                  'primary_pregain': (0x1a4ae,)},
    # Pocket ACE: two ULL filter slots, three Media Gain slots; its Media stages are off.
    'ace0728': {'ull': (0x1b6a6, 0x1b6de), 'gain': (0x19d6e, 0x1c4da, 0x1c596), 'pregain': ()},
    # Pocket S2 Pro: two ULL filter slots, one Media Gain slot, the Primary filter (0x433B) and
    # the active Media tuning filter (0x434F). The bass flag flattens all four filters.
    's2pro1126': {'ull': (0x1c652, 0x1c686), 'gain': (0x1a9fa,), 'pregain': (), 'primary_config': (0x1b986,),
                  'media_config': (0x1aa0a,)},
    # Pocket DS: both ULL filter stages read one CDDO slot, one Media Gain slot; its Media and
    # Primary filter stages are off, so neither flag touches them.
    'ds1226': {'ull': (0x1b036,), 'gain': (0x1971e,), 'pregain': ()},
}
# S2 Pro Media tuning filter with the bass flag: its five stages on every channel, all unity.
FLAT_MEDIA_TUNING = bytes.fromhex('01000000feffffff0700ffff00000500' + '0000004000000000000000000000000000000000' * 5
                                  + '020002000200020002000000')
# S mini Primary filter: one unity stage, Q30, shift 2 (the S mini's own stock Media filter bytes).
UNITY_STAGE = bytes.fromhex(
    '01000000060000000000000000000100000000400000000000000000000000000000000002000000')
BYPASS = bytes.fromhex(
    '02000000060000000000000000000100000000400000000000000000000000000000000002000000'
    'f8ffffff0700ffff0000010079679c3d95e93288ab58483a459d6988d5731b3802000000')
# The ACE's ULL shelf has its own coefficients, so its bypass keeps those on the other channels.
BYPASS_ACE = bytes.fromhex(
    '02000000060000000000000000000100000000400000000000000000000000000000000002000000'
    'f8ffffff0700ffff000001009bb9413e2473f18679bce43a0a171587fb194a3902000000')
BYPASSES = {'ace0728': BYPASS_ACE}
UNITY = bytes.fromhex('00200000')
# The other consumers of the stock pregain body, which keep it.
PREGAIN_SHARED = {'0708': (0x1a5fa, 0x1be82), '0303': (0x1a48e, 0x1bd16)}
# DMG Media filter stage: one record for left and right (mask 6), Q27.
STOCK_PREGAIN = bytes.fromhex('0100000006000000000000004a0c0204')
UNITY_PREGAIN = bytes.fromhex('01000000060000000000000000000008')


def media_payloads(profile):
    selected = {slot: UNITY for slot in SLOTS[profile]['gain']}
    selected.update({slot: UNITY_PREGAIN for slot in SLOTS[profile]['pregain']})
    selected.update({slot: UNITY_PREGAIN for slot in SLOTS[profile].get('primary_pregain', ())})
    return selected


def independent_expected(base, profile, mask):
    """Account for every output byte using fixed target offsets, not generator rows."""
    expected = bytearray(base)
    acdb = Acdb(base)
    start, length = acdb.chunks['POOL']
    payloads = {}
    if mask & 8:
        payloads.update({slot: BYPASSES.get(profile, BYPASS) for slot in SLOTS[profile]['ull']})
        payloads.update({slot: UNITY_STAGE for slot in SLOTS[profile].get('primary_config', ())})
        payloads.update({slot: FLAT_MEDIA_TUNING for slot in SLOTS[profile].get('media_config', ())})
    if mask & 16:
        payloads.update(media_payloads(profile))
    suffix = bytearray()
    used = {}
    # New bodies are appended in the order of the calibration table, which is not slot order.
    order = [row.pointer_offset for row in acdb.calibrations()]
    for slot, body in sorted(payloads.items(), key=lambda item: order.index(item[0])):
        if body not in used:
            used[body] = length + len(suffix)
            suffix += struct.pack('<I', len(body)) + body
        struct.pack_into('<I', expected, slot, used[body])
    if suffix:
        struct.pack_into('<I', expected, 8, len(base) - 12 + len(suffix))
        struct.pack_into('<I', expected, start - 4, length + len(suffix))
    return bytes(expected[:start + length] + suffix + expected[start + length:])


class FactoryDspCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock, cls.assets, cls.manifests = {}, {}, {}
        for profile, spec in factory.PROFILES.items():
            cls.stock[profile] = spec['source'].read_bytes()
            cls.assets[profile] = {0: cls.stock[profile]}
            cls.manifests[profile] = json.loads((spec['asset_dir'] / 'factory-dsp-variants.json').read_text())
            for mask in range(1, spec['max_mask'] + 1):
                cls.assets[profile][mask] = (spec['asset_dir'] / f'QRD_DVT_acdb_cal.expander_{mask}.acdb').read_bytes()

    def test_all_224_assets_match_independent_exact_byte_plan(self):
        count = 0
        for profile, variants in self.assets.items():
            for mask, data in variants.items():
                with self.subTest(profile=profile, mask=mask):
                    self.assertEqual(data, independent_expected(variants[mask & 7], profile, mask))
                    count += 1
        self.assertEqual(count, 224)

    def test_released_variants_zero_through_seven_unchanged(self):
        for profile, spec in factory.PROFILES.items():
            for mask in range(8):
                with self.subTest(profile=profile, mask=mask):
                    self.assertEqual(hashlib.sha256(self.assets[profile][mask]).hexdigest(),
                                     spec['legacy'].EXPECTED_OUTPUT_SHA256[mask])

    def test_every_calibration_identity_and_unselected_payload_preserved(self):
        for profile, variants in self.assets.items():
            for mask, data in variants.items():
                with self.subTest(profile=profile, mask=mask):
                    base = Acdb(variants[mask & 7])
                    out = Acdb(data)
                    before, after = base.calibrations(), out.calibrations()
                    self.assertEqual(len(before), len(after))
                    selected = ({slot: BYPASSES.get(profile, BYPASS) for slot in SLOTS[profile]['ull']} if mask & 8 else {})
                    if mask & 8:
                        selected.update({slot: UNITY_STAGE for slot in SLOTS[profile].get('primary_config', ())})
                        selected.update({slot: FLAT_MEDIA_TUNING for slot in SLOTS[profile].get('media_config', ())})
                    if mask & 16:
                        selected.update(media_payloads(profile))
                    changed = 0
                    for old, new in zip(before, after):
                        self.assertEqual(old.identity(), new.identity())
                        self.assertEqual(new.payload, selected.get(old.pointer_offset, old.payload))
                        if old.payload != new.payload:
                            changed += 1
                    self.assertEqual(changed, (2 + len(SLOTS[profile].get('primary_config', ())) + len(SLOTS[profile].get('media_config', ())) if mask & 8 else 0) + (len(media_payloads(profile)) if mask & 16 else 0))
                    self.assertEqual(base.graphs(), out.graphs())

    def test_bypass_is_exact_tested_stereo_payload_and_preserves_other_channels(self):
        fixture = (ROOT / 'diagnostics/system-eq-investigation/eq-ull-audition-fixtures.h').read_text()
        match = re.search(r'ull_bypass_config\[\]=\{([^}]+)\}', fixture)
        self.assertIsNotNone(match)
        self.assertEqual(BYPASS, bytes(map(int, match.group(1).split(','))))
        self.assertEqual(BYPASS, factory.ULL_BYPASS)
        self.assertEqual(len(BYPASS), 76)
        self.assertEqual(struct.unpack_from('<III', BYPASS), (2, 6, 0))
        self.assertEqual(struct.unpack_from('<II', BYPASS, 40), (0xfffffff8, 0xffff0007))
        self.assertEqual(BYPASS[48:], factory.STOCK_ULL[12:])
        self.assertEqual(struct.unpack_from('<5i', BYPASS, 16), (1 << 30, 0, 0, 0, 0))

    def test_original_pool_and_non_parameter_chunks_preserve_aliased_gain(self):
        for mask, data in self.assets['evo0708'].items():
            if not mask & 16:
                continue
            with self.subTest(mask=mask):
                base = Acdb(self.assets['evo0708'][mask & 7])
                out = Acdb(data)
                oldpool = base.chunk_bytes('POOL')
                self.assertEqual(out.chunk_bytes('POOL')[:len(oldpool)], oldpool)
                # The offload Q13 gain is aliased by parameter 08001035 and
                # data references in later chunks. Every original consumer
                # must still see 0x16a7, even though our Gain sees 0x2000.
                self.assertEqual(out.pool(0xed258)[1], bytes.fromhex('a7160000'))
                alias = [r for r in out.calibrations() if
                         (r.subgraph, r.instance, r.parameter) == (0xb000000e, 0x403e, 0x08001035)
                         and r.keys == ((0xa4000000, 3),)]
                self.assertEqual(len(alias), 1)
                self.assertEqual(alias[0].pool_offset, 0xed258)
                self.assertEqual(alias[0].payload, bytes.fromhex('a7160000'))
                for tag in base.chunks:
                    if tag not in ('CDDO', 'POOL'):
                        self.assertEqual(base.chunk_bytes(tag), out.chunk_bytes(tag), tag)

    def test_dmg_media_level_changes_one_gain_and_one_pregain_only(self):
        for profile in ('0708', '0303'):
            gain_slot, = SLOTS[profile]['gain']
            pregain_slot, = SLOTS[profile]['pregain']
            stock = Acdb(self.stock[profile])
            gain, = [r for r in stock.calibrations() if r.pointer_offset == gain_slot]
            pregain, = [r for r in stock.calibrations() if r.pointer_offset == pregain_slot]
            # 5168 / 8192 is -4.0 dB; 0x04020c4a / 2^27 is -6.0 dB.
            self.assertEqual((gain.subgraph, gain.instance, gain.parameter, gain.payload),
                             (0xb0000008, 0x42e6, 0x08001006, bytes.fromhex('30140000')))
            self.assertEqual((pregain.subgraph, pregain.instance, pregain.parameter, pregain.payload),
                             (0xb0000008, 0x40e5, 0x08001021, STOCK_PREGAIN))
            for mask, data in self.assets[profile].items():
                if not mask & 16:
                    continue
                with self.subTest(profile=profile, mask=mask):
                    base = Acdb(self.assets[profile][mask & 7])
                    out = Acdb(data)
                    oldpool = base.chunk_bytes('POOL')
                    self.assertEqual(out.chunk_bytes('POOL')[:len(oldpool)], oldpool)
                    # The stock pregain body is shared with other modules. They keep
                    # it: only the Media stage's own pointer moves.
                    self.assertEqual(out.pool(pregain.pool_offset)[1], STOCK_PREGAIN)
                    rows = {r.pointer_offset: r for r in out.calibrations()}
                    for other in PREGAIN_SHARED[profile]:
                        self.assertEqual((rows[other].pool_offset, rows[other].payload),
                                         (pregain.pool_offset, STOCK_PREGAIN))
                    self.assertEqual(rows[pregain_slot].payload, UNITY_PREGAIN)
                    self.assertEqual(rows[gain_slot].payload, UNITY)
                    # The stage's enables and filters, and the Gain block's enable, are as shipped.
                    for old, new in zip(base.calibrations(), out.calibrations()):
                        if (old.subgraph, old.instance) in ((0xb0000008, 0x40e5), (0xb0000008, 0x42e6)) \
                                and old.pointer_offset not in (pregain_slot, gain_slot):
                            self.assertEqual((old.pool_offset, old.payload), (new.pool_offset, new.payload))
                    for tag in base.chunks:
                        if tag not in ('CDDO', 'POOL'):
                            self.assertEqual(base.chunk_bytes(tag), out.chunk_bytes(tag), tag)

    def test_generator_reproduces_new_feature_combinations(self):
        for profile in self.assets:
            for mask in (8, 15, 16, 24, 31):
                with self.subTest(profile=profile, mask=mask):
                    data, report = factory.make_variant(self.stock[profile], profile, mask)
                    self.assertEqual(data, self.assets[profile][mask])
                    self.assertEqual(report['sha256'], hashlib.sha256(data).hexdigest())

    def test_manifest_and_shell_native_tables_cover_every_hash(self):
        shell = ROOT / 'app/src/main/assets/payload/factory_dsp_profiles.sh'
        native = ROOT / 'tools/native/eq_factory_dsp_profiles.h'
        # The FIT Elite builds its own variants (tools/patch_fitelite.py); generate() adds its manifest last.
        manifests = dict(self.manifests)
        manifests['fitelite0409'] = json.loads((ROOT / 'app/src/main/assets/payload/config/fitelite0409/factory-dsp-variants.json').read_text())
        self.assertEqual(shell.read_text(), factory.render_shell(manifests))
        self.assertEqual(native.read_text(), factory.render_native(manifests))
        native_rows = re.findall(r'\{"([^"]+)", "([0-9a-f]{64})", (\d+)u\}', native.read_text())
        # Seven profiles here plus the FIT Elite, and since 0.8.1 the 32 open-level images of each of the seven.
        # 0.12.8: plus the 64 images of the DMG 0708 with the USB headphone filter stage (mask bit 64).
        self.assertEqual(len(native_rows), 256 + 224 + 64)
        lines = []
        for profile, manifest in self.manifests.items():
            self.assertEqual(manifest['factory_options_default'],
                             {'ull_bass_bypass': False, 'media_gain_unity': False})
            expected_hash_list = ''.join(f'{v["sha256"]}  {v["asset"]}\n'
                                         for m, v in manifest['variants'].items() if int(m))
            expected_hash_list += f'{manifest["ull_open"]["variants"]["32"]}  QRD_DVT_acdb_cal.expander_32.acdb\n'
            self.assertEqual((factory.PROFILES[profile]['asset_dir'] /
                              'factory-dsp-variants.sha256').read_text(), expected_hash_list)
            for mask, variant in manifest['variants'].items():
                digest = hashlib.sha256(self.assets[profile][int(mask)]).hexdigest()
                self.assertEqual(variant['sha256'], digest)
                self.assertIn((profile, digest, mask), native_rows)
                lines.append(f'test "$(factory_dsp_profile_hash {profile} {mask})" = {digest} || exit 1')
                lines.append(f'test "$(factory_dsp_hash_mask {profile} {digest})" = {mask} || exit 2')
            expected_masks = ' '.join(map(str, self.assets[profile]))
            lines.append(f'test "$(factory_dsp_masks {profile})" = "{expected_masks}" || exit 3')
        # 0.12.8: mask bit 64 exists on the DMG 0708 alone (the USB headphone filter stage), up to 127.
        usb = json.loads((ROOT / 'app/src/main/assets/payload/config/factory-dsp-variants.json').read_text())['usb_stage']['variants']
        self.assertEqual(sorted(map(int, usb)), list(range(64, 128)))
        for mask, digest in usb.items():
            self.assertIn(('0708', digest, mask), native_rows)
            lines.append(f'test "$(factory_dsp_profile_hash 0708 {mask})" = {digest} || exit 6')
            lines.append(f'test "$(factory_dsp_hash_mask 0708 {digest})" = {mask} || exit 7')
            lines.append(f'! factory_dsp_hash_mask 0303 {digest} || exit 8')
        for profile, value in (('0708', '128'), ('0303', '64'), ('evo0708', '64'), ('smini0123', '64'), ('ace0728', '64'),
                               ('s2pro1126', '64'), ('ds1226', '64'),
                               ('fitelite0409', '32'), ('fitelite0409', '63'),
                               ('unknown', '0'), ('0708', '-1'), ('0708', '08')):
            lines.append(f'! factory_dsp_profile_hash {profile} {value} || exit 4')
        lines.append('! factory_dsp_hash_mask evo0708 invalid || exit 5')
        script = '. ' + shlex.quote(str(shell)) + '\n' + '\n'.join(lines)
        result = subprocess.run(['sh', '-c', script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ull_open_level_variants(self):
        """Mask bit 32: the ULL volume stage without its unkeyed rows, five bytes off the variant of mask - 32."""
        import patch_ull_open_level as ull_open
        shell = ROOT / 'app/src/main/assets/payload/factory_dsp_profiles.sh'
        backend = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        stage = 'stage_calibration() {' + backend.split('\nstage_calibration() {', 1)[1].split('\n}\n', 1)[0] + '\n}\n'
        native_rows = re.findall(r'\{"([^"]+)", "([0-9a-f]{64})", (\d+)u\}',
                                 (ROOT / 'tools/native/eq_factory_dsp_profiles.h').read_text())
        self.assertEqual(set(self.manifests), {'0708', '0303', 'evo0708', 'smini0123', 'ace0728', 's2pro1126', 'ds1226'})
        # The file that was heard and recorded on the Pocket DMG 0708 is mask 63 of that profile.
        self.assertEqual(self.manifests['0708']['ull_open']['variants']['63'],
                         '06a5315f5960b0608fd9a04b13b5fde2326ee5b234a7920f1bf9e9a9558a664c')
        heard = ROOT / 'diagnostics/ull-return-pop-20261213/test-calibration/QRD_DVT_acdb_cal.dmg0708-ull-no-unkeyed.acdb'
        if heard.is_file():  # The work folder keeps the test file itself; the repository only its hash above.
            self.assertEqual(hashlib.sha256(heard.read_bytes()).hexdigest(),
                             self.manifests['0708']['ull_open']['variants']['63'])
        seen = set()
        with tempfile.TemporaryDirectory(prefix='ull-open-') as tmp:
            for profile, manifest in self.manifests.items():
                opened = manifest['ull_open']
                directory = factory.PROFILES[profile]['asset_dir']
                suffix = '' if profile == '0708' else '/' + profile
                self.assertEqual(str(directory), str(ROOT / 'app/src/main/assets/payload/config') + suffix)
                self.assertEqual((opened['mask_bit'], opened['asset'], len(opened['edits']), len(opened['variants'])),
                                 (32, 'QRD_DVT_acdb_cal.expander_32.acdb', 5, 32))
                self.assertEqual(sorted((edit['from'], edit['to']) for edit in opened['edits']),
                                 [(0x0d, 0x07)] * 3 + [(0x18, 0x14)] * 2)
                edits = ' '.join('%d:%03o' % (edit['offset'], edit['to']) for edit in opened['edits'])
                lines = [f'. {shlex.quote(str(shell))}', 'load_factory_dsp_profiles() { :; }',
                         f'PAYLOAD={shlex.quote(str(ROOT / "app/src/main/assets/payload"))}',
                         f'PROFILE_SUFFIX={suffix}', f'FIRMWARE_PROFILE={profile}', stage,
                         f'test "$(factory_dsp_ull_open_edits {profile})" = "{edits}" || exit 9']
                for mask in range(32):
                    source = self.assets[profile][mask]
                    # The five bytes, written here by hand; the generator's own result is in the manifest.
                    data = bytearray(source)
                    for edit in opened['edits']:
                        self.assertEqual(data[edit['offset']], edit['from'])
                        data[edit['offset']] = edit['to']
                    data = bytes(data)
                    digest = hashlib.sha256(data).hexdigest()
                    self.assertNotIn(digest, seen)
                    seen.add(digest)
                    self.assertEqual(opened['variants'][str(mask + 32)], digest)
                    self.assertIn((profile, digest, str(mask + 32)), native_rows)
                    if mask in (0, 31):  # The full reading of the file, on the plainest and the fullest variant.
                        self.assertEqual(ull_open.apply(source), data)
                        self.assertEqual([tuple(change) for change in ull_open.edits(source)],
                                         [(edit['offset'], edit['from'], edit['to']) for edit in opened['edits']])
                        # What is gone: the twelve unkeyed rows of the two ULL volume stages, and only those.
                        before, after = Acdb(source).calibrations(), Acdb(data).calibrations()
                        gone = [row for row in before if row not in after]
                        self.assertEqual(sorted({(row.subgraph, row.instance, row.keys) for row in gone}),
                                         [(0xb00000c6, 0x450b, ()), (0xb000014a, 0x48b5, ())])
                        self.assertEqual(len(gone), 12)
                        self.assertEqual([row for row in before if row not in gone], after)
                        # The 16 rows keyed by the volume level stay: with Exact volume off the level is set as before.
                        self.assertEqual(len([row for row in after if (row.subgraph, row.instance) == (0xb00000c6, 0x450b)
                                              and row.parameter == 0x08001038 and row.keys]), 16)
                        # Applying it twice is refused.
                        with self.assertRaises(ValueError):
                            ull_open.apply(data)
                    target = shlex.quote(str(Path(tmp) / f'{profile}-{mask + 32}.acdb'))
                    lines.append(f'test "$(factory_dsp_profile_hash {profile} {mask + 32})" = {digest} || exit 1')
                    lines.append(f'test "$(factory_dsp_hash_mask {profile} {digest})" = {mask + 32} || exit 2')
                    # The backend's own staging step makes the same bytes on the device.
                    lines.append(f'stage_calibration {mask + 32} {target} || exit 3')
                    lines.append(f'test "$(sha256sum < {target} | cut -d" " -f1)" = {digest} || exit 4')
                    lines.append(f'rm -f {target}')
                self.assertEqual(hashlib.sha256((directory / opened['asset']).read_bytes()).hexdigest(),
                                 opened['variants']['32'])
                lines += ['! stage_calibration 64 /dev/null || exit 5', '! stage_calibration x /dev/null || exit 5',
                          "! stage_calibration '' /dev/null || exit 5",
                          'FIRMWARE_PROFILE=fitelite0409', '! stage_calibration 40 /dev/null || exit 6',
                          '! factory_dsp_ull_open_edits fitelite0409 || exit 7', '! factory_dsp_ull_open_edits unknown || exit 7']
                result = subprocess.run(['sh', '-c', '\n'.join(lines)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, profile + result.stdout + result.stderr)
        self.assertEqual(len(seen), 224)
        # The FIT Elite's file never had the rows: the tool refuses it, and its manifest has no such part.
        elite = json.loads((ROOT / 'app/src/main/assets/payload/config/fitelite0409/factory-dsp-variants.json').read_text())
        self.assertNotIn('ull_open', elite)
        with self.assertRaises(ValueError):
            ull_open.apply((ROOT / 'app/src/main/assets/payload/config/fitelite0409/QRD_DVT_acdb_cal.expander_31.acdb').read_bytes())
        # The backend sets the bit only with Exact volume for low latency games, and only where the profile has it.
        self.assertIn('if [ "${6:-0}" = 1 ] && ull_open_supported; then calibration_open=32; fi', backend)
        self.assertIn('calibration_mask "${5:-0}" "${6:-0}" "${7:-0}" "${8:-0}" "${9:-0}" "${11:-0}" "${13:-0}")', backend)
        self.assertIn('"$media_gain_unity" "$exact_volume_ull" "$usb_eq") || fail', backend)
        self.assertIn('"${requested_media_gain_unity:-0}" "${requested_exact_volume_ull:-0}" "${requested_usb_eq:-0}") || return', backend)
        self.assertIn('stage_calibration "$staged_expander_mask" "$STAGING/system/$ACDB_REL" || fail', backend)
        self.assertIn('[ "$(file_sha256 "$STAGING/system/$ACDB_REL")" = "$(expander_profile_hash "$staged_expander_mask")" ] || '
                      "fail 'Staged speaker calibration validation failed'", backend)

    def test_wrong_firmware_modified_inputs_and_invalid_masks_fail_closed(self):
        source = self.stock['0708']
        for profile, data, mask in [('evo0708', source, 8), ('0303', source, 8),
                                    ('0708', self.assets['0708'][8], 8),
                                    ('0708', source[:-1], 8), ('missing', source, 0)]:
            with self.subTest(profile=profile, mask=mask):
                with self.assertRaises(ValueError):
                    factory.make_variant(data, profile, mask)
        for profile in self.assets:
            for mask in (-1, factory.PROFILES[profile]['max_mask'] + 1, True, 8.0, '8'):
                with self.subTest(profile=profile, mask=mask):
                    with self.assertRaises(ValueError):
                        factory.make_variant(self.stock[profile], profile, mask)


if __name__ == '__main__':
    unittest.main()
