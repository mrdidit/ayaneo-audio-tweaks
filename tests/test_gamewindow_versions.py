"""Which GameWindow builds each profile accepts. Offline: the real backend functions with
pm and sha256sum stubbed."""
import shlex
import unittest

import test_firmware_backend as existing

OLD_DMG = '20fdc4eff9baa84f6c62081a44b71dc573e0aa8e99dab22ca770a3bbfc260b77'   # 1.5.66, code 186
NEW_DMG = '2d0c2b61ed6edfe9081dade4fb1ef7edbcd32024d02d5c29f269cb46f78b2e22'   # 1.5.110, code 230, DMG 0708
SMINI = 'ef5ad78d306ea392e90ca6c1b8d8f0aee33c0ad90bc0dd8d0b61b8545782da80'
ELITE = '524f1ae2756d67fd9a449a5beb458a7204d8f8d7d29310ee973017c227ad4d4d'
S2PRO = 'cdaf4bde736c014b490309c32d64e50da7a7caf18633708cbaa16a166e1b2c07'
DS = 'cb15f0f2ae1038883024508a40df55f90c035d7d49335b16d9abae72f89b7ffd'   # 1.5.15, code 134, the Pocket DS's file
NEW_ACE = '8ed43219929ac65328bc95a0628220154d350b2fef1cec1cd1a22e7c206beb90'   # 1.5.110, code 230, the ACE's own file
PROFILES = {
    'dmg0708': f"select_firmware_profile {existing.FW['0708']}\n",
    'dmg0303': f"select_firmware_profile {existing.FW['0303']}\n",
    'evo0708': "select_firmware_profile 01.00_20250708_private_user 'Pocket EVO' AR07\n",
    'smini0123': "select_firmware_profile 01.00_20260123_private_user 'Pocket S mini' AR16\n",
    'ace0728': "select_firmware_profile 01.00_20250728_private_user 'Pocket ACE' AR06\n",
    'fitelite0409': "select_firmware_profile 01.00_20260409_private_user 'Pocket FIT Elite' ''\n",
    's2pro1126': "select_firmware_profile 01.00_20251126_private_user 'Pocket S2 Pro' ''\n",
    'ds1226': "select_firmware_profile 01.00_20261226_private_user 'Pocket DS' AR11\n",
}
EVERY = (OLD_DMG, NEW_DMG, SMINI, ELITE, S2PRO, DS, NEW_ACE, '0' * 64, NEW_ACE[:-1] + '1')
# What each profile accepts. NEW_ACE is the file AYASettings 1.1.118 installs over an older
# GameWindow (2026-12-20): read on the ACE, DMG 0303, EVO, S mini and S2 Pro; the DMG 0708 takes
# it for a unit still on 1.5.66. The FIT Elite keeps its own build alone.
ACCEPTED = {
    'dmg0708': {OLD_DMG, NEW_DMG, NEW_ACE},
    'dmg0303': {OLD_DMG, NEW_DMG, NEW_ACE},
    'evo0708': {OLD_DMG, NEW_DMG, NEW_ACE},
    'smini0123': {SMINI, NEW_ACE},
    'ace0728': {OLD_DMG, NEW_ACE},
    'fitelite0409': {ELITE},
    's2pro1126': {S2PRO, NEW_ACE},
    # Its own 1.5.15 alone: the newer file was not read on this device.
    'ds1226': {DS},
}


class GameWindowVersionTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend

    def accepts(self, selection, apk_hash):
        # The Pocket DS also pins the Ayaneo home app, which runs its equaliser; here it is the
        # inspected file, so only the GameWindow file decides (the pin itself: test_ds_backend).
        body = ("pm() { case $2 in com.ayaneo.home) echo package:/system/app/AYAHome/AYAHome.apk;; "
                "*) echo package:/data/app/gw/base.apk;; esac; }\n"
                "file_sha256() { case $1 in */AYAHome.apk) "
                "echo 36aa05b47045cf8a5907e3a562a9171125163558cb54036519b65a458cc65759;; *) echo "
                + shlex.quote(apk_hash) + ";; esac; }\n"
                + selection + "if gamewindow_compatible; then echo yes; else echo no; fi\n")
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip().splitlines()[-1] == 'yes'

    def test_each_profile_accepts_its_own_builds_and_nothing_else(self):
        self.assertEqual(set(ACCEPTED), set(PROFILES))
        for name, selection in PROFILES.items():
            for apk_hash in EVERY:
                with self.subTest(profile=name, apk=apk_hash[:8]):
                    self.assertEqual(self.accepts(selection, apk_hash), apk_hash in ACCEPTED[name])

    def test_dmg_family_accepts_both_builds_and_nothing_else(self):
        # The 2026-12-10 rule, kept: both older builds, and no other device's own build.
        for name in ('dmg0708', 'dmg0303', 'evo0708'):
            with self.subTest(profile=name):
                self.assertTrue(self.accepts(PROFILES[name], OLD_DMG))
                self.assertTrue(self.accepts(PROFILES[name], NEW_DMG))
                self.assertFalse(self.accepts(PROFILES[name], SMINI))
                self.assertFalse(self.accepts(PROFILES[name], ELITE))
                self.assertFalse(self.accepts(PROFILES[name], '0' * 64))

    def test_a_profile_chosen_after_another_does_not_keep_its_builds(self):
        # The third accepted build is reset on every selection, like the other two.
        after_dmg = PROFILES['dmg0303'] + PROFILES['fitelite0409']
        self.assertFalse(self.accepts(after_dmg, NEW_ACE))
        self.assertFalse(self.accepts(after_dmg, NEW_DMG))
        self.assertTrue(self.accepts(after_dmg, ELITE))
        unknown = PROFILES['evo0708'] + "select_firmware_profile 01.00_20990101_private_user 'Pocket DMG' AR02\n"
        self.assertFalse(self.accepts(unknown, NEW_ACE))

    def test_the_new_file_is_named_once_in_the_script(self):
        import pathlib
        backend = (pathlib.Path(__file__).resolve().parents[1] / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        self.assertEqual(backend.count(NEW_ACE), 1)
        self.assertIn('GAMEWINDOW_HASH_1118=' + NEW_ACE, backend)
        self.assertEqual(backend.count('$GAMEWINDOW_HASH_1118'), 6)
        elite = backend.split('FIRMWARE_PROFILE=fitelite0409', 1)[1].split(';;', 1)[0]
        self.assertNotIn('GAMEWINDOW_HASH_1118', elite)
        self.assertIn('GAMEWINDOW_HASH_ALT=\n', elite)


if __name__ == '__main__':
    unittest.main()
