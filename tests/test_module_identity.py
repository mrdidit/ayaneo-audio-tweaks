"""The module's audio files are mounted only on the firmware they were made for."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'app/src/main/assets/payload/module/post-fs-data.sh'


class ModuleIdentityTests(unittest.TestCase):
    def boot(self, identity, props):
        with tempfile.TemporaryDirectory() as d:
            module = Path(d) / 'module'; module.mkdir(); bin_dir = Path(d) / 'bin'; bin_dir.mkdir()
            (module / 'post-fs-data.sh').write_text(SCRIPT.read_text())
            if identity is not None:
                (module / 'identity').write_text(identity)
            getprop = bin_dir / 'getprop'
            getprop.write_text('#!/bin/sh\ncase "$1" in ' + ' '.join(f'{k}) echo "{v}";;' for k, v in props.items()) + ' esac\n')
            getprop.chmod(0o755)
            env = dict(os.environ, PATH=str(bin_dir) + ':' + os.environ['PATH'])
            subprocess.run(['sh', str(module / 'post-fs-data.sh')], env=env, check=True)
            return (module / 'skip_mount').exists()

    def test_skips_mount_only_when_the_firmware_changed(self):
        props = {'ro.build.display.id': '01.00_20260409_private_user', 'ro.product.model': 'Pocket FIT Elite',
                 'ro.product.device.type': ''}
        same = 'build=01.00_20260409_private_user\nmodel=Pocket FIT Elite\ntype=\n'
        self.assertFalse(self.boot(same, props))
        self.assertTrue(self.boot(same.replace('0409', '0501'), props))
        self.assertTrue(self.boot(same, dict(props, **{'ro.product.model': 'Pocket S mini'})))
        # A module staged before this check has no identity file and mounts as before.
        self.assertFalse(self.boot(None, props))

    def test_staging_records_the_identity_and_ships_the_script(self):
        source = (ROOT / 'app/src/main/assets/payload/dmgaudio.sh').read_text()
        stage = source.split('stage_module() {\n', 1)[1].split('\n}', 1)[0]
        self.assertIn('cp "$PAYLOAD/module/post-fs-data.sh" "$STAGING/post-fs-data.sh"', stage)
        self.assertIn("printf 'build=%s\\nmodel=%s\\ntype=%s\\n' \"$(getprop ro.build.display.id)\" "
                      "\"$(getprop ro.product.model)\" \"$(getprop ro.product.device.type)\" > \"$STAGING/identity\"", stage)
        self.assertIn('chmod 755 "$STAGING/service.sh" "$STAGING/post-fs-data.sh"', stage)


if __name__ == '__main__':
    unittest.main()
