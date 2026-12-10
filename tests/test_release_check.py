"""The release check refuses skipped tests."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ReleaseCheckTests(unittest.TestCase):
    def test_skips_fail_the_release_check(self):
        source = (ROOT / 'tools/run_release_tests.py').read_text()
        self.assertIn('if result.failures or result.errors or result.skipped or not result.testsRun:', source)
        self.assertIn("passed, {len(result.skipped)} skipped", source)


if __name__ == '__main__':
    unittest.main()
