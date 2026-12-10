"""Release check: run the whole test suite and fail when any test fails or is skipped.

Several tests skip when a tool or a build is missing (a JDK, the API 35 SDK, the NDK, a built
APK, evidence files). A skipped test checked nothing, so a release needs "N passed, 0 skipped".
Build the APK first: python3 tools/build_apk.py
"""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def main():
    sys.path.insert(0, str(ROOT / 'tests'))
    suite = unittest.defaultTestLoader.discover(str(ROOT / 'tests'), pattern='test_*.py', top_level_dir=str(ROOT / 'tests'))
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    passed = result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped)
    print(f'{passed} passed, {len(result.skipped)} skipped, {len(result.failures)} failed, {len(result.errors)} errors')
    for test, reason in result.skipped:
        print(f'SKIPPED {test.id()}: {reason}')
    if result.failures or result.errors or result.skipped or not result.testsRun:
        raise SystemExit('Release check failed: every test must run and pass.')


if __name__ == '__main__':
    main()
