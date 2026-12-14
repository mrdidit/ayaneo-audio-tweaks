"""Exact volume switches: the resource manager variants, the evidence they rest on, and the backend.

What is checked here, offline only:
- each payload variant equals the stock DMG 0708 file except for its <config_volume> block, and its
  hash is the one the backend checks before and after staging;
- PAL decides per stream type: the reference source parses a flag plus a stream list, and both
  the stream calibration keys (no volume level key) and the volume path (a direct gain) depend on
  the flag AND the stream being listed; the vendor PAL library of both devices carries the same
  parser and stream names;
- in both devices' calibration, in every speaker graph of the three stream types the switches can
  list, the volume level key (0xA4000000) selects rows of the volume control module only, never of
  a filter stage, so the Speaker EQ may accept those routes without the key;
- the backend stages nothing and writes no new configuration key while both switches are off,
  stages the exact variant otherwise, refuses an unknown file, and reports a restart when the
  mounted file differs from the saved choice.
Not checked: how it sounds, and whether the vendor binary behaves like the reference source in
every branch [I]. No device, ADB or root command runs.
"""
import hashlib
from pathlib import Path
import re
import shutil
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'tests'))
import eq_generate_dmg_fixtures as dmg  # noqa: E402
import eq_generate_fixtures as evo  # noqa: E402
import make_exact_volume_variants as variants  # noqa: E402
from patch_mbdrc_expander import Acdb  # noqa: E402
from patch_mbdrc_expander_groups import module_inventory  # noqa: E402
import test_factory_dsp_backend as factory_backend  # noqa: E402

PAYLOAD = ROOT / 'app/src/main/assets/payload'
BACKEND = PAYLOAD / 'dmgaudio.sh'
REFERENCE = ROOT / 'diagnostics/precision-test/reference-source'
VENDOR_PAL = {'dmg0708': ROOT / 'diagnostics/precision-test/libar-pal.so',
              'evo0708': ROOT / 'diagnostics/system-eq-investigation/evo-live/libar-pal.so'}
STOCK = variants.STOCK
RELATIVE = 'system/vendor/etc/audio/sku_kalama/resourcemanager_kalama_qrd.xml'
STREAM, DEVICE, SPEAKER, VOLUME = 0xa1000000, 0xa2000000, 0xa2000001, 0xa4000000
MODULE_VOL_CTRL = 0x0700101B
LISTED = {'music': {0xa100000f, 0xa100000a}, 'ull': {0xa1000011}}
PAL_NAMES = {0xa100000f: 'PAL_STREAM_PCM_OFFLOAD', 0xa100000a: 'PAL_STREAM_COMPRESSED',
             0xa1000011: 'PAL_STREAM_ULTRA_LOW_LATENCY'}
MASKS = {1: 'music', 2: 'ull', 3: 'both'}
CALIBRATION = 'system/vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def backend_constant(name):
    return re.search(r'^%s=([0-9a-f]{64})$' % name, BACKEND.read_text(), re.M).group(1)


class Variants(unittest.TestCase):
    def test_payload_files_are_the_generator_output(self):
        built = variants.variants(STOCK.read_bytes())
        self.assertEqual(set(built), {'music', 'ull', 'both'})
        for name, data in built.items():
            with self.subTest(variant=name):
                self.assertEqual((PAYLOAD / 'config' / variants.NAME.format(name)).read_bytes(), data)

    def test_only_the_volume_block_differs_from_stock(self):
        stock = STOCK.read_text()
        head, tail = stock.split(variants.STOCK_BLOCK)
        for name, streams in variants.VARIANTS.items():
            with self.subTest(variant=name):
                text = (PAYLOAD / 'config' / variants.NAME.format(name)).read_text()
                self.assertTrue(text.startswith(head) and text.endswith(tail))
                block = text[len(head):len(text) - len(tail)]
                self.assertIn('<use_volume_set_param>1</use_volume_set_param>', block)
                self.assertEqual(tuple(re.findall(r'<supported_stream>(\w+)</supported_stream>', block)), streams)
        # The stock file lists two stream types with the flag off: on its own the list does nothing.
        self.assertIn('<use_volume_set_param>0</use_volume_set_param>', variants.STOCK_BLOCK)

    def test_switches_list_exactly_their_stream_types(self):
        expected = {'music': {PAL_NAMES[s] for s in LISTED['music']}, 'ull': {PAL_NAMES[s] for s in LISTED['ull']}}
        expected['both'] = expected['music'] | expected['ull']
        for name, streams in variants.VARIANTS.items():
            self.assertEqual(set(streams), expected[name], name)
            for never in ('PAL_STREAM_DEEP_BUFFER', 'PAL_STREAM_LOW_LATENCY', 'PAL_STREAM_SPATIAL_AUDIO',
                          'PAL_STREAM_VOIP_RX', 'PAL_STREAM_GENERIC'):
                self.assertNotIn(never, streams)

    def test_backend_hashes_match_stock_and_variants(self):
        self.assertEqual(sha256(STOCK.read_bytes()), variants.STOCK_SHA256)
        self.assertEqual(backend_constant('RM_ORIGINAL'), variants.STOCK_SHA256)
        # The DMG 0708 file read on 2026-12-07 is that same stock file.
        self.assertEqual(sha256((ROOT / 'diagnostics/precision-test/resourcemanager_kalama_qrd.current.xml')
                                .read_bytes()), variants.STOCK_SHA256)
        for constant, name in (('RM_MUSIC', 'music'), ('RM_ULL', 'ull'), ('RM_BOTH', 'both')):
            self.assertEqual(backend_constant(constant),
                             sha256((PAYLOAD / 'config' / variants.NAME.format(name)).read_bytes()), constant)

    def test_generator_refuses_another_stock_file(self):
        with self.assertRaises(ValueError):
            variants.variants(STOCK.read_bytes().replace(b'<use_volume_set_param>0', b'<use_volume_set_param>1'))


class PalEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The PAL reference source and the vendor libraries stay in the work folder: the GitHub
        # export does not carry them, so there these evidence checks are reported as skipped.
        if not REFERENCE.is_dir() or not all(path.exists() for path in VENDOR_PAL.values()):
            raise unittest.SkipTest('PAL evidence files are not in this copy')

    def source(self, name):
        return (REFERENCE / name).read_text(errors='replace')

    def test_reference_pal_parses_flag_and_stream_list(self):
        rm = self.source('ResourceManager.cpp')
        body = rm.split('void ResourceManager::process_config_volume', 1)[1].split('\n}', 1)[0]
        self.assertIn('"use_volume_set_param"', body)
        self.assertIn('volumeSetParamInfo_.isVolumeUsingSetParam = atoi(data->data_buf);', body)
        self.assertIn('volumeSetParamInfo_.streams_.push_back(st);', body)
        self.assertIn('"supported_stream"', body)
        defs = self.source('PalDefs.h')
        for name in PAL_NAMES.values():
            self.assertIn('{std::string{ "%s" },' % name, defs)

    def test_both_volume_paths_need_flag_and_listed_stream(self):
        ckv = self.source('PayloadBuilder.cpp').split('int PayloadBuilder::populateStreamCkv', 1)[1].split('\n}', 1)[0]
        self.assertIn('if ((vol_set_param_info.isVolumeUsingSetParam == false) ||\n'
                      '                ((vol_set_param_info.isVolumeUsingSetParam == true) && !isStreamAvail)) {\n'
                      '                keyVector.push_back(std::make_pair(VOLUME,LEVEL_15));', ckv)
        stream = self.source('StreamPCM.cpp')
        self.assertIn('if (isStreamAvail && vol_set_param_info.isVolumeUsingSetParam) {', stream)
        self.assertIn('PAL_PARAM_ID_VOLUME_USING_SET_PARAM, (void *)pld);', stream)
        self.assertIn('status = session->setConfig(this, CALIBRATION, TAG_STREAM_VOLUME);', stream)
        session = self.source('SessionAlsaPcm.cpp')
        self.assertIn('if (isStreamAvail && vol_set_param_info.isVolumeUsingSetParam) {', session)

    def test_vendor_pal_of_both_devices_has_the_parser_and_names(self):
        for device, path in VENDOR_PAL.items():
            data = path.read_bytes()
            with self.subTest(device=device):
                for needle in (b'use_volume_set_param', b'supported_stream', b'process_config_volume',
                               *(name.encode() for name in PAL_NAMES.values())):
                    self.assertIn(needle, data)


class CalibrationEvidence(unittest.TestCase):
    def test_volume_key_selects_only_the_volume_module_in_listed_graphs(self):
        for device, (path, digest, profiles) in {'dmg0708': (dmg.SOURCE, dmg.SOURCE_SHA, dmg.PROFILES),
                                                 'evo0708': (evo.SOURCE, evo.SOURCE_SHA, evo.PROFILES)}.items():
            raw = path.read_bytes()
            self.assertEqual(sha256(raw), digest)
            db = Acdb(raw)
            modules = {(sg, instance): module for sg, _, module, instance in module_inventory(db)}
            keyed = {}
            for row in db.calibrations():
                if any((key[0] if isinstance(key, tuple) else key) == VOLUME for key in row.keys):
                    keyed.setdefault(row.subgraph, set()).add(modules.get((row.subgraph, row.instance)))
            targets = {sg for _, sg, _, _ in profiles}
            seen = set()
            for keys, subgraphs in db.graphs():
                values = dict(keys)
                if values.get(DEVICE) != SPEAKER or values.get(STREAM) not in PAL_NAMES:
                    continue
                seen.add(values[STREAM])
                for sg in subgraphs:
                    with self.subTest(device=device, stream=hex(values[STREAM]), subgraph=hex(sg)):
                        self.assertLessEqual(keyed.get(sg, set()), {MODULE_VOL_CTRL})
                        if sg in targets:
                            self.assertNotIn(sg, keyed)
            self.assertEqual(seen, set(PAL_NAMES), device)

    def test_helper_accepts_missing_volume_key_only_on_listed_streams(self):
        native = (ROOT / 'tools/native/eq_discovery.h').read_text()
        body = native.split('static int stream_calibration_supported(', 1)[1].split('\n}', 1)[0]
        self.assertIn('if(k->n==1 && k->key[0]==0xa4000000U)return 1;', body)
        self.assertEqual({int(v, 16) for v in re.findall(r'stream==(0x[0-9a-f]+)U', body)}, set(PAL_NAMES))
        self.assertIn('if(speaker){if(!stream_calibration_supported(&r.sckv,stream_key(&r.sgkv))', native)


class Backend(unittest.TestCase):
    setUp = factory_backend.FactoryDspBackendTests.setUp
    own_module = factory_backend.FactoryDspBackendTests.own_module
    run_backend = factory_backend.FactoryDspBackendTests.run_backend

    def run_ok(self, body, **kwargs):
        result = self.run_backend(body, **kwargs)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_off_stages_nothing_and_each_mask_stages_its_variant(self):
        for profile in factory_backend.PROFILES:
            for mask in range(4):
                with self.subTest(profile=profile, mask=mask):
                    module = self.directory / 'module'
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                    self.run_ok(f'''
begin_apply_transaction
stage_module 0 0 0 0 0 0 0 0 0 {mask & 1} {mask >> 1}
APPLY_PENDING=0
''', profile=profile)
                    target = module / RELATIVE
                    self.assertEqual(target.exists(), mask != 0)
                    if mask:
                        self.assertEqual(target.read_bytes(),
                                         (PAYLOAD / 'config' / variants.NAME.format(MASKS[mask])).read_bytes())
                    # Nothing else of the module depends on the switches, with one addition since 0.8.1:
                    # the low latency switch also brings the calibration file whose ULL volume stage has
                    # no unkeyed rows (mask bit 32; here mask 32, the stock file with those five bytes).
                    others = sorted(p.relative_to(module).as_posix() for p in module.rglob('*')
                                    if p.is_file() and p.relative_to(module).as_posix() != RELATIVE)
                    if mask == 0:
                        self.reference = getattr(self, 'reference', {})
                        self.reference[profile] = others
                    elif mask & 2:
                        self.assertEqual(others, sorted(self.reference[profile] + [CALIBRATION]))
                        suffix = factory_backend.PROFILES[profile][3]
                        self.assertEqual((module / CALIBRATION).read_bytes(),
                                         (PAYLOAD / ('config' + suffix) / 'QRD_DVT_acdb_cal.expander_32.acdb').read_bytes())
                    else:
                        self.assertEqual(others, self.reference[profile])

    def test_low_latency_switch_brings_the_open_level_calibration(self):
        import json
        for profile, (_, _, _, suffix, _) in factory_backend.PROFILES.items():
            manifest = json.loads((PAYLOAD / ('config' + suffix) / 'factory-dsp-variants.json').read_text())
            for base in (0, 1, 7, 8, 31):
                for exact in (0, 1, 2, 3):
                    with self.subTest(profile=profile, base=base, exact=exact):
                        module = self.directory / 'module'
                        shutil.rmtree(module, ignore_errors=True)
                        shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                        self.run_ok(f'''
begin_apply_transaction
stage_module 0 0 0 0 {base & 1} {base >> 1 & 1} {base >> 2 & 1} {base >> 3 & 1} {base >> 4 & 1} {exact & 1} {exact >> 1}
APPLY_PENDING=0
''', profile=profile)
                        target = module / CALIBRATION
                        mask = base + (32 if exact & 2 else 0)
                        self.assertEqual(target.exists(), mask != 0)
                        if not mask:
                            continue
                        expected = (manifest['ull_open']['variants'][str(mask)] if mask >= 32
                                    else manifest['variants'][str(mask)]['sha256'])
                        self.assertEqual(sha256(target.read_bytes()), expected)
                        if mask < 32:  # Without the switch the file is the app's own, byte for byte, as before.
                            self.assertEqual(target.read_bytes(), (PAYLOAD / ('config' + suffix) /
                                                                   f'QRD_DVT_acdb_cal.expander_{mask}.acdb').read_bytes())

    def test_open_level_status_and_refusals(self):
        self.own_module()
        # mounted mask, wanted switches (expander ll, exact ull), expected: ll state, exact ull state, restart
        cases = [(0, 0, 0, 'original original 0'), (32, 0, 1, 'original configured 0'),
                 # After the update: the switch is on, the file is still the one without the change.
                 (0, 0, 1, 'original pending 1'), (1, 1, 1, 'configured pending 1'),
                 (33, 1, 1, 'configured configured 0'), (33, 1, 0, 'configured pending 1'),
                 (32, 1, 1, 'pending configured 1')]
        both = backend_constant('RM_BOTH')
        for mounted, ll, exact, expected in cases:
            with self.subTest(mounted=mounted, ll=ll, exact=exact):
                out = self.run_ok(f'''
ACDB_HASH=$(expander_profile_hash {mounted})
RM_HASH={both if exact else variants.STOCK_SHA256}
exact_volume_support || :
enabled=1
MODULE_STATUS=enabled
requested_expander_ll={ll}
requested_exact_volume_music={exact}
requested_exact_volume_ull={exact}
REBOOT_REQUIRED=0
expander_delta_clear() {{ return 0; }}
expander_status
exact_volume_status
printf '%s %s %s' "$EXPANDER_LL_STATUS" "$EXACT_VOLUME_ULL_STATUS" "$REBOOT_REQUIRED"
''')
                self.assertEqual(out, expected)
        out = self.run_ok('''
printf '%s ' "$(calibration_mask 1 0 0 0 0)" "$(calibration_mask 1 0 0 0 0 0)" "$(calibration_mask 1 0 0 0 0 1)" "$(calibration_mask 0 0 0 0 0 1)"
calibration_mask 1 0 0 0 0 2 || printf 'refused '
FIRMWARE_PROFILE=fitelite0409
printf '%s' "$(calibration_mask 1 0 0 0 0 1)"
''')
        self.assertEqual(out, '1 1 33 32 refused 1')

    def test_off_configuration_is_byte_identical_to_the_earlier_format(self):
        legacy = self.run_ok('write_config 1 0 aya 1 1 0 1 0 1 0 recommended "" 1 0\ncat "$STATE/config"')
        off = self.run_ok('write_config 1 0 aya 1 1 0 1 0 1 0 recommended "" 1 0 0 0\ncat "$STATE/config"')
        self.assertEqual(off, legacy)
        self.assertNotIn('exact_volume', off)
        on = self.run_ok('write_config 1 0 aya 1 1 0 1 0 1 0 recommended "" 1 0 1 0\ncat "$STATE/config"')
        self.assertEqual(on, legacy + 'exact_volume_music=1\nexact_volume_ull=0\n')
        on = self.run_ok('write_config 1 0 aya 1 1 0 1 0 1 0 recommended "" 1 0 0 1\ncat "$STATE/config"')
        self.assertEqual(on, legacy + 'exact_volume_music=0\nexact_volume_ull=1\n')
        result = self.run_backend('write_config 1 0 aya 1 1 0 1 0 1 0 recommended "" 1 0 2 0')
        self.assertNotEqual(result.returncode, 0)
        # Restore writes the four-argument form: no exact-volume keys.
        self.assertNotIn('exact_volume', self.run_ok('write_config 0 0 aya 0\ncat "$STATE/config"'))

    def test_support_follows_the_mounted_file(self):
        cases = [(variants.STOCK_SHA256, False, '1 0 '), (backend_constant('RM_MUSIC'), True, '1 1 '),
                 (backend_constant('RM_BOTH'), True, '1 3 '),
                 (backend_constant('RM_ULL'), False, '0 2 Exact volume file is mounted without this app-owned module'),
                 ('0' * 64, False, '0 unknown Unknown audio resource manager configuration'),
                 ('', False, '0 unknown Unknown audio resource manager configuration')]
        for digest, owned, expected in cases:
            with self.subTest(digest=digest[:8], owned=owned):
                shutil.rmtree(self.directory / 'module', ignore_errors=True)
                if owned:
                    self.own_module()
                out = self.run_ok(f'RM_HASH={digest}\nexact_volume_support || :\n'
                                  'printf "%s %s %s" "$EXACT_VOLUME_SUPPORTED" "$EXACT_VOLUME_MOUNTED_MASK" '
                                  '"$EXACT_VOLUME_REASON"')
                self.assertEqual(out, expected)

    def test_another_module_with_the_file_disables_only_these_switches(self):
        for parent in ('modules', 'modules_update'):
            with self.subTest(parent=parent):
                shutil.rmtree(self.directory / 'modules', ignore_errors=True)
                shutil.rmtree(self.directory / 'modules_update', ignore_errors=True)
                other = self.directory / parent / 'someone_else' / RELATIVE
                other.parent.mkdir(parents=True)
                other.write_text('x')
                out = self.run_ok(f'RM_HASH={variants.STOCK_SHA256}\nexact_volume_support || :\n'
                                  'printf "%s %s|" "$EXACT_VOLUME_SUPPORTED" "$EXACT_VOLUME_REASON"\n'
                                  'if conflicts >/dev/null; then printf ok; else printf conflict; fi')
                self.assertEqual(out, '0 Overlapping module: someone_else|ok')

    def test_status_reports_pending_until_the_restart_loads_the_choice(self):
        hashes = {0: variants.STOCK_SHA256, 1: backend_constant('RM_MUSIC'), 2: backend_constant('RM_ULL'),
                  3: backend_constant('RM_BOTH')}
        cases = [(0, 0, 1, 'original original 0'), (0, 1, 1, 'pending original 1'), (1, 1, 1, 'configured original 0'),
                 (1, 0, 1, 'pending original 1'), (3, 3, 1, 'configured configured 0'), (1, 3, 1, 'configured pending 1'),
                 (2, 2, 1, 'original configured 0'),
                 # Restored or switched off: the loaded variant is pending removal.
                 (1, 1, 0, 'pending original 1'), (0, 0, 0, 'original original 0')]
        self.own_module()
        for mounted, desired, enabled, expected in cases:
            with self.subTest(mounted=mounted, desired=desired, enabled=enabled):
                out = self.run_ok(f'''
RM_HASH={hashes[mounted]}
exact_volume_support || :
enabled={enabled}
MODULE_STATUS=enabled
requested_exact_volume_music={desired & 1}
requested_exact_volume_ull={desired >> 1}
REBOOT_REQUIRED=0
exact_volume_status
printf '%s %s %s' "$EXACT_VOLUME_MUSIC_STATUS" "$EXACT_VOLUME_ULL_STATUS" "$REBOOT_REQUIRED"
''')
                self.assertEqual(out, expected)
        out = self.run_ok('RM_HASH=\nexact_volume_support || :\nenabled=1\nMODULE_STATUS=enabled\n'
                          'requested_exact_volume_music=0\nrequested_exact_volume_ull=0\nREBOOT_REQUIRED=0\n'
                          'exact_volume_status\nprintf "%s %s %s" "$EXACT_VOLUME_MUSIC_STATUS" '
                          '"$EXACT_VOLUME_ULL_STATUS" "$REBOOT_REQUIRED"')
        self.assertEqual(out, 'unsupported unsupported 0')

    def apply_mocked(self, args, supported=1):
        self.own_module()
        return self.run_backend(f'''
is_root() {{ return 0; }}
has_magisk() {{ return 0; }}
support_check() {{ EXACT_VOLUME_SUPPORTED={supported}; EXACT_VOLUME_REASON='Unknown audio resource manager configuration'; return 0; }}
validate_payload() {{ return 0; }}
prepare_state() {{ return 0; }}
backup_eq() {{ return 0; }}
mute_for_gain_return() {{ return 0; }}
stop_daemon() {{ return 0; }}
begin_apply_transaction() {{ mkdir -p "$ROLLBACK"; printf '%s\\n' "$OWNER" > "$ROLLBACK/owner"; }}
snapshot_apply_eq() {{ return 0; }}
stage_module() {{ printf 'factory=%s,%s exact=%s,%s\\n' "$8" "$9" "${{10:-}}" "${{11:-}}"; }}
enforce_eq() {{ return 0; }}
start_daemon() {{ return 0; }}
report() {{ return 0; }}
''', dispatcher=True, arguments=args)

    def test_apply_takes_two_more_arguments_and_keeps_them_otherwise(self):
        config = self.state / 'config'
        base = ['apply', '0', '0', 'off', '0', '0', '0', '0', '0', '0', 'recommended', '', '0', '0']
        result = self.apply_mocked(base)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('exact=0,0', result.stdout)
        self.assertNotIn('exact_volume', config.read_text())
        result = self.apply_mocked(base + ['1', '0'])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('exact=1,0', result.stdout)
        self.assertIn('exact_volume_music=1\nexact_volume_ull=0\n', config.read_text())
        # Shorter forms keep the saved choice, as the factory DSP pair does.
        result = self.apply_mocked(base)
        self.assertIn('exact=1,0', result.stdout)
        result = self.apply_mocked(['apply', '0', '0', 'off'])
        self.assertIn('exact=1,0', result.stdout)
        result = self.apply_mocked(base + ['0', '0'])
        self.assertIn('exact=0,0', result.stdout)
        self.assertNotIn('exact_volume', config.read_text())
        for bad in (['2', '0'], ['0', 'x']):
            result = self.apply_mocked(base + bad)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('error=Invalid exact volume option', result.stdout)
        result = self.apply_mocked(base + ['0'])
        self.assertNotEqual(result.returncode, 0)

    def test_apply_refuses_a_switch_on_an_unknown_file_but_not_the_rest(self):
        base = ['apply', '0', '0', 'off', '0', '0', '1', '0', '0', '0', 'recommended', '', '0', '0']
        result = self.apply_mocked(base + ['0', '1'], supported=0)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('error=Exact volume is not available: Unknown audio resource manager configuration', result.stdout)
        result = self.apply_mocked(base + ['0', '0'], supported=0)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_report_names_every_key_the_app_reads(self):
        source = BACKEND.read_text()
        for key in ('exact_volume_supported', 'exact_volume_reason', 'exact_volume_music_state',
                    'exact_volume_music_requested', 'exact_volume_ull_state', 'exact_volume_ull_requested'):
            self.assertIn('kv %s ' % key, source)
        java = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        for key in ('exact_volume_supported', 'exact_volume_reason', 'exact_volume_music_state',
                    'exact_volume_music_requested', 'exact_volume_ull_state', 'exact_volume_ull_requested'):
            self.assertIn('"%s"' % key, java)


if __name__ == '__main__':
    unittest.main()
