# Ayaneo Audio Tweaks

<p align="center">
  <a href="https://github.com/mrdidit/ayaneo-audio-tweaks/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/mrdidit/ayaneo-audio-tweaks?color=A88BFF"></a>
  <a href="https://github.com/mrdidit/ayaneo-audio-tweaks/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/mrdidit/ayaneo-audio-tweaks/total?color=A88BFF"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/mrdidit/ayaneo-audio-tweaks"></a>
  <img alt="Android 8.0 or later" src="https://img.shields.io/badge/Android-8.0%2B-3DDC84?logo=android&logoColor=white">
  <img alt="Root through Magisk" src="https://img.shields.io/badge/Root-Magisk-00AF9C">
  <a href="https://ko-fi.com/mrdidit"><img alt="Support on Ko-fi" src="https://img.shields.io/badge/Ko--fi-Support-FF5E5B?logo=kofi&logoColor=white"></a>
</p>

A root Android app that makes the built-in speakers of AYANEO handhelds sound better. It supports the Pocket DMG, Pocket EVO, Pocket S mini, Pocket FIT Elite, Pocket ACE and Pocket S2 Pro.

Version 0.14.0 adds the Pocket DS and makes the Speaker EQ's background worker much lighter on every device: it starts far fewer programs than before and stays on the slow cores. It also fixes the Speaker EQ switching itself off after headphones on the Pocket FIT Elite.

What it gives you:

- a ten-band equaliser for the speakers that works in every game and player,
- switches that turn off parts of the factory sound processing, such as bass cuts and the effect that makes quiet sounds even quieter,
- evenly spaced volume steps,
- a fix for the Ayaneo Equalizer coming up wrong after a restart,
- tools that show which audio path a game or player is using.

The project is unofficial and is not affiliated with AYANEO. Formerly released as "DMG Audio Fix"; the package name (`dev.dmgaudio.fix`) and the Magisk module (`dmg_audio_fix`) are unchanged, so newer releases install over older ones and keep saved selections.

Current version: 0.13.0.

## Contents

- [Screenshots](#screenshots)
- [Words used on this page](#words-used-on-this-page)
- [Supported devices](#supported-devices)
- [Requirements](#requirements)
- [Features](#features)
  - [Speaker EQ](#speaker-eq)
  - [Headphone EQ over USB](#headphone-eq-over-usb)
  - [Tweaks](#tweaks)
  - [Themed volume bar](#themed-volume-bar)
  - [Visualiser](#visualiser)
  - [Diagnostics](#diagnostics)
  - [Interface and settings](#interface-and-settings)
- [How it works](#how-it-works)
- [Installation and use](#installation-and-use)
- [Restore and removal](#restore-and-removal)
- [Permissions and privacy](#permissions-and-privacy)
- [Building from source](#building-from-source)
- [Current limitations](#current-limitations)
- [Verification status](#verification-status)
- [Development plan](#development-plan)
- [License](#license)
- [Credits](#credits)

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

## Words used on this page

- **Speaker path.** Android sends speaker sound over one of three routes, and each has its own factory tuning. **Primary** carries most games and system sounds. **ULL** (ultra-low latency) carries games that ask for the fastest output, such as GameNative. **Media** carries music and video players.
- **DSP.** The sound chip's own processing, which shapes everything on its way to the speakers. The app's equaliser and tweaks work there, so they apply to every app.
- **Calibration file.** The factory file that tells the DSP how to tune each path. The tweaks load a changed copy of it; the original is never modified.
- **Tweak.** A switch on the Tweaks page. Tweaks are saved, and take effect after **Apply selections** and a restart.

## Supported devices

The app changes anything only when the model, the firmware build and the device's audio files match exactly what it knows. Anything else is refused.

| Device | Type | Firmware build | Tweaks | Speaker EQ |
| --- | --- | --- | --- | --- |
| Pocket DMG | AR02 | `01.00_20250708_private_user` (0708) | Yes | Yes |
| Pocket DMG | AR02 | `01.00_20260303_private_user` (0303) | Yes | Yes |
| Pocket EVO | AR07 | `01.00_20250708_private_user` (0708) | Yes | Yes |
| Pocket S mini | AR16 | `01.00_20260123_private_user` (0123) | Yes (testing) | Yes (testing) |
| Pocket FIT Elite | (none) | `01.00_20260409_private_user` (0409) | Yes (testing) | Yes (testing, see below) |
| Pocket ACE | AR06 | `01.00_20250728_private_user` (0728) | Yes (testing) | Yes (testing) |
| Pocket S2 Pro | (none) | `01.00_20251126_private_user` (1126) | Yes (testing) | Yes (testing) |
| Pocket DS | AR11 | `01.00_20261226_private_user` (1226) | Yes (testing) | Yes (testing) |

"Testing" means it was set up and used on one device.

Notes per device:

- **Pocket DMG and EVO.** They need the GameWindow system app in version 1.5.66 (code 186), or the 1.5.110 (code 230) that came with the AYASettings 1.1.117 or 1.1.118 update.
- **Pocket S mini.** It needs GameWindow 1.5.106 (code 226), or the 1.5.110 (code 230) that came with the AYASettings 1.1.118 update. The Ayaneo Equalizer start-up bug was not seen there (its GameWindow reads the switch correctly at start); keeping the Ayaneo Equalizer off is still recommended. The Speaker EQ covers all three paths, Primary, ULL and Media, as on the DMG and EVO (testing). Its game (Primary) path has a factory bass cut and a −6 dB pregain that the DMG and EVO do not have; the two Factory DSP switches remove them (see [Tweaks](#tweaks)).
- **Pocket FIT Elite.** The speaker idle detector and 24-bit output do not exist there, and the bass cut is on the Primary path, so the switch reads Disable Primary bass cut. Its game (ULL) path has no filter stage at the factory; the app adds one in its calibration file. **Speaker EQ on games (the ULL path) therefore works on the FIT Elite only while at least one calibration tweak is applied**: one of the three Software expanders switches, Disable Primary bass cut, or Remove Media volume reduction. With none of them on, the untouched factory calibration is loaded and the EQ reaches Primary and Media only. The volume curve, Exact volume and Game audio path do not count, because they do not change the calibration.
- **Pocket S2 Pro and ACE.** The GameWindow 1.5.110 (code 230) that came with the AYASettings 1.1.118 update is accepted on both, beside the version each had before.
- **Pocket S2 Pro.** The factory tuning cuts bass on both game paths and filters the Media path, so the bass switch there reads Disable factory cuts and removes all of them at once; the Speaker EQ then does the shaping. Remove Media volume reduction takes away its −4.5 dB on the Media path.
- **Pocket DS.** It needs GameWindow 1.5.15 (code 134) and the Ayaneo home app 1.0.125; the app checks both exact files. The bass cut is on the ULL path only. Remove Media volume reduction takes away −5.5 dB. Ayaneo's equaliser sits under AYASettings / Device / Equalizer: **Disable AYA EQ** switches it off and reads that back, **Use AYA Settings** leaves it alone. Headphone EQ over USB and the visualiser are not offered.
- **The same GameWindow version can be a different file.** Ayaneo has shipped different GameWindow files under one version number (1.5.110, code 230). The app checks the exact file, not the number, so after an Ayaneo update it can say "Unknown AYA GameWindow version" although the version is listed here. Nothing is wrong with the device then: the new file needs an update of this app, and the device shows as supported again once that update is installed.
- **Headphone EQ over USB.** Pocket DMG on firmware 0708 only, as a trial. On the other devices and on the DMG's 0303 firmware the option is not shown.

On other firmware and on other devices the app can still export a compatibility report (see [Diagnostics](#diagnostics)).

## Requirements

- Root through Magisk.
- One of the supported device and firmware combinations above.
- Android 8.0 or later (the app targets API 33).

## Features

### Speaker EQ

A live equaliser for the built-in speakers. It works inside the device's own sound processing (a DSP filter stage), so it applies to every app that plays through the speakers, and it needs no restart. Experimental.

Available on the Pocket DMG (0708 and 0303), Pocket EVO 0708, Pocket S mini 0123 (testing), Pocket FIT Elite 0409 (testing; on its ULL game path only while a calibration tweak is applied, see [Supported devices](#supported-devices)), Pocket ACE 0728 (testing) and Pocket S2 Pro 1126 (testing).

- **Ten bands:** 31.5, 63, 125, 250 and 500 Hz, then 1, 2, 4, 8 and 16 kHz, each from −6 to +6 dB in 0.5 dB steps. A change is applied when the fader is released.
- **On/off switch** for a direct comparison, and **Reset flat**.
- **Response curve** drawn above the faders from the same filter shapes that are written to the DSP (low shelf, eight peaks, high shelf). A dashed line shows the net level when the preamp lowers it.
- **A curve per speaker path.** Android routes speaker sound over three paths: Primary (most games and system sounds), ULL (ultra-low latency / MMAP) and Media (music and video players). "All paths" gives all three the same curve; Primary, ULL or Media edits one path and leaves the others alone.
- **Preamp**, per path. Auto lowers the overall level by the sum of the boosts (plus 0.05 dB), so that boosts cannot clip even where they could never add up. Curve peak lowers it by the highest point of the drawn curve, rounded up to the next 0.5 dB, so boosts still cannot clip but less level is lost (for example +2 dB from 31.5 to 125 Hz, +1 dB at 250 and 500 Hz, −3 dB from 1 kHz: Auto −8 dB, Curve peak −4 dB). Manual sets a fixed level from −24 to 0 dB. A Speaker EQ that was never set starts on Curve peak.
- **Delay EQ writes:** a slider from Off to 10 seconds, 2 seconds unless changed. While faders or the manual level keep moving, nothing is written until they have been still that long; Off keeps the short default delay. The switch, presets and Reset flat are applied at once.
- **Pick a band by touch:** touching a fader's cap selects and highlights it, and the gamepad then moves that band.
- **Built-in presets:** Flat, Bass, Warm, Vocal, Bright, V-shape and Smooth. They shape the sound by cutting only.
- **Custom presets:** up to 24, saved under a name, with rename and delete. A preset of your own keeps the Preamp choice (Auto, Curve peak or Manual with its level) that was set when you saved it, and picking it sets the Preamp again. The built-in presets are curves only and leave the Preamp as it is. To change the Preamp of a preset of your own, pick it, set the Preamp and save it again under the same name.
- **Spectrum bars** behind the faders, on the Equalizer page, in the full-screen editor and in the overlay panel. Off by default; the switch is in the Equalizer page's settings. A small root helper reads the speaker DSP's own copy of what goes to the speaker, so music, Primary games and ULL games all show, with the EQ already in the sound. Nothing is recorded or saved, and the app asks for no audio permission. The bars run only while they are on screen. "Bars level" sets how sensitive they are, from −16 to +16 dB. With "Bars follow volume" off (the default) the bars show the music at the same height at every volume step; on, they rise and fall with the volume.
- **Full-screen editor** with longer faders, the curve, the path chooser, presets and Save.
- **Restore after restart.** A restart resets the DSP to its factory sound; the EQ is switched back on a few seconds after start-up when it was left on. This can be switched off. If it cannot be switched back on (the device became unsupported, for example after an Ayaneo update brought an unknown GameWindow; Ayaneo's own Equalizer is on; or root or audio was not ready in time), the Speaker EQ tile on Overview turns to the warning colour and says "Off · could not be switched back on", the Equalizer page gives the reason, and after a failed restore at start-up one notification says so.
- **Background worker.** While the EQ is on, a root worker looks for new playback every three seconds and applies the curve to it. The complete safety check of the device and its audio files runs when the EQ is switched on, after every change of the settings and about once a minute; the looks in between are short. The worker and everything it starts stay on the slowest cores of the device. Measured on a Pocket DS, a Pocket S2 Pro and a Pocket FIT Elite it starts about 6 small programs a second. Switching the EQ off restores the factory filter state.
- **Keep Ayaneo's equaliser off while you use the Speaker EQ. Highly recommended.** The Speaker EQ only switches on with Ayaneo's equaliser off, and **Disable AYA EQ** on the Tweaks page keeps it that way. Why:
  - Two equalisers on the same speakers add up. The curve you hear is no longer the one you set, and the Preamp no longer protects the level, so it can distort.
  - Ayaneo's equaliser does not reach games on the Ultra low latency path, so it changes music and games differently.
  - If it is switched on while the Speaker EQ runs, the Speaker EQ switches itself off and asks for **Restore**. The worker now notices that at its next complete check, so both can work together for up to about a minute first. It was three seconds before.
- **Recovery.** Every write is read back and journaled. An interrupted change stops further writes and is undone with **Restore filters**.
- **Sample music.** A short looping tune, generated by the app in the style of 1990s sound-card music, for hearing the EQ without starting a game or a player. It plays on the path being edited, and the app shows the path the device actually gave it. On ULL it starts after a second of silence, as games do, so the click of that path opening is not heard. It stops when another page is opened.
- **Floating route tile.** A small movable overlay that stays over games and players and shows the speaker path in use, the kind of audio, the stream's format and sample rate, and whether the EQ supports that route. It updates about every three seconds.
  - **EQ over the game.** Its **EQ** button opens the Speaker EQ over the game: the ten faders of the path that is playing (or a path chosen on the panel), on/off and the presets (your own first, then the built-in ones), by touch only, so the game keeps the controller.
  - **Controller.** An optional switch, "Controller in the EQ panel" (off by default), lets the panel take the controller while it is open: the D-pad moves between the chips and faders, A picks a fader up and B closes the panel; some games pause or stop their sound meanwhile.
  - **Touches stay out of the game.** While the panel is open, a see-through cover over the screen catches every touch, so none reaches the game; a touch outside the panel closes it.
  - **Saving.** **Save**, beside the path chips, stores the curve on the faders as "Custom 1", "Custom 2" and so on (no keyboard opens over a game; rename it on the Equalizer page); the same curve is not saved twice.
  - **Speed and safety.** Opening the panel and writing a change each take about 10 seconds, shown by the moving mark and a "Reading…" or "Writing…" line. Changes are written when a fader is let go, with the same checks and journal as the Equalizer page, and the Equalizer page shows them when the app is opened again. If an earlier change still needs **Restore filters**, the panel leaves it to the Equalizer page.
  - **A change made while a game plays can cause a short dropout or click** while the new filter is written, as on the Equalizer page; it is not a fault.
  - **When the tile cannot tell.** A single failed route check is retried before the tile shows it; repeated failures are shown. While the Speaker EQ is being written, or the audio backend is busy, the tile keeps its last answer and looks again a moment later; it says the route status is out of date only after 30 seconds without an answer.

Accepted routes are speaker routes with a 44.1 or 48 kHz stereo source, as PCM (16, 24 or 32-bit) or a music codec decoded by the DSP (MP3, AAC, FLAC, ALAC, APE, WMA, Vorbis). On the direct PCM and compressed offload outputs of the Media path, 88.2, 96, 176.4 and 192 kHz sources and mono sources are accepted as well: the filters run after the converter to the speaker's 48 kHz stereo. Headphones, Bluetooth, other sample rates and unknown routes are left untouched.

### Headphone EQ over USB

On the Pocket DMG (0708). A trial.

- **Headphone EQ over USB** on the Tweaks page adds one filter stage to the USB output in the app's calibration file. It needs **Apply selections** and a restart, also to switch it off again.
- With it on, the USB output runs at 24 bit instead of 32, because the DSP passes the stage over at 32 bit.
- The **Equalizer** page then offers **Speakers / USB headphones** and follows the plug. The headphone side has its own **Headphone EQ** switch, ten faders, the presets, your own presets (one list shared with the speakers) and **Preamp** with Auto, Curve peak and Manual.
- It works on every path over USB: Primary, ULL and Media, at 44.1 to 384 kHz.
- The curve is written again by a small background worker while USB headphones are plugged in, because the DSP forgets it when the last USB stream closes.
- One curve serves all USB headphones.

### Tweaks

Switches that change the factory sound. They are saved into a Magisk module owned by the app and loaded when the device starts. Each takes effect after **Apply selections** and a restart, and is undone the same way. All are off by default.

**Software expander, per speaker path.** The factory tuning uses a downward expander: it makes quiet sound even quieter, which changes how low volume steps and quiet passages sound. Three independent switches turn it off (they set its slope to zero):

- Primary low latency (native Android games, RetroArch)
- Ultra-low latency / MMAP (for example GameNative)
- Media / deep buffer / offload (music and video players)

Limiters, compressors, crossover filters and hardware protection are not changed.

**Factory DSP (experimental).**

- **Disable ULL bass cut:** removes the factory bass shelf on both speakers for ultra-low-latency audio. On the Pocket S mini it also removes the factory bass cut of the game (Primary) path, about −10 dB below 300 Hz, so games get much more bass. On the Pocket S2 Pro the switch reads **Disable factory cuts**: it removes the bass cuts of both game paths and flattens the tuning filter of the Media path.
- **Remove Media volume reduction:** sets the factory level reductions of the Media path to 0 dB. On the Pocket EVO these are three gain blocks (−10, −4 and −3 dB). On the Pocket DMG they are a −4 dB gain block and a −6 dB pregain, which together play music about 10 dB below games. On the Pocket S mini it is one −3 dB gain block; the switch also sets the −6 dB pregain of the game (Primary) path to 0 dB, so games are louder too. On the Pocket S2 Pro it is one −4.5 dB gain block.

**Exact volume (experimental).** Some outputs set their volume by rounding up to one of 16 DSP volume steps instead of using Android's exact volume, so low and middle steps play louder there than elsewhere. Two switches send the exact volume instead:

- **Exact volume for music playback:** direct PCM and compressed offload, the outputs of the stock Music app and of offload players. Music then follows the same volume steps as Media and games.
- **Exact volume for low latency games:** ultra-low latency / MMAP (for example GameNative). Those games can get quieter at low and middle steps; the top step stays the same. On the Pocket DMG, EVO, S mini and ACE the switch also loads a speaker calibration whose low latency volume stage does not open at full level, so a game coming back from the background does not pop; versions up to 0.8.0 popped there.

Both change only the volume block (`<config_volume>`) of the audio HAL's resource manager file, and are available only while that file is the known stock file. Primary, deep buffer and low latency are not changed.

**Game audio path (experimental).** Games that ask for the fastest output, such as GameNative, use the low latency (MMAP) output. The Pocket DMG 0708 and EVO firmware connect it to the speaker, so those games play on the Ultra low latency (ULL) path; the DMG 0303 and S mini firmware leave it unconnected, so they play on the Primary path. The choice under Exact volume sets that connection on any supported device: **Ultra low latency** or **Low latency (Primary)**, the firmware's own choice selected by default. It changes only the speaker routes of the audio policy file (the 0708 and 0303 policy files differ in exactly those 12 lines), works with the 24-bit option, and needs Apply and a restart. Restore puts back the stock file. Used on a Pocket S2 Pro, switching games from Ultra low latency to Primary.

**Volume curve.**

- **Fixed volume curve:** evens out the steps of the speaker volume. On the Pocket DMG 0708 the jump between steps 2 and 3 drops from 15 dB to about 6.6 dB; the number of steps and the maximum level stay the same. The Pocket EVO gets an even 4 dB per step. Firmware 0303 already includes the recommended curve.
- **Custom volume curve:** an editor with fifteen vertical faders, one per volume step, all on screen at once. **Keep shape** moves the steps between the one being changed and the first and last step in proportion, so lowering step 15 lowers the whole curve above step 1 by its share. Up to 24 curves can be saved under names.

**Output.**

- **24-bit output:** switches the primary output to 24-bit samples. Volume levels and amplifier gains stay the same.
- **Disable speaker idle detector:** switches off Idle Detect on the five speaker mixer routes. The amplifier's own noise gate is not changed.

**Ayaneo Equalizer.** The stock Ayaneo Equalizer can come up in the wrong state after a restart. Two modes address this:

- **Use AYA Settings:** repairs the start-up lookup and leaves the AYA switch in control.
- **Disable AYA EQ:** turns it off, which the Speaker EQ of this app requires.

Both act immediately on Apply and are checked once per start-up. **Check EQ periodically** repeats the check every 15 seconds.

**Recovery.** Restore original settings disables the app's module and restores the saved Ayaneo Equalizer settings.

### Themed volume bar

On every supported device, experimental, off by default. The switch is on the Tweaks page.

With it on, a volume key shows a slim bar in the theme's colours instead of Android's volume panel: one block per volume step, the current step marked with its number, nothing lit at mute. **Position** places it at the top, bottom, left or right. Holding a key keeps stepping. Only media volume is handled; during a call Android's own panel appears. The bar stays for 3 seconds. With a seasonal theme the blocks form a picture and the step number is left out.

- **Speaker EQ from the bar.** A small **EQ** block sits at the end of the bar. A tap on it, or volume up and volume down pressed together, opens the Speaker EQ panel over the game or player, without the floating tile. The panel opens on the path that is playing; when more than one path is open it opens on Media while music plays and says so in its status line. A tap on **i** beside "On" shows what is playing.
- **USB headphones on the Pocket DMG.** With USB headphones in, the panel opens on the Headphone EQ, and its **i** reads, for example, "USB headphones · ULL", then the rate and bit depth and the Headphone EQ's state.
- **Pocket DS.** The bar shows on the top screen and follows the volume keys. The touch bar on the bottom screen sets the volume without moving it. While Ayaneo's per-screen volume is on, the app's bar steps aside.
- **Pocket DMG.** The DMG has no volume keys. Its wheel belongs to Ayaneo's GameWindow, which changes the volume itself and draws its own strip on the right edge; Android gives the wheel's presses to GameWindow whatever the app does. So on the DMG the app does not draw a bar of its own. It redraws GameWindow's volume strip, brightness strip and function picker in the theme's colours, through an Android overlay in the app's Magisk module: rows of blocks that light with the level, an **EQ** label under the volume strip that opens the Speaker EQ panel by a tap, and pixel icons and lettering in the picker. There is no Position choice and no two-key shortcut. The look needs **Apply selections** and one restart; after that the switch, a change of theme, **Restore** and **Remove everything from this device** take effect at once. It is drawn for GameWindow 1.5.110 (code 230) only: with another GameWindow the app shows its bar over GameWindow's strip instead, and GameWindow's own look returns by itself if Ayaneo updates it. What GameWindow does is unchanged: the position of the strip, how long it stays, and the animation of the picker are its own.

  ![The Pocket DMG's volume and brightness strips in all eight themes](screenshots/dmg-strips-themes.png)

  The volume strip (with **EQ**) and the brightness strip (with the sun) in each of the eight themes.

  <img src="screenshots/dmg-function-picker.png" alt="The Pocket DMG's function picker in the Dot Matrix theme" width="420">

  The function picker, here in the Dot Matrix theme. Both pictures are drawn from the files the app installs, not photographed.

  With a seasonal theme both strips show that theme's picture, with its top piece riding on the level.

- **Why an accessibility service.** Android hands key presses only to an accessibility service. The app's service receives every key press, acts on volume up and volume down, passes every other key on unchanged and stores nothing. It cannot read the screen.
- **Listed on every device.** "Ayaneo Audio Tweaks volume bar" is listed in Android's Accessibility settings on every device, because Android only learns of such a service when the app is installed. On a device the app does not support it has no use, and the service is built to switch itself off there.
- **Android's block for apps installed from a file.** Android 13 and later do not let an app installed from an APK file run an accessibility service until "Allow restricted settings" is given. The app gives itself that permission through root when the bar is switched on.
- **Updates.** Before installing an update from an APK file, switch the bar off, and on again afterwards. An update from inside the app needs nothing. If the bar was on and an update switched it off, the app switches it on again the next time the Tweaks page is opened.
- **If Android does not know the service yet,** the switch says so and asks for one restart.
- **Restore original settings** and **Remove everything** switch the bar off.

### Visualiser

On the Pocket DMG. Experimental.

- Music visuals drawn from the sound that is playing, opened with the **Visualiser** button on the Speaker EQ panel, also over a game.
- It shows MilkDrop presets from a folder of your own, chosen with **Visualiser presets folder** on the Tweaks page. The app reads that folder and nothing else. No presets come with the app.
- A preset browser with folders, favourites, hidden presets and a "Crashed" list; auto change; a sleep timer; a usage panel with frame rate, CPU, GPU and battery figures; "Visualisation Settings" with a "Controls" screen.
- **Visualiser button combination:** one button, or two held together, that open it from anywhere. It works only while **Themed volume bar** is on. Every button still reaches the game.
- A preset that crashes the drawing engine is put on the "Crashed" list and passed over next time. A file is deleted only when you ask for it there, and the app asks first.

### Diagnostics

- **Check route:** names the speaker path in use right now (Primary, ULL1, ULL2 or Media), its source rate and format, and whether the EQ supports it, with the reason when it does not.
- **Verify tweaks:** plays the app's sample, muted, on Primary, ULL and Media in turn, reads the DSP during each, and confirms that the 24-bit output, the idle detector setting and the volume curve are in effect. Nothing needs to be playing.
- **Overview tiles:** one tile per tweak showing whether it is saved, loaded, or waiting for a restart. The expander, ULL bass cut and Media gain tiles say "read from DSP" once the Speaker EQ helper has read that path during playback; otherwise they say "set successfully", meaning the setting is in the loaded file. "Set, but the DSP disagrees" means a reading of the DSP did not match it. Tapping a tile opens the Tweaks page at its option. The two Exact volume tiles say "Not available here" where the switches are not available.
- **System summary** of device, firmware, module state and the result of the last EQ restore after a restart.
- **Session log** with Show, Copy and Save.
- **Compatibility report:** a ZIP export for reviewing unsupported firmware or reporting a problem. It contains firmware properties, the mounted audio configuration and calibration files, the GameWindow APK and version data, the vendor audio libraries the EQ depends on, audio service snapshots, the app's own state and saved presets, and the session log. It contains no recorded audio, serial number, Android ID or account data, and nothing is uploaded.

### Interface and settings

- **Five pages:** Overview, Tweaks, Equalizer, Diagnostics and Settings, on a side rail in landscape and a bottom bar in portrait.
- **Retro look** with a pixel typeface and eight colour themes: Dot Matrix, Terminal, Forge, Woodgrain, Captain, Pocket, Glacier and Nebula. **Text colour** (below Theme): Tinted (the default, text drawn toward the theme's colour), White or High contrast.
- **Seasonal themes.** In the theme list, **Seasonal themes** opens eight more for Christmas: Candy Cane, Fairy Lights, Snowfall, Christmas Tree, Santa Claus, Gingerbread, Eau de Nephew and Mulled Wine. **Classic** goes back to the ordinary eight, and the list used last opens next time. A seasonal theme adds a small Christmas tree and a short snowfall to the "Audio Tweaks" card on the Overview page, colours the spectrum bars and faders on the Equalizer page, and turns the themed volume bar into a small picture that grows with the volume. The snowfall lasts about 20 seconds each time the page opens and does not show while Android's "Remove animations" is on.
- **Full controller support** in AYANEO and Xbox modes:
  - D-pad or left stick moves focus, A presses, B goes back, L1 and R1 switch pages.
  - Y explains the control in focus: what it does and when it takes effect. On the touch screen, a long press on a control opens the same explanation.
  - Sliders and faders are picked up with A before the D-pad changes them, so passing over one never changes a value.
  - The menu and the page are separate areas; "Free navigation", on unless switched off, lets left and right cross between them.
- **Navigation sounds:** short square-wave blips generated by the app, which follow the media volume. Off unless switched on in Settings. They stay silent while another app is playing (a music player, for example): starting them then could make the speaker pop and the Speaker EQ load again. They start once that playback stops.
- **Activity indicator:** the fader mark in the menu moves while a request to the device is running.
- **Export and import** of custom EQ presets and volume curves as one small text file, for sharing. Export can add two more parts. "App settings" is how the app looks and behaves: theme, text colour, the Settings switches, Delay EQ writes, the bars' level and Bars follow volume, and the update check; on import the app asks before using them. "Tweaks choices" is what is set on the Tweaks page; that part loads only on the same device model and firmware build and is refused anywhere else, and loading it only sets the page's controls: nothing changes until Apply selections and a restart. The file names the device model and firmware build it was made on (no name or serial number), and the import message says where the presets came from and notes when that was another device or firmware. Importing adds to the existing lists and replaces nothing; every imported value is range-checked.
- **Updates:** Settings > Updates checks GitHub for the latest full release (drafts and pre-releases are skipped) and shows its version and notes. "Download and install" downloads the APK and the release's SHA256SUMS, checks the checksum, the package name, the version and that the APK is signed with the same key as the installed app, asks once more, and installs it with root without further questions; the app closes and opens again. If the root install fails, Android's own installer is used through an install session (it asks to confirm). An optional "Notify me about updates" switch, off by default, checks once a day at an hour you choose ("Daily check at", noon unless changed; Android runs it once the device is awake and online after that hour) and shows one notification per new version; it never downloads anything by itself.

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

A release holds the APK, its notes and the checksums. There is no Magisk ZIP to flash: the app creates and updates its own module on Apply selections. Releases up to 0.8.0 carried an empty starter module; if it is installed, it can stay, and the first Apply selections replaces it.

When updating, the APK is installed over the old one and the module is left in place. Magisk keeps showing the version of the last Apply selections until the next one. After an update that changes the module's backend or start-up scripts, Overview says "The app was updated. Apply and restart." until Apply selections has been pressed and the device restarted.

## Restore and removal

To undo the tweaks and keep the app:

1. Press **Restore original settings** on the Tweaks page.
2. Restart the device to unmount the overlays.

To remove the app completely:

1. Export your presets first if you want to keep them.
2. Press **Remove everything** on the Tweaks page and confirm. It restores the original settings first, as Restore does. Then it removes what the app placed on the device: the module (switched off now, deleted by Magisk at the next start), the saved choices, the backups, the Speaker EQ helper and its journal, and any staged update. Last it offers to uninstall the app (Android asks to confirm); if you keep it, it clears its own data, including presets and volume curves, and closes. Only folders with the app's own owner mark are touched. If the quiet speaker profile of an older version is still loaded, it stops after the restore: restart, then press it again.
3. Restart the device.

Restore and uninstalling alone do not remove these files. They are in root folders Android does not link to the app, so a new install finds your saved curve and EQ again. The module is `dmg_audio_fix`; its state and backups are in `/data/adb/dmg_audio_fix`. Restore and restart before changing firmware.

## Permissions and privacy

The app has no storage permission. Files are written only through Android's file picker, on request. It declares seven permissions:

| Permission | Used for |
| --- | --- |
| Display over other apps | The optional floating route tile, and the Speaker EQ panel opened from the themed volume bar. On a supported device the app allows this for itself through root when **Show overlay** is first tapped, when **Themed volume bar** is switched on, or at a tap on the bar's **EQ** while it is still missing (Android blocks the setting for apps installed from a file on newer firmware); if that fails, Android's settings page opens to allow it by hand |
| Foreground service | Keeping the floating tile running |
| Notifications | The floating tile's notification with its Stop action. Allowed through root with the overlay on a supported device; Android asks only if that fails |
| Run at start-up | Switching the Speaker EQ back on after a restart, and keeping the optional daily update check scheduled |
| Internet, network state | The update check on GitHub only |
| Install packages | Android's own installer, used for an update only when the root install fails |

The app also declares one accessibility service, used only for the themed volume bar. It asks Android for key presses only; it cannot read window content, perform gestures or take screenshots, and it sends and stores nothing. On a device the app does not support it has no use and is built to switch itself off.

The app's only network connection is the update check. It contacts GitHub only (`api.github.com` and the release downloads of `github.com/mrdidit/ayaneo-audio-tweaks`), only when you tap Check for updates, Download and install, or, with "Notify me about updates" on, once a day at the chosen hour. The request sends no personal or device data: no query, no account, and a fixed user agent (`AyaneoAudioTweaks-update-check`). The only web link is a card at the end of the Settings page, which opens in the browser only after a confirmation.

The app carries one third-party library, projectM 4.1.8, which draws the visualiser. It is used on the Pocket DMG only, makes no network connection, and its licence texts are in the APK.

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
- The visualiser's library, `libprojectM-4.so`, is kept in the tree and rebuilt by `tools/build_visualiser.py`, which needs an Android NDK and the projectM 4.1.8 source (see `THIRD-PARTY-NOTICES.md`).
- Releases must be signed with the same key for updates to install over earlier versions.

The offline test suite covers the calibration generator byte for byte, the backend scripts, the native helper against a mocked transport, and the interface logic. It does not touch a device.

## Current limitations

- After headphones are pulled, the Equalizer page and the panel can still read "Waiting for supported speaker playback" although the curve is back on the speakers. **Refresh EQ** or any tap there reads it again. Every device except the Pocket DMG (0708) with Headphone EQ over USB on. A fix comes with the next version.
- The Headphone EQ over USB is on the Pocket DMG (0708) only. The other devices do not detect USB headphones and show no hint about it.
- Bluetooth and 3.5 mm headphones have no EQ on any device.
- One curve serves all USB headphones.
- The visualiser is on the Pocket DMG only.
- Pocket DMG: with a music player on Media, pulling USB headphones can still make the Speaker EQ ask for a restore. **Restore** on the Equalizer page brings it back. Seen once, on 26 December.
- Pocket DMG: after long use with several plug cycles, a game over USB headphones can land on Primary instead of ULL until the device is restarted. The panel's **i** shows the path. Seen on one day, cause not found.

## Verification status

The app changes the factory audio processing on a small number of exact firmware builds. Some parts have been used and listened to on the devices; other parts are checked by tests only. This list says which is which.

- **Used on a Pocket DMG (0708):** the expander switches, the fixed volume curve, 24-bit output, the idle detector switch, the Ayaneo Equalizer fix, the Speaker EQ, the sample music, and controller navigation.
- **Tested on a Pocket DMG (0303) and a Pocket EVO (0708):** both profiles have been installed and used on the device, and both work.
- **Checked on version 0.8.0 before its release:** the release build was installed and checked on a Pocket DMG (0708 and 0303), a Pocket EVO (0708), a Pocket S mini (0123), a Pocket FIT Elite (0409) and a Pocket ACE (0728). On the FIT Elite and the ACE the tweaks, the Speaker EQ and the spectrum bars are in use; both remain marked as testing.
- **Checked on version 0.9.0 before its release:** the release build was installed and checked on a Pocket DMG (0708 and 0303), a Pocket EVO, a Pocket S mini, a Pocket FIT Elite, a Pocket ACE and a Pocket S2 Pro. On the S2 Pro that included Restore original settings, Remove everything and a fresh install. On a Pocket DMG the Accessibility entry was tried by hand: Android refused to switch it on as a restricted setting, also after "Allow restricted settings".
- **Checked on version 0.11.0 before its release:** the release build was installed and checked on a Pocket DMG (0708 and 0303), a Pocket EVO, a Pocket S mini, a Pocket FIT Elite, a Pocket ACE and a Pocket S2 Pro. On the DMG that included the retro strips and picker in GameWindow, the switch off and on without a restart, and a change of theme.
- **Checked on version 0.12.0 before its release:** the release build was installed and checked on a Pocket DMG (0708) and a Pocket ACE: a seasonal theme with its tree and snowfall, the Equalizer page and the volume bar, an ordinary theme, the sound, and the Speaker EQ panel opened from the bar.
- **Checked before the 0.13.0 release, on its test builds:** on a Pocket DMG (0708) the Headphone EQ over USB, the visualiser, and the Speaker EQ carrying on after USB headphones were pulled during a game; on a Pocket S2 Pro and a Pocket FIT Elite the same with 3.5 mm headphones; on a Pocket ACE the Speaker EQ with a USB output plugged in and out. Not checked on this version: Pocket DMG (0303), Pocket EVO, Pocket S mini, and Bluetooth headphones disconnecting during a game.
- **Checked before the 0.14.0 release, on its test builds:** on a Pocket DS the themed volume bar on the top screen, the spectrum bars, **Disable AYA EQ** staying off after a restart, and the Speaker EQ with its switch and with headphones in and out; on a Pocket S2 Pro the Speaker EQ with a game on Ultra low latency and headphones in and out, 3.5 mm and USB; on a Pocket FIT Elite the same after the fix; on a Pocket DMG (0708 and 0303) the update, Apply and restart and the Speaker EQ; on a Pocket ACE the Speaker EQ on Primary with headphones in and out; on a Pocket EVO the update and the Speaker EQ. The worker's load was counted on the DS, the S2 Pro and the FIT Elite. Not checked on this version: Pocket S mini.
- **Pocket S2 Pro (1126):** set up and used on the device before the 0.9.0 release. The tweaks were applied and read back after a restart, 24-bit output was read on the primary output, a game was read on the Ultra low latency path with the Speaker EQ on it, the spectrum bars follow the volume, a game coming back from the background did not pop, and the game audio path was switched to Primary. The themed volume bar was used in all four positions, switched off and on, and through a restart.
- **Pocket S mini (0123):** the tweaks were applied and load after a restart, and the Speaker EQ and the spectrum bars are in use there through the app.
- **Exact volume for low latency games and the return pop:** heard and recorded on a Pocket DMG (0708) on 2026-12-13 and 2026-12-14, with a game on the low latency path. With the switch on and the calibration of versions up to 0.8.0 the speakers popped when the game came back; with the calibration 0.8.1 loads there was no pop, and the volume keys worked as before with the switch on and off. The files for the Pocket DMG 0303, EVO, S mini and ACE are made by the same five-byte change. With version 0.8.1 installed and the tweaks applied by the app, a game coming back was listened to on a Pocket DMG (0708 and 0303), an EVO, an S mini and an ACE: no pop on any of them.
- **EQ panel with the controller:** that the first D-pad press starts on the 31 Hz fader was checked on a Pocket S mini only, where it had failed after a restart.
- **Verified offline or in an emulator only:** the sound of Remove Media volume reduction on the DMG, compressed-offload routes, and the full Restore and restart cycle.
- **Not measured:** no acoustic measurements were made. The response curve and the level figures come from the filter design and the calibration files.

The status shown for a tweak first describes the loaded configuration file. During playback the Speaker EQ helper also reads, read-only, the parts of the DSP the factory DSP switches change: the filter stage (ULL bass cut, and the Media or game pregain on the DMG and S mini), the expander of each path and the Media gain blocks. On 2026-12-09 every speaker path of a Pocket S mini, a Pocket DMG 0708, a Pocket DMG 0303 and a Pocket EVO was read this way, and every switch read as active. On 2026-12-10 the Primary and ULL expanders of a Pocket FIT Elite read as switched off on the DSP; their layout differs from the other devices and is accepted on the FIT Elite only. The 24-bit output, idle detector and volume curve are checked by Verify tweaks. The factory DSP switches and the Speaker EQ stay marked experimental: being active is not the same as having been listened to.

Use at own risk. Speaker protection, limiters and hardware compressors are not disabled by any option.

## Development plan

- **More audio paths.** The Media switch and the Media curve of the Speaker EQ cover every Media output: deep buffer, direct PCM (used by the stock Music app, read live on a DMG 0708 on 2026-12-07) and compressed offload. Still outside the app: VoIP calls, the haptics output and headphones. The one exception among headphones is the Headphone EQ over USB on the Pocket DMG.

## License

The app's own code, scripts and tests are under the [MIT License](LICENSE). The licence does not cover the AYANEO factory audio files kept in this repository for the build and the tests (calibration, mixer, policy and volume files under `diagnostics/`, `EVO/` and `app/src/main/assets/payload/config/`, and the files the app derives from them); those remain AYANEO's. The Jersey 15 typeface is under its own licence, see [Credits](#credits). The visualiser's library file, `libprojectM-4.so`, is not under the MIT licence either: it is projectM, under the GNU LGPL 2.1, see [Credits](#credits) and [THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md).

## Credits

The interface typeface is Jersey 15, under the SIL Open Font License 1.1; the licence text is included in the APK next to the font. On the Pocket DMG the module also holds sixteen small overlay packages for GameWindow, `dev.dmgaudio.fix.wheelstrip` and one for each further theme; each carries the same font with its licence text.

The visualiser is drawn by [projectM](https://github.com/projectM-visualizer/projectm) 4.1.8 (commit `4967dc003e5206d7df3ff447287f7609c47d2343`), an unchanged copy under the GNU LGPL 2.1, shipped as its own library file beside the app's MIT code. Its licence texts are in the APK and in `THIRD-PARTY-NOTICES.md`, its source is attached to each release that carries it, and `tools/build_visualiser.py` builds it from that source.
