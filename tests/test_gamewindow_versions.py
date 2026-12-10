"""Which GameWindow builds each profile accepts. Offline: the real backend functions with
pm and sha256sum stubbed."""
import shlex
import unittest

import test_firmware_backend as existing

OLD_DMG = '20fdc4eff9baa84f6c62081a44b71dc573e0aa8e99dab22ca770a3bbfc260b77'   # 1.5.66, code 186
NEW_DMG = '2d0c2b61ed6edfe9081dade4fb1ef7edbcd32024d02d5c29f269cb46f78b2e22'   # 1.5.110, code 230, DMG 0708
SMINI = 'ef5ad78d306ea392e90ca6c1b8d8f0aee33c0ad90bc0dd8d0b61b8545782da80'
ELITE = '524f1ae2756d67fd9a449a5beb458a7204d8f8d7d29310ee973017c227ad4d4d'
PROFILES = {
    'dmg0708': f"select_firmware_profile {existing.FW['0708']}\n",
    'dmg0303': f"select_firmware_profile {existing.FW['0303']}\n",
    'evo0708': "select_firmware_profile 01.00_20250708_private_user 'Pocket EVO' AR07\n",
    'smini0123': "select_firmware_profile 01.00_20260123_private_user 'Pocket S mini' AR16\n",
}


class GameWindowVersionTests(unittest.TestCase):
    setUp = existing.FirmwareBackendTests.setUp
    run_backend = existing.FirmwareBackendTests.run_backend

    def accepts(self, selection, apk_hash):
        body = ("pm() { echo package:/data/app/gw/base.apk; }\n"
                "file_sha256() { echo " + shlex.quote(apk_hash) + "; }\n"
                + selection + "if gamewindow_compatible; then echo yes; else echo no; fi\n")
        result = self.run_backend(body)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip().splitlines()[-1] == 'yes'

    def test_dmg_family_accepts_both_builds_and_nothing_else(self):
        for name in ('dmg0708', 'dmg0303', 'evo0708'):
            with self.subTest(profile=name):
                self.assertTrue(self.accepts(PROFILES[name], OLD_DMG))
                self.assertTrue(self.accepts(PROFILES[name], NEW_DMG))
                self.assertFalse(self.accepts(PROFILES[name], SMINI))
                self.assertFalse(self.accepts(PROFILES[name], ELITE))
                self.assertFalse(self.accepts(PROFILES[name], '0' * 64))

    def test_other_profiles_keep_their_one_build(self):
        selection = PROFILES['smini0123']
        self.assertTrue(self.accepts(selection, SMINI))
        for other in (OLD_DMG, NEW_DMG, ELITE):
            self.assertFalse(self.accepts(selection, other))


if __name__ == '__main__':
    unittest.main()
