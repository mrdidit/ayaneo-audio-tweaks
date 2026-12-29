#!/usr/bin/env python3
"""Package the signed APK with its notes and checksums.

There is no Magisk ZIP in a release: the app writes its own module on Apply selections.
"""
from pathlib import Path
import hashlib
import shutil
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def digest(data):
    return hashlib.sha256(data).hexdigest()


def main():
    manifest = ET.parse(ROOT / "app/src/main/AndroidManifest.xml").getroot()
    android = "{http://schemas.android.com/apk/res/android}"
    version = manifest.attrib[android + "versionName"]
    version_code = manifest.attrib[android + "versionCode"]
    if not version or version in (".", "..") or Path(version).name != version:
        raise ValueError("Manifest versionName must be a safe release directory name")
    if not version_code.isdecimal() or int(version_code) <= 0:
        raise ValueError("Manifest versionCode must be a positive integer")
    source_apk = ROOT / "build/Ayaneo-Audio-Tweaks.apk"
    expected_sha = source_apk.with_suffix(".apk.sha256").read_text().split()[0]
    if digest(source_apk.read_bytes()) != expected_sha:
        raise ValueError("APK checksum mismatch")
    prefix = "assets/payload/"
    with zipfile.ZipFile(source_apk) as source:
        module_prop = source.read(prefix + "module/module.prop").decode()
        metadata = dict(line.split("=", 1) for line in module_prop.splitlines() if "=" in line)
        if metadata.get("version") != version or metadata.get("versionCode") != version_code:
            raise ValueError(
                f"APK module metadata does not match manifest {version} (code {version_code}); rebuild the APK"
            )
    destination = ROOT / version
    destination.mkdir(exist_ok=True)
    apk = destination / f"Ayaneo-Audio-Tweaks-{version}.apk"
    shutil.copyfile(source_apk, apk)
    notes = f"""Ayaneo Audio Tweaks {version}

Formerly DMG Audio Fix. Same app, package, signing key and Magisk module: it
installs over any earlier release and keeps your saved selections.

New in this release
In short: a new device, the Pocket DS, and a much lighter Speaker EQ on
every device.
- New device, Pocket DS (testing): type AR11 on firmware
  01.00_20261226_private_user (1226). It gets the Tweaks, the Speaker EQ on
  Primary, ULL and Media, the themed volume bar and the spectrum bars. Other
  firmware builds of the DS are refused.
- Pocket DS, what is different there: the bass cut exists on the ULL path
  only, so Disable ULL bass cut changes ULL and nothing else. Remove Media
  volume reduction takes away −5.5 dB. Games that ask for the fastest output
  play on Primary unless Game audio path is set to Ultra low latency.
- Pocket DS, Ayaneo Equalizer: the DS has Ayaneo's equaliser under
  AYASettings / Device / Equalizer. Disable AYA EQ switches it off and reads
  that back. Use AYA Settings leaves it alone. The Speaker EQ asks for it to
  be off, as on every device.
- Pocket DS, themed volume bar: it shows on the top screen and follows the
  volume keys. The touch bar on the bottom screen still sets the volume but
  does not move the bar, as with the stock one. With Ayaneo's per-screen
  volume switched on, the app's bar steps aside.
- Pocket DS, not there: Headphone EQ over USB and the visualiser stay on the
  Pocket DMG.
- Changed, all devices, a much lighter Speaker EQ. While the Speaker EQ is
  on, a small background worker looks every three seconds whether new
  playback needs the curve. Until now every one of those looks also ran the
  complete safety check of the device and its audio files. That started
  about 50 small programs a second, all day, on whichever core was free, and
  it kept waking the fastest core. On the Pocket DS that showed as a warmer
  device and a higher battery drain at rest.
- What the worker does now: the complete safety check runs when the EQ is
  switched on, after every change of the settings, and about once a minute.
  The looks in between are short. The helper also checks its files itself
  instead of starting other programs for it, and it never writes to the DSP
  without that check.
- Moved to the slow cores: the worker and everything it starts now stay on
  the slowest cores of each device, so the fast cores can sleep. On the
  Pocket DS these are cores 0 to 2, on the Pocket S2 Pro cores 0 and 1, on
  the Pocket FIT Elite cores 0 to 5.
- Measured: on the Pocket DS the worker went from about 50 new programs a
  second to about 6, and at rest the fastest core now sits at its lowest
  clock 97 % of the time. The S2 Pro and the FIT Elite also measure about 6
  a second. The curve still comes back within about three seconds after a
  switch between speakers and headphones.
- Fixed, Pocket FIT Elite, Speaker EQ switching itself off after headphones:
  with a game on Ultra low latency, plugging headphones in and out made the
  Speaker EQ switch itself off and ask for a restore. It now carries on.
  Checked with 3.5 mm and with USB headphones.
- Info page: the Audio module line adds \"same as this version\" when the
  installed module needs no update, so an older number there is not taken
  for a failed update.
- Not new, only made clear: your own presets bring their Preamp with them.
  Picking one sets Auto, Curve peak or Manual as it was when the preset was
  saved. The built-in presets do not touch the Preamp.
- After the update: the app offers Apply and restart once on every device.
- Keep Ayaneo's equaliser off while you use the Speaker EQ. Highly
  recommended. The Speaker EQ only switches on with Ayaneo's equaliser off,
  and Disable AYA EQ on the Tweaks page keeps it that way. Why:
  - Two equalisers on the same speakers add up. The curve you hear is no
    longer the one you set, and the Preamp no longer protects the level, so
    it can distort.
  - Ayaneo's equaliser does not reach games on the Ultra low latency path,
    so it changes music and games differently.
  - If it is switched on while the Speaker EQ runs, the Speaker EQ switches
    itself off and asks for Restore. The worker now notices that at its next
    complete check, so both can work together for up to about a minute
    first. It was three seconds before.
- Checked on test build 0.13.5, which has the same code: Pocket DS, Pocket
  S2 Pro, Pocket FIT Elite, Pocket ACE, Pocket EVO and the Pocket DMG on
  firmware 0708 and 0303.
- Not checked on this version: the Pocket S mini. The Speaker EQ part
  changed on every device, so a report from it is welcome.

Current limitations
- After headphones are pulled, the Equalizer page and the panel can still
  read \"Waiting for supported speaker playback\" although the curve is back
  on the speakers. Refresh EQ or any tap there reads it again. Every device
  except the Pocket DMG (0708) with Headphone EQ over USB on. A fix comes
  with the next version.
- The Headphone EQ over USB is on the Pocket DMG (0708) only. The other
  devices do not detect USB headphones and show no hint about it; the
  Speaker EQ is not affected by plugging them in or out.
- One curve serves all USB headphones. Bluetooth and 3.5 mm headphones have
  no EQ.
- The visualiser is on the Pocket DMG only.
- Pocket DMG: with a music player on Media, pulling USB headphones can still
  make the Speaker EQ ask for a restore. Restore on the Equalizer page
  brings it back. Seen once, on 26 December.
- Pocket DMG: after long use with several plug cycles, a game over USB
  headphones can land on Primary instead of ULL until the device is
  restarted. The panel's i shows the path. Seen on one day, cause not found.

The visualiser is drawn by projectM 4.1.8 (commit 4967dc0,
https://github.com/projectM-visualizer/projectm), an unchanged copy under
the GNU LGPL 2.1, shipped as its own library file. Its source is attached to
this release as projectM-4.1.8-source.tar.gz. The app's own code stays under
the MIT licence.

From 0.13.0
- New, Pocket DMG (0708), Headphone EQ over USB: a ten-band equaliser for
  USB headphones and USB adapters. It works in games and players alike, on
  Primary, ULL and Media. Marked as a trial.
- How to switch it on: on the Tweaks page turn on Headphone EQ over USB,
  then Apply selections and restart. After that the Equalizer page shows a
  choice Speakers / USB headphones, and follows the plug by itself.
- What it has: its own Headphone EQ switch, the same ten faders and presets
  as the Speaker EQ, your own presets shared with the speakers, and Preamp
  with Auto, Curve peak and Manual.
- What it costs: with the option on, the USB output runs at 24 bit instead
  of 32. The filter stage is passed over at 32 bit, so there is no way round
  that.
- Volume bar and tile: with USB headphones in, the EQ panel from the themed
  volume bar opens on the Headphone EQ, and the floating tile reads \"USB
  headphones\". The panel's i also names the path of what is playing: ULL,
  Primary or Media.
- New, Pocket DMG, Visualiser (experimental): music visuals drawn from the
  sound that is playing, opened with the Visualiser button on the Speaker EQ
  panel, also over a game. It needs your own folder of MilkDrop presets
  (.milk files), chosen on the Tweaks page.
- In the visualiser: a preset browser with folders, favourites and hidden
  presets, auto change, a sleep timer, a usage panel, and \"Visualisation
  Settings\" with a \"Controls\" screen that lists every button. A button
  combination of your choice can open it from anywhere while Themed volume
  bar is on.
- Fixed, all devices, Speaker EQ switching itself off after headphones are
  pulled: when headphones were unplugged during a game, the Speaker EQ could
  answer \"Active speaker route is not supported\", switch itself off and
  ask for a restore. It now carries on. Checked with USB headphones on the
  Pocket DMG and with 3.5 mm headphones on the Pocket S2 Pro and FIT Elite.
  Bluetooth headphones disconnecting during a game: not tested yet.
- Changed, all devices, the Equalizer panel from the volume bar: it opens at
  once and fills in what is playing a moment later, instead of waiting. A
  Preamp button sits before the presets.

From 0.12.0
- New, seasonal themes: eight Christmas themes join the eight you know.
- How to find them: open Settings, tap Theme, then tap Seasonal themes at
  the bottom of the list. Pick one and it is applied at once. Classic in the
  same place takes you back to the eight ordinary themes. The list you used
  last is the one that opens next time.
- What a seasonal theme changes: the colours of the whole app, a small
  Christmas tree with presents on the \"Audio Tweaks\" card of the Overview
  page, a little snowfall over that card each time you open the page, and
  the spectrum bars and faders on the Equalizer page in the theme's colours.
- Themed volume bar: with a seasonal theme the bar becomes a small picture
  that grows with the volume: a candy cane with a bow, a string of lights, a
  snowman, a Christmas tree with its star, Santa, a gingerbread man, a
  perfume bottle or mulled wine with a slice of orange. The step number is
  left out on these.
- Pocket DMG: the retro volume and brightness strips show the same pictures.
- After the update: the app offers Apply and restart once on every device.
  On the Pocket DMG that installs the seasonal strips; on the other devices
  it changes nothing.
- Nothing else changes: the eight ordinary themes look as they did, and the
  sound of every device is the same as in 0.11.0. A seasonal theme is only a
  look.
- Good to know: the snowfall is a short animation of about 20 seconds. With
  Android's \"Remove animations\" switched on it does not show.
- Fixed, all devices, Speaker EQ panel on the wrong tab: opened from the
  volume bar's EQ block, the panel could open on \"ULL\" while music was
  playing on Media. That happened when two paths were open at the same
  moment, for example a game in the background and a player. The panel now
  opens on Media while music plays, looks again when the app is busy for a
  moment, and says so in its status line when it had to choose.

From 0.11.0
- Pocket DMG, retro volume and brightness strips: the strip GameWindow draws
  on the right edge for the wheel now has the app's look, in the colours of
  your theme. The volume strip has an EQ label under it; a tap on it opens
  the Speaker EQ panel. The brightness strip has a sun.
- Pocket DMG, function picker: the list for choosing what the wheel does has
  the same panel, with pixel icons and pixel lettering.
- Pocket DMG, all eight themes: strips and picker follow the theme chosen in
  the app, and a change of theme shows at once.
- Pocket DMG, how to get it: switch on Themed volume bar on the Tweaks page,
  press Apply selections and restart once. After that, switching the bar off
  puts GameWindow's own strip and picker back at once, and switching it on
  brings the retro ones back. Restore and Remove everything from this device
  put GameWindow's own look back too.
- Pocket DMG, good to know: GameWindow still does the work. It changes the
  volume and brightness and decides where the strip sits and how long it
  stays; the app only changes how they are drawn. The look is made for
  GameWindow 1.5.110; with another GameWindow the bar covers GameWindow's
  strip as in 0.10.0, and GameWindow's own look comes back by itself if
  Ayaneo updates it.
- Not a Pocket DMG? You can still update: on the Pocket EVO, S mini, FIT
  Elite, ACE and S2 Pro the app works as in 0.10.0 and your selections stay.
  The app offers Apply selections and restart once after the update.
- Fixed, all devices, \"An earlier audio operation was cut off\": if the
  device was restarted at the very moment the app was working, every later
  step could answer with that message until the next restart, and the
  Speaker EQ was not put back in that time. The app now clears such a
  leftover by itself.
- Fixed, all devices, Speaker EQ from the volume bar: a tap on EQ, or volume
  up and down together, opened nothing on a device where the floating tile
  had never been switched on. Switching the bar on now gives the app
  Android's \"display over other apps\" permission, and a tap on EQ gives it
  if it is still missing.
- Updates: when an update of the app changes only the strip's pictures, the
  app offers Apply and restart as for any other change.

Ayaneo can ship a different GameWindow file under the same version number:
the app checks the exact file, so a new one needs an update of this app.

From 0.10.0
In short: 0.10.0 brought the themed volume bar to every supported device,
let it open the Speaker EQ, and made the app work again after Ayaneo's
December update.

Works again after Ayaneo's AYASettings 1.1.118 update
That update installs a new GameWindow on the Pocket DMG, EVO, S mini, S2 Pro
and ACE. Version 0.9.0 does not know that file, so it shows the device as
"not supported" after the update. This version accepts it. After updating
the app, open it once; if the Equalizer page says the speaker filters need
restoring, press Restore filters.

Themed volume bar on every supported device (experimental)
The bar was on the Pocket S2 Pro only. It is now offered on the Pocket S
mini, ACE, EVO, FIT Elite and both Pocket DMG firmwares too. It is still off
until you switch it on: Tweaks page, "Volume bar", Themed volume bar.

Speaker EQ from the volume bar
- The bar has a small EQ block at its end. Tap it and the Speaker EQ panel
  opens over the game or player, without the floating tile.
- Pressing volume up and volume down together does the same.
- The panel opens on the path that is playing. A tap on i, beside "On",
  shows what is playing.
- The bar now stays for 3 seconds, so there is time to reach the block.
- The bar and the EQ block are centred together, and the bar is shortened
  on a low screen so both fit.

Pocket DMG: the bar works differently
The DMG has no volume keys. Its dial belongs to Ayaneo's GameWindow, which
changes the volume itself and always draws its own volume strip on the right
edge. GameWindow has no setting to switch that strip off, and Android gives
the dial's presses to GameWindow whatever the app does. So on the DMG:
- The bar appears whenever the volume changes, and always sits on the right,
  exactly over GameWindow's strip to hide it. There is no Position choice.
- GameWindow's strip can flash for a moment at the first step, before the
  bar covers it.
- When the dial is set to something other than volume (brightness, for
  example), you see GameWindow's own strip.
- The Speaker EQ panel opens by tapping the EQ block. The two-key shortcut
  does not exist on the DMG.
- If the bar was already on before you update the app, switch it off and on
  once, or restart.

Fixed
- A device that had become "not supported" could show "Speaker EQ needs
  restoring" with a button that could not do anything. The app now says to
  restart the device to get the original speaker filters back, and offers
  the button only where it works.

From 0.9.0
In short: 0.9.0 added the Pocket S2 Pro and, on that device only, a
volume bar in the app's own look. The sound of the other devices did not
change. The small helper program behind the Speaker EQ was new on every
device, because it had to learn the S2 Pro; on the others it does the same
as before.

Pocket S2 Pro (testing), firmware 01.00_20251126_private_user
- Speaker EQ for games and for music, with the spectrum bars.
- The Tweaks page: the three software expander switches, the volume curve,
  Exact volume, Game audio path, 24-bit output and the speaker idle
  detector.
- Disable factory cuts. The S2 Pro's speakers are tuned thin at the
  factory, with bass cuts for games and a tuning filter for music. This one
  switch removes them all, so you start from a flat sound and shape it
  yourself with the Speaker EQ.
- Remove Media volume reduction takes away the factory -4.5 dB on music and
  video.
Support is marked "testing", like the S mini, FIT Elite and ACE: it was
tested on one device.

Themed volume bar (Pocket S2 Pro only, experimental)
Press a volume key and, instead of Android's volume panel, you get a slim
bar in the colours of your theme, with one block per volume step and the
step number in the current block.
- It is off until you switch it on: Tweaks page, "Volume bar", Themed
  volume bar.
- Position puts it at the top, bottom, left or right of the screen.
- Holding a volume key keeps stepping.
- It only replaces the panel for media volume. Calls and other volume types
  still show Android's panel.
Three things to know:
- How it works. Android only lets an app see the volume keys through an
  "accessibility service". The app's service gets every key press, acts on
  volume up and volume down, passes every other key on unchanged, and
  stores nothing.
- Updating from a file. If you install a new version from an APK file while
  the bar is on, switch the bar off first and on again afterwards. Updating
  from inside the app (Settings, Updates) needs nothing.
- If the switch asks for a restart, restart once and switch it on again.
  Android sometimes only notices the service after a restart.

On all devices
- "Ayaneo Audio Tweaks volume bar" is listed in Android's Accessibility
  settings on every device. Outside the Pocket S2 Pro it has no use. The
  service is built to switch itself off there, and on a Pocket DMG Android
  did not let it be switched on at all.
- "Restore original settings" and "Remove everything" also switch the
  volume bar off.

Tested
- Pocket S2 Pro: all tweaks applied and verified after a restart, Speaker
  EQ on and off, the spectrum bars, a game returning from the background
  with no pop, switching the game audio path from Ultra low latency to
  Primary, low volume steps, the volume bar in all four positions, and
  Restore original settings, Remove everything and a fresh install.
- Pocket DMG (0708 and 0303), Pocket EVO, Pocket S mini, Pocket FIT Elite
  and Pocket ACE: 0.9.0 installed over 0.8.1 on each, and everything works
  as before.
- On a Pocket DMG the Accessibility entry was tried by hand: Android
  refused to switch it on as a restricted setting, also after "Allow
  restricted settings".

From 0.8.1
- Fixed: with "Exact volume for low latency games" on, a game coming back
  from the background popped on the speakers of the Pocket DMG, EVO, S mini
  and ACE. The switch now also loads a speaker calibration whose low latency
  volume stage does not open at full level. If the switch is on, press Apply
  selections and restart once after the update. Listened to with this
  version on a Pocket DMG (0708 and 0303), EVO, S mini and ACE: no pop on
  any of them. The Pocket FIT Elite never popped and is unchanged. Nothing
  changes for anyone with the switch off.
- Settings export: Export (Settings, Share presets and settings) can add
  "App settings" (theme, text colour, the Settings switches, Delay EQ
  writes, the bars' level and Bars follow volume, the update check) and
  "Tweaks choices" (what is set on the Tweaks page). On import the app asks
  before it uses them. Tweaks choices load only on the same device model and
  firmware build and are refused anywhere else; loading them only sets the
  page's controls, and nothing changes until Apply selections and a restart.
- Updates: "Daily check at" sets the hour of the daily check behind "Notify
  me about updates", noon unless changed. Android runs it once the
  device is awake and online after that hour.
- Equalizer page: your own presets are listed before the built-in ones, as
  in the overlay panel.
- Fixed: the Equalizer page showed the Speaker EQ as off after a restart
  although it was on. It happened when the app was opened in the first
  seconds after the restart, before the EQ was switched back on; the page
  never looked again. It now reads the EQ again when the switch-back ends,
  and says "Coming back on after restart…" until then. In every version
  with "EQ back on after restart".
- Overview: one box and one button. What the device needs next (Apply and
  restart after an update, Apply selections when the module lost the saved
  tweaks, Restart device now after Apply) is the button of the status box,
  in place of Refresh, with the reason above it. The second "Restart
  required" card is gone. After an update the box says that the app was
  updated, not "Saved tweaks are not loaded".
- Overlay EQ panel with the controller: the first D-pad press lands on the
  31 Hz fader, not on the On switch, and also when Android is in key state
  as the panel opens (seen on a Pocket S mini after a restart: the focus
  sat unseen on the close mark). The close mark is touch only now; B
  closes the panel. Checked on the Pocket S mini only.

Changed defaults
- Navigation sounds are off and Free navigation is on. Delay EQ writes is 2
  seconds. Bars follow volume is off. These also change on an existing
  install where that control was never touched; a control you have set keeps
  your setting.
- Preamp: a Speaker EQ that was never set (off, flat, Auto) starts on Curve
  peak. With a flat curve that sounds the same. A set EQ keeps its choice.

Removed
- The starter Magisk ZIP. The app writes its own module on Apply selections,
  so nothing needed it. A starter module that is installed can stay.

From 0.8.0
- Pocket ACE (testing), firmware 01.00_20250728_private_user: the tweaks,
  Speaker EQ on Primary, ULL and the three Media paths, Game audio path,
  Exact volume and a custom volume curve. The firmware's own volume curve is
  kept, so there is no recommended curve. Speaker EQ, the expanders, ULL
  bass and Media gain were read back from the DSP on the device.
- Spectrum bars behind the EQ faders, on the Equalizer page, in its
  full-screen editor and in the overlay panel. Off by default; the switch is
  in the Equalizer page's settings. On every supported device. A small root
  helper reads the speaker DSP's own copy of what goes to the speaker, so
  music, Primary games and ULL games all show, with the EQ already in the
  sound. Nothing is recorded or saved, and the app asks for no audio
  permission. The bars run only while they are on screen.
  "Bars level" sets how sensitive the bars are, from -16 to +16 dB.
  "Bars follow volume" (on by default): the bars rise and fall with the
  volume. Off, they show the music at the same height at every volume step.
- Controller in the EQ panel (Equalizer page, Floating route status): off by
  default. On, the overlay EQ panel takes the controller while it is open:
  the D-pad moves between the chips and faders, A picks a fader up, B closes
  the panel. The game gets the controller back when the panel closes; some
  games pause or stop their sound meanwhile.
- Text colour (Settings, below Theme): Tinted, the new default, White (the
  text of earlier versions) or High contrast. After the update the text is
  Tinted unless you pick White.

Improved
- The overlay EQ panel follows Delay EQ writes, as the Equalizer page does,
  and marks the preset the faders match.
- The EQ faders are calmer: a darker fill and a smaller knob, so the bars
  behind stay readable. The touch area is unchanged.
- When the original speaker filters need putting back, a notice with a
  Restore filters button appears right under the Speaker EQ switch, Overview
  says so, and the Equalizer entry in the menu is marked.
- "Restore original settings" asks before it runs, like Remove everything.
- The menu on the left is taller, and the pages beside it line up with it.
- Changing the theme no longer writes or reads the Speaker EQ again.
- Pocket FIT Elite: spectrum bars as on the other devices.

Fixed
- An audio step cut off by a restart or power cut could leave its lock
  behind. Speaker EQ then showed "not supported", and Apply, Restore and
  Remove everything failed until a folder was removed by hand (also in
  0.7.0). A lock from before the last restart is now cleared by itself.
- A hard power loss in the first minute after the app's folders were made
  could empty a file the app needs, after which Apply, Restore and Remove
  everything refused. The files are now flushed to disk and repaired.
- Apply flushes its files before the module is enabled, and a failed start
  leaves the EQ worker running.
- Equalizer page: a fader change still waiting its Delay EQ writes time is
  sent when the app is left or the theme changes; the sample is not closed
  in the middle of an EQ write; a refused read no longer locks the faders.
- A theme or text colour is not changed while Apply, Restore or a check is
  running.
- Picking a theme or text colour with the controller no longer sends the
  selection to the menu and back.
- Texts: the Speaker EQ "not supported" lines name every supported device.

Known issues
- With "Exact volume for low latency games" on, a game coming back from the
  background could pop on the speakers (fixed in 0.8.1).
- Android's own limit, seen on the EVO: while Android's screen recording is
  on, a ULL game plays on Primary instead and gets that path's sound and EQ
  curve.

Tested on a Pocket DMG (0708 and 0303), Pocket EVO (0708), Pocket S mini
(0123), Pocket FIT Elite (0409) and Pocket ACE (0728).

From 0.7.0
- Pocket FIT Elite (testing), firmware 01.00_20260409_private_user: the
  tweaks, Speaker EQ on Primary, games (ULL) and Media, Game audio path and
  Exact volume. The Primary and ULL expanders are read live from the DSP.
  Limit: Speaker EQ in games works only while at least one calibration tweak
  is applied (the three Software expander switches, Disable Primary bass cut
  or Remove Media volume reduction). The game path has no filter stage in the
  factory calibration; the app adds one to its own calibration file. With
  none of the five on, the EQ still works on Primary and Media. No speaker
  idle detector and no 24-bit output on this device; its bass cut is on the
  Primary path, so the switch reads Disable Primary bass cut.
- Speaker EQ over games: the floating route tile has an EQ button that opens
  the Speaker EQ over the game or player, by touch only, with a see-through
  cover so no touch reaches the game. All paths or one path (Primary, ULL,
  Media), on/off and the presets, your own first. Save, beside the path
  chips, stores the curve as "Custom 1", "Custom 2" and so on (rename it on
  the Equalizer page); the same curve is not saved twice. Opening the panel
  and writing a change each take about 10 seconds: the moving mark and a
  "Reading..." or "Writing..." line show meanwhile, so give it a moment.
- Show overlay needs no trip to Android's settings: the app allows the
  floating tile and its notification through root. If root refuses, Android
  asks as before.
- Pocket DMG after Ayaneo's AYASettings 1.1.117 update: the GameWindow
  1.5.110 it installs is accepted (the exact file; its equalizer code was
  compared with 1.5.66, and only its start-up read of the Ayaneo Equalizer
  switch changed, a fix). With 0.6.5 a DMG with this update shows as
  unsupported. The Pocket EVO got AYASettings 1.1.115 with the old
  GameWindow, which was already accepted.
- After an app update, Overview says "The app was updated. Apply and
  restart." while the tweaks still run the previous version, and its Refresh
  button becomes Apply and restart: it applies your saved choices, then
  offers the restart.
- When Speaker EQ was left on but could not be switched back on (the device
  became unsupported, Ayaneo's own Equalizer is on, or root or audio was not
  ready after a restart): the Speaker EQ tile turns to the warning colour
  ("Off - could not be switched back on"), the Equalizer page gives the
  reason, and after a failed restore at restart one notification says so.
- Remove everything (Tweaks page, Recovery): restores first, then removes the
  app's module, saved choices, backups, Speaker EQ helper and any staged
  update, and offers to uninstall the app (Android asks to confirm). If you
  keep the app, it clears its own data. Restore and uninstalling alone leave
  those root files in place, so a reinstall found the old curve and EQ.
- Preset files name the device model and firmware they were made on.
  Importing shows the result in a dialog, closed with OK, naming the source
  and noting another device or firmware. Older versions ignore that line.
- Verify tweaks also lists Speaker EQ, the volume curve, Exact volume and
  Game audio path in its result.
- Playing the sample updates the Overview tiles with what it reads from the
  DSP.
- Plainer tile words: "On - set successfully", "Off - set successfully",
  "Set, but the DSP disagrees", "Factory", "Not verified".
- Export compatibility report shows "Collecting... about a minute" on its own
  button while it works.
- The route tile keeps its last answer while the Speaker EQ is written or the
  audio backend is busy, and says "out of date" only after 30 seconds.
- Navigation sounds stay silent while another app is playing, so opening the
  app over a music player no longer pops the speaker or reloads the Speaker
  EQ.
- The ULL sample starts after a second of silence, as a game does, so the
  click of the low-latency path opening is gone on the older devices.
- The sample on the Equalizer page stops when another page is opened.
- The route tile no longer shows "Another audio check is running" for a long
  while after an EQ change.
- Verify tweaks no longer reports "no playback" for a path an earlier step
  did reach.
- The Restart button's volume safeguard now also works on the Pocket S mini.
- An Apply that was killed or lost power is undone at the next Apply;
  Restore also clears it.
- After a firmware update, the module's audio files are left unmounted at
  boot until the tweaks are applied again.
- In-app updates are staged in a root-only folder.
- The starter Magisk ZIP accepts the Pocket S mini and carries Magisk's
  standard installer files.
- The Speaker EQ helper opens its settings folder with the correct Android
  ARM64 flags (they were x86 values; the FIT Elite's storage refused them,
  the others accepted them by chance).

From 0.6.5
- Verify tweaks needs nothing playing any more. It plays the app's sample,
  muted, on Primary, ULL and Media in turn (about 4 seconds each, about 16
  seconds in all), reads the DSP during each, and then checks 24-bit output,
  the idle detector and the volume curve. A short window explains this
  first; the page shows each step and ends with one line per path. Where
  games use the Primary path (DMG 0303, or the S mini set to Primary), the
  ULL line says so. Checked on the Pocket S mini.

From 0.6.4
- Live readback of every tweak tile: during playback the Speaker EQ helper
  now also reads, read-only, each path's expander and the Media gain blocks
  from the DSP. The expander tiles and the Media gain tile (now on the EVO
  too) say "read from DSP" once that path has played. Checked on the Pocket
  S mini, Pocket DMG 0708 and 0303, and Pocket EVO, on every speaker path.
- Pocket S mini: the ULL bass cut and Media gain tiles are read from the DSP
  as well (they were not before), through the game path's filter stage.
- Tapping an Overview tile opens the Tweaks page at that tweak's own option.
- The Tweaks page introduction sits in a card with its own title.
- Custom volume curve: fifteen vertical faders side by side, so the whole
  curve fits on the screen, with - and + for the selected step. New Keep
  shape switch: moving a step moves the steps between it and the first and
  the last step in proportion; lowering step 15 brings every step above
  step 1 down by its share, and step 1 stays.

From 0.6.3
- Pocket S mini (firmware 0123, GameWindow 1.5.106), marked testing: every
  tweak, and the Speaker EQ on Primary, ULL and Media, as on the DMG and EVO.
  Its game (Primary) path has a factory bass cut and a -6 dB pregain; Disable
  ULL bass cut and Remove Media volume reduction remove them too. The Ayaneo
  Equalizer start-up bug was not seen on the S mini; keeping the Ayaneo
  Equalizer off is still recommended. A device with an earlier S mini test
  build applied is recognised: Apply selections and restart once.
- Exact volume (experimental): switches for music playback and for low
  latency games, with their own Overview tiles.
- Game audio path (experimental): Ultra low latency or Low latency (Primary)
  for games that ask for the fastest output, such as GameNative, on every
  supported device. The firmware's own choice is the default.
- The Tweaks page now comes before the Equalizer page.
- Speaker EQ on hi-res (88.2-192 kHz) and mono music on the direct PCM and
  compressed offload Media outputs.
- Live tiles: the ULL bass cut tile, and the Media gain tile on the DMG, are
  read from the DSP during playback.
- Preamp Curve peak mode: lowers the level by the curve's highest point, so
  boosts cannot clip and less level is lost than with Auto.
- Touching a fader's cap selects that band for the controller.
- Delay EQ writes: Off to 10 seconds while you keep editing.
- In-app updates: Settings > Updates checks GitHub, downloads and checks the
  release, and installs it after you confirm. Optional daily notification,
  off by default. The app contacts GitHub only for this and sends no
  personal data.

From 0.6.2
- Pocket EVO held sideways: the pages now fill the whole width beside the
  menu. On its 1920 x 1080 screen they used to stop short, with wide empty
  bands on both sides; they now keep the same gaps as on the Pocket DMG.
- On the Overview page the header card and the state tiles now line up with
  the cards below them: the header has the same frame and shadow as a card.
- On the touch screen, a long press on a control opens the same explanation
  as Y on a controller. Faders and sliders are not affected, and the
  controller works as before. "Explain with Y" in Settings switches both.
- Tested on a Pocket EVO and on a Pocket DMG with firmware 0303: both work.

From 0.6.0
- Speaker EQ on the Pocket DMG with firmware 0303. It has the same audio
  libraries and the same filter calibration as 0708, so the EQ works the same
  way there. Checked read-only on a 0303 device with nothing playing; no EQ
  change has been written on 0303 yet and nothing has been heard there.
- The preset rows no longer scroll sideways: on the Pocket DMG "V-shape" was
  cut off and "Smooth" out of view. The built-in presets, your own presets
  and the saved volume curves now go on in a second line.

From 0.5.9
- Fixed: the Speaker EQ went off with "Playback changed during the check" and
  Refresh EQ did not bring it back. When a Media stream starts while a Primary
  stream plays, the device reconnects the Primary stream and sets its filters
  back to the factory sound; the EQ helper then refused that stream for as
  long as it stayed open. The helper now follows the reconnected stream, and
  the EQ worker writes the curve again within a few seconds.
- With navigation sounds on, a Media sample starts a few seconds after the
  press: the app closes its own silent Primary stream first, so the sample
  does not cause that reconnect.
- Remove Media volume reduction is now also on the Pocket DMG with firmware
  0303 (same -4 dB gain block and -6 dB pregain). Not yet loaded or heard on
  a 0303 device.
- The Y explanation of the Media gain tile no longer says Pocket EVO only.

From 0.5.8
- For testing on the Pocket DMG (firmware 0708): Remove Media volume
  reduction, under Factory DSP on the Tweaks page. The factory tuning plays
  the Media path about 10 dB below games (a -4 dB gain block and a -6 dB
  pregain); the switch sets both to 0 dB. Off by default. Needs Apply
  selections and a restart, also to switch it off. Not yet heard on a device.
- Without that switch, the sample music is 4 dB louder on the Media path.
- Starting and stopping the sample quickly could leave the Speaker EQ off
  with "The previous EQ change did not finish". Stop sample now silences the
  sample at once and closes its stream when no EQ change can be under way,
  and an EQ change made right after a stream closed waits a few seconds.

From 0.5.7
- The sample music plays on each speaker path. It follows the path being
  edited: Primary (and All paths) as a native game plays, ULL as a low-latency
  (MMAP) game plays, Media as a music player plays. The line beside the button
  names the path the app found the sample on, or says that Android gave it
  another one. ULL uses a small native library new in this release.
  The ULL and Media samples are untested on a device.
- While the app waits for the device, the faders of the mark at the top of
  the menu move, also beside the title of the full-screen editor.
- Play sample has one size: as wide as the buttons above it on the page, and
  the same for Play and Stop. Starting the sample hides the route overlay.

From 0.5.6
- Fixed: "Restart required" that came back after every restart, seen after the
  app's module was removed in Magisk and the starter ZIP installed. The app
  now says "Saved tweaks are not loaded" and offers Apply selections; one
  restart after that loads them.
To update, install the APK over the old one and leave the module in Magisk
alone. Magisk shows the
version you last pressed Apply selections with, and the next Apply renews it.

From 0.5.5
- Sample music: "Play sample" on the Equalizer page and in the full-screen
  editor plays a short looping tune made by the app, 1990s sound-card style,
  with a real bass line, so the EQ can be heard without a game or a player.
  It plays on the Primary path only; ULL and Media samples are not included
  yet. Listened to as a WAV file on a computer; not yet played through the
  app on a device.
- "+ Save" in the full-screen editor.
- Export asks which EQ presets and volume curves go into the file.
Checked in an emulator only.

From 0.5.4
- Fixed: with a controller, switching the Speaker EQ on or off threw focus to
  the menu and back. Buttons, switches and choices now keep focus while their
  request runs; they are dimmed and ignore presses until it has finished.
  Checked in an emulator only.

From 0.5.3
- Fixed: in 0.5.2 the Speaker EQ switched itself off while the app was in use
  and had to be turned on again by hand. The app's own navigation sounds made
  the speaker's Primary path start and stop, which the EQ helper cannot work
  through. The app now keeps that path open with silence while it is on screen
  and sounds are on. Switching Navigation sounds off in Settings makes the app
  silent, as before 0.5.2.
- The background EQ worker looks again (up to four times, three seconds apart)
  when playback starts or stops at the moment it looks, if it had not written
  anything yet. Before, it switched the EQ off.
If 0.5.2 left the Equalizer page saying "The previous EQ change did not
finish", tap Restore filters once, then switch the Speaker EQ on again.

From 0.5.2
- Controller: the page menu and the page are separate. A on a menu entry opens
  the page at its top, B goes back to the menu, B on the menu asks before
  leaving. Left and right stay in their row; up and down go straight up or
  down. "Free navigation" in Settings lets left and right cross over as well.
- Y explains the control in focus in a pop-up (can be switched off).
- Retro sounds for moving, sliders, apply, cancel and back. They follow the
  media volume and can be switched off.
- A Settings page: Theme (moved from Overview), sounds, Y explanations, free
  navigation, the list of controls, export and import of your presets.
- Changing the theme no longer checks the device again.
- Full screen for the Speaker EQ, with longer faders.
- Export and import of your own EQ presets and volume curves as a text file.
  Importing adds to your lists and replaces nothing.
- Tweaks: Apply selections offers to restart now or later. Everything on that
  page loads at the next restart, except the Ayaneo Equalizer card, which
  works as soon as you apply.
- Diagnostics: Check route and Verify tweaks in one card, both results on the
  page, and neither locks out the other.
- The compatibility report also collects the vendor audio libraries the
  Speaker EQ depends on, this app's module state and saved choices, and the
  app's own status, settings, presets and session log.
- Attention text uses the theme's own colour and no longer amber.
- A new icon: five equaliser faders with no frame, shaped by the launcher.

Experimental speaker EQ: Pocket DMG 0708 and 0303, Pocket EVO 0708, Pocket
S mini 0123 (testing). Disable
the Ayaneo Equalizer first (Tweaks page). Opening or installing never enables
it. On DMG 0303 it is new in 0.6.0 and has not been heard yet.

0.5.2 was installed on a Pocket DMG (0708), where its sounds switched the
Speaker EQ off; the cause was read from that device. The fix for it (0.5.3)
was checked with the offline test suite and an emulator only and has NOT run on a DMG or EVO
yet: if the EQ still switches itself off, turn Navigation sounds off in
Settings. Y and B were checked in an emulator with injected key events; if
AYANEO controller mode sends other keys for them, they will not respond in
that mode. The presets are untested starting points.

Ayaneo-Audio-Tweaks-{version}.apk
Fresh installs start with every fix switch OFF and EQ set to Use AYA Settings.
Installing or opening the app leaves stock audio untouched. Existing users keep
their own saved selections when updating; this release imports nobody else's.

To enable fixes: open Ayaneo Audio Tweaks, grant Magisk root, choose your
options on the Tweaks page, press Apply selections, then restart when prompted. The APK creates or replaces
its Magisk module automatically. Releases up to 0.8.0 also carried a starter
Magisk ZIP; it is gone, because nothing needed it. A starter module that is
already installed can stay: the first Apply selections replaces it.
Recommended labels are suggestions; they do not turn switches on automatically.

New optional factory DSP switches (experimental, default OFF):
- Disable ULL bass cut: bypasses the factory bass shelf on both speakers and
  both ULL instances on supported DMG/EVO profiles. Ayaneo EQ is separate.
- Remove Media volume reduction (EVO 0708 and DMG 0708/0303): on the EVO it sets
  the shared Media -10 dB, deep buffer -4 dB and offload -3 dB Gain blocks to
  0 dB; on the DMG the Media -4 dB Gain block and -6 dB filter pregain. These
  are overall volume reductions, not bass cuts. These paths become louder at
  the same step.
Both choices require Apply selections and restart, including when turned off.
They persist across new playback sessions and combine with the expander choices.
Our ten-band EQ's Off/flat settings retain the selected factory DSP baseline.
Compressors, limiters, other routes and hardware protection remain unchanged.
The EVO live ULL bypass sounded good in the user's latest test; persistent reboot
behavior, DMG listening and Media gain removal need device validation.

Supported device profiles (exact model, type and firmware required):
- Pocket DMG / AR02: 01.00_20250708_private_user (0708)
- Pocket DMG / AR02: 01.00_20260303_private_user (0303, March 2026)
- Pocket EVO / AR07: 01.00_20250708_private_user (0708)
- Pocket S mini / AR16: 01.00_20260123_private_user (0123, Testing; GameWindow 1.5.106, or
  the 1.5.110 from AYASettings 1.1.118)
- Pocket FIT Elite: 01.00_20260409_private_user (0409, Testing)
- Pocket ACE / AR06: 01.00_20250728_private_user (0728, Testing)
- Pocket S2 Pro: 01.00_20251126_private_user (1126, Testing)
- Pocket DS / AR11: 01.00_20261226_private_user (1226, Testing; GameWindow 1.5.15 and
  the Ayaneo home app 1.0.125)
The app verifies each profile's own audio files and the inspected AYA GameWindow
APK before applying fixes. Files mixed between devices or builds are rejected.

0303 support is new and needs playback/reboot feedback from users. Its expander
patches use the 0303 calibration and preserve that build's DSP gain/ramp settings.
Its existing output routing is retained; app-to-path examples may differ from
0708 because 0303 removed the MMAP output routes. The recommended volume curve is
already built into 0303. In Recommended mode, Fixed Volume Curve shows "Already
provided by this firmware" and is unavailable; no redundant overlay is installed.
Custom mode enables the switch and installs the selected custom curve.

EVO support is new and needs playback/reboot feedback. Its separate calibration
preserves EVO tuning and covers both speakers across all three media processing
paths. The three expander switches remain independent. EVO's speaker Music curve
is mute, then -56 dB to 0 dB in even 4 dB increments; its maximum is 1 dB below
stock. EQ disable/startup-repair options are the same as DMG; removing EQ can
separately remove its attenuation. Mixer and output-format controls are optional.
Amplifier NG2 and hardware companders are not disabled by the expander switches.

Supported DMG and EVO profiles also offer an optional custom speaker Music curve:
15 strictly increasing audible levels within -96 to 0 dB, set with sliders,
with position 0 kept mute. The maximum may be any value up to 0 dB. Apply selections and restart to
load it. The other stream/device curves and independent fix choices are retained.

For other firmware: grant root, open Diagnostics, and select
Export compatibility report. Save and share the ZIP for review. This works on
unsupported firmware and does not apply fixes. Playback is optional; an export
while the affected app is playing can provide additional active-path evidence.
The ZIP includes audio configuration files, GameWindow APKs and audio-state
metadata. It contains no recorded audio or personal app data and is not uploaded.

Existing users update with the APK and keep their selected fixes. To return to
stock first, use Restore original settings in the APK and restart.

SHA256SUMS verifies the release files.
"""
    (destination / "README.txt").write_text(notes)
    release_files = [apk, destination / "README.txt"]
    (destination / "SHA256SUMS").write_text("".join(
        f"{digest(path.read_bytes())}  {path.name}\n" for path in release_files
    ))
    for path in release_files:
        print(f"{path}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
