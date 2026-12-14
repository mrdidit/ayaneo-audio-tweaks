"""A device refusal must be for the right reason, not any failure."""
SUPPORT = '\nsupport_check\n'
REASONED = ('\nsupport_check; refusal_code=$?; printf \'support_reason=%s\\n\' "$SUPPORT_REASON"; '
            'printf \'support_profile=%s:%s\\n\' "$DEVICE_PROFILE" "$FIRMWARE_PROFILE"; exit "$refusal_code"\n')

# The device or firmware itself is not a known one. A later file check then replaces the reason
# text, so this is read from the profile that was selected: none.
IDENTITY = 'no profile'
MUSIC_VOLUME = 'Unknown music volume policy'
GAMEWINDOW = 'Unknown AYA GameWindow version'
TABLE = 'Unknown default volume table'
VOLUME = 'Unknown or modified app volume policy'
MIXER = 'Unknown speaker mixer configuration'
PRIMARY = 'Unknown primary audio output policy'
CALIBRATION = 'Unknown speaker calibration database'
UNOWNED = 'Patched files are mounted without this app-owned module'


def assert_refused(test, body, *reasons, message=None):
    """Runs a body ending in support_check and checks that it refuses with one of `reasons`."""
    test.assertTrue(body.endswith(SUPPORT), 'the body must end with support_check')
    result = test.run_backend(body[:-len(SUPPORT)] + REASONED)
    test.assertNotEqual(result.returncode, 0, message or result.stdout + result.stderr)
    lines = [line for line in result.stdout.splitlines() if line.startswith('support_reason=')]
    test.assertEqual(len(lines), 1, result.stdout + result.stderr)
    reason = lines[0].split('=', 1)[1]
    profile = [line for line in result.stdout.splitlines() if line.startswith('support_profile=')][0].split('=', 1)[1]
    if IDENTITY in reasons:
        test.assertEqual(reasons, (IDENTITY,))
        test.assertEqual(profile, 'unknown:unknown', 'refused, but not as an unknown device or firmware')
        return result
    test.assertNotIn('unknown', profile, 'refused as an unknown device, not for the file under test')
    test.assertTrue(any(reason.startswith(expected) for expected in reasons),
                    f'refused for another reason: {reason!r}, expected one of {reasons}')
    return result
