"""Offline Pocket DS profile isolation, staging and curve verification checks."""
from pathlib import Path
import hashlib
import shlex
import shutil
import sys
import unittest

import refusals

import test_firmware_backend as existing


ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
sys.path.insert(0, str(ROOT / 'tools'))
CONFIG = PAYLOAD / 'config/ds1226'
VENDOR = ROOT / 'diagnostics/pocket-ds-20261228/vendor'
SMINI = PAYLOAD / 'config/smini0123'
MIXER_FILE = 'audio__sku_kalama__mixer_paths_kalama_qrd_dvt.xml'
POLICY_FILE = 'audio__sku_kalama_qssi__audio_policy_configuration.xml'
FIRMWARE = '01.00_20261226_private_user'
# GameWindow 1.5.15 (code 134), the file read off the device.
GAMEWINDOW = 'cb15f0f2ae1038883024508a40df55f90c035d7d49335b16d9abae72f89b7ffd'
# Ayaneo home app 1.0.125, the file that runs the DS's equaliser, read off the device.
HOME = '36aa05b47045cf8a5907e3a562a9171125163558cb54036519b65a458cc65759'
MIXERS = ('original', 'fixed', 'original_quiet', 'fixed_quiet')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ds_hashes():
    files = {
        'volume': 'audio_policy_volumes.xml',
        'table': 'default_volume_tables.xml',
        'mixer': MIXER_FILE,
        'primary': POLICY_FILE,
        'acdb': 'QRD_DVT_acdb_cal.acdb',
    }
    return {key: digest(VENDOR / name) for key, name in files.items()}


def curve_probe(values):
    return ''.join(f'curve_{index}={value}\n' for index, value in enumerate(values)) + 'probe_ok=1\n'


class DsBackendTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend
    own_module = existing.FirmwareBackendTests.own_module
    report_mocks = existing.FirmwareBackendTests.report_mocks

    def select(self):
        return 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nselect_firmware_profile ' + FIRMWARE + " 'Pocket DS' AR11\n"

    def support_mocks(self, *, overrides=None, model='Pocket DS', device_type='AR11', firmware=FIRMWARE):
        hashes = ds_hashes()
        hashes.update(overrides or {})
        body = existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=hashes, firmware=firmware)
        body = body.replace("printf 'Pocket DMG'", 'printf %s ' + shlex.quote(model))
        return body.replace('printf AR02', 'printf %s ' + shlex.quote(device_type))

    def report_fields(self, probe, config='enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n'):
        self.own_module()
        (self.state / 'config').write_text(config)
        body = self.support_mocks() + self.report_mocks()
        body += '\napp_process() { printf %s ' + shlex.quote(probe) + '; }\nDO_PROBE=1\nreport\n'
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)

    def stock_curve(self):
        # The DMG 0303's curve: the volume policy and the volume table are that firmware's files.
        result = self.run_backend(f'select_firmware_profile {existing.FW["0303"]}\nprintf %s "$VOLUME_EXPECTED"\n')
        curve = result.stdout.split()
        self.assertEqual((len(curve), curve[0], curve[-1]), (16, '-758', '0'))
        return curve

    def test_vendor_files_read_on_the_device_match_the_reused_payloads(self):
        # Byte-identical to files other profiles already carry.
        self.assertEqual(digest(VENDOR / 'audio_policy_volumes.xml'), digest(PAYLOAD / 'config/audio_policy_volumes.original.xml'))
        self.assertEqual(digest(VENDOR / POLICY_FILE), digest(PAYLOAD / 'config/0303/audio_policy_configuration.original.xml'))
        self.assertEqual((CONFIG / 'audio_policy_configuration.pcm8_24.xml').read_bytes(),
                         (PAYLOAD / 'config/0303/audio_policy_configuration.pcm8_24.xml').read_bytes())
        self.assertEqual((VENDOR / 'default_volume_tables.xml').read_bytes(), (PAYLOAD / 'config/0303/default_volume_tables.xml').read_bytes())
        self.assertEqual((CONFIG / 'default_volume_tables.xml').read_bytes(), (VENDOR / 'default_volume_tables.xml').read_bytes())
        self.assertEqual((VENDOR / MIXER_FILE).read_bytes(), (SMINI / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes())
        self.assertEqual((CONFIG / 'mixer_paths_kalama_qrd_dvt.original.xml').read_bytes(), (VENDOR / MIXER_FILE).read_bytes())
        # The resource manager file is the stock one the kalama profiles share.
        script = (PAYLOAD / 'dmgaudio.sh').read_text()
        self.assertIn('RM_ORIGINAL=' + digest(VENDOR / 'audio__sku_kalama__resourcemanager_kalama_qrd.xml') + '\n', script)

    def test_exact_ds_profile_is_supported_and_all_payloads_validate(self):
        result = self.run_backend(self.support_mocks() + '''
support_check || exit 92
validate_payload
printf '%s|%s|%s|%s|%s|%s\\n' "$FIRMWARE_PROFILE" "$DEVICE_PROFILE" "$DEVICE_LABEL" "$FIRMWARE_TESTING" "$VOLUME_BUILTIN" "$GAMEWINDOW_HASH"
media_gain_unity_supported && echo media_gain_supported
''')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines(), [f'ds1226|ds|Pocket DS|1|1|{GAMEWINDOW}', 'media_gain_supported'])

    def test_model_type_build_must_match_as_a_tuple(self):
        identities = [
            ('Pocket DMG', 'AR11', FIRMWARE),
            ('Pocket S mini', 'AR11', FIRMWARE),
            ('Pocket DS', 'AR02', FIRMWARE),
            ('Pocket DS', 'AR16', FIRMWARE),
            ('Pocket DS', '', FIRMWARE),
            ('Pocket S mini', 'AR16', FIRMWARE),
            # The firmware the device had on 2026-12-16: same audio files, not accepted unseen.
            ('Pocket DS', 'AR11', '01.00_20260822_private_user'),
            ('Pocket DS', 'AR11', '01.00_20260123_private_user'),
            ('Pocket DS', 'AR11', '01.00_20260303_private_user'),
            ('Pocket DS', 'AR11', '01.00_20250708_private_user'),
            ('Pocket DS', 'AR11', FIRMWARE + '_modified'),
        ]
        for model, device_type, firmware in identities:
            with self.subTest(model=model, device_type=device_type, firmware=firmware):
                body = self.support_mocks(model=model, device_type=device_type, firmware=firmware)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.IDENTITY)

    def test_gamewindow_is_pinned_per_profile(self):
        # The real check, not the mock: each profile accepts its own inspected APK only.
        script = self.select() + '''
pm() { case "$2" in com.ayaneo.home) [ -z "${TEST_NO_HOME:-}" ] || return 0; printf 'package:/system/app/AYAHome/AYAHome.apk\\n';;
    *) printf 'package:/data/app/gw/base.apk\\n';; esac; }
file_sha256() { case "$1" in */AYAHome.apk) printf '%s' "${TEST_HOME:-''' + HOME + '''}";; *) printf '%s' "$TEST_APK";; esac; }
'''
        copy = ROOT / 'diagnostics/pocket-ds-20261228/ayahome-1.0.125.apk'
        if copy.is_file():
            self.assertEqual(digest(copy), HOME)
        # The home app runs the equaliser here: another file, or none, is refused as well.
        for extra in ('TEST_HOME=' + GAMEWINDOW, 'TEST_HOME=' + 'a' * 64, 'TEST_NO_HOME=1'):
            with self.subTest(home=extra):
                result = self.run_backend(f'TEST_APK={GAMEWINDOW}\n{extra}\n' + script + 'gamewindow_compatible\n')
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        # No other profile asks for a home app.
        result = self.run_backend('for fw in 01.00_20250708_private_user 01.00_20250303_private_user; do '
                                  'select_firmware_profile $fw; [ -z "$AYA_HOME_HASH" ] || exit 9; done\n')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        others = ['20fdc4eff9baa84f6c62081a44b71dc573e0aa8e99dab22ca770a3bbfc260b77',  # DMG 1.5.66
                  '2d0c2b61ed6edfe9081dade4fb1ef7edbcd32024d02d5c29f269cb46f78b2e22',  # DMG 1.5.110
                  '8ed43219929ac65328bc95a0628220154d350b2fef1cec1cd1a22e7c206beb90',  # 1.5.110 from AYASettings 1.1.118
                  'ef5ad78d306ea392e90ca6c1b8d8f0aee33c0ad90bc0dd8d0b61b8545782da80', '']  # S mini 1.5.106
        self.assertEqual(digest(ROOT / 'diagnostics/pocket-ds-20261228/gamewindow-1.5.15.apk') if
                         (ROOT / 'diagnostics/pocket-ds-20261228/gamewindow-1.5.15.apk').is_file() else GAMEWINDOW, GAMEWINDOW)
        for apk, accepted in [(GAMEWINDOW, True)] + [(other, False) for other in others]:
            with self.subTest(apk=apk):
                result = self.run_backend(f'TEST_APK={apk}\n' + script + 'gamewindow_compatible\n')
                self.assertEqual(result.returncode == 0, accepted, result.stdout + result.stderr)
        result = self.run_backend(f'TEST_APK={GAMEWINDOW}\n' + script +
                                  'select_firmware_profile 01.00_20250708_private_user\nCHECKED_APK_PATH=\ngamewindow_compatible\n')
        self.assertNotEqual(result.returncode, 0)

    EQ_MOCKS = '''
gamewindow_compatible() { return 0; }
setting() { [ -r "$STATE/set.$(printf %s "$1" | tr / _)" ] && cat "$STATE/set.$(printf %s "$1" | tr / _)" || printf null; }
put_setting() { printf '%s=%s\\n' "$1" "$2" >> "$STATE/writes"; [ -n "${TEST_WRITE_LOST:-}" ] || printf %s "$2" > "$STATE/set.$(printf %s "$1" | tr / _)"; }
eq_presence() { printf 'called\\n' >> "$STATE/presence"; printf unknown; }
start() { printf %s "$1" > "$STATE/set.ayaneo_share_equalizer_enabled"; }
'''

    def eq_run(self, body):
        result = self.run_backend(self.select() + self.EQ_MOCKS + body)
        writes = (self.state / 'writes').read_text().split() if (self.state / 'writes').exists() else []
        self.assertFalse((self.state / 'presence').exists(), 'the DS has no audio effect to look for')
        return result, writes

    def test_ayaneo_equalizer_choices_use_the_switch_alone(self):
        # Decided 2026-12-28: "Use AYA Settings" leaves it alone, "Disable AYA EQ" sets the switch
        # off and reads it back. No sentinel key exists on the DS and none is ever written.
        for value in ('0', '1'):
            result, writes = self.eq_run(f'start {value}\nenforce_eq aya\n')
            self.assertEqual((result.returncode, writes), (0, []), result.stdout + result.stderr)
            (self.state / 'writes').unlink(missing_ok=True)
        result, writes = self.eq_run('start 0\nenforce_eq off\n')
        self.assertEqual((result.returncode, writes), (0, []))
        result, writes = self.eq_run('start 1\nenforce_eq off\n')
        self.assertEqual((result.returncode, writes), (0, ['ayaneo/share/equalizer_enabled=0']), result.stderr)
        (self.state / 'writes').unlink()
        # A write that does not take is a failure, not a silent success.
        result, writes = self.eq_run('TEST_WRITE_LOST=1\nstart 1\nenforce_eq off\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(writes, ['ayaneo/share/equalizer_enabled=0'])
        # The other devices still write their sentinel and look for the effect.
        result = self.run_backend('select_firmware_profile 01.00_20250708_private_user\n' + self.EQ_MOCKS +
                                  'eq_presence() { printf off; }\nstart 0\nenforce_eq aya\ncat "$STATE/writes"\n')
        self.assertIn('ayaneo/setting/equalizer_enabled=0', result.stdout, result.stderr)

    def test_overview_and_speaker_eq_read_the_switch(self):
        for value, shown in (('0', 'off'), ('1', 'on'), (None, 'unknown')):
            with self.subTest(value=value):
                self.own_module()
                (self.state / 'config').write_text('enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n')
                body = self.support_mocks() + self.report_mocks()
                body += '\neq_presence() { printf on; }\nsetting() { case "$1" in ayaneo/share/equalizer_enabled) printf %s ' + \
                    (value or 'null') + ';; *) printf null;; esac; }\nreport\n'
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f'eq_state={shown}\n', result.stdout)
        guard = (PAYLOAD / 'system_eq.sh').read_text()
        start = guard.index('eq_aya_off() {'); function = guard[start:guard.index('\n}\n', start) + 3]
        for present, share, sentinel, off in (('0', '0', 'null', True), ('0', '1', 'null', False), ('0', 'null', '0', False),
                                              ('1', '0', '0', True), ('1', '0', 'null', False), ('1', '1', '0', False),
                                              ('', '0', '0', True), ('', '0', 'null', False)):
            with self.subTest(present=present, share=share, sentinel=sentinel):
                result = self.run_backend(f'SHARE=sh SENTINEL=se AYA_EQ_PRESENT={present}\n'
                                          f'setting() {{ case "$1" in sh) printf {share};; se) printf {sentinel};; esac; }}\n'
                                          + function + 'eq_aya_off\n')
                self.assertEqual(result.returncode == 0, off, result.stdout + result.stderr)

    def test_other_devices_files_rejected_even_when_owned(self):
        self.own_module()
        overrides = [{'mixer': digest(PAYLOAD / f'config/mixer_paths_kalama_qrd_dvt.{name}.xml')} for name in MIXERS]
        overrides += [{'table': digest(PAYLOAD / 'config/default_volume_tables.xml')},
                      {'table': digest(SMINI / 'default_volume_tables.xml')},
                      {'acdb': existing.profile_hashes('0303')['acdb']},
                      {'acdb': existing.profile_hashes('0708')['acdb']},
                      {'acdb': digest(ROOT / 'EVO/vendor/QRD_DVT_acdb_cal.acdb')}]
        overrides += [{'acdb': digest(folder / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}
                      for folder in [existing.config_dir('0708'), existing.config_dir('0303'), SMINI] for mask in (1, 7, 8, 16, 31)]
        for override in overrides:
            with self.subTest(override=override):
                refusals.assert_refused(self, self.support_mocks(overrides=override) + '\nsupport_check\n',
                                        refusals.TABLE, refusals.CALIBRATION, refusals.MIXER)

    def test_ds_calibration_files_rejected_on_the_dmg_and_the_s_mini(self):
        import test_smini_backend as smini
        self.own_module()
        files = [VENDOR / 'QRD_DVT_acdb_cal.acdb'] + [CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb' for mask in (1, 7, 8, 16, 31)]
        for path in files:
            override = {'acdb': digest(path)}
            for profile in ('0708', '0303'):
                with self.subTest(file=path.name, profile=profile):
                    body = existing.FirmwareBackendTests.support_mocks(self, profile, overrides=override)
                    refusals.assert_refused(self, body + '\nsupport_check\n', refusals.CALIBRATION)
            with self.subTest(file=path.name, profile='smini0123'):
                body = smini.SminiBackendTests.support_mocks(self, overrides=override)
                refusals.assert_refused(self, body + '\nsupport_check\n', refusals.CALIBRATION)

    def test_all_known_ds_patches_require_owned_module(self):
        patches = [{'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} for mask in (1, 7, 8, 16, 31)]
        patches += [{'mixer': digest(CONFIG / f'mixer_paths_kalama_qrd_dvt.{name}.xml')} for name in MIXERS[1:]]
        patches.append({'primary': digest(CONFIG / 'audio_policy_configuration.pcm8_24.xml')})
        # The low latency speaker route variants are the DMG 0708 policy files.
        patches += [{'primary': digest(PAYLOAD / f'config/audio_policy_configuration.{name}.xml')}
                    for name in ('original', 'pcm8_24')]
        for override in patches:
            with self.subTest(override=override):
                body = self.support_mocks(overrides=override) + '\nsupport_check\n'
                refusals.assert_refused(self, body, refusals.UNOWNED)
                module = self.own_module()
                result = self.run_backend(body)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                shutil.rmtree(module)

    def test_every_option_stages_the_ds_files(self):
        for mask in (0, 1, 2, 4, 7, 8, 16, 24, 31):
            for gate, quiet in ((1, 0), (0, 1), (1, 1)):
                with self.subTest(mask=mask, gate=gate, quiet=quiet):
                    module = self.directory / 'module'
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                    bits = ' '.join(str((mask >> bit) & 1) for bit in range(5))
                    result = self.run_backend(self.select() + f'''
validate_payload
begin_apply_transaction
stage_module 1 {gate} 1 {quiet} {bits}
APPLY_PENDING=0
''')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    vendor = module / 'system/vendor/etc'
                    mixer = {(1, 0): 'fixed', (0, 1): 'original_quiet', (1, 1): 'fixed_quiet'}[(gate, quiet)]
                    # No volume overlay: the firmware curve is kept.
                    expected = {
                        'audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml': CONFIG / f'mixer_paths_kalama_qrd_dvt.{mixer}.xml',
                        'audio/sku_kalama_qssi/audio_policy_configuration.xml': CONFIG / 'audio_policy_configuration.pcm8_24.xml',
                    }
                    if mask:
                        expected['acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb'] = CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'
                    self.assertEqual({p.relative_to(vendor).as_posix() for p in vendor.rglob('*') if p.is_file()}, set(expected))
                    for target, source in expected.items():
                        self.assertEqual((vendor / target).read_bytes(), source.read_bytes(), target)

    def test_game_path_stages_the_other_policy_on_each_profile(self):
        # The Pocket DS's policy (the 0303's file) is the 0708's minus the low latency speaker route, line for line.
        stock = (CONFIG / 'audio_policy_configuration.original.xml').read_text().splitlines()
        mmap = (PAYLOAD / 'config/audio_policy_configuration.original.xml').read_text().splitlines()
        changed = [i for i, (a, b) in enumerate(zip(stock, mmap)) if a != b]
        self.assertEqual(len(stock), len(mmap))
        self.assertEqual(len(changed), 12)
        for i in changed:
            self.assertEqual(mmap[i].replace('mmap_no_irq_out,', ''), stock[i])
        self.assertEqual(digest(CONFIG / 'audio_policy_configuration.original.xml'),
                         digest(PAYLOAD / 'config/0303/audio_policy_configuration.original.xml'))
        cases = {
            'ds': (self.select(), {
                (0, 'primary'): None, (1, 'primary'): CONFIG / 'audio_policy_configuration.pcm8_24.xml',
                (0, 'ull'): PAYLOAD / 'config/audio_policy_configuration.original.xml',
                (1, 'ull'): PAYLOAD / 'config/audio_policy_configuration.pcm8_24.xml'}),
            '0708': (existing.FirmwareBackendTests.select(self, '0708'), {
                (0, 'ull'): None, (1, 'ull'): PAYLOAD / 'config/audio_policy_configuration.pcm8_24.xml',
                (0, 'primary'): PAYLOAD / 'config/0303/audio_policy_configuration.original.xml',
                (1, 'primary'): PAYLOAD / 'config/0303/audio_policy_configuration.pcm8_24.xml'}),
        }
        for profile, (select, sources) in cases.items():
            for (precision, path), source in sources.items():
                with self.subTest(profile=profile, precision=precision, path=path):
                    module = self.directory / 'module'
                    shutil.rmtree(module, ignore_errors=True)
                    shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
                    result = self.run_backend(select + f"""
validate_payload
begin_apply_transaction
stage_module 0 0 {precision} 0 0 0 0 0 0 0 0 {path}
APPLY_PENDING=0
""")
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    target = module / 'system/vendor/etc/audio/sku_kalama_qssi/audio_policy_configuration.xml'
                    if source is None:
                        self.assertFalse(target.exists())
                    else:
                        self.assertEqual(target.read_bytes(), source.read_bytes())
        # A fresh transaction: the loop above left one open, which alone would refuse the next.
        shutil.rmtree(self.base / 'apply-rollback', ignore_errors=True)
        shutil.rmtree(self.directory / 'module', ignore_errors=True)
        result = self.run_backend(self.select() + 'validate_payload\nbegin_apply_transaction\nstage_module 0 0 0 0 0 0 0 0 0 0 0 fast\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('error=Invalid primary output options', result.stdout)

    def test_game_path_status_and_config(self):
        self.own_module()
        ull = digest(PAYLOAD / 'config/audio_policy_configuration.original.xml')
        base = 'enabled=1\nvolume=0\ngate=0\nprecision=0\neq=aya\n'
        def fields(config, primary=None, profile=None):
            (self.state / 'config').write_text(config)
            overrides = {'primary': primary} if primary else None
            mocks = (existing.FirmwareBackendTests.support_mocks(self, '0708', overrides=overrides) if profile == '0708'
                     else self.support_mocks(overrides=overrides))
            result = self.run_backend(mocks + self.report_mocks() + "\napp_process() { printf %s 'probe_ok=1'; }\nreport\n")
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            return dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
        keys = ('game_path_factory', 'game_path_requested', 'game_path_state')
        f = fields(base)
        self.assertEqual(tuple(f[k] for k in keys), ('primary', 'primary', 'original'))
        self.assertEqual(f['game_path_mounted'], 'primary')
        f = fields(base + 'game_path=ull\n')
        self.assertEqual((f['game_path_requested'], f['game_path_state'], f['precision_state'], f['reboot_required']),
                         ('ull', 'pending', 'original', '1'))
        f = fields(base + 'game_path=ull\n', primary=ull)
        self.assertEqual((f['supported'], f['game_path_state'], f['game_path_mounted'], f['precision_state']),
                         ('1', 'configured', 'ull', 'original'))
        # Mounted but no longer asked for: back to stock after a restart.
        f = fields(base, primary=ull)
        self.assertEqual((f['game_path_state'], f['reboot_required']), ('pending', '1'))
        f = fields(base.replace('precision=0', 'precision=1') + 'game_path=ull\n',
                   primary=digest(PAYLOAD / 'config/audio_policy_configuration.pcm8_24.xml'))
        self.assertEqual((f['game_path_state'], f['precision_state']), ('configured', 'configured'))
        # The DMG 0708 ships the ULL route; the Primary choice is the 0303 policy.
        f = fields(base, profile='0708')
        self.assertEqual(tuple(f[k] for k in keys), ('ull', 'ull', 'original'))
        f = fields(base + 'game_path=primary\n', profile='0708')
        self.assertEqual((f['game_path_state'], f['reboot_required']), ('pending', '1'))
        f = fields(base + 'game_path=primary\n', profile='0708',
                   primary=digest(PAYLOAD / 'config/0303/audio_policy_configuration.original.xml'))
        self.assertEqual((f['supported'], f['game_path_state'], f['game_path_mounted']), ('1', 'configured', 'primary'))
        # The key is written only away from the firmware's path, so other configs stay byte for byte the same.
        for path, expected in (('', None), ('primary', None), ('ull', 'game_path=ull')):
            result = self.run_backend(self.select() + f'prepare_state\nwrite_config 0 0 aya 1 0 0 0 0 0 0 recommended "" 0 0 0 0 {path}\n')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            lines = [l for l in (self.state / 'config').read_text().splitlines() if l.startswith('game_path')]
            self.assertEqual(lines, [expected] if expected else [])
        result = self.run_backend(self.select() + 'prepare_state\nwrite_config 0 0 aya 1 0 0 0 0 0 0 recommended "" 0 0 0 0 1\n')
        self.assertNotEqual(result.returncode, 0)
        # Refused before anything is written: the last valid choice stays.
        self.assertEqual([l for l in (self.state / 'config').read_text().splitlines() if l.startswith('game_path')], ['game_path=ull'])

    def test_boot_worker_profile_hashes_need_no_config_assets(self):
        self.own_module()
        for mask in (0, 1, 2, 3, 4, 5, 6, 7, 8, 16, 31):
            overrides = {'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')} if mask else {}
            with self.subTest(mask=mask):
                result = self.run_backend(self.support_mocks(overrides=overrides) + '''
PAYLOAD_KEEP=$PAYLOAD
support_check || exit 93
printf '%s|%s\\n' "$FIRMWARE_PROFILE" "$(expander_hash_mask "$ACDB_HASH")"
''')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(result.stdout.strip(), f'ds1226|{mask}')
        for mask in range(1, 8):
            with self.subTest(embedded=mask):
                result = self.run_backend(self.support_mocks(overrides={'acdb': digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb')}) + '''
PAYLOAD=/nonexistent-module-backend
support_check || exit 93
printf '%s\\n' "$(expander_hash_mask "$ACDB_HASH")"
''')
                self.assertEqual(result.stdout.strip(), str(mask), result.stdout + result.stderr)

    def test_profile_transitions_reset_mixer_gamewindow_and_paths(self):
        fields = ['FIRMWARE_PROFILE', 'DEVICE_PROFILE', 'DEVICE_LABEL', 'FIRMWARE_TESTING',
                  'PROFILE_SUFFIX', 'VOLUME_PROFILE_SUFFIX', 'MIXER_PROFILE_SUFFIX', 'VOLUME_BUILTIN_PROFILE',
                  'VOLUME_FIXED', 'VOLUME_EXPECTED', 'TABLE_ORIGINAL', 'PRIMARY_ORIGINAL', 'PRIMARY_PCM24',
                  'MIXER_ORIGINAL', 'MIXER_FIXED', 'MIXER_ORIGINAL_QUIET', 'MIXER_FIXED_QUIET', 'GAMEWINDOW_HASH', 'GAMEWINDOW_HASH_ALT', 'GAMEWINDOW_HASH_ALT2',
                  'ACDB_ORIGINAL', 'ACDB_EXPANDER_OFF'] + [f'ACDB_MASK_{mask}' for mask in range(1, 8)]
        capture = '\n'.join(f'printf "%s=%s\\n" {name} "${name}"' for name in fields) + '\n'
        evo = "select_firmware_profile 01.00_20250708_private_user 'Pocket EVO' AR07\n"
        for selection in [f'select_firmware_profile {existing.FW["0708"]}\n', f'select_firmware_profile {existing.FW["0303"]}\n',
                          evo, 'select_firmware_profile 01.00_unknown || :\n']:
            with self.subTest(selection=selection):
                baseline = self.run_backend(selection + capture)
                after = self.run_backend(self.select() + selection + capture)
                self.assertEqual(baseline.returncode, 0, baseline.stderr)
                self.assertEqual(after.stdout, baseline.stdout)
        own = self.run_backend(self.select() + capture)
        self.assertEqual(self.run_backend(evo + self.select() + capture).stdout, own.stdout)
        self.assertIn('MIXER_PROFILE_SUFFIX=/ds1226', own.stdout)
        self.assertIn('PROFILE_SUFFIX=/ds1226', own.stdout)
        self.assertIn('VOLUME_EXPECTED=' + ' '.join(self.stock_curve()), own.stdout)
        self.assertIn('MIXER_ORIGINAL=' + digest(VENDOR / MIXER_FILE), own.stdout)
        self.assertIn('GAMEWINDOW_HASH=' + GAMEWINDOW, own.stdout)
        self.assertIn('ACDB_ORIGINAL=' + digest(VENDOR / 'QRD_DVT_acdb_cal.acdb'), own.stdout)
        for mask in range(1, 8):
            self.assertIn(f'ACDB_MASK_{mask}=' + digest(CONFIG / f'QRD_DVT_acdb_cal.expander_{mask}.acdb'), own.stdout)
        # Coming from the S mini, and going to it, leaves nothing of the other behind.
        smini = "select_firmware_profile 01.00_20260123_private_user 'Pocket S mini' AR16\n"
        self.assertEqual(self.run_backend(smini + self.select() + capture).stdout, own.stdout)
        self.assertEqual(self.run_backend(self.select() + smini + capture).stdout, self.run_backend(smini + capture).stdout)
        dmg = self.run_backend(f'select_firmware_profile {existing.FW["0708"]}\n' + capture).stdout
        self.assertIn('MIXER_PROFILE_SUFFIX=\n', dmg)
        self.assertIn('MIXER_ORIGINAL=' + digest(PAYLOAD / 'config/mixer_paths_kalama_qrd_dvt.original.xml'), dmg)

    def test_firmware_curve_is_kept_and_verified(self):
        curve = self.stock_curve()
        fields = self.report_fields(curve_probe(curve))
        self.assertEqual(fields['supported'], '1', fields.get('support_reason'))
        self.assertEqual((fields['device_profile'], fields['device_label'], fields['firmware_profile']), ('ds', 'Pocket DS', 'ds1226'))
        self.assertEqual(fields['volume_builtin'], '1')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['volume_expected_curve'], ' '.join(curve))
        self.assertEqual(fields['media_gain_unity_supported'], '1')
        self.assertEqual(fields['game_path_factory'], 'primary')
        changed = curve.copy(); changed[11] = '-4.7'
        self.assertEqual(self.report_fields(curve_probe(changed))['volume_state'], 'firmware_fixed')

    def test_recommended_volume_switch_requests_no_overlay(self):
        fields = self.report_fields(curve_probe(self.stock_curve()), 'enabled=1\nvolume=1\ngate=0\nprecision=0\neq=aya\n')
        self.assertEqual(fields['volume_state'], 'firmware_fixed_verified')
        self.assertEqual(fields['reboot_required'], '0')

    def test_features_measured_per_device_are_not_offered(self):
        script = (PAYLOAD / 'dmgaudio.sh').read_text()
        # Themed volume bar: offered since the keys were watched on 2026-12-28, this firmware only.
        gate = script.split("fail 'The themed volume bar is only offered on a supported device'", 1)[1].split('esac', 1)[0]
        self.assertEqual(gate.count('ds'), 2)
        self.assertIn('|ds:ds1226) ;;', gate)
        # Spectrum bars: measured with music on 2026-12-28, this firmware only.
        self.assertEqual(script.split('    spectrum-tap)', 1)[1].split(';;\n    verify)', 1)[0].count('ds:ds1226'), 2)
        # Headphone EQ over USB: Pocket DMG 0708 only.
        result = self.run_backend(self.select() + 'usb_eq_supported && echo yes || echo no\n')
        self.assertEqual(result.stdout.strip(), 'no')

    def test_volume_bar_steps_aside_for_the_per_screen_volume(self):
        java = ROOT / 'app/src/main/java/dev/dmgaudio/fix'
        rules = (java / 'VolumeBar.java').read_text()
        self.assertIn('static boolean twoScreens(String deviceProfile) {\n        return "ds".equals(deviceProfile);', rules)
        self.assertIn('static final String SCREEN_VOLUME_SETTING = "ayaneo/share/dual_screen_volume_control";', rules)
        # Only a plain 0 gives the keys to the bar: the home app reads a missing value as on.
        self.assertIn('static boolean screenVolumeOn(String setting) {\n        return !"0".equals(setting);', rules)
        service = (java / 'VolumeBarService.java').read_text()
        key = service.split('protected boolean onKeyEvent(KeyEvent event) {', 1)[1].split('\n    }\n', 1)[0]
        # Before any step or bar, and only on the two-screen device.
        self.assertLess(key.index('if (twoScreens && screenVolumeOn()) return aside(key);'), key.index('VolumeBar.action('))
        aside = service.split('private boolean aside(int key) {', 1)[1].split('\n    }\n', 1)[0]
        self.assertEqual(aside.count('return'), 2)
        self.assertNotIn('return true', aside)
        self.assertNotIn('adjustStreamVolume', aside); self.assertNotIn('showBar', aside)
        # The setting is read, never written, and nothing is drawn on the other screen.
        self.assertNotIn('Settings.System.put', service)
        self.assertNotIn('createDisplayContext', service)
        activity = (java / 'MainActivity.java').read_text()
        self.assertIn('boolean twoScreens = device && VolumeBar.twoScreens(status.get("device_profile"));', activity)


if __name__ == '__main__':
    unittest.main()
