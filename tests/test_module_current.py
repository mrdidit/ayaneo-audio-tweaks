"""After an app update the applied module still runs the old backend: the report says so.
Offline: the real backend function on temporary folders."""
from pathlib import Path
import shlex
import shutil
import unittest

import test_payloads as existing
import test_expander_backend

ROOT = Path(__file__).resolve().parents[1]
PAYLOAD = ROOT / 'app/src/main/assets/payload'
FILES = {'backend/dmgaudio.sh': 'dmgaudio.sh', 'backend/factory_dsp_profiles.sh': 'factory_dsp_profiles.sh',
         'post-fs-data.sh': 'module/post-fs-data.sh', 'service.sh': 'module/service.sh'}


class ModuleCurrentTests(unittest.TestCase):
    setUp = existing.BackendRecoveryTests.setUp
    own_module = test_expander_backend.ExpanderBackendTests.own_module

    def check(self, enabled=1):
        self.state.mkdir(parents=True, exist_ok=True)
        (self.state / 'config').write_text(f'enabled={enabled}\n')
        body = 'PAYLOAD=' + shlex.quote(str(PAYLOAD)) + '\nmodule_current_state\n'
        return test_expander_backend.ExpanderBackendTests.run_backend(self, body)

    def install(self):
        module = self.own_module()
        for installed, shipped in FILES.items():
            target = module / installed
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(PAYLOAD / shipped, target)
        return module

    def test_same_files_are_current_and_a_changed_one_is_not(self):
        module = self.install()
        result = self.check()
        self.assertEqual(result.stdout.strip(), 'module_current=1', result.stderr)
        for installed in FILES:
            with self.subTest(file=installed):
                module = self.install()
                (module / installed).write_text('older build\n')
                self.assertEqual(self.check().stdout.strip(), 'module_current=0')

    def test_nothing_is_said_unless_the_tweaks_are_applied(self):
        module = self.install()
        (module / 'backend/dmgaudio.sh').write_text('older build\n')
        self.assertEqual(self.check(enabled=0).stdout.strip(), '')
        (module / 'disable').write_text('')
        self.assertEqual(self.check().stdout.strip(), '')
        shutil.rmtree(module)
        self.assertEqual(self.check().stdout.strip(), '')

    def test_info_screen_says_when_the_module_is_the_one_this_version_would_write(self):
        # The module's own version label (module.prop, shown by Magisk) is not among the compared
        # files: a build that changes none of the module's scripts leaves the module, and with it
        # that label, as it is. The Info screen then says the module is the same as this version.
        self.assertNotIn('module.prop', ' '.join(FILES))
        backend = (PAYLOAD / 'dmgaudio.sh').read_text().split('module_current_state() {', 1)[1].split('\n}\n', 1)[0]
        self.assertNotIn('module.prop', backend)
        java = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('fact("Audio module", readable(status.get("module"))\n'
                      '                + ("1".equals(status.get("module_current")) ? " \\u00b7 same as this version" : ""), Ui.TEXT);', java)
        # Said only for the report "1": not when the module is older (the app then offers "Apply and
        # restart") and not when nothing is applied (no report at all, see the test above).
        self.assertEqual(java.count('same as this version'), 1)


if __name__ == '__main__':
    unittest.main()
