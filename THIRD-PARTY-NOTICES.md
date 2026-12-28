# Third-party notices

Ayaneo Audio Tweaks is under the MIT License (see `LICENSE`). Two things in it are by others and keep their own licences: the visualiser's library and the interface typeface.

## projectM (the visualiser's library)

- **What it is:** [projectM](https://github.com/projectM-visualizer/projectm), the open MilkDrop engine. It draws the visualiser on the Pocket DMG.
- **Version:** 4.1.8, commit `4967dc003e5206d7df3ff447287f7609c47d2343`, unchanged.
- **Licence:** GNU Lesser General Public License, version 2.1. The full text is in [`licenses/projectM-LGPL-2.1.txt`](licenses/projectM-LGPL-2.1.txt), projectM's own copyright notice in [`licenses/projectM-COPYING.txt`](licenses/projectM-COPYING.txt). The same licence text is inside the APK under `assets/licenses/`.
- **How it is shipped:** as its own library file, `lib/arm64-v8a/libprojectM-4.so` in the APK (`app/src/main/jniLibs/arm64-v8a/libprojectM-4.so` in this repository). The app only calls it; none of its code is mixed into the app's own code.
- **Its source:** every release that carries the library has the exact source it was built from attached as `projectM-4.1.8-source.tar.gz`, on the [releases page](https://github.com/mrdidit/ayaneo-audio-tweaks/releases). It is the upstream source at the commit above, with its submodule, and nothing else.
- **Building it yourself, or swapping it:** `tools/build_visualiser.py` builds the library from that source with an Android NDK and puts it in place; `tools/build_apk.py` then builds the app with it. To use a changed projectM, change the source, run the two scripts and install the result. An app built this way is signed with your own key, so Android will not install it over the released app: remove that one first.

### Parts that projectM builds in

projectM's source carries four small parts by others. They are built into `libprojectM-4.so` as projectM ships them.

| Part | By | Licence | Text |
| --- | --- | --- | --- |
| projectm-eval | The projectM Team | MIT | [`licenses/projectm-eval-MIT.md`](licenses/projectm-eval-MIT.md) |
| hlslparser | Unknown Worlds Entertainment, Inc. | MIT | [`licenses/hlslparser-MIT.txt`](licenses/hlslparser-MIT.txt) |
| SOIL2 | Jonathan Dummer, fork by Martin Lucas Golini; with stb_image by Sean Barrett | Public domain, as its files say. One file in it, `etc1_utils`, is Copyright 2009 Google Inc. under the Apache License 2.0 | [`licenses/Apache-2.0.txt`](licenses/Apache-2.0.txt) for `etc1_utils` |
| glm (OpenGL Mathematics) | G-Truc Creation | The Happy Bunny License or the MIT License, as [its own repository](https://github.com/g-truc/glm) states. The copy inside projectM has no licence file of its own | see its repository |

The source archive on the release holds all four as projectM carries them, with every notice their files contain.

## Jersey 15 (the typeface)

The interface typeface is Jersey 15, under the SIL Open Font License 1.1. The licence text is in the APK next to the font, and in each of the small overlay packages the app installs on the Pocket DMG.

## MilkDrop presets

No presets come with the app. The visualiser shows presets from a folder you choose, and those files are yours to answer for.

## AYANEO's audio files

The factory audio files kept in this repository for the build and the tests remain AYANEO's and are not under the MIT License. The README's License section names them.
