# Ayaneo Audio Tweaks

A root Android app for the built-in speakers of the AYANEO Pocket DMG and Pocket EVO. It adds a live ten-band speaker equaliser, removes several factory sound-processing behaviours, fixes the volume steps and the Ayaneo Equalizer start-up bug, and includes tools for checking which audio path a game or player is using.

The project is unofficial and is not affiliated with AYANEO. Formerly released as "DMG Audio Fix"; the package name (`dev.dmgaudio.fix`) and the Magisk module (`dmg_audio_fix`) are unchanged, so newer releases install over older ones and keep saved selections.

Current version: 0.6.2.

## Contents

- [Screenshots](#screenshots)
- [Supported devices](#supported-devices)
- [Requirements](#requirements)
- [Features](#features)
  - [Speaker EQ](#speaker-eq)
  - [Tweaks](#tweaks)
  - [Diagnostics](#diagnostics)
  - [Interface and settings](#interface-and-settings)
- [How it works](#how-it-works)
- [Installation and use](#installation-and-use)
- [Restore and removal](#restore-and-removal)
- [Permissions and privacy](#permissions-and-privacy)
- [Building from source](#building-from-source)
- [Verification status](#verification-status)
- [Development plan](#development-plan)

## Screenshots

Taken from version 0.6.0 in an emulator at the Pocket DMG's screen size, with sample data. The first nine use the Dot Matrix theme.

| Overview | Equalizer | Faders |
| --- | --- | --- |
| ![Overview page](screenshots/overview.png) | ![Equalizer page](screenshots/equalizer.png) | ![Equalizer faders](screenshots/equalizer-faders.png) |

| Full-screen editor | Tweaks | Factory DSP |
| --- | --- | --- |
| ![Full-screen EQ editor](screenshots/equalizer-fullscreen.png) | ![Tweaks page](screenshots/tweaks.png) | ![Factory DSP switches](screenshots/tweaks-factory-dsp.png) |

| Volume curve editor | Diagnostics | Settings |
| --- | --- | --- |
| ![Custom volume curve editor](screenshots/volume-curve-editor.png) | ![Diagnostics page](screenshots/diagnostics.png) | ![Settings page](screenshots/settings.png) |

| Theme chooser | Captain theme |
| --- | --- |
| ![Theme chooser](screenshots/themes.png) | ![Equalizer page in the Captain theme](screenshots/equalizer-captain-theme.png) |

## Supported devices

Changes are applied only on an exact match of model, device type, firmware build and configuration file hashes. Anything else is refused.

| Device | Type | Firmware build | Tweaks | Speaker EQ |
| --- | --- | --- | --- | --- |
| Pocket DMG | AR02 | `01.00_20250708_private_user` (0708) | Yes | Yes |
| Pocket DMG | AR02 | `01.00_20260303_private_user` (0303) | Yes | Yes |
| Pocket EVO | AR07 | `01.00_20250708_private_user` (0708) | Yes | Yes |

All profiles require the GameWindow system app in version 1.5.66 (code 186). On other firmware and on other devices the app can still export a compatibility report (see [Diagnostics](#diagnostics)).

## Requirements

- Root through Magisk.
- One of the supported device and firmware combinations above.
- Android 8.0 or later (the app targets API 33).

## Features

### Speaker EQ

A live equaliser for the built-in speakers, on the Pocket DMG (0708 and 0303) and Pocket EVO 0708. It works on the device's own DSP filter stage, so it applies to every app that plays through the speakers. Experimental.

- **Ten bands:** 31.5, 63, 125, 250 and 500 Hz, then 1, 2, 4, 8 and 16 kHz, each from −6 to +6 dB in 0.5 dB steps. A change is applied when the fader is released.
- **On/off switch** for a direct comparison, and **Reset flat**.
- **Response curve** drawn above the faders from the same filter shapes that are written to the DSP (low shelf, eight peaks, high shelf). A dashed line shows the net level when the preamp lowers it.
- **A curve per speaker path.** Android routes speaker sound over three paths: Primary (most games and system sounds), ULL (ultra-low latency / MMAP) and Media (music and video players). "All paths" gives all three the same curve; Primary, ULL or Media edits one path and leaves the others alone.
- **Preamp**, per path. Auto lowers the overall level by the sum of the boosts so that boosts cannot clip. Manual sets a fixed level from −24 to 0 dB.
- **Built-in presets:** Flat, Bass, Warm, Vocal, Bright, V-shape and Smooth. They shape the sound by cutting only.
- **Custom presets:** up to 24, saved under a name, with rename and delete.
- **Full-screen editor** with longer faders, the curve, the path chooser, presets and Save.
- **Restore after restart.** A restart resets the DSP to its factory sound; the EQ is switched back on a few seconds after start-up when it was left on. This can be switched off.
- **Background worker.** While the EQ is on, a root worker looks for new playback every three seconds and applies the curve to it. Switching the EQ off restores the factory filter state.
- **Recovery.** Every write is read back and journaled. An interrupted change stops further writes and is undone with **Restore filters**.
- **Sample music.** A short looping tune, generated by the app in the style of 1990s sound-card music, for hearing the EQ without starting a game or a player. It plays on the path being edited, and the app shows the path the device actually gave it.
- **Floating route tile.** A small movable overlay that stays over games and players and shows the speaker path in use, the kind of audio, the stream's format and sample rate, and whether the EQ supports that route. It updates about every three seconds.

Accepted routes are stereo speaker routes with a 44.1 or 48 kHz source, as PCM (16, 24 or 32-bit) or a music codec decoded by the DSP (MP3, AAC, FLAC, ALAC, APE, WMA, Vorbis). Headphones, Bluetooth, other sample rates and unknown routes are left untouched.

### Tweaks

Tweaks are saved into a Magisk module owned by the app and are loaded at start-up. Each takes effect after **Apply selections** and a restart, and is undone the same way. All are off by default.

**Software expander, per speaker path.** The factory tuning uses a downward expander, which lowers quiet sound further and changes how low volume steps and quiet passages sound. Three independent switches set its slope to zero:

- Primary low latency (native Android games, RetroArch)
- Ultra-low latency / MMAP (for example GameNative)
- Media / deep buffer / offload (music and video players)

Limiters, compressors, crossover filters and hardware protection are not changed.

**Factory DSP (experimental).**

- **Disable ULL bass cut:** removes the factory bass shelf on both speakers for ultra-low-latency audio.
- **Remove Media volume reduction:** sets the factory level reductions of the Media path to 0 dB. On the Pocket EVO these are three gain blocks (−10, −4 and −3 dB). On the Pocket DMG they are a −4 dB gain block and a −6 dB pregain, which together play music about 10 dB below games.

**Volume curve.**

- **Fixed volume curve:** evens out the steps of the speaker volume. On the Pocket DMG 0708 the jump between steps 2 and 3 drops from 15 dB to about 6.6 dB; the number of steps and the maximum level stay the same. The Pocket EVO gets an even 4 dB per step. Firmware 0303 already includes the recommended curve.
- **Custom volume curve:** an editor with one slider per volume step and a preview. Up to 24 curves can be saved under names.

**Output.**

- **24-bit output:** switches the primary output to 24-bit samples. Volume levels and amplifier gains stay the same.
- **Disable speaker idle detector:** switches off Idle Detect on the five speaker mixer routes. The amplifier's own noise gate is not changed.

**Ayaneo Equalizer.** The stock Ayaneo Equalizer can come up in the wrong state after a restart. Two modes address this:

- **Use AYA Settings:** repairs the start-up lookup and leaves the AYA switch in control.
- **Disable AYA EQ:** turns it off, which the Speaker EQ of this app requires.

Both act immediately on Apply and are checked once per start-up. **Check EQ periodically** repeats the check every 15 seconds.

**Recovery.** Restore original settings disables the app's module and restores the saved Ayaneo Equalizer settings.

### Diagnostics

- **Check route:** names the speaker path in use right now (Primary, ULL1, ULL2 or Media), its source rate and format, and whether the EQ supports it, with the reason when it does not.
- **Verify tweaks:** confirms during playback that the 24-bit output, the idle detector setting and the volume curve are in effect.
- **Overview tiles:** one tile per tweak showing whether it is saved, loaded, or waiting for a restart.
- **System summary** of device, firmware, module state and the result of the last EQ restore after a restart.
- **Session log** with Show, Copy and Save.
- **Compatibility report:** a ZIP export for reviewing unsupported firmware or reporting a problem. It contains firmware properties, the mounted audio configuration and calibration files, the GameWindow APK and version data, the vendor audio libraries the EQ depends on, audio service snapshots, the app's own state and saved presets, and the session log. It contains no recorded audio, serial number, Android ID or account data, and nothing is uploaded.

### Interface and settings

- **Five pages:** Overview, Equalizer, Tweaks, Diagnostics and Settings, on a side rail in landscape and a bottom bar in portrait.
- **Retro look** with a pixel typeface and eight colour themes: Dot Matrix, Terminal, Forge, Woodgrain, Captain, Pocket, Glacier and Nebula.
- **Full controller support** in AYANEO and Xbox modes:
  - D-pad or left stick moves focus, A presses, B goes back, L1 and R1 switch pages.
  - Y explains the control in focus: what it does and when it takes effect. On the touch screen, a long press on a control opens the same explanation.
  - Sliders and faders are picked up with A before the D-pad changes them, so passing over one never changes a value.
  - The menu and the page are separate areas; an optional "Free navigation" mode lets left and right cross between them.
- **Navigation sounds:** short square-wave blips generated by the app, which follow the media volume and can be switched off.
- **Activity indicator:** the fader mark in the menu moves while a request to the device is running.
- **Export and import** of custom EQ presets and volume curves as one small text file, for sharing. Importing adds to the existing lists and replaces nothing; every imported value is range-checked.
- **Ko-fi card:** a small animated coffee shop at the end of the Settings page. Pressing it asks first; only the "Caffeine unlocked" answer opens the developer's Ko-fi page in the browser.

## How it works

- **Read-only until asked.** Opening the app only reads the device's state. Nothing is applied by installing or opening it, and the device is never restarted automatically.
- **Tweaks through a Magisk module.** Apply selections writes the selected configuration into the app's own module: a calibration file generated for that exact firmware, plus volume, mixer and output-format overlays as selected. The files are mounted over the stock ones at start-up, so every new audio session uses them without any per-app setup. The stock files are never modified.
- **Calibration variants are generated offline.** Each variant is produced from the stock calibration of that firmware by redirecting only the selected values; every other value, graph and module definition is checked to be identical. All combinations of the calibration switches are included in the app.
- **Speaker EQ through a native helper.** A small root helper writes filter coefficients to the running DSP filter stage of a recognised speaker route, reads each write back, and keeps a recovery journal. Factory filters that are active on a path are kept.
- **Fails closed.** Unknown firmware, changed vendor libraries, mixed or modified configuration files, overlapping modules and unrecognised DSP states are refused rather than changed.
- **One root session.** A single root shell is kept open while the app is in use, so Magisk asks once per session.

## Installation and use

1. Install the APK from the release and open the app. It updates an installed DMG Audio Fix.
2. Grant root in Magisk. The Overview page then shows whether the device is supported and the current state.
3. On the Tweaks page, select the options and press **Apply selections**.
4. Restart the device. Ayaneo Equalizer changes act at once; everything else on the Tweaks page loads at start-up.
5. For the Speaker EQ, set the Ayaneo Equalizer mode to Disable AYA EQ, apply, and then use the switch on the Equalizer page. The Speaker EQ needs no restart.

The release also contains a small Magisk ZIP. It is an empty starter module and is optional: the app creates and updates its own module on Apply selections.

When updating, the APK is installed over the old one and the module is left in place. Magisk keeps showing the version of the last Apply selections until the next one.

## Restore and removal

1. Press **Restore original settings** on the Tweaks page.
2. Restart the device to unmount the overlays.
3. Uninstall the app.

Uninstalling the APK alone does not remove the Magisk module. The module is `dmg_audio_fix`; its state and backups are in `/data/adb/dmg_audio_fix`. Restore and restart before changing firmware.

## Permissions and privacy

The app has no network permission and no storage permission. Files are written only through Android's file picker, on request. It declares four permissions:

| Permission | Used for |
| --- | --- |
| Display over other apps | The optional floating route tile |
| Foreground service | Keeping the floating tile running |
| Notifications | The floating tile's notification with its Stop action |
| Run at start-up | Switching the Speaker EQ back on after a restart |

The app makes no network connection of its own. The only web link is the Ko-fi card on the Settings page, which hands `https://ko-fi.com/mrdidit` to the browser after a confirmation.

There are no third-party runtime dependencies.

## Building from source

Python 3 and a JDK with `keytool` are required. The build has no Gradle project; it calls the Android build tools directly.

```sh
python3 tools/build_apk.py                # builds build/Ayaneo-Audio-Tweaks.apk
python3 -m unittest discover -s tests     # offline test suite
python3 tools/package_release.py          # release folder named after the version
```

- The build script downloads the official Android API 35 platform and build tools when no SDK is present, on Linux or Windows.
- The native EQ helper is built from `tools/native` with a pinned clang (`DMG_EQ_CLANG` and `DMG_EQ_LLD` select others; `DMG_JAVA_HOME` selects a JDK).
- The sample music's native library is kept in the tree and rebuilt by `tools/build_tune_native.py` when an Android NDK is present.
- Releases must be signed with the same key for updates to install over earlier versions.

The offline test suite covers the calibration generator byte for byte, the backend scripts, the native helper against a mocked transport, and the interface logic. It does not touch a device.

## Verification status

The app changes vendor audio processing on a small number of exact firmware builds. Parts of it have been used on hardware; other parts are verified offline only.

- **Used on a Pocket DMG (0708):** the expander switches, the fixed volume curve, 24-bit output, the idle detector switch, the Ayaneo Equalizer fix, the Speaker EQ, the sample music, and controller navigation.
- **Tested on a Pocket DMG (0303) and a Pocket EVO (0708):** both profiles have been installed and used on the device, and both work.
- **Verified offline or in an emulator only:** the sound of Remove Media volume reduction on the DMG, compressed-offload routes, and the full Restore and restart cycle.
- **Not measured:** no acoustic measurements were made. The response curve and the level figures come from the filter design and the calibration files.

The status shown for a tweak describes the loaded configuration file, not a live readback of the DSP. The factory DSP switches and the Speaker EQ are marked experimental in the app for this reason.

Use at own risk. Speaker protection, limiters and hardware compressors are not disabled by any option.

## Development plan

- **More audio paths.** The Media switch and the Media curve of the Speaker EQ cover the deep-buffer Media output, which most players use. Some players, such as the stock Music app, play through a direct PCM output instead: a separate speaker path in the audio HAL with its own calibration. Support for that path and other remaining output paths is planned.

## Credits

The interface typeface is Jersey 15, under the SIL Open Font License 1.1; the licence text is included in the APK next to the font.
