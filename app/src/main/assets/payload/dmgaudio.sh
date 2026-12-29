#!/system/bin/sh
# Pocket DMG / EVO / S mini / FIT Elite / ACE / S2 Pro / DS audio controller. Run in Magisk's mount-master namespace (su -mm).
# Only the explicit apply/restore/reboot/daemon commands modify device state.
set -u
umask 077
PAYLOAD=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
BASE=/data/adb/dmg_audio_fix
STATE=$BASE/state
MODULE=/data/adb/modules/dmg_audio_fix
ROLLBACK=$BASE/apply-rollback
# The starter ZIP's module before Magisk moves it at the next start, and the in-app update folder.
PENDING_MODULE=/data/adb/modules_update/dmg_audio_fix
UPDATE_DIR=/data/adb/dmg_audio_fix_update
OWNER=dmg_audio_fix_v1
SHARE=ayaneo/share/equalizer_enabled
SENTINEL=ayaneo/setting/equalizer_enabled
VENDOR_VOLUME=/vendor/etc/audio_policy_volumes.xml
# The volume table the output policy includes. The Pocket S2 Pro reads its AR10 variant.
TABLE_REL_DEFAULT=vendor/etc/default_volume_tables.xml
TABLE_REL=$TABLE_REL_DEFAULT
VENDOR_TABLE=/$TABLE_REL
# Vendor files the options replace, relative to / (Magisk overlays them under
# system/). The kalama devices share these paths; the FIT Elite has its own.
MIXER_REL_KALAMA=vendor/etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml
PRIMARY_REL_KALAMA=vendor/etc/audio/sku_kalama_qssi/audio_policy_configuration.xml
ACDB_REL_KALAMA=vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb
RM_REL_KALAMA=vendor/etc/audio/sku_kalama/resourcemanager_kalama_qrd.xml
MIXER_REL=$MIXER_REL_KALAMA
PRIMARY_REL=$PRIMARY_REL_KALAMA
ACDB_REL=$ACDB_REL_KALAMA
RM_REL=$RM_REL_KALAMA
# Payload names of the resource manager variants: <RM_ASSET>.<music|ull|both>.xml
RM_ASSET=config/resourcemanager_kalama_qrd
# kalama: audio_policy_configuration.<original|pcm8_24>.xml per policy directory.
# aidl (FIT Elite): audio_module_config_primary.<original|game_primary>.xml, 16-bit only.
PRIMARY_KIND=kalama
# The speaker mixer options (idle detector, quiet speaker) need the WSA codec
# path; the 24-bit option needs the kalama primary policy.
MIXER_SUPPORTED=1
PRECISION_SUPPORTED=1
VENDOR_MIXER=/$MIXER_REL
VENDOR_PRIMARY=/$PRIMARY_REL
VENDOR_ACDB=/$ACDB_REL
ACDB_DELTA=/data/vendor/audio/acdbdata/delta
VENDOR_RM=/$RM_REL
# PAL resource manager: stock, and the exact-volume variants that change only
# <config_volume> (tools/make_exact_volume_variants.py). Bit 1: direct PCM and
# compressed offload (music); bit 2: ULL/MMAP. Deep buffer and low latency are never listed.
RM_ORIGINAL=b5e115d0eedf689cfe27b2e10b2315cb5e68e3fa3c61a33221e92eaf2a625c10
RM_MUSIC=fd0ddb4b465cc94e4209e97078a40f6007bb274898d1f59db814abf3b666c99a
RM_ULL=90a28eed9e6a64f687168d83d10b4859412eb7a5fc4287b5d648d6685c0d9b11
RM_BOTH=f1c12983f31f062fd30ffb9690ba691325e989a044f662e543f3a7d981513eaa
RM_ORIGINAL_KALAMA=$RM_ORIGINAL
RM_MUSIC_KALAMA=$RM_MUSIC
RM_ULL_KALAMA=$RM_ULL
RM_BOTH_KALAMA=$RM_BOTH
# The same four files with 24 bit asked for on the two USB outputs: bit 4 of the same mask. They
# go with the USB headphone filter stage (calibration mask bit 64) and are known only where that
# stage exists, the Pocket DMG 0708: see usb_eq_supported.
RM_USB=dc592b483756cf2fad8ea04800d1628ea6ed34d714ab5851d716115c1c576265
RM_MUSIC_USB=9ba8eeec7b8db07c358381b044d3210d7f69cc043b3ef0b45c0c36a67e2ca932
RM_ULL_USB=93041a5b613f14c3d9519141c53357a3efaf5cf9606cce8e9d8cc68277f8f607
RM_BOTH_USB=b5efc19816b491dc5bdc7663a62a4c96bc355efac6fdb13540b7f2ee0394b6e6
EXACT_VOLUME_SUPPORTED=0
EXACT_VOLUME_REASON=
EXACT_VOLUME_MOUNTED_MASK=unknown
VOLUME_ORIGINAL=6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7
VOLUME_FIXED=1a896aa218c343b14cbebbe41fe2c9e1b22a273a19d4646c4aad62d034ed75e2
TABLE_ORIGINAL=2f393725cde400638434bdbd5af18d662393a8c826449819b3cf527fecbbe651
MIXER_ORIGINAL=fa5720736e0beaa105b93269226762448b4081cebc3958963c49f7577a87d988
MIXER_FIXED=fbf7c16193b28d27f1201cdf9b8c76696d717557ad4b407dbabf81c31e6ea2d6
MIXER_ORIGINAL_QUIET=9245cd286d10136f1ac0c8467c18c9458b19e9ec263bc72e5e696871a9607ed3
MIXER_FIXED_QUIET=497c49e96a5d43df8753d31d757eebd270b093dc0596b2ec7c6ed22148464922
PRIMARY_ORIGINAL=c3bbaf29e8e2260995182698cd518824e879fc4120b2401c4cec4ee6750d2c7d
PRIMARY_PCM24=86ab1c93fad5ff281b16ba71a23cefd6ca7822692dad46b3a0da9591df55579c
ACDB_ORIGINAL=5ea49e3636a83421e52a1eaaa201e59c4b915e9332924cbb283c6bb0da3eee1f
ACDB_EXPANDER_OFF=bdd200d0edff928c075122b02bc8ecf296c7e0adcb6824e24fcbf8660ba1d43a
# All runtime hashes are embedded: the boot worker does not need app assets.
ACDB_MASK_1=$ACDB_EXPANDER_OFF
ACDB_MASK_2=c7368c945e592dc42cd8de5a4e67802cc726b6079eb0f4e0913968f47104fb78
ACDB_MASK_3=8dd36e2b81fc15c430685862b2a36112310094f35af7fa10e259f05c9af330f1
ACDB_MASK_4=f9d8c4ada5ff0ed4e21110bf96c3624fb3f0c6e1770a974eef3cdeb3bb223431
ACDB_MASK_5=f673d7eac85c8e6bbefbd705f7165260d6476e7efd229a51c69d9029abfe1d8c
ACDB_MASK_6=639d3c8233054b839679871d27c3ef138a5435f97fef68fc00fc1b5670a14e81
ACDB_MASK_7=0975ec027af37bc0224cadbf2e244cbbd3721575b10b42c28258b69435e9ae03
GAMEWINDOW_HASH=20fdc4eff9baa84f6c62081a44b71dc573e0aa8e99dab22ca770a3bbfc260b77
# Keep boot workers self-contained: profile selection needs no APK assets.
VOLUME_FIXED_DMG=$VOLUME_FIXED
VOLUME_EXPECTED_DMG='-758 -53.263157895 -46.631578947 -40 -36.55 -32.525 -28.5 -25.05 -21.025 -17 -14.45 -11.475 -8.5 -5.95 -2.975 0'
VOLUME_EXPECTED=$VOLUME_EXPECTED_DMG
VOLUME_PROFILE_SUFFIX=
MIXER_PROFILE_SUFFIX=
MIXER_ORIGINAL_DMG=$MIXER_ORIGINAL
MIXER_FIXED_DMG=$MIXER_FIXED
MIXER_ORIGINAL_QUIET_DMG=$MIXER_ORIGINAL_QUIET
MIXER_FIXED_QUIET_DMG=$MIXER_FIXED_QUIET
GAMEWINDOW_HASH_DMG=$GAMEWINDOW_HASH
# GameWindow 1.5.110 (code 230), delivered with AYASettings 1.1.117 on the DMG 0708 on
# 2026-12-10. Its equalizer code is 1.5.66's apart from renamed obfuscated methods, except that
# it now reads the share key it observes at start (the 1.5.66 start-up defect is fixed): same
# settings keys, same observer, same DynamicsProcessing construction. Comparison:
# diagnostics/ayasettings-update-20261210/equalizer-compare.txt.
GAMEWINDOW_HASH_DMG_1110=2d0c2b61ed6edfe9081dade4fb1ef7edbcd32024d02d5c29f269cb46f78b2e22
# GameWindow 1.5.110 (code 230) as AYASettings 1.1.118 installs it over an older GameWindow:
# one and the same file on the Pocket ACE, DMG 0303, EVO, S mini and S2 Pro, each read on
# 2026-12-20. Its equalizer code is the accepted 1.5.110's line for line
# (diagnostics/pocket-ace-update-20261220/findings.txt). The DMG 0708 that was read kept its
# own 1.5.110; it accepts this file for a unit that is still on 1.5.66. Not the FIT Elite's.
GAMEWINDOW_HASH_1118=8ed43219929ac65328bc95a0628220154d350b2fef1cec1cd1a22e7c206beb90
# The Pocket DMG's wheel strip: pictures for the strip GameWindow shows when the wheel changes
# the volume or the brightness, as a resource overlay with no code (app/src/wheelstrip). Staged
# into the module only on the DMG and switched on only while GameWindow is one of the two files
# whose strip was read: same layout, shapes and picture names in both (2026-12-22).
WHEEL_STRIP_PACKAGE=dev.dmgaudio.fix.wheelstrip
# The two files, under names of their own: which profiles accept a GameWindow for the EQ repair
# and which files the strip was drawn for are separate lists.
WHEEL_STRIP_TARGET_DMG=${GAMEWINDOW_HASH_DMG_1110}
WHEEL_STRIP_TARGET_SHARED=${GAMEWINDOW_HASH_1118}
WHEEL_STRIP_ASSET=overlay/wheel-strip.apk
WHEEL_STRIP_REL=product/overlay/AyaneoAudioTweaksWheelStrip/AyaneoAudioTweaksWheelStrip.apk
# One overlay per theme of the app, all staged, one switched on: the one for the theme the app
# last named (wheel-strip-theme), Dot Matrix until it has. Dot Matrix keeps the first overlay's
# package, file and folder; every other theme adds its id to each.
# The seasonal themes (2026-12-24) follow the eight ordinary ones.
WHEEL_STRIP_THEMES='classic amber rust cocoa captain pocket ice grape candy lights snow tree santa ginger nephew wine'
wheel_strip_package() { case "$1" in classic) echo "$WHEEL_STRIP_PACKAGE";; *) echo "$WHEEL_STRIP_PACKAGE.$1";; esac; }
wheel_strip_asset() { case "$1" in classic) echo "$WHEEL_STRIP_ASSET";; *) echo "${WHEEL_STRIP_ASSET%.apk}-$1.apk";; esac; }
wheel_strip_rel() {
    case "$1" in classic) echo "$WHEEL_STRIP_REL";;
        *) echo "${WHEEL_STRIP_REL%/*/*}/AyaneoAudioTweaksWheelStrip-$1/AyaneoAudioTweaksWheelStrip-$1.apk";; esac
}
wheel_strip_known() { case " $WHEEL_STRIP_THEMES " in *" $1 "*) [ -n "$1" ];; *) return 1;; esac; }
GAMEWINDOW_HASH_ALT2=
TABLE_0708=$TABLE_ORIGINAL
PRIMARY_0708=$PRIMARY_ORIGINAL
PRIMARY_PCM24_0708=$PRIMARY_PCM24
ACDB_0708=$ACDB_ORIGINAL
ACDB_0708_1=$ACDB_MASK_1
ACDB_0708_2=$ACDB_MASK_2
ACDB_0708_3=$ACDB_MASK_3
ACDB_0708_4=$ACDB_MASK_4
ACDB_0708_5=$ACDB_MASK_5
ACDB_0708_6=$ACDB_MASK_6
ACDB_0708_7=$ACDB_MASK_7
FIRMWARE_PROFILE=0708
DEVICE_PROFILE=dmg
DEVICE_LABEL='Pocket DMG'
FIRMWARE_TESTING=0
PROFILE_SUFFIX=
VOLUME_BUILTIN_PROFILE=0
VOLUME_BUILTIN=0
# Game audio path: the 0708/EVO policy connects the low latency (MMAP) output to the
# speaker, the 0303/S mini policy does not. The two policies differ only in those route
# lines, so each one's files are the other's switched variant.
PRIMARY_0303=1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef
PRIMARY_PCM24_0303=18c86b5fd0d255bcad59730052ebba36e1fa04af33ae81b2a81c1fdd42ed6b7e
FACTORY_GAME_PATH=ull
PRIMARY_ALT=$PRIMARY_0303
PRIMARY_PCM24_ALT=$PRIMARY_PCM24_0303
ALT_POLICY_SUFFIX=/0303
# 0 only on the Pocket DS, whose GameWindow has no equaliser: there the Ayaneo home app runs it
# through a system-wide equaliser of the firmware's audio service. It reads the share key it
# observes at start (no start-up defect, no sentinel key) and shows no audio effect, so on or off
# is the share key alone. AYA_HOME_HASH pins that home app next to GameWindow; empty elsewhere.
AYA_EQ_PRESENT=1
AYA_HOME_HASH=

select_firmware_profile() {
    # Reset every profile-dependent value on each call, including unknown builds.
    VOLUME_FIXED=$VOLUME_FIXED_DMG
    VOLUME_EXPECTED=$VOLUME_EXPECTED_DMG
    VOLUME_PROFILE_SUFFIX=
    MIXER_PROFILE_SUFFIX=
    MIXER_ORIGINAL=$MIXER_ORIGINAL_DMG
    MIXER_FIXED=$MIXER_FIXED_DMG
    MIXER_ORIGINAL_QUIET=$MIXER_ORIGINAL_QUIET_DMG
    MIXER_FIXED_QUIET=$MIXER_FIXED_QUIET_DMG
    GAMEWINDOW_HASH=$GAMEWINDOW_HASH_DMG
    GAMEWINDOW_HASH_ALT=$GAMEWINDOW_HASH_DMG_1110
    GAMEWINDOW_HASH_ALT2=
    AYA_EQ_PRESENT=1
    AYA_HOME_HASH=
    TABLE_ORIGINAL=$TABLE_0708
    PRIMARY_ORIGINAL=$PRIMARY_0708
    PRIMARY_PCM24=$PRIMARY_PCM24_0708
    ACDB_ORIGINAL=$ACDB_0708
    ACDB_MASK_1=$ACDB_0708_1
    ACDB_MASK_2=$ACDB_0708_2
    ACDB_MASK_3=$ACDB_0708_3
    ACDB_MASK_4=$ACDB_0708_4
    ACDB_MASK_5=$ACDB_0708_5
    ACDB_MASK_6=$ACDB_0708_6
    ACDB_MASK_7=$ACDB_0708_7
    ACDB_EXPANDER_OFF=$ACDB_MASK_1
    FIRMWARE_PROFILE=unknown
    DEVICE_PROFILE=unknown
    DEVICE_LABEL='Unsupported device'
    FIRMWARE_TESTING=0
    PROFILE_SUFFIX=
    VOLUME_BUILTIN_PROFILE=0
    VOLUME_BUILTIN=0
    # 0708 and EVO ship the ULL game path; their switched variant is the 0303 file.
    FACTORY_GAME_PATH=ull
    PRIMARY_ALT=$PRIMARY_0303
    PRIMARY_PCM24_ALT=$PRIMARY_PCM24_0303
    ALT_POLICY_SUFFIX=/0303
    MIXER_REL=$MIXER_REL_KALAMA
    PRIMARY_REL=$PRIMARY_REL_KALAMA
    ACDB_REL=$ACDB_REL_KALAMA
    RM_REL=$RM_REL_KALAMA
    TABLE_REL=$TABLE_REL_DEFAULT
    RM_ASSET=config/resourcemanager_kalama_qrd
    RM_ORIGINAL=$RM_ORIGINAL_KALAMA
    RM_MUSIC=$RM_MUSIC_KALAMA
    RM_ULL=$RM_ULL_KALAMA
    RM_BOTH=$RM_BOTH_KALAMA
    PRIMARY_KIND=kalama
    MIXER_SUPPORTED=1
    PRECISION_SUPPORTED=1
    VENDOR_MIXER=/$MIXER_REL; VENDOR_PRIMARY=/$PRIMARY_REL; VENDOR_ACDB=/$ACDB_REL; VENDOR_RM=/$RM_REL; VENDOR_TABLE=/$TABLE_REL
    # The build date is shared across models. Runtime callers always supply both
    # identity fields; one-argument use keeps the legacy offline DMG interface.
    case "$1:${2-Pocket DMG}:${3-AR02}" in
        '01.00_20250708_private_user:Pocket DMG:AR02')
            FIRMWARE_PROFILE=0708; DEVICE_PROFILE=dmg; DEVICE_LABEL='Pocket DMG'
            GAMEWINDOW_HASH_ALT2=$GAMEWINDOW_HASH_1118;;
        '01.00_20260303_private_user:Pocket DMG:AR02')
            FIRMWARE_PROFILE=0303
            GAMEWINDOW_HASH_ALT2=$GAMEWINDOW_HASH_1118
            DEVICE_PROFILE=dmg
            DEVICE_LABEL='Pocket DMG'
            FIRMWARE_TESTING=1
            PROFILE_SUFFIX=/0303
            VOLUME_BUILTIN_PROFILE=1
            TABLE_ORIGINAL=700b3e3979801bc09875e948bfae489d4c488e8b17911e8dcc2eebbfd17bb4ec
            PRIMARY_ORIGINAL=1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef
            PRIMARY_PCM24=18c86b5fd0d255bcad59730052ebba36e1fa04af33ae81b2a81c1fdd42ed6b7e
            FACTORY_GAME_PATH=primary
            PRIMARY_ALT=$PRIMARY_0708
            PRIMARY_PCM24_ALT=$PRIMARY_PCM24_0708
            ALT_POLICY_SUFFIX=
            ACDB_ORIGINAL=28d2e528e44bf9abb5167c6cc065f9e7ed1a9329b2c28a5288b9f35c72298a34
            ACDB_MASK_1=a94cdd8defee8713bb1a231fa70de2d9882cd9d77b4a0445d69e808d2c73e8fc
            ACDB_MASK_2=f40bae0129eb2648899dc2f0bf6285842a05ce014584325072b35b98a31db504
            ACDB_MASK_3=8606b20b7a6db493559c88052eec90615ac1b22626171da2b88aaea1a41ac517
            ACDB_MASK_4=333340bde3cc107900fdbbf1a62c2668e0935253fd09cae3acafc6e8b9dc83e8
            ACDB_MASK_5=5460a8e3dcede1e36d5226af1a4ecbf21fa98cc6778f7746e94587ada67424cd
            ACDB_MASK_6=6adae089272893a97fd6dfeccf0039cdbbd1b3425fbba69de72ce79d03802d63
            ACDB_MASK_7=202b766c193c70bd8eea278ff88829c399add9a8746d222a8530bb5ad9643bfd
            ACDB_EXPANDER_OFF=$ACDB_MASK_1;;
        '01.00_20250708_private_user:Pocket EVO:AR07')
            FIRMWARE_PROFILE=evo0708
            GAMEWINDOW_HASH_ALT2=$GAMEWINDOW_HASH_1118
            DEVICE_PROFILE=evo
            DEVICE_LABEL='Pocket EVO'
            FIRMWARE_TESTING=1
            PROFILE_SUFFIX=/evo0708
            VOLUME_PROFILE_SUFFIX=/evo0708
            VOLUME_FIXED=57d1d4361c0d63afb58d83c42c82fe9f05b72f9615e2f08717e14d229b76a265
            VOLUME_EXPECTED='-758 -56 -52 -48 -44 -40 -36 -32 -28 -24 -20 -16 -12 -8 -4 0'
            TABLE_ORIGINAL=a006bfcb33c6faa633bd8de92f3fe63a3953b2263e24588063fbcec6ffbb5292
            ACDB_ORIGINAL=2567cbcdd251d3824b5136eb67e6ad685540bccf51703c87dd10f8409018f857
            ACDB_MASK_1=dd94497665ae32b1284778039d8110d13dfdbaec8514ee3bb0c106b70bcd687c
            ACDB_MASK_2=05a4650b4d8b4f52a54c29f87711b56bb96a4f9fc8d4cba500a696f38f51136c
            ACDB_MASK_3=a971ade6bc63320eed6b974c510a52c336d9b968caa343c8085932f1964a4fd7
            ACDB_MASK_4=5c6617916118295bf5dd1c378fbe962605e678082375b1397c948887c85ece3c
            ACDB_MASK_5=439ea804cf6a117ed4b41a7932a9f15423642b029af73a433d787b7036f6dc17
            ACDB_MASK_6=e108780efba37821b4e7b857c3717fda50f3f40a820d68cecb8c8249ec8bd25b
            ACDB_MASK_7=3aebdb7645b8ac3e7597f708f06435e74ee09157ebe74ddca99e262e6205d2c6
            ACDB_EXPANDER_OFF=$ACDB_MASK_1;;
        # Pocket ACE: same platform and speaker amplifiers. Its mixer, primary
        # output policy, resource manager, volume policy and GameWindow are
        # byte-identical to the DMG 0708's; its volume table and ACDB are its own
        # (tools/patch_mbdrc_expander_ace.py). The firmware's own speaker curve is
        # kept: the volume fix is not applied; custom curves work as on 0303.
        '01.00_20250728_private_user:Pocket ACE:AR06')
            FIRMWARE_PROFILE=ace0728
            DEVICE_PROFILE=ace
            DEVICE_LABEL='Pocket ACE'
            FIRMWARE_TESTING=1
            PROFILE_SUFFIX=/ace0728
            VOLUME_BUILTIN_PROFILE=1
            VOLUME_EXPECTED='-758 -45 -38.5 -28.571428571 -20 -13.666666667 -10.428571429 -8.566666667 -7.214285714 -5.657142857 -4.531428571 -3.528571429 -2.5625 -1.6 -0.8 0'
            TABLE_ORIGINAL=c9787e714ddda4b625e264fed2c850e245eecf96a12c21613e6bfe5dcc7d4698
            # GameWindow 1.5.66 (code 186), the DMG 0708's file, or the 1.5.110 (code 230) that
            # AYASettings 1.1.118 installed on 2026-12-20.
            GAMEWINDOW_HASH_ALT=$GAMEWINDOW_HASH_1118
            ACDB_ORIGINAL=826e605480e2297db23a9c9799bb2895592f20c37dc168051bc4ba4dcaa477b4
            ACDB_MASK_1=d0baed3d815648a412690df4b3a4eea53d3c5b67d6bdd2f4eba2fb93015d62d5
            ACDB_MASK_2=449cbe85f254e0ef0c721205fb68ded0144e4ac2d1572c6b9ae08dca84ddff00
            ACDB_MASK_3=0a1f6ff45b6793840cbf50c629a2de735bba2be64fe9b897e5cdfaddc0794f1f
            ACDB_MASK_4=b88fbf1bb39fc886de07c6589e2255c6e41669d17ba12dbed2c620e012d9d248
            ACDB_MASK_5=c8621b65d460cd8b3eefc370fbaae70e45055086d00fe35ecd4420456a2fc1f2
            ACDB_MASK_6=47ea0c712df84c67c83ddc66bd47fa1f016c6b8b628877c328bfb94d219f71eb
            ACDB_MASK_7=7ced971b6d7ac3bf57676d84879e5aa38607f3b71c76555b77ef6b43b4c21aed
            ACDB_EXPANDER_OFF=$ACDB_MASK_1;;
        # Pocket S mini: same platform and speaker amplifiers. Its volume policy,
        # resource manager and primary output policy are byte-identical to the
        # DMG's (the primary policy to 0303's); its volume table, mixer, ACDB
        # and GameWindow are its own (tools/patch_mbdrc_expander_smini.py).
        # The firmware's own speaker curve already has even low steps, so the
        # volume fix is not applied; custom curves work as on 0303.
        '01.00_20260123_private_user:Pocket S mini:AR16')
            FIRMWARE_PROFILE=smini0123
            DEVICE_PROFILE=smini
            DEVICE_LABEL='Pocket S mini'
            FIRMWARE_TESTING=1
            PROFILE_SUFFIX=/smini0123
            MIXER_PROFILE_SUFFIX=/smini0123
            VOLUME_BUILTIN_PROFILE=1
            VOLUME_EXPECTED='-758 -44 -40 -34 -28 -24 -20 -16 -12 -8 -6 -4.8 -3.6 -1.8 -0.8 0'
            TABLE_ORIGINAL=3c3f7a62c1bab688d607ae552dfe608d3408f51d5d60f6e807167b11a92484b0
            PRIMARY_ORIGINAL=1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef
            PRIMARY_PCM24=18c86b5fd0d255bcad59730052ebba36e1fa04af33ae81b2a81c1fdd42ed6b7e
            FACTORY_GAME_PATH=primary
            PRIMARY_ALT=$PRIMARY_0708
            PRIMARY_PCM24_ALT=$PRIMARY_PCM24_0708
            ALT_POLICY_SUFFIX=
            MIXER_ORIGINAL=883018c133186660d7dd06a97a65052c992e6b8444e325f12eff468a452720c6
            MIXER_FIXED=a99e97bdf23e06cafd1d693aa820f25a11c96bbc87efe69697d9b3432ffe8129
            MIXER_ORIGINAL_QUIET=b65dbb76b88d1d79339b84048c18ea5d402d70d5bbc374cee4a604d54da6eb19
            MIXER_FIXED_QUIET=5a854620413416e4690427ede1c9d88fed327858285d3466fa23af7a4892dfaa
            # GameWindow 1.5.106 (code 226): at start it reads the share key it
            # observes; the startup defect of 1.5.66 was not seen on this device.
            GAMEWINDOW_HASH=ef5ad78d306ea392e90ca6c1b8d8f0aee33c0ad90bc0dd8d0b61b8545782da80
            # Or the 1.5.110 that AYASettings 1.1.118 installed over it on 2026-12-20.
            GAMEWINDOW_HASH_ALT=$GAMEWINDOW_HASH_1118
            ACDB_ORIGINAL=d0784691497210bd506b8ea0d08df85d659bdc090248d66fe45614bfd6be100c
            ACDB_MASK_1=5f241ded4ddc9a2dc23ecc1510a56e9cf76821bb687a1339323903158a9dc0a2
            ACDB_MASK_2=b7126298b0dc99461b91119caed32b4b53b779ccb516502139b203f76fe857c9
            ACDB_MASK_3=b53420b133d7907680cf543fdaec9880e83bec8ea88c00442230f304fa8c7fff
            ACDB_MASK_4=bba9ce6f46326758293b33aae3a86d5b84b514f174f511b31aa527a4fb6d98a7
            ACDB_MASK_5=96b9e0b3c952c03bf40d3d5f855512b9193cbb6ddfcce4d201ae15763f749456
            ACDB_MASK_6=3785f50f1ccc65944ffc0782ba2af8dcd26b54ffc4716b94eff6be92ed676842
            ACDB_MASK_7=d8093d3e0b9eac20bc992d8da86e19daf95ddc817db7d6233e3b16877f614da4
            ACDB_EXPANDER_OFF=$ACDB_MASK_1;;
        # Pocket DS: same platform and speaker amplifiers. Its mixer is the S mini's
        # file; its primary output policy and its volume table are the DMG 0303's;
        # its volume policy and resource manager are the DMG's stock files. Its
        # ACDB is its own, laid out like the S mini's (tools/patch_mbdrc_expander_ds.py).
        # The firmware's own speaker curve is kept: the volume fix is not applied;
        # custom curves work as on 0303. Read on the device on 2026-12-28.
        '01.00_20261226_private_user:Pocket DS:AR11')
            FIRMWARE_PROFILE=ds1226
            DEVICE_PROFILE=ds
            DEVICE_LABEL='Pocket DS'
            FIRMWARE_TESTING=1
            PROFILE_SUFFIX=/ds1226
            MIXER_PROFILE_SUFFIX=/ds1226
            VOLUME_BUILTIN_PROFILE=1
            TABLE_ORIGINAL=700b3e3979801bc09875e948bfae489d4c488e8b17911e8dcc2eebbfd17bb4ec
            PRIMARY_ORIGINAL=1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef
            PRIMARY_PCM24=18c86b5fd0d255bcad59730052ebba36e1fa04af33ae81b2a81c1fdd42ed6b7e
            FACTORY_GAME_PATH=primary
            PRIMARY_ALT=$PRIMARY_0708
            PRIMARY_PCM24_ALT=$PRIMARY_PCM24_0708
            ALT_POLICY_SUFFIX=
            MIXER_ORIGINAL=883018c133186660d7dd06a97a65052c992e6b8444e325f12eff468a452720c6
            MIXER_FIXED=a99e97bdf23e06cafd1d693aa820f25a11c96bbc87efe69697d9b3432ffe8129
            MIXER_ORIGINAL_QUIET=b65dbb76b88d1d79339b84048c18ea5d402d70d5bbc374cee4a604d54da6eb19
            MIXER_FIXED_QUIET=5a854620413416e4690427ede1c9d88fed327858285d3466fa23af7a4892dfaa
            # GameWindow 1.5.15 (code 134), read off the device on 2026-12-28: it has no
            # equaliser at all. The Ayaneo home app 1.0.125 runs it instead, through the
            # firmware's system-wide equaliser (diagnostics/pocket-ds-20261228/
            # gamewindow-findings.txt). Only these two files are accepted, both together.
            GAMEWINDOW_HASH=cb15f0f2ae1038883024508a40df55f90c035d7d49335b16d9abae72f89b7ffd
            GAMEWINDOW_HASH_ALT=
            AYA_HOME_HASH=36aa05b47045cf8a5907e3a562a9171125163558cb54036519b65a458cc65759
            AYA_EQ_PRESENT=0
            ACDB_ORIGINAL=2f48d328b301c5edd329168411915e9e5c05d2ec6cc5e26856ca49f3568def9f
            ACDB_MASK_1=1b6b420cedcbceb889a8376e8684da03b5cc6df040ba53c3d1955cb22a45a712
            ACDB_MASK_2=156d992a52f1f3a65ccd8cf40b4eeef0a421ff60a7b3212fe093a8b023272626
            ACDB_MASK_3=8e33cde170be3c6eb73692606f1cf47d05b484a4594db07d9c955b8da1d939d8
            ACDB_MASK_4=4c8019ce785772dfcf9b1450f16604a00f02d390f9a20b2c2541fa86110339d5
            ACDB_MASK_5=78c6115a06b3a5b480a98be504c64efd609790aaa85c0cb29e15114c8821ea3e
            ACDB_MASK_6=f730d494f0ee04b8b008b098b24e7a15a89b36288fcc27a1b31f95cdd3049d82
            ACDB_MASK_7=578a2749e09d10f66e732e380e52316882d5b7fe7e2a5df475dab4ee74aea073
            ACDB_EXPANDER_OFF=$ACDB_MASK_1;;
        # Pocket FIT Elite: SM8750 (sun), Android 16, AIDL audio HAL. The speakers
        # are two AW88261 amplifiers on I2S, not the WSA codec, so the mixer options
        # do not apply. The primary module lives in audio_module_config_primary.xml;
        # games open its raw_out port, which plays on ULL (tools/patch_fitelite.py).
        # The volume policy is the DMG/EVO stock file; the firmware has its own curve.
        '01.00_20260409_private_user:Pocket FIT Elite:')
            FIRMWARE_PROFILE=fitelite0409
            DEVICE_PROFILE=fitelite
            DEVICE_LABEL='Pocket FIT Elite'
            FIRMWARE_TESTING=1
            PROFILE_SUFFIX=/fitelite0409
            VOLUME_BUILTIN_PROFILE=1
            VOLUME_EXPECTED='-758 -46 -32 -25.142857143 -20 -15.916666667 -12.285714286 -9.833333333 -7.928571429 -6.014285714 -4.531428571 -3.471428571 -2.3375 -1.2 -0.5 0'
            TABLE_ORIGINAL=8f5c1fb389771c353ef4f8346a5851437f6cfc2d694ccc2f2e7152d5f3d17859
            MIXER_REL=vendor/etc/audio/sku_sun/mixer_paths_sun_qrd_sku2.xml
            PRIMARY_REL=vendor/etc/audio/audio_module_config_primary.xml
            ACDB_REL=vendor/etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb
            RM_REL=vendor/etc/audio/sku_sun/resourcemanager_sun_qrd_sku2.xml
            RM_ASSET=config/fitelite0409/resourcemanager_sun_qrd_sku2
            RM_ORIGINAL=54c6686d639c7d3fdf19245447ea3dc8c9c4da72ba7748110007c2429a1ebe1a
            RM_MUSIC=2fa6d3a3a52345b5e7522ff0e844e19edaf8ab6c9d297b18342675c861c5641b
            RM_ULL=c31d7dc6d2d1a7f5d8d0cccf880162b9131dd469eeaf44efd9ac9e58a1ef9823
            RM_BOTH=79ebe4b3b407c220b3d523ad90e8d845e53b9bd3fc0b420327ada0b4cf3cd370
            PRIMARY_KIND=aidl
            MIXER_SUPPORTED=0
            PRECISION_SUPPORTED=0
            # The stock mixer is the only known one; no variant hash can match a file.
            MIXER_ORIGINAL=ee16b58f4118f6334e61d4434d16c5a9a7070cb8e9982ca12675c941e1795f4d
            MIXER_FIXED=none
            MIXER_ORIGINAL_QUIET=none
            MIXER_FIXED_QUIET=none
            FACTORY_GAME_PATH=ull
            PRIMARY_ORIGINAL=5b48f2e86003d5a1335b5a523e4f1445e6a67bac7ce6af2264a8bce6a3783ce1
            PRIMARY_PCM24=none
            PRIMARY_ALT=72b414f866eff30dfa756dc832af69fcae7de1186e747d95f6f9cb6702a5e1bc
            PRIMARY_PCM24_ALT=none
            ALT_POLICY_SUFFIX=/fitelite0409
            # GameWindow 1.5.110 (code 230): its equalizer code is the same as
            # 1.5.106's apart from renamed obfuscated methods; the decompiled
            # comparison is diagnostics/pocket-fit-elite-20261209/gamewindow/equalizer-compare.txt.
            GAMEWINDOW_HASH=524f1ae2756d67fd9a449a5beb458a7204d8f8d7d29310ee973017c227ad4d4d
            GAMEWINDOW_HASH_ALT=
            ACDB_ORIGINAL=0504c5a3906f9c8abf7c0a32fef9855469c2430a23489178813025aa7e53ef25
            ACDB_MASK_1=3089c4a6a808ddf33901fed9614bec449db2b00a43e141e72d9e260471d0cbe2
            ACDB_MASK_2=c882c06c3fdca5ada7d96fa1c7d6878e67a91795800200f6ae350a5e191c2fe1
            ACDB_MASK_3=d785b279cf8cd77a1c02662336981aa01e2aa7a275cfacfc7233ee9412dd1bef
            ACDB_MASK_4=cafae57acd97ef363d065069c6bce5b036a20a42f3fd347b6ce442b0f43aa6be
            ACDB_MASK_5=bcfe5e048087bfea958e7e4a83226caed03ff8063237d7caff673c7573b4a2de
            ACDB_MASK_6=e62564321aaac45dab41903cc8a4a6cb7ab4152bafd74febd864f51df237f18b
            ACDB_MASK_7=55cf10118db6ada9f3fa30db82a1afb1f14faad4ab7d3baa1b26af74a61f6aa3
            ACDB_EXPANDER_OFF=$ACDB_MASK_1;;
        # Pocket S2 Pro: its own platform (pineapple, Android 14) with the kalama kind of
        # audio service and two WSA884x amplifiers on the WSA2 macro. Every file is its own
        # (tools/patch_mbdrc_expander_s2pro.py); the output policy and the volume table are
        # the firmware's AR10 variants, the volume policy is the DMG/EVO stock file. The
        # firmware's own speaker curve is kept: the volume fix is not applied; custom curves
        # work as on 0303. Games open the raw and the MMAP output, both on ULL.
        '01.00_20251126_private_user:Pocket S2 Pro:')
            FIRMWARE_PROFILE=s2pro1126
            DEVICE_PROFILE=s2pro
            DEVICE_LABEL='Pocket S2 Pro'
            FIRMWARE_TESTING=1
            PROFILE_SUFFIX=/s2pro1126
            MIXER_PROFILE_SUFFIX=/s2pro1126
            VOLUME_BUILTIN_PROFILE=1
            VOLUME_EXPECTED='-758 -46 -32 -25.142857143 -20 -15.916666667 -12.285714286 -9.833333333 -7.928571429 -6.014285714 -4.531428571 -3.528571429 -2.5625 -1.6 -0.8 0'
            TABLE_ORIGINAL=d7cce780627ce7b4003d42a1411a078bf18c6e43be864984dd58e5364bedc0a9
            TABLE_REL=vendor/etc/default_volume_tables_ar10.xml
            MIXER_REL=vendor/etc/audio/sku_pineapple/mixer_paths_pineapple_qrd.xml
            PRIMARY_REL=vendor/etc/audio/sku_pineapple_qssi/audio_policy_configuration_ar10.xml
            ACDB_REL=vendor/etc/acdbdata/pineapple_qrd/QRD_acdb_cal.acdb
            RM_REL=vendor/etc/audio/sku_pineapple/resourcemanager_pineapple_qrd.xml
            RM_ASSET=config/s2pro1126/resourcemanager_pineapple_qrd
            RM_ORIGINAL=09e660800999d88ec673d5c0dcb5bc23fe60c050cfafb7939d8111146a8aecc8
            RM_MUSIC=7e8f2407f8852b3d19f905ade9322b5e0073d9c00a1b3509ab98710b183895ec
            RM_ULL=7e7b8125ab4b307f5821371e7256d48d9ce14a243b9a2543e8c3a752845e69c3
            RM_BOTH=d99051110f0359b18034f4774a24f466186022b8f002a9f66579cd18d43abf0c
            MIXER_ORIGINAL=a63c91faef284eee071def1e0decbde3148283c9c72ae94f1e52f587e8db4a6b
            MIXER_FIXED=3de70e6f56e74435b35e12b749addf14d67fb9c9350c548755db33f8dfd9556a
            MIXER_ORIGINAL_QUIET=b5b7397de77b815c7ea8bf0b5b38da7142f74fad94582b15f00e1648c79ff66b
            MIXER_FIXED_QUIET=d21d91c223f99e4d2f0ef2e5f9370368f5099f1f9eafa5d9e75f1be46f25f4e3
            FACTORY_GAME_PATH=ull
            PRIMARY_ORIGINAL=3cd4f7907be8c691644351d5366061beaa42945e942e97c861d7c4faed67fac7
            PRIMARY_PCM24=07fff42baedf996dafb89abf0339d7530d33ea0a48f5903b232492ee791b6c6b
            PRIMARY_ALT=4f46f9ed1ddd22893f7e07c3b33ee7d7e59bebb958a610408ecd1b1bef8d0a50
            PRIMARY_PCM24_ALT=57b311ab26e0e13e09ca85b060aef674afbc25412fb9bb3465a387278dd67641
            ALT_POLICY_SUFFIX=/s2pro1126/game_primary
            # GameWindow 1.5.99 (code 217): its equalizer code is the same as 1.5.106's
            # apart from renamed obfuscated methods; the decompiled comparison is
            # diagnostics/pocket-s2-pro-20261214/gamewindow-equalizer-compare.txt.
            GAMEWINDOW_HASH=cdaf4bde736c014b490309c32d64e50da7a7caf18633708cbaa16a166e1b2c07
            # Or the 1.5.110 that AYASettings 1.1.118 installed over it on 2026-12-20.
            GAMEWINDOW_HASH_ALT=$GAMEWINDOW_HASH_1118
            ACDB_ORIGINAL=8aa692b1dafad6bec25b1ff8b4ac21a984b49c24e3ac23b9d1896cb13c2c7b5e
            ACDB_MASK_1=91cfb18b7ad1fe821e655919e57bebb3ab5da08fe954f8094e29ada06bb407e3
            ACDB_MASK_2=b8cfbd9f83c04f2c2445802b343df137321aec4617666b3cb3bfe5f4b955fe1e
            ACDB_MASK_3=afb80598d14ea132974281bcad957a9b69a17b53b6a49e1c23231fa4ae026776
            ACDB_MASK_4=393ee3296f9fc36f057f23b7e1629d9e56e3db782ce6af3fe1f0b563fa2046aa
            ACDB_MASK_5=814dd48b3bf5c0cba4b595b0efc859e2e3a0a64e6cb4e98d4690e95a13763640
            ACDB_MASK_6=8d2a99a409ef4a6f7a464c3be41f19bf789fa963cc2549b32711f1cb4efb7640
            ACDB_MASK_7=4cf2a741ee0e2542157f1800793ce917acbd5b646a4fd3c983b49a3d30615581
            ACDB_EXPANDER_OFF=$ACDB_MASK_1;;
        *) return 1;;
    esac
    VENDOR_MIXER=/$MIXER_REL
    VENDOR_PRIMARY=/$PRIMARY_REL
    VENDOR_ACDB=/$ACDB_REL
    VENDOR_RM=/$RM_REL
    VENDOR_TABLE=/$TABLE_REL
}
LOCKED=0
LOCK_FD_HELD=0
MOUNTED_DEBUG=0
STAGING=
DAEMON=0
DAEMON_SLEEP=
APPLY_PENDING=0
MEDIA_MUTED_FOR_GAIN_RETURN=0

kv() { printf '%s=%s\n' "$1" "$2"; }
fail() { kv success 0; kv error "$*"; exit 1; }
file_sha256() { sha256sum "$1" 2>/dev/null | awk '{print $1}'; }
read_value() { [ -f "$1" ] && cat "$1"; }
setting() { settings --user 0 get system "$1" 2>/dev/null; }
put_setting() {
    settings --user 0 put system "$1" "$2" >/dev/null 2>&1 || return 1
    [ "$(setting "$1")" = "$2" ]
}
cfg() { [ -f "$STATE/config" ] && awk -F= -v k="$1" '$1==k {print substr($0,index($0,"=")+1); exit}' "$STATE/config"; }

# Custom curves are data only. Never source saved configuration or metadata.
normalize_volume_curve() {
    [ "${#1}" -le 180 ] || return 1
    printf '%s\n' "$1" | LC_ALL=C awk -F, '
        NR!=1 {bad=1; next}
        {if(NF!=15)bad=1; for(i=1;i<=NF;i++) {
            if($i !~ /^-?[0-9]+([.][0-9][0-9]?)?$/)bad=1;
            v=$i+0; if(v < -96 || v > 0 || (i>1 && v<=prev))bad=1;
            values[i]=v; prev=v;
        }}
        END {if(bad || NR!=1)exit 1; for(i=1;i<=15;i++)printf "%s%.2f",(i==1?"":","),values[i]+0; printf "\n"}'
}

volume_stock_template() {
    for volume_template in "$PAYLOAD/config/audio_policy_volumes.original.xml" "$PAYLOAD/audio_policy_volumes.original.xml"; do
        if [ -f "$volume_template" ] && [ ! -L "$volume_template" ] &&
           [ "$(file_sha256 "$volume_template")" = "$VOLUME_ORIGINAL" ]; then
            printf '%s' "$volume_template"; return 0
        fi
    done
    return 1
}

render_custom_volume() (
    render_curve=$(normalize_volume_curve "$1") || exit 1
    render_template=$(volume_stock_template) || exit 1
    # The exact stock template is hash checked above. Keep every other byte/route.
    LC_ALL=C awk -v curve="$render_curve" '
        BEGIN {split(curve, values, ",")}
        $0=="    <volume stream=\"AUDIO_STREAM_MUSIC\" deviceCategory=\"DEVICE_CATEGORY_SPEAKER\"" {
            count++; if(count!=1 || getline<=0 || $0!="                                        ref=\"DEFAULT_DEVICE_CATEGORY_SPEAKER_VOLUME_CURVE\"/>")exit 1;
            print "    <volume stream=\"AUDIO_STREAM_MUSIC\" deviceCategory=\"DEVICE_CATEGORY_SPEAKER\">";
            print "        <point>1,-9600</point>";
            for(i=1;i<=15;i++)printf "        <point>%d,%.0f</point>\n",int(100*i/15),values[i]*100;
            print "    </volume>"; next
        }
        {print}
        END {if(count!=1)exit 1}' "$render_template"
)

custom_volume_hash() (
    # Keep the template's trailing blank lines through command substitution.
    custom_xml=$(render_custom_volume "$1" && printf '.') || exit 1
    printf '%s' "${custom_xml%.}" | sha256sum | awk '{print $1}'
)

write_volume_descriptor() {
    printf 'profile=%s\nbaseline=%s\ntable=%s\ncurve=%s\nboot=%s\n' \
        "$FIRMWARE_PROFILE" "$VOLUME_ORIGINAL" "$TABLE_ORIGINAL" "$2" "$3" > "$1"
}

read_volume_descriptor() {
    # Reconstruct the complete record, including profile identity and stock table.
    # A saved digest alone is deliberately insufficient to authorize an overlay.
    [ -f "$1" ] && [ ! -L "$1" ] || return 1
    [ "$(wc -c < "$1")" -le 512 ] || return 1
    descriptor_curve=$(awk -F= '$1=="curve" {print substr($0,index($0,"=")+1); exit}' "$1")
    descriptor_curve=$(normalize_volume_curve "$descriptor_curve") || return 1
    descriptor_expected=$(printf 'profile=%s\nbaseline=%s\ntable=%s\ncurve=%s\nboot=%s\n' \
        "$FIRMWARE_PROFILE" "$VOLUME_ORIGINAL" "$TABLE_ORIGINAL" "$descriptor_curve" "$2")
    [ "$(cat "$1")" = "$descriptor_expected" ] || return 1
    DESCRIPTOR_CURVE=$descriptor_curve
    DESCRIPTOR_HASH=$(custom_volume_hash "$descriptor_curve") || return 1
    [ -n "$DESCRIPTOR_HASH" ]
}

volume_module_policy_valid() {
    is_owned "$MODULE" || return 0
    module_volume_path=$MODULE/system/vendor/etc/audio_policy_volumes.xml
    if [ -e "$MODULE/volume-custom" ] || [ -L "$MODULE/volume-custom" ]; then
        read_volume_descriptor "$MODULE/volume-custom" any || return 1
        [ -f "$module_volume_path" ] && [ ! -L "$module_volume_path" ] &&
            [ "$(file_sha256 "$module_volume_path")" = "$DESCRIPTOR_HASH" ] || return 1
    elif [ -e "$module_volume_path" ] || [ -L "$module_volume_path" ]; then
        [ ! -L "$module_volume_path" ] || return 1
        case "$(file_sha256 "$module_volume_path")" in "$VOLUME_ORIGINAL"|"$VOLUME_FIXED") :;; *) return 1;; esac
    fi
}

# The music volume curve that is mounted now, as 15 dB values for steps 1 to 15, for the spectrum
# bars. Reads only. Fails when the mounted files are not ones whose curve is known: the firmware's
# own files on a profile with a built-in curve, or this app's custom curve.
# The DMG 0708 firmware's own speaker curve, from its stock policy and table files (the app's
# Recommended curve replaces it; VOLUME_EXPECTED is that one here).
SPECTRUM_STOCK_CURVE_DMG0708='-35.833333333 -30 -15 -13.95 -12.725 -11.5 -10.45 -9.225 -8 -4 -3 -2 -1.5 -1 0'
# The EVO 0708 firmware's own speaker curve, the same way. Its table ends at +1 dB; the top step is
# written as 0 here, the most the bars' sum takes.
SPECTRUM_STOCK_CURVE_EVO0708='-34.736842105 -27.368421053 -20 -18.5 -16.75 -15 -13.5 -11.75 -10 -8.2 -6.1 -4 -2.5 -0.75 0'
spectrum_mounted_curve() {
    VOLUME_HASH=$(file_sha256 "$VENDOR_VOLUME")
    spectrum_stock=
    case "$DEVICE_PROFILE:$FIRMWARE_PROFILE" in
        dmg:0708) spectrum_stock=$SPECTRUM_STOCK_CURVE_DMG0708;;
        evo:evo0708) spectrum_stock=$SPECTRUM_STOCK_CURVE_EVO0708;;
    esac
    if [ -n "$spectrum_stock" ] && [ "$VOLUME_HASH" = "$VOLUME_ORIGINAL" ]; then
        [ "$(file_sha256 "$VENDOR_TABLE")" = "$TABLE_ORIGINAL" ] || return 1
        spectrum_values=$spectrum_stock
    elif [ -n "$spectrum_stock" ] && [ "$VOLUME_HASH" = "$VOLUME_FIXED" ]; then
        # The Recommended curve: this app's own policy file, by its exact hash.
        spectrum_values=${VOLUME_EXPECTED#-758 }
    elif [ "$VOLUME_HASH" = "$VOLUME_ORIGINAL" ]; then
        [ "$VOLUME_BUILTIN_PROFILE" = 1 ] || return 1
        [ "$(file_sha256 "$VENDOR_TABLE")" = "$TABLE_ORIGINAL" ] || return 1
        spectrum_values=${VOLUME_EXPECTED#-758 }
    else
        CUSTOM_VOLUME_CSV=
        custom_volume_mounted_matches || return 1
        spectrum_values=$(printf '%s' "$CUSTOM_VOLUME_CSV" | tr ',' ' ')
    fi
    # Exactly 15 plain numbers from -100 to 0, or nothing.
    printf '%s\n' "$spectrum_values" | awk 'NF != 15 { exit 1 }
        { for (i = 1; i <= NF; i++) if ($i !~ /^-?[0-9]+(\.[0-9]+)?$/ || $i + 0 > 0 || $i + 0 < -100) exit 1; print }'
}

custom_volume_mounted_matches() {
    is_owned "$MODULE" || return 1
    if read_volume_descriptor "$MODULE/volume-custom" any && [ "$VOLUME_HASH" = "$DESCRIPTOR_HASH" ]; then
        CUSTOM_VOLUME_CSV=$DESCRIPTOR_CURVE; return 0
    fi
    # Keep the actual mounted curve through A -> B -> C updates in one boot.
    # It expires on reboot, when the new module policy is expected to be loaded.
    descriptor_boot=$(boot_id); [ -n "$descriptor_boot" ] || return 1
    if read_volume_descriptor "$MODULE/volume-mounted" "$descriptor_boot" && [ "$VOLUME_HASH" = "$DESCRIPTOR_HASH" ]; then
        CUSTOM_VOLUME_CSV=$DESCRIPTOR_CURVE; return 0
    fi
    return 1
}

boot_id() { cat /proc/sys/kernel/random/boot_id 2>/dev/null; }
is_owned() { [ ! -L "$1" ] && { [ "$(read_value "$1/owner")" = "$OWNER" ] || owner_lost "$1"; }; }
# A power cut soon after a folder was made can bring its owner file back empty. The folder is still
# this app's when that file is a real, empty file and the folder is the state folder or its Apply
# transaction (fixed paths under /data/adb), or a module folder whose module.prop carries this
# app's id. Anything else with a missing, linked or different owner file stays unknown.
owner_lost() {
    [ -d "$1" ] && [ -f "$1/owner" ] && [ ! -L "$1/owner" ] && [ ! -s "$1/owner" ] || return 1
    case "$1" in
        "$BASE"|"$ROLLBACK") return 0;;
    esac
    [ -f "$1/module.prop" ] && [ ! -L "$1/module.prop" ] && grep -qx 'id=dmg_audio_fix' "$1/module.prop"
}
# Writes a lost owner file again, and flushes it.
mend_owner() {
    owner_lost "$1" || return 0
    printf '%s\n' "$OWNER" > "$1/owner" && sync
}
# Themed volume bar: this app's entry in Android's list of enabled accessibility services.
VOLUME_BAR_COMPONENT=dev.dmgaudio.fix/dev.dmgaudio.fix.VolumeBarService
volume_bar_read() {
    VOLUME_BAR_ON=0; VOLUME_BAR_OTHERS=; VOLUME_BAR_ERROR='Cannot read the accessibility services'
    volume_bar_list=$(settings get secure enabled_accessibility_services 2>/dev/null) || return 1
    [ "$volume_bar_list" != null ] || volume_bar_list=
    VOLUME_BAR_ERROR='Unexpected accessibility service list'
    case "$volume_bar_list" in *[!A-Za-z0-9_./:\$-]*) return 1;; esac
    VOLUME_BAR_OTHERS=$(printf '%s' "$volume_bar_list" | tr ':' '\n' | grep -v -x -F "$VOLUME_BAR_COMPONENT" | grep . | tr '\n' ':')
    VOLUME_BAR_OTHERS=${VOLUME_BAR_OTHERS%:}
    case ":$volume_bar_list:" in *":$VOLUME_BAR_COMPONENT:"*) VOLUME_BAR_ON=1;; esac
    return 0
}
volume_bar_remove() {
    # Only this app's entry goes. With no other service left the list is removed;
    # accessibility_enabled is Android's to keep.
    [ "$VOLUME_BAR_ON" = 1 ] || return 0
    if [ -n "$VOLUME_BAR_OTHERS" ]; then
        settings put secure enabled_accessibility_services "$VOLUME_BAR_OTHERS" || return 1
    else
        settings delete secure enabled_accessibility_services >/dev/null || return 1
    fi
    VOLUME_BAR_ON=0
}
volume_bar_restore() {
    # Restore and Remove everything: the bar goes off with the rest, and with it the DMG's strip
    # and picker, at once. Never stops either of them.
    command -v settings >/dev/null 2>&1 || return 0
    volume_bar_read && volume_bar_remove || :
    wheel_strip_sync || :
}
is_root() { [ "$(id -u)" = 0 ]; }
has_magisk() { command -v magisk >/dev/null 2>&1 && magisk -v >/dev/null 2>&1 && [ -d /data/adb/modules ]; }
mixer_is_quiet() { [ "$1" = "$MIXER_ORIGINAL_QUIET" ] || [ "$1" = "$MIXER_FIXED_QUIET" ]; }
mixer_gate_off() { [ "$1" = "$MIXER_FIXED" ] || [ "$1" = "$MIXER_FIXED_QUIET" ]; }
mixer_profile_hash() {
    case "$1:$2" in
        0:0) printf '%s' "$MIXER_ORIGINAL";; 1:0) printf '%s' "$MIXER_FIXED";;
        0:1) printf '%s' "$MIXER_ORIGINAL_QUIET";; 1:1) printf '%s' "$MIXER_FIXED_QUIET";;
        *) return 1;;
    esac
}
expander_choice() {
    case "$1" in
        ll) choice=$(cfg expander_ll); [ -n "$choice" ] || choice=$(cfg expander);;
        ull) choice=$(cfg expander_ull);;
        media) choice=$(cfg expander_media);;
        *) return 1;;
    esac
    printf '%s' "${choice:-0}"
}
expander_mask() {
    case "$1:$2:$3" in [01]:[01]:[01]) printf '%s' "$(($1 + 2*$2 + 4*$3))";; *) return 1;; esac
}
factory_dsp_choice() {
    case "$1" in ull_bass_bypass|media_gain_unity) choice=$(cfg "$1");; *) return 1;; esac
    printf '%s' "${choice:-0}"
}
load_factory_dsp_profiles() {
    # The app and installed worker carry the same generated, source-bound map.
    [ -f "$PAYLOAD/factory_dsp_profiles.sh" ] && [ ! -L "$PAYLOAD/factory_dsp_profiles.sh" ] || return 1
    . "$PAYLOAD/factory_dsp_profiles.sh"
}
# The Media level option: on the EVO it sets three Media Gain blocks to 0 dB; on
# the DMG (firmware 0708 and 0303) the one Media Gain block (-4 dB) and the
# pregain of the Media filter stage (-6 dB); on the S mini the one Media Gain
# block (-3 dB), its Media filter stage being off at the factory; on the FIT
# Elite its one Media Gain block (-3.5 dB) and the active Primary pregain; on
# the ACE its three Media Gain blocks (-1 dB each); on the S2 Pro its one Media
# Gain block (-4.5 dB); on the Pocket DS its one Media Gain block (-5.5 dB).
media_gain_unity_supported() {
    [ "$DEVICE_PROFILE" = evo ] || [ "$FIRMWARE_PROFILE" = 0708 ] || [ "$FIRMWARE_PROFILE" = 0303 ] ||
        [ "$FIRMWARE_PROFILE" = smini0123 ] || [ "$FIRMWARE_PROFILE" = fitelite0409 ] ||
        [ "$FIRMWARE_PROFILE" = ace0728 ] || [ "$FIRMWARE_PROFILE" = s2pro1126 ] ||
        [ "$FIRMWARE_PROFILE" = ds1226 ]
}
exact_volume_choice() {
    case "$1" in exact_volume_music|exact_volume_ull) choice=$(cfg "$1");; *) return 1;; esac
    printf '%s' "${choice:-0}"
}
# The USB headphone filter stage and its 24-bit USB configuration: Pocket DMG 0708 only, where it
# was heard (2026-12-25). Everything about it below asks this first.
usb_eq_supported() {
    [ "$FIRMWARE_PROFILE" = 0708 ] && load_factory_dsp_profiles && factory_dsp_usb_stage "$FIRMWARE_PROFILE" >/dev/null 2>&1
}
usb_eq_choice() {
    choice=$(cfg usb_eq)
    printf '%s' "${choice:-0}"
}
# Bits 1 and 2: the exact-volume switches. Bit 4 (argument 3): 24 bit on the USB outputs.
exact_volume_mask() {
    case "$1:$2:${3:-0}" in [01]:[01]:[01]) printf '%s' "$(($1 + 2*$2 + 4*${3:-0}))";; *) return 1;; esac
}
exact_volume_variant() {
    case "$1" in
        1) printf music;; 2) printf ull;; 3) printf both;;
        4) printf usb;; 5) printf music_usb;; 6) printf ull_usb;; 7) printf both_usb;; *) return 1;;
    esac
}
exact_volume_hash() {
    case "$1" in
        0) printf '%s' "$RM_ORIGINAL";; 1) printf '%s' "$RM_MUSIC";;
        2) printf '%s' "$RM_ULL";; 3) printf '%s' "$RM_BOTH";;
        [4567]) usb_eq_supported || return 1
            case "$1" in
                4) printf '%s' "$RM_USB";; 5) printf '%s' "$RM_MUSIC_USB";;
                6) printf '%s' "$RM_ULL_USB";; 7) printf '%s' "$RM_BOTH_USB";;
            esac;;
        *) return 1;;
    esac
}
exact_volume_hash_mask() {
    case "$1" in
        "$RM_ORIGINAL") printf 0;; "$RM_MUSIC") printf 1;;
        "$RM_ULL") printf 2;; "$RM_BOTH") printf 3;;
        *) [ -n "$1" ] && usb_eq_supported || return 1
            case "$1" in
                "$RM_USB") printf 4;; "$RM_MUSIC_USB") printf 5;;
                "$RM_ULL_USB") printf 6;; "$RM_BOTH_USB") printf 7;; *) return 1;;
            esac;;
    esac
}
# Only the exact-volume switches depend on this file: an unknown file turns them
# off and leaves every other option available.
exact_volume_support() {
    EXACT_VOLUME_SUPPORTED=0
    EXACT_VOLUME_REASON=
    EXACT_VOLUME_MOUNTED_MASK=$(exact_volume_hash_mask "${RM_HASH:-}") || {
        EXACT_VOLUME_MOUNTED_MASK=unknown
        EXACT_VOLUME_REASON='Unknown audio resource manager configuration'; return 1; }
    if [ "$EXACT_VOLUME_MOUNTED_MASK" != 0 ] && ! is_owned "$MODULE"; then
        EXACT_VOLUME_REASON='Exact volume file is mounted without this app-owned module'; return 1
    fi
    # Another module that overlays this file, pending or disabled too.
    exact_volume_owner=$(conflicts "system/$RM_REL $RM_REL") || {
        EXACT_VOLUME_REASON=$exact_volume_owner; return 1; }
    EXACT_VOLUME_SUPPORTED=1
}
# Bit 32 of the calibration mask: the ULL volume stage without its unkeyed rows, so a game
# coming back from the background does not open at full level (a pop). It goes with "Exact
# volume for low latency games" (argument 6) on the profiles that have those rows; the Pocket
# FIT Elite has none. Without that switch nothing about the calibration file changes.
ull_open_supported() {
    load_factory_dsp_profiles && factory_dsp_ull_open_edits "$FIRMWARE_PROFILE" >/dev/null 2>&1
}
calibration_mask() {
    calibration_expanders=$(expander_mask "$1" "$2" "$3") || return 1
    case "$4:$5:${6:-0}" in [01]:[01]:[01]) :;; *) return 1;; esac
    [ "$5" = 0 ] || media_gain_unity_supported || return 1
    calibration_open=0
    if [ "${6:-0}" = 1 ] && ull_open_supported; then calibration_open=32; fi
    # Bit 64 (argument 7): the USB headphone filter stage. Asked for where it does not exist is an error.
    calibration_usb=0
    case "${7:-0}" in 0) :;; 1) usb_eq_supported || return 1; calibration_usb=64;; *) return 1;; esac
    printf '%s' "$((calibration_expanders + 8*$4 + 16*$5 + calibration_open + calibration_usb))"
}
# Writes a four-byte little-endian <value> at <offset> of <file>.
usb_stage_value() {
    case "$2:$3" in *[!0-9:]*|:*|*:) return 1;; esac
    printf "\\$(printf '%03o' "$(($3 & 255))")\\$(printf '%03o' "$((($3 >> 8) & 255))")\\$(printf '%03o' "$((($3 >> 16) & 255))")\\$(printf '%03o' "$((($3 >> 24) & 255))")" |
        dd of="$1" bs=1 seek="$2" conv=notrunc 2>/dev/null
}
# Makes the file with the USB headphone filter stage, <output>, from the file without it, <base>
# (tools/patch_usb_stage.py: 8 bytes more in SGIT, the new graph records at the end of POOL, and
# 28 four-byte values). The caller checks the result against the hash of its mask.
usb_stage_compose() {
    usb_stage_layout=$(load_factory_dsp_profiles && factory_dsp_usb_stage "$FIRMWARE_PROFILE") || return 1
    usb_stage_module=$(factory_dsp_usb_stage_module "$FIRMWARE_PROFILE") || return 1
    usb_stage_values=$(factory_dsp_usb_stage_values "$FIRMWARE_PROFILE") || return 1
    usb_stage_base=$1; usb_stage_output=$2
    set -- $usb_stage_layout
    [ "$#" = 5 ] || return 1
    case "$1$2$3$4" in *[!0-9]*) return 1;; esac
    usb_stage_records=$PAYLOAD/config$PROFILE_SUFFIX/usb-stage.pool
    [ -f "$usb_stage_records" ] && [ ! -L "$usb_stage_records" ] && [ "$(file_sha256 "$usb_stage_records")" = "$5" ] || return 1
    usb_stage_pool=$(od -An -tu4 -j"$2" -N4 "$usb_stage_base" | tr -d ' \n') || return 1
    case "$usb_stage_pool" in ''|*[!0-9]*) return 1;; esac
    usb_stage_total=$(wc -c < "$usb_stage_base") && usb_stage_added=$(wc -c < "$usb_stage_records") || return 1
    usb_stage_total=$((usb_stage_total)); usb_stage_added=$((usb_stage_added))
    usb_stage_end=$(($3 + usb_stage_pool))
    [ "$1" -lt "$2" ] && [ "$2" -lt "$3" ] && [ "$usb_stage_end" -le "$usb_stage_total" ] || return 1
    { head -c "$1" "$usb_stage_base" && printf "$usb_stage_module" &&
        tail -c "+$(($1 + 1))" "$usb_stage_base" | head -c "$((usb_stage_end - $1))" &&
        cat "$usb_stage_records" && tail -c "+$((usb_stage_end + 1))" "$usb_stage_base"; } > "$usb_stage_output" || return 1
    usb_stage_plus=0
    for usb_stage_item in $usb_stage_values; do
        if [ "$usb_stage_item" = + ]; then usb_stage_plus=$usb_stage_pool; continue; fi
        case "$usb_stage_item" in *[!0-9:]*|*:*:*|:*|*:) return 1;; *:*) ;; *) return 1;; esac
        [ "${usb_stage_item%%:*}" -lt "$1" ] || return 1
        usb_stage_value "$usb_stage_output" "${usb_stage_item%%:*}" "$((${usb_stage_item#*:} + usb_stage_plus))" || return 1
    done
    usb_stage_value "$usb_stage_output" "$(($2 + $4))" "$((usb_stage_pool + usb_stage_added))" &&
        usb_stage_value "$usb_stage_output" 8 "$((usb_stage_total - 12 + usb_stage_added + $4))"
}
# Writes the calibration file of <mask> to <path>. Masks up to 32 are files of the app. Masks
# 33 to 63 are the file of mask - 32 with the profile's five open-level bytes set; the caller
# checks the result against the hash of the mask, so a wrong byte is never mounted.
stage_calibration() {
    case "$1" in ''|*[!0-9]*) return 1;; esac
    # Masks 64 to 127: the file of mask - 64 with the USB headphone filter stage added. The stock
    # file (mask 64) is not in the app: it is the file of mask 32 with its five bytes set back.
    if [ "$1" -ge 64 ]; then
        [ "$1" -le 127 ] && usb_eq_supported || return 1
        if [ "$1" = 64 ]; then
            stage_edits=$(load_factory_dsp_profiles && factory_dsp_ull_open_undo "$FIRMWARE_PROFILE") || return 1
            cp "$PAYLOAD/config$PROFILE_SUFFIX/QRD_DVT_acdb_cal.expander_32.acdb" "$2.base" || return 1
            for stage_edit in $stage_edits; do
                case "$stage_edit" in *[!0-9:]*|*:*:*|:*|*:) rm -f "$2.base"; return 1;; *:*) ;; *) rm -f "$2.base"; return 1;; esac
                printf "\\${stage_edit#*:}" | dd of="$2.base" bs=1 seek="${stage_edit%%:*}" conv=notrunc 2>/dev/null || { rm -f "$2.base"; return 1; }
            done
        else
            stage_calibration "$(($1 - 64))" "$2.base" || { rm -f "$2.base"; return 1; }
        fi
        # The base is itself checked before anything is built on it.
        if [ "$(file_sha256 "$2.base")" != "$(expander_profile_hash "$(($1 - 64))")" ]; then rm -f "$2.base"; return 1; fi
        usb_stage_compose "$2.base" "$2"; stage_result=$?
        rm -f "$2.base"
        return "$stage_result"
    fi
    if [ "$1" -le 32 ]; then
        cp "$PAYLOAD/config$PROFILE_SUFFIX/QRD_DVT_acdb_cal.expander_$1.acdb" "$2"
        return
    fi
    [ "$1" -le 63 ] || return 1
    stage_edits=$(load_factory_dsp_profiles && factory_dsp_ull_open_edits "$FIRMWARE_PROFILE") || return 1
    cp "$PAYLOAD/config$PROFILE_SUFFIX/QRD_DVT_acdb_cal.expander_$(($1 - 32)).acdb" "$2" || return 1
    for stage_edit in $stage_edits; do
        case "$stage_edit" in *[!0-9:]*|*:*:*|:*|*:) return 1;; *:*) ;; *) return 1;; esac
        printf "\\${stage_edit#*:}" | dd of="$2" bs=1 seek="${stage_edit%%:*}" conv=notrunc 2>/dev/null || return 1
    done
}
expander_profile_hash() {
    case "$1" in
        0) printf '%s' "$ACDB_ORIGINAL";; 1) printf '%s' "$ACDB_MASK_1";;
        2) printf '%s' "$ACDB_MASK_2";; 3) printf '%s' "$ACDB_MASK_3";;
        4) printf '%s' "$ACDB_MASK_4";; 5) printf '%s' "$ACDB_MASK_5";;
        6) printf '%s' "$ACDB_MASK_6";; 7) printf '%s' "$ACDB_MASK_7";;
        *) load_factory_dsp_profiles && factory_dsp_profile_hash "$FIRMWARE_PROFILE" "$1";;
    esac
}
expander_hash_mask() {
    case "$1" in
        "$ACDB_ORIGINAL") printf 0;; "$ACDB_MASK_1") printf 1;;
        "$ACDB_MASK_2") printf 2;; "$ACDB_MASK_3") printf 3;;
        "$ACDB_MASK_4") printf 4;; "$ACDB_MASK_5") printf 5;;
        "$ACDB_MASK_6") printf 6;; "$ACDB_MASK_7") printf 7;;
        *) load_factory_dsp_profiles && factory_dsp_hash_mask "$FIRMWARE_PROFILE" "$1";;
    esac
}
# A mounted file of this app's own earlier build whose bytes the current build no
# longer makes (the S mini test build before its Primary filter edits). It counts
# as ours, so Apply can replace it, but it is never the current file: a restart
# is always pending while it is mounted.
acdb_superseded_mask() {
    load_factory_dsp_profiles && factory_dsp_superseded_mask "$FIRMWARE_PROFILE" "$1"
}
# Expected primary policy hash for <precision 0|1> <game path ull|primary>.
primary_policy_hash() {
    case "$2" in ull|primary) :;; *) return 1;; esac
    [ "$1" = 0 ] || [ "$PRECISION_SUPPORTED" = 1 ] || return 1
    if [ "$2" = "$FACTORY_GAME_PATH" ]; then
        case "$1" in 0) printf '%s' "$PRIMARY_ORIGINAL";; 1) printf '%s' "$PRIMARY_PCM24";; *) return 1;; esac
    else
        case "$1" in 0) printf '%s' "$PRIMARY_ALT";; 1) printf '%s' "$PRIMARY_PCM24_ALT";; *) return 1;; esac
    fi
}
# Payload file of the primary policy for <precision 0|1> <game path ull|primary>.
primary_asset() {
    primary_policy_hash "$1" "$2" >/dev/null || return 1
    if [ "$PRIMARY_KIND" = aidl ]; then
        if [ "$2" = "$FACTORY_GAME_PATH" ]; then printf 'config%s/audio_module_config_primary.original.xml' "$PROFILE_SUFFIX"
        else printf 'config%s/audio_module_config_primary.game_primary.xml' "$PROFILE_SUFFIX"; fi
        return 0
    fi
    primary_variant=original; [ "$1" = 0 ] || primary_variant=pcm8_24
    if [ "$2" = "$FACTORY_GAME_PATH" ]; then primary_dir=$PROFILE_SUFFIX; else primary_dir=$ALT_POLICY_SUFFIX; fi
    printf 'config%s/audio_policy_configuration.%s.xml' "$primary_dir" "$primary_variant"
}
# "<precision> <game path>" of a known primary policy hash of this profile.
primary_policy_parts() {
    for policy_pair in 0:ull 1:ull 0:primary 1:primary; do
        policy_hash=$(primary_policy_hash "${policy_pair%:*}" "${policy_pair#*:}") || continue
        [ -n "$1" ] && [ "$policy_hash" = "$1" ] || continue
        printf '%s %s' "${policy_pair%:*}" "${policy_pair#*:}"; return 0
    done
    return 1
}
mute_for_gain_return() {
    [ "$1" = 0 ] || return 0
    if [ "$(cfg quiet)" != 1 ] && ! mixer_is_quiet "$(file_sha256 "$VENDOR_MIXER")" &&
        ! mixer_is_quiet "$(file_sha256 "$MODULE/system/$MIXER_REL")"; then return 0; fi
    cmd media_session volume --stream 3 --set 0 >/dev/null 2>&1 || return 1
    media_volume=$(cmd media_session volume --stream 3 --get 2>/dev/null) || return 1
    media_index=$(printf '%s\n' "$media_volume" | sed -n 's/.*volume is \([0-9][0-9]*\).*/\1/p')
    [ "$media_index" = 0 ] || return 1
    MEDIA_MUTED_FOR_GAIN_RETURN=1
    kv media_muted_for_gain_return 1
}
gamewindow_compatible() {
    apk_path=$(pm path com.ayaneo.gamewindow 2>/dev/null | sed -n '1s/^package://p')
    [ -n "$apk_path" ] || return 1
    if [ "$apk_path" != "${CHECKED_APK_PATH:-}" ]; then
        CHECKED_APK_HASH=$(file_sha256 "$apk_path")
        CHECKED_APK_PATH=$apk_path
    fi
    [ "$CHECKED_APK_HASH" = "$GAMEWINDOW_HASH" ] ||
        { [ -n "${GAMEWINDOW_HASH_ALT:-}" ] && [ "$CHECKED_APK_HASH" = "$GAMEWINDOW_HASH_ALT" ]; } ||
        { [ -n "${GAMEWINDOW_HASH_ALT2:-}" ] && [ "$CHECKED_APK_HASH" = "$GAMEWINDOW_HASH_ALT2" ]; } || return 1
    # Pocket DS: the home app that runs the equaliser must be the inspected file as well.
    [ -n "${AYA_HOME_HASH:-}" ] || return 0
    home_path=$(pm path com.ayaneo.home 2>/dev/null | sed -n '1s/^package://p')
    [ -n "$home_path" ] || return 1
    if [ "$home_path" != "${CHECKED_HOME_PATH:-}" ]; then
        CHECKED_HOME_HASH=$(file_sha256 "$home_path")
        CHECKED_HOME_PATH=$home_path
    fi
    [ "$CHECKED_HOME_HASH" = "$AYA_HOME_HASH" ]
}

# yes: this is the DMG and GameWindow is a file the strip's pictures were drawn for.
# no: another device or another GameWindow. unknown: Android cannot say yet (early in boot).
wheel_strip_gate() {
    [ "$DEVICE_PROFILE" = dmg ] || { echo no; return 0; }
    strip_target=$(pm path com.ayaneo.gamewindow 2>/dev/null | sed -n '1s/^package://p')
    [ -n "$strip_target" ] && [ -f "$strip_target" ] || { echo unknown; return 0; }
    case "$(file_sha256 "$strip_target")" in
        "$WHEEL_STRIP_TARGET_DMG"|"$WHEEL_STRIP_TARGET_SHARED") echo yes;;
        *) echo no;;
    esac
}
# Switches the staged overlay on for a GameWindow it was drawn for and off for any other, so an
# update of GameWindow gets its own look back. On only while "Themed volume bar" is on (this app's
# service is in Android's list): the strip and picker are that switch's look on the DMG, and off,
# Restore and Remove everything give GameWindow's own back at once. Fails while Android's overlay
# service, package list or settings are not up yet; the caller tries again.
wheel_strip_sync() {
    strip_list=$(cmd overlay list --user 0 2>/dev/null) && [ -n "$strip_list" ] || return 1
    # The theme the app named, if its overlay is there; Dot Matrix otherwise (a module staged by
    # an earlier build has that one alone).
    strip_theme=$(read_value "$STATE/wheel_strip_theme")
    wheel_strip_known "$strip_theme" && printf '%s\n' "$strip_list" | grep -q -x -e ".* $(wheel_strip_package "$strip_theme")" || strip_theme=classic
    strip_gate=
    for strip_each in $WHEEL_STRIP_THEMES; do
        strip_line=$(printf '%s\n' "$strip_list" | grep -x -e ".* $(wheel_strip_package "$strip_each")" | head -n 1)
        [ -n "$strip_line" ] || continue
        if [ -z "$strip_gate" ]; then
            select_firmware_profile "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" || DEVICE_PROFILE=unknown
            strip_gate=$(wheel_strip_gate)
            [ "$strip_gate" != unknown ] || return 1
            if [ "$strip_gate" = yes ]; then
                volume_bar_read || return 1
                [ "$VOLUME_BAR_ON" = 1 ] || strip_gate=no
            fi
        fi
        strip_want=no; [ "$strip_gate" != yes ] || [ "$strip_each" != "$strip_theme" ] || strip_want=yes
        case "$strip_want:$strip_line" in
            yes:'[x]'*|no:'[ ]'*|no:---*) :;;
            yes:*) wheel_strip_switch enable "$(wheel_strip_package "$strip_each")" || return 1;;
            no:*) wheel_strip_switch disable "$(wheel_strip_package "$strip_each")" || return 1;;
        esac
    done
}
wheel_strip_switch() {
    case "$1" in
        enable) cmd overlay enable --user 0 "$2" >/dev/null 2>&1;;
        disable) cmd overlay disable --user 0 "$2" >/dev/null 2>&1;;
    esac
}

release_lock() {
    if [ "$LOCKED" = 1 ] && [ "$(read_value "$BASE/operation.lock/pid")" = "$$" ]; then
        rm -f "$BASE/operation.lock/pid"
        rmdir "$BASE/operation.lock" 2>/dev/null || :
    fi
    LOCKED=0
    if [ "$LOCK_FD_HELD" = 1 ]; then
        flock -u 9 9>&9 2>/dev/null || :
        exec 9>&-
        LOCK_FD_HELD=0
    fi
}

# The operation lock folder was made before the current boot (its time is older than now minus
# the uptime, with a few seconds of margin for the clock being set at boot; a restart takes longer).
lock_from_before_boot() {
    lock_made=$(stat -c %Y "$BASE/operation.lock" 2>/dev/null) || return 1
    lock_now=$(date +%s) || return 1
    lock_up=$(cut -d. -f1 /proc/uptime 2>/dev/null) || return 1
    case "$lock_made$lock_now$lock_up" in ''|*[!0-9]*) return 1;; esac
    [ "$lock_made" -lt $((lock_now - lock_up - 5)) ]
}

# The lock's process number is a running copy of one of this app's scripts.
lock_owner_is_ours() {
    case "$1" in ''|*[!0-9]*) return 1;; esac
    [ -r "/proc/$1/cmdline" ] || return 1
    tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null | grep -Eq '(dmgaudio|system_eq)\.sh'
}

# A lock whose owner was never written (an empty pid file) and that is older than a moment. Whoever takes the lock holds the
# guard (flock) from before the folder is made until after it is gone, and the kernel frees the
# guard when that step dies. So with the guard in hand, such a lock is nobody's: its step was cut
# off between making the folder and its owner's number reaching the disk (seen on a Pocket DMG,
# 2026-12-23: made 3 s before a restart, inside lock_from_before_boot's margin). The moment is for
# a worker of an older version, which made the folder without the guard and wrote its number at once.
lock_without_owner_is_old() {
    lock_made=$(stat -c %Y "$BASE/operation.lock" 2>/dev/null) || return 1
    lock_now=$(date +%s) || return 1
    case "$lock_made$lock_now" in ''|*[!0-9]*) return 1;; esac
    [ "$lock_made" -lt $((lock_now - 5)) ]
}
try_operation_lock() {
    # Kernel flock serializes stale-PID recovery too; it is released after a crash.
    # Keep the PID directory as inspectable metadata and for old worker versions.
    OPERATION_LOCK_BUSY=0
    exec 9>"$BASE/operation.guard" || return 1
    # Android mksh marks exec-opened FDs close-on-exec; explicitly pass FD9.
    if ! flock -n 9 9>&9; then OPERATION_LOCK_BUSY=1; exec 9>&-; return 1; fi
    LOCK_FD_HELD=1
    if ! mkdir "$BASE/operation.lock" 2>/dev/null; then
        [ ! -L "$BASE/operation.lock" ] || { release_lock; return 1; }
        # A lock made before this boot is stale whatever it holds: nothing from then is running,
        # and its process number may belong to another process by now. So a restart always clears
        # a lock that a restart or a power cut left behind. One from this boot is judged by its owner.
        lock_pid=$(read_value "$BASE/operation.lock/pid")
        if lock_from_before_boot; then
            # Unless the number is one of this app's own scripts, running now: then the clock moved.
            if lock_owner_is_ours "$lock_pid"; then OPERATION_LOCK_BUSY=1; release_lock; return 1; fi
        else
            case "$lock_pid" in
                '')
                    # No owner was written. Old enough: nobody's, cleared below. Younger: wait, like a busy one.
                    lock_without_owner_is_old || { OPERATION_LOCK_BUSY=1; release_lock; return 1; };;
                *[!0-9]*) release_lock; return 1;;
                *) if kill -0 "$lock_pid" 2>/dev/null; then OPERATION_LOCK_BUSY=1; release_lock; return 1; fi;;
            esac
        fi
        rm -f "$BASE/operation.lock/pid"
        if ! rmdir "$BASE/operation.lock" 2>/dev/null || ! mkdir "$BASE/operation.lock"; then
            release_lock; return 1
        fi
    fi
    LOCKED=1
    printf '%s\n' "$$" > "$BASE/operation.lock/pid" || { release_lock; return 1; }
}

wait_operation_lock() {
    # Foreground commands may overlap a short background EQ check. Wait only
    # for ownership to end: never retry a DSP write, remove a live lock or stop
    # its owner. Workers continue to use the nonblocking try_operation_lock.
    operation_wait_ticks=0
    while ! try_operation_lock; do
        [ "$OPERATION_LOCK_BUSY" = 1 ] || return 1
        if [ "$operation_wait_ticks" -ge 100 ]; then return 2; fi
        sleep 0.1 || return 1
        operation_wait_ticks=$((operation_wait_ticks+1))
    done
}

# Undoes an unfinished Apply: from the EXIT trap, or at the next Apply when the last
# one was killed or lost power before its trap ran (the operation lock is held then).
recover_apply() {
    if is_owned "$ROLLBACK" && [ -f "$ROLLBACK/module.existed" ]; then
        if [ -d "$ROLLBACK/module" ]; then
            rollback_apply || kv recovery 'Previous module transaction could not be fully restored; saved recovery files were retained. Do not restart until reviewed.'
        elif is_owned "$MODULE" && restore_prior_config && restore_apply_eq; then
            rm -rf "$ROLLBACK"
            if [ "$(cfg enabled)" = 1 ] && [ ! -f "$MODULE/disable" ] && [ ! -f "$MODULE/remove" ]; then start_daemon; fi
            kv recovery 'Apply stopped before replacing the previous module; its original configuration was restored.'
        else kv recovery 'Previous module state needs review; saved recovery files were retained.'; fi
    elif is_owned "$MODULE"; then
        if mute_for_gain_return 0; then
            touch "$MODULE/disable" 2>/dev/null || :
            if is_owned "$ROLLBACK" && [ -f "$ROLLBACK/config" ]; then restore_prior_config || :
            else write_config 0 0 aya 0 || :; fi
            if restore_apply_eq; then
                kv recovery 'Incomplete apply disabled its module and restored the previous EQ settings. Restore remains available.'
                is_owned "$ROLLBACK" && rm -rf "$ROLLBACK"
            else kv recovery 'Module disabled but previous EQ settings could not be fully restored; saved recovery files were retained.'; fi
        else
            # A new quiet profile is safer than silently scheduling +18 dB.
            restore_apply_eq || kv recovery 'Previous EQ settings could not be fully restored; saved recovery files were retained.'
            # At the start of the next Apply the options are not parsed yet: keep the saved
            # configuration then; that Apply stops for review on the leftover transaction.
            if [ "${RECOVERING_AT_APPLY:-0}" != 1 ] && mixer_is_quiet "$(file_sha256 "$MODULE/system/$MIXER_REL")"; then
                rm -f "$MODULE/disable"
                write_config "${volume:-0}" "${gate:-0}" "${eq:-aya}" 0 "${precision:-0}" 1 "${expander_ll:-0}" "${expander_ull:-0}" "${expander_media:-0}" "${eq_periodic:-0}" "${volume_mode:-recommended}" "${volume_custom_curve:-}" "${ull_bass_bypass:-0}" "${media_gain_unity:-0}" "${exact_volume_music:-0}" "${exact_volume_ull:-0}" "${game_path:-}" "${usb_eq:-0}" || :
            fi
            kv recovery 'Media mute could not be verified. The quiet profile was retained to avoid a speaker gain increase; retry Restore before restarting.'
        fi
    elif is_owned "$ROLLBACK"; then
        restore_prior_config && restore_apply_eq && rm -rf "$ROLLBACK"
    fi
}

cleanup() {
    [ "$MOUNTED_DEBUG" = 0 ] || umount /sys/kernel/debug >/dev/null 2>&1
    if [ "$APPLY_PENDING" = 1 ]; then recover_apply; fi
    release_lock
    [ -z "$DAEMON_SLEEP" ] || kill "$DAEMON_SLEEP" 2>/dev/null || :
    if [ "$DAEMON" = 1 ] && [ "$(read_value "$STATE/daemon.pid")" = "$$" ]; then
        rm -f "$STATE/daemon.pid" "$STATE/daemon.lock/pid"
        rmdir "$STATE/daemon.lock" 2>/dev/null || :
    fi
    if [ -n "$STAGING" ] && [ -d "$STAGING" ] && [ ! -L "$STAGING" ]; then rm -rf "$STAGING"; fi
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

# 0.6.5 and earlier wrote a staging folder's owner file last: one left by a killed Apply
# is known by our module id, staged as a regular file.
stage_from_old_build() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ ! -e "$1/owner" ] && [ -f "$1/module.prop" ] && [ ! -L "$1/module.prop" ] &&
        grep -qx 'id=dmg_audio_fix' "$1/module.prop"
}

conflicts() {
    conflict_paths=${1:-system/vendor/etc/audio_policy_volumes.xml system/vendor/etc/default_volume_tables.xml system/$MIXER_REL system/$PRIMARY_REL system/$ACDB_REL vendor/etc/audio_policy_volumes.xml vendor/etc/default_volume_tables.xml $MIXER_REL $PRIMARY_REL $ACDB_REL system/$TABLE_REL $TABLE_REL}
    for parent in /data/adb/modules /data/adb/modules_update; do
        [ -d "$parent" ] || continue
        for candidate in "$parent"/* "$parent"/.dmg_audio_fix.stage.*; do
            [ -d "$candidate" ] || continue
            if [ "$candidate" = "$MODULE" ]; then
                is_owned "$candidate" || { printf '%s' 'Unrecognized module using dmg_audio_fix ID'; return 1; }
                continue
            fi
            # Our own staging folder left by an Apply that died: the next Apply removes it.
            # One that is not ours is checked like any other module.
            case "${candidate##*/}" in .dmg_audio_fix.stage.*) ! is_owned "$candidate" && ! stage_from_old_build "$candidate" || continue;; esac
            # Pending/disabled overlays also require review; they may still be mounted this boot.
            for relative in $conflict_paths; do
                if [ -e "$candidate/$relative" ] || [ -L "$candidate/$relative" ]; then
                    printf 'Overlapping module: %s' "${candidate##*/}"; return 1
                fi
            done
        done
    done
    return 0
}

support_check() {
    SUPPORT_REASON=
    CUSTOM_VOLUME_MOUNTED=0
    CUSTOM_VOLUME_CSV=
    FIRMWARE=$(getprop ro.build.display.id)
    select_firmware_profile "$FIRMWARE" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" || SUPPORT_REASON='Unsupported device or firmware; supported profiles are DMG 0708, DMG 0303, EVO 0708 and S mini 0123'
    gamewindow_compatible || SUPPORT_REASON='Unknown AYA GameWindow version; EQ repair requires the inspected APK'
    VOLUME_HASH=$(file_sha256 "$VENDOR_VOLUME")
    MIXER_HASH=$(file_sha256 "$VENDOR_MIXER")
    PRIMARY_HASH=$(file_sha256 "$VENDOR_PRIMARY")
    ACDB_HASH=$(file_sha256 "$VENDOR_ACDB")
    TABLE_HASH=$(file_sha256 "$VENDOR_TABLE")
    RM_HASH=$(file_sha256 "$VENDOR_RM")
    exact_volume_support || :
    [ "$TABLE_HASH" = "$TABLE_ORIGINAL" ] || SUPPORT_REASON='Unknown default volume table'
    volume_module_policy_valid || SUPPORT_REASON='Unknown or modified app volume policy'
    case "$VOLUME_HASH" in
        "$VOLUME_ORIGINAL"|"$VOLUME_FIXED") ;;
        *) if custom_volume_mounted_matches; then CUSTOM_VOLUME_MOUNTED=1;
           else SUPPORT_REASON='Unknown music volume policy'; fi;;
    esac
    if [ "$VOLUME_BUILTIN_PROFILE" = 1 ] && [ "$TABLE_HASH" = "$TABLE_ORIGINAL" ]; then
        case "$VOLUME_HASH" in "$VOLUME_ORIGINAL"|"$VOLUME_FIXED") VOLUME_BUILTIN=1;; esac
        [ "$CUSTOM_VOLUME_MOUNTED" != 1 ] || VOLUME_BUILTIN=1
    fi
    case "$MIXER_HASH" in "$MIXER_ORIGINAL"|"$MIXER_FIXED"|"$MIXER_ORIGINAL_QUIET"|"$MIXER_FIXED_QUIET") ;; *) SUPPORT_REASON='Unknown speaker mixer configuration';; esac
    primary_policy_parts "$PRIMARY_HASH" >/dev/null || SUPPORT_REASON='Unknown primary audio output policy'
    expander_hash_mask "$ACDB_HASH" >/dev/null || acdb_superseded_mask "$ACDB_HASH" >/dev/null ||
        SUPPORT_REASON='Unknown speaker calibration database'
    if [ "$VOLUME_HASH" = "$VOLUME_FIXED" ] || [ "$MIXER_HASH" = "$MIXER_FIXED" ] || mixer_is_quiet "$MIXER_HASH" || { [ "$PRIMARY_HASH" != "$PRIMARY_ORIGINAL" ] && primary_policy_parts "$PRIMARY_HASH" >/dev/null; } || { [ "$ACDB_HASH" != "$ACDB_ORIGINAL" ] && expander_hash_mask "$ACDB_HASH" >/dev/null; } || acdb_superseded_mask "$ACDB_HASH" >/dev/null || { [ "$RM_HASH" != "$RM_ORIGINAL" ] && exact_volume_hash_mask "$RM_HASH" >/dev/null; }; then
        is_owned "$MODULE" || SUPPORT_REASON='Patched files are mounted without this app-owned module'
    fi
    CONFLICT=$(conflicts) || SUPPORT_REASON=$CONFLICT
    [ -z "$SUPPORT_REASON" ]
}

validate_payload() {
    [ "$(file_sha256 "$PAYLOAD/config/audio_policy_volumes.original.xml")" = "$VOLUME_ORIGINAL" ] &&
    [ "$(file_sha256 "$PAYLOAD/config$VOLUME_PROFILE_SUFFIX/audio_policy_volumes.fixed.xml")" = "$VOLUME_FIXED" ] &&
    [ "$(file_sha256 "$PAYLOAD/config$PROFILE_SUFFIX/default_volume_tables.xml")" = "$TABLE_ORIGINAL" ] &&
    { [ "$MIXER_SUPPORTED" != 1 ] || {
    [ "$(file_sha256 "$PAYLOAD/config$MIXER_PROFILE_SUFFIX/mixer_paths_kalama_qrd_dvt.original.xml")" = "$MIXER_ORIGINAL" ] &&
    [ "$(file_sha256 "$PAYLOAD/config$MIXER_PROFILE_SUFFIX/mixer_paths_kalama_qrd_dvt.fixed.xml")" = "$MIXER_FIXED" ] &&
    [ "$(file_sha256 "$PAYLOAD/config$MIXER_PROFILE_SUFFIX/mixer_paths_kalama_qrd_dvt.original_quiet.xml")" = "$MIXER_ORIGINAL_QUIET" ] &&
    [ "$(file_sha256 "$PAYLOAD/config$MIXER_PROFILE_SUFFIX/mixer_paths_kalama_qrd_dvt.fixed_quiet.xml")" = "$MIXER_FIXED_QUIET" ]; }; } || fail 'Payload configuration validation failed'
    for policy_pair in 0:ull 1:ull 0:primary 1:primary; do
        policy_expected=$(primary_policy_hash "${policy_pair%:*}" "${policy_pair#*:}") || continue
        policy_file=$(primary_asset "${policy_pair%:*}" "${policy_pair#*:}") || fail 'Payload configuration validation failed'
        [ "$(file_sha256 "$PAYLOAD/$policy_file")" = "$policy_expected" ] || fail 'Payload configuration validation failed'
    done
    load_factory_dsp_profiles || fail 'Factory DSP profile map is missing'
    profile_masks=$(factory_dsp_masks "$FIRMWARE_PROFILE") || fail 'Unknown factory DSP profile'
    for profile_mask in $profile_masks; do
        [ "$profile_mask" != 0 ] || continue
        [ "$(file_sha256 "$PAYLOAD/config$PROFILE_SUFFIX/QRD_DVT_acdb_cal.expander_$profile_mask.acdb")" = "$(expander_profile_hash "$profile_mask")" ] || fail 'Speaker calibration payload validation failed'
    done
    if ull_open_supported; then
        [ "$(file_sha256 "$PAYLOAD/config$PROFILE_SUFFIX/QRD_DVT_acdb_cal.expander_32.acdb")" = "$(expander_profile_hash 32)" ] || fail 'Speaker calibration payload validation failed'
    fi
    [ -f "$PAYLOAD/module/module.prop" ] && [ -f "$PAYLOAD/module/service.sh" ] && [ -f "$PAYLOAD/module/post-fs-data.sh" ] || fail 'Module templates are missing'
}

prepare_state() {
    if [ -e "$BASE" ] || [ -L "$BASE" ]; then
        is_owned "$BASE" || fail 'Unrecognized or symlinked state directory'
        mend_owner "$BASE" || fail 'Cannot identify the root state directory'
    else
        mkdir -m 700 "$BASE" || fail 'Cannot create root state directory'
        printf '%s\n' "$OWNER" > "$BASE/owner" || fail 'Cannot identify the root state directory'
        # Flushed at once: a power cut must not bring the owner file back empty.
        sync
    fi
    [ ! -L "$STATE" ] || fail 'State directory must not be a symbolic link'
    mkdir -p "$STATE" || fail 'Cannot create state directory'
    chmod 700 "$BASE" "$STATE"
    wait_operation_lock
    operation_lock_result=$?
    case "$operation_lock_result" in
        0) :;;
        2) kv operation_busy 1; fail operation_busy;;
        *) fail 'An earlier audio operation was cut off. Restart the device, then try again';;
    esac
}

valid_backup() {
    [ "$(read_value "$STATE/original/complete")" = "$OWNER" ] || return 1
    for backup_label in share sentinel; do
        case "$(read_value "$STATE/original/$backup_label.exists")" in
            0) :;; 1) [ -f "$STATE/original/$backup_label.value" ] || return 1;; *) return 1;;
        esac
    done
}

backup_eq() {
    if [ -e "$STATE/original" ]; then valid_backup || fail 'Original EQ backup is incomplete or unrecognized'; return 0; fi
    temp=$STATE/original.new
    [ ! -e "$temp" ] && [ ! -L "$temp" ] || fail 'Incomplete EQ backup needs review'
    mkdir "$temp" || fail 'Cannot create EQ backup'
    all_settings=$(settings --user 0 list system 2>/dev/null) || fail 'Cannot read Android system settings'
    [ -n "$all_settings" ] || fail 'Android settings are not ready'
    for label in share sentinel; do
        if [ "$label" = share ]; then key=$SHARE; else key=$SENTINEL; fi
        if printf '%s\n' "$all_settings" | grep -q "^$key="; then
            printf '1\n' > "$temp/$label.exists"
            original_value=$(setting "$key") || fail 'Cannot read an original EQ setting value'
            printf '%s\n' "$original_value" > "$temp/$label.value"
        else printf '0\n' > "$temp/$label.exists"; fi
    done
    printf '%s\n' "$OWNER" > "$temp/complete"
    mv "$temp" "$STATE/original" || fail 'Cannot finish EQ backup'
}

restore_eq_values() {
    eq_snapshot=$1
    [ "$(read_value "$eq_snapshot/complete")" = "$OWNER" ] || return 1
    # Restore the actual AYA switch before removing its startup sentinel.
    for label in share sentinel; do
        if [ "$label" = share ]; then key=$SHARE; else key=$SENTINEL; fi
        case "$(read_value "$eq_snapshot/$label.exists")" in
            1) [ -f "$eq_snapshot/$label.value" ] && put_setting "$key" "$(cat "$eq_snapshot/$label.value")" || return 1;;
            0) settings --user 0 delete system "$key" >/dev/null 2>&1 || return 1
               restored_settings=$(settings --user 0 list system 2>/dev/null) || return 1
               printf '%s\n' "$restored_settings" | grep -q "^$key=" && return 1;;
            *) return 1;;
        esac
    done
    return 0
}

restore_eq() {
    valid_backup && restore_eq_values "$STATE/original"
}

snapshot_apply_eq() {
    is_owned "$ROLLBACK" || return 1
    mkdir "$ROLLBACK/eq" || return 1
    apply_settings=$(settings --user 0 list system 2>/dev/null) || return 1
    [ -n "$apply_settings" ] || return 1
    for label in share sentinel; do
        if [ "$label" = share ]; then key=$SHARE; else key=$SENTINEL; fi
        if printf '%s\n' "$apply_settings" | grep -q "^$key="; then
            printf '1\n' > "$ROLLBACK/eq/$label.exists" || return 1
            apply_value=$(setting "$key") || return 1
            printf '%s\n' "$apply_value" > "$ROLLBACK/eq/$label.value" || return 1
        else printf '0\n' > "$ROLLBACK/eq/$label.exists" || return 1; fi
    done
    printf '%s\n' "$OWNER" > "$ROLLBACK/eq/complete"
}

restore_apply_eq() {
    [ -f "$ROLLBACK/eq.mutated" ] || return 0
    is_owned "$ROLLBACK" && restore_eq_values "$ROLLBACK/eq"
}

eq_presence() {
    # Never construct AudioEffect: that could create an engine while inspecting it.
    if [ "${FLINGER_SNAPSHOT_READY:-0}" = 1 ]; then flinger=$FLINGER_SNAPSHOT;
    else flinger=$(dumpsys -t 1 media.audio_flinger 2>/dev/null) || { printf unknown; return; }; fi
    [ -n "$flinger" ] || { printf unknown; return; }
    # This supported firmware emits these sections in every complete dump.
    # dumpsys can print a timeout/failure message while returning exit code 0.
    # Android 16 on the FIT Elite prints no effect libraries, TimeCheck or
    # retired lines; its complete dump ends with Patches, Device Effects and
    # Sound Dose. Only that profile accepts that layout.
    eq_dump_layout=kalama; [ "$FIRMWARE_PROFILE" = fitelite0409 ] && eq_dump_layout=fitelite
    printf '%s\n' "$flinger" | awk -v layout="$eq_dump_layout" '
        tolower($0) ~ /dump timeout|failed to dump|error dumping|permission denial|can.t find service/ {bad=1}
        /^Libraries loaded:/ {libraries=1}
        /^Output thread .*type [0-9]+/ {output=1}
        /^TimeCheck:/ {timecheck=1}
        /^retired \[.*\]$/ {complete=1}
        /^Patches:/ {patches=1}
        /^Device Effects:/ {device_effects=1}
        /^Sound Dose:/ {dose=1}
        END {if (layout == "fitelite") exit (bad || !output || !patches || !device_effects || !dose)
             exit (bad || !libraries || !output || !timecheck || !complete)}' || { printf unknown; return; }
    aya_pids=$(pidof com.ayaneo.gamewindow 2>/dev/null)
    [ -n "$aya_pids" ] || { printf off; return; }
    printf '%s\n' "$flinger" | awk -v pids="$aya_pids" -v layout="$eq_dump_layout" '
        BEGIN {split(pids,a," "); for(i in a) owned[a[i]]=1}
        /^Historical Thread Log/ {live=0}
        /^Input thread / {live=0}
        /^Output thread / {live=1; candidate=0; session=-1}
        !live {next}
        /effects for session/ {session=$NF}
        /Effect ID [0-9]+:/ {candidate=0}
        /Session State Registered Enabled Suspended/ && layout != "fitelite" {getline; enabled=$4}
        # Android 16 (FIT Elite) adds an Internal column before Enabled, which moves it to $5.
        /Session State Registered Internal Enabled Suspended/ && layout == "fitelite" {getline; enabled=$5}
        /- UUID: e0e6539b-1781-7261-676f-6d7573696340/ {if(session==0 && enabled=="y") candidate=1}
        candidate && ($1 in owned) && $2==2147483647 && $3=="yes" {found=1}
        END {print (found ? "on" : "off")}'
}

enforce_eq() {
    eq_selection=$1
    gamewindow_compatible || return 1
    # Pocket DS: no start-up defect and no sentinel key. "Use AYA Settings" writes nothing;
    # "Disable AYA EQ" sets the Ayaneo switch to off and reads it back.
    if [ "$AYA_EQ_PRESENT" != 1 ]; then
        [ "$eq_selection" = off ] || return 0
        [ "$(setting "$SHARE")" = 0 ] && return 0
        put_setting "$SHARE" 0 || return 1
        [ "$(setting "$SHARE")" = 0 ]
        return
    fi
    [ "$(setting "$SENTINEL")" = 0 ] || put_setting "$SENTINEL" 0 || return 1
    share_value=$(setting "$SHARE") || return 1
    # AYA mode preserves the actual user-controlled enable choice.
    [ "$eq_selection" != aya ] || [ "$share_value" != 1 ] || return 0
    eq_release_sent=0
    if [ "$share_value" = 1 ]; then
        put_setting "$SHARE" 0 || return 1
        eq_release_sent=1
    elif [ "$eq_selection" = off ] && [ "$share_value" != 0 ]; then
        put_setting "$SHARE" 0 || return 1
    fi
    # One logical check allows delayed service readiness/release. Four one-second
    # dumpsys calls + three one-second waits + one 0.3s pulse stay bounded.
    FLINGER_SNAPSHOT_READY=0
    eq_attempt=0
    while [ "$eq_attempt" -lt 4 ]; do
        case "$(eq_presence)" in
            off) return 0;;
            on) if [ "$eq_release_sent" = 0 ]; then
                    # A 0->0 write does not notify Settings observers.
                    put_setting "$SHARE" 1 || return 1
                    sleep 0.3
                    put_setting "$SHARE" 0 || return 1
                    eq_release_sent=1
                fi;;
            *) :;; # Unknown is not evidence that the engine is absent.
        esac
        eq_attempt=$((eq_attempt+1))
        [ "$eq_attempt" -ge 4 ] || sleep 1
    done
    return 1
}

eq_check_done() {
    current_boot=$(boot_id)
    [ -n "$current_boot" ] && [ "$(read_value "$STATE/eq.checked")" = "$current_boot:$1" ]
}

record_eq_check() {
    current_boot=$(boot_id)
    [ -n "$current_boot" ] || return 1
    printf '%s:%s\n' "$current_boot" "$1" > "$STATE/eq.checked.new" &&
        mv "$STATE/eq.checked.new" "$STATE/eq.checked"
}

stop_daemon() {
    # Apply/Restore invalidates the previous check before touching EQ settings.
    # A failed Apply can then restart the old worker to repair its saved mode.
    rm -f "$STATE/eq.checked" "$STATE/eq.checked.new"
    daemon_pid=$(read_value "$STATE/daemon.pid")
    case "$daemon_pid" in ''|*[!0-9]*) return 0;; esac
    if [ -r "/proc/$daemon_pid/cmdline" ]; then
        daemon_cmd=$(tr '\000' ' ' < "/proc/$daemon_pid/cmdline")
        case "$daemon_cmd" in *"$MODULE/backend/dmgaudio.sh daemon"*)
            kill "$daemon_pid" 2>/dev/null || :
            tries=0
            while kill -0 "$daemon_pid" 2>/dev/null && [ "$tries" -lt 20 ]; do sleep 0.1; tries=$((tries+1)); done
            kill -0 "$daemon_pid" 2>/dev/null && fail 'Previous EQ worker has not stopped'
            ;;
            *) : ;; # Reused/unrelated PID: never signal it.
        esac
    fi
    rm -f "$STATE/daemon.pid"
}

start_daemon() {
    nohup sh "$MODULE/service.sh" > "$STATE/service.log" 2>&1 < /dev/null 9>&- &
}

write_config() {
    # The legacy alias remains LL-only; new callers persist all three choices.
    config_volume_mode=${11-$(cfg volume_mode)}; config_volume_mode=${config_volume_mode:-recommended}
    case "$config_volume_mode" in recommended|custom) :;; *) return 1;; esac
    config_volume_curve=${12-$(cfg volume_custom_curve)}
    if [ -n "$config_volume_curve" ]; then config_volume_curve=$(normalize_volume_curve "$config_volume_curve") || return 1; fi
    case "${13:-0}:${14:-0}:${15:-0}:${16:-0}" in [01]:[01]:[01]:[01]) :;; *) return 1;; esac
    case "${17:-$FACTORY_GAME_PATH}" in ull|primary) :;; *) return 1;; esac
    case "${18:-0}" in 0|1) :;; *) return 1;; esac
    # The exact-volume keys are written only when a switch is on, so a config
    # without them is byte for byte the one earlier versions wrote.
    config_exact=
    if [ "${15:-0}:${16:-0}" != 0:0 ]; then config_exact=$(printf 'exact_volume_music=%s\nexact_volume_ull=%s\n' "${15}" "${16}"); fi
    # Likewise the game path, only when it is not the firmware's own.
    if [ "${17:-$FACTORY_GAME_PATH}" != "$FACTORY_GAME_PATH" ]; then config_exact=${config_exact:+$config_exact
}game_path=${17}; fi
    # And the USB headphone filter stage, only when it is on.
    if [ "${18:-0}" = 1 ]; then config_exact=${config_exact:+$config_exact
}usb_eq=1; fi
    printf 'volume=%s\ngate=%s\neq=%s\nenabled=%s\nprecision=%s\nquiet=%s\nexpander=%s\nexpander_ll=%s\nexpander_ull=%s\nexpander_media=%s\neq_periodic=%s\npending_boot_id=%s\nvolume_mode=%s\nvolume_custom_curve=%s\null_bass_bypass=%s\nmedia_gain_unity=%s\n' "$1" "$2" "$3" "$4" "${5:-0}" "${6:-0}" "${7:-0}" "${7:-0}" "${8:-0}" "${9:-0}" "${10:-0}" "$(boot_id)" "$config_volume_mode" "$config_volume_curve" "${13:-0}" "${14:-0}" > "$STATE/config.new" &&
    { [ -z "$config_exact" ] || printf '%s\n' "$config_exact" >> "$STATE/config.new"; } &&
    mv "$STATE/config.new" "$STATE/config"
}

begin_apply_transaction() {
    [ ! -e "$ROLLBACK" ] && [ ! -L "$ROLLBACK" ] || fail 'A previous apply transaction needs review'
    mkdir "$ROLLBACK" || fail 'Cannot create apply rollback state'
    printf '%s\n' "$OWNER" > "$ROLLBACK/owner" || fail 'Cannot identify apply rollback state'
    if [ -f "$STATE/config" ]; then
        cp "$STATE/config" "$ROLLBACK/config" || fail 'Cannot preserve prior configuration'
    else touch "$ROLLBACK/config.absent" || fail 'Cannot preserve absent configuration'; fi
    if [ -e "$MODULE" ]; then
        is_owned "$MODULE" || fail 'Cannot preserve an unrecognized module'
        touch "$ROLLBACK/module.existed" || fail 'Cannot preserve prior module state'
    fi
    APPLY_PENDING=1
}

restore_prior_config() {
    is_owned "$ROLLBACK" || return 1
    if [ -f "$ROLLBACK/config" ]; then
        cp "$ROLLBACK/config" "$STATE/config.rollback" && mv "$STATE/config.rollback" "$STATE/config"
    elif [ -f "$ROLLBACK/config.absent" ]; then rm -f "$STATE/config"
    else return 1; fi
}

rollback_apply() {
    is_owned "$ROLLBACK" && is_owned "$ROLLBACK/module" || return 1
    if [ -e "$MODULE" ]; then
        is_owned "$MODULE" || return 1
        [ ! -e "$ROLLBACK/failed-module" ] || return 1
        mv "$MODULE" "$ROLLBACK/failed-module" || return 1
    fi
    if ! mv "$ROLLBACK/module" "$MODULE"; then
        [ ! -d "$ROLLBACK/failed-module" ] || mv "$ROLLBACK/failed-module" "$MODULE"
        return 1
    fi
    restore_prior_config && restore_apply_eq || return 1
    rm -rf "$ROLLBACK"
    if [ "$(cfg enabled)" = 1 ] && [ ! -f "$MODULE/disable" ] && [ ! -f "$MODULE/remove" ]; then start_daemon; fi
    kv recovery 'Incomplete apply restored the previous owned module and exact configuration; speaker gain was not changed.'
}

stage_module() {
    STAGING=/data/adb/modules/.dmg_audio_fix.stage.$$
    [ ! -e "$STAGING" ] && [ ! -L "$STAGING" ] || fail 'Staging path already exists'
    # Marked disabled and owned before anything is copied: a crash part way leaves a
    # folder Magisk will not load and the next Apply recognises as ours.
    mkdir "$STAGING" && touch "$STAGING/disable" && printf '%s\n' "$OWNER" > "$STAGING/owner" || fail 'Cannot create module staging directory'
    # Only the kalama devices have the sku_kalama folder. The others get no folder here that no
    # file goes into: each staged file makes its own (an empty one would be a new vendor folder).
    if [ "$FIRMWARE_PROFILE" = fitelite0409 ] || [ "$FIRMWARE_PROFILE" = s2pro1126 ]; then
        mkdir -p "$STAGING/system/vendor/etc" "$STAGING/backend" || fail 'Cannot create module staging directory'
    else
        mkdir -p "$STAGING/system/vendor/etc/audio/sku_kalama" "$STAGING/backend" || fail 'Cannot create module staging directory'
    fi
    cp "$PAYLOAD/module/module.prop" "$STAGING/module.prop" && cp "$PAYLOAD/module/service.sh" "$STAGING/service.sh" &&
        cp "$PAYLOAD/module/post-fs-data.sh" "$STAGING/post-fs-data.sh" || fail 'Cannot copy module templates'
    # What post-fs-data.sh compares at boot, before Magisk mounts the audio files.
    printf 'build=%s\nmodel=%s\ntype=%s\n' "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" > "$STAGING/identity" || fail 'Cannot record the module firmware identity'
    cp "$PAYLOAD/dmgaudio.sh" "$STAGING/backend/dmgaudio.sh" || fail 'Cannot copy service backend'
    cp "$PAYLOAD/factory_dsp_profiles.sh" "$STAGING/backend/factory_dsp_profiles.sh" || fail 'Cannot copy factory DSP profile map'
    [ ! -f "$PAYLOAD/probe.dex" ] || cp "$PAYLOAD/probe.dex" "$STAGING/backend/probe.dex" || fail 'Cannot copy diagnostic probe'
    stock_volume_template=$(volume_stock_template) || fail 'Known stock volume template is missing'
    cp "$stock_volume_template" "$STAGING/backend/audio_policy_volumes.original.xml" || fail 'Cannot stage volume template'
    if [ "${CUSTOM_VOLUME_MOUNTED:-0}" = 1 ]; then
        write_volume_descriptor "$STAGING/volume-mounted" "$CUSTOM_VOLUME_CSV" "$(boot_id)" || fail 'Cannot preserve mounted curve identity'
    fi
    if [ "$1" = 1 ]; then
        if [ "${volume_mode:-recommended}" = custom ]; then
            volume_custom_curve=$(normalize_volume_curve "$volume_custom_curve") || fail 'Invalid custom volume curve'
            render_custom_volume "$volume_custom_curve" > "$STAGING/system/vendor/etc/audio_policy_volumes.xml" || fail 'Cannot stage custom volume curve'
            write_volume_descriptor "$STAGING/volume-custom" "$volume_custom_curve" any || fail 'Cannot identify custom volume curve'
            [ "$(file_sha256 "$STAGING/system/vendor/etc/audio_policy_volumes.xml")" = "$(custom_volume_hash "$volume_custom_curve")" ] || fail 'Custom volume curve validation failed'
        elif [ "$VOLUME_BUILTIN_PROFILE" = 0 ]; then
            cp "$PAYLOAD/config$VOLUME_PROFILE_SUFFIX/audio_policy_volumes.fixed.xml" "$STAGING/system/vendor/etc/audio_policy_volumes.xml" || fail 'Cannot stage volume policy'
        fi
    fi
    mixer_variant=
    case "$2:${4:-0}" in
        0:0) :;; 1:0) mixer_variant=fixed;;
        0:1) mixer_variant=original_quiet;; 1:1) mixer_variant=fixed_quiet;;
        *) fail 'Invalid speaker mixer options';;
    esac
    if [ -n "$mixer_variant" ]; then
        [ "$MIXER_SUPPORTED" = 1 ] || fail 'Speaker mixer options are not available on this device'
        mkdir -p "$STAGING/system/${MIXER_REL%/*}" || fail 'Cannot create mixer policy directory'
        cp "$PAYLOAD/config$MIXER_PROFILE_SUFFIX/mixer_paths_kalama_qrd_dvt.$mixer_variant.xml" "$STAGING/system/$MIXER_REL" || fail 'Cannot stage mixer policy'
    fi
    staged_game_path=${12:-$FACTORY_GAME_PATH}
    case "${3:-0}:$staged_game_path" in [01]:ull|[01]:primary) :;; *) fail 'Invalid primary output options';; esac
    primary_source=
    if [ "$staged_game_path" != "$FACTORY_GAME_PATH" ] || [ "${3:-0}" = 1 ]; then
        primary_source=$(primary_asset "${3:-0}" "$staged_game_path") || fail 'This primary output option is not available on this device'
    fi
    if [ -n "$primary_source" ]; then
        mkdir -p "$STAGING/system/${PRIMARY_REL%/*}" || fail 'Cannot create primary policy directory'
        cp "$PAYLOAD/$primary_source" "$STAGING/system/$PRIMARY_REL" || fail 'Cannot stage primary precision policy'
        [ "$(file_sha256 "$STAGING/system/$PRIMARY_REL")" = "$(primary_policy_hash "${3:-0}" "$staged_game_path")" ] || fail 'Staged primary policy validation failed'
    fi
    staged_expander_mask=$(calibration_mask "${5:-0}" "${6:-0}" "${7:-0}" "${8:-0}" "${9:-0}" "${11:-0}" "${13:-0}") || fail 'Invalid speaker calibration options'
    if [ "$staged_expander_mask" != 0 ]; then
        mkdir -p "$STAGING/system/${ACDB_REL%/*}" || fail 'Cannot create speaker calibration directory'
        stage_calibration "$staged_expander_mask" "$STAGING/system/$ACDB_REL" || fail 'Cannot stage speaker expander calibration'
        [ "$(file_sha256 "$STAGING/system/$ACDB_REL")" = "$(expander_profile_hash "$staged_expander_mask")" ] || fail 'Staged speaker calibration validation failed'
    fi
    staged_exact_mask=$(exact_volume_mask "${10:-0}" "${11:-0}" "${13:-0}") || fail 'Invalid exact volume options'
    if [ "$staged_exact_mask" != 0 ]; then
        staged_exact_variant=$(exact_volume_variant "$staged_exact_mask") || fail 'Invalid exact volume options'
        mkdir -p "$STAGING/system/${RM_REL%/*}" || fail 'Cannot create exact volume directory'
        cp "$PAYLOAD/$RM_ASSET.$staged_exact_variant.xml" "$STAGING/system/$RM_REL" || fail 'Cannot stage exact volume configuration'
        [ "$(file_sha256 "$STAGING/system/$RM_REL")" = "$(exact_volume_hash "$staged_exact_mask")" ] || fail 'Staged exact volume configuration validation failed'
    fi
    if [ "$(wheel_strip_gate)" = yes ]; then
        for staged_strip in $WHEEL_STRIP_THEMES; do
            staged_strip_asset=$(wheel_strip_asset "$staged_strip"); staged_strip_rel=$(wheel_strip_rel "$staged_strip")
            [ -f "$PAYLOAD/$staged_strip_asset" ] || fail 'The wheel strip overlay is missing from the payload'
            mkdir -p "$STAGING/system/${staged_strip_rel%/*}" && cp "$PAYLOAD/$staged_strip_asset" "$STAGING/system/$staged_strip_rel" || fail 'Cannot stage the wheel strip overlay'
            [ "$(file_sha256 "$STAGING/system/$staged_strip_rel")" = "$(file_sha256 "$PAYLOAD/$staged_strip_asset")" ] || fail 'Staged wheel strip overlay validation failed'
        done
    fi
    printf '%s\n' "$OWNER" > "$STAGING/owner"
    # Enable only after settings and the requested configuration are committed.
    touch "$STAGING/disable" || fail 'Cannot mark staging module disabled'
    chmod -R 755 "$STAGING" || fail 'Cannot set module directory permissions'
    find "$STAGING" -type f -exec chmod 644 {} \;
    chmod 755 "$STAGING/service.sh" "$STAGING/post-fs-data.sh" "$STAGING/backend/dmgaudio.sh"
    chown -R 0:0 "$STAGING" || fail 'Cannot set module ownership'
    chcon -R u:object_r:system_file:s0 "$STAGING" || fail 'Cannot label module files for Magisk'
    find "$STAGING/system/vendor/etc" -type f -exec chcon u:object_r:vendor_configs_file:s0 {} \; || fail 'Cannot label vendor configuration files'
    previous=$ROLLBACK/module
    [ ! -e "$previous" ] && [ ! -L "$previous" ] || fail 'A previous module transaction needs review'
    if [ -e "$MODULE" ]; then is_owned "$MODULE" || fail 'Refusing to replace unknown module'; mv "$MODULE" "$previous" || fail 'Cannot save previous module'; fi
    if ! mv "$STAGING" "$MODULE"; then
        fail 'Cannot publish staged module'
    fi
    STAGING=
}

gate_status() {
    GATE_STATUS=unknown
    QUIET_ROUTE_ACTIVE=0
    [ "$MIXER_SUPPORTED" = 1 ] || { GATE_STATUS=unsupported; return; }
    mixer_dump=$(tinymix 2>/dev/null) || return
    [ -n "$mixer_dump" ] || return
    # The Pocket S2 Pro's speaker amplifiers sit on the second WSA macro: the same controls,
    # named WSA2_. Every other device reads exactly as before.
    gate_macro=WSA
    [ "$FIRMWARE_PROFILE" != s2pro1126 ] || gate_macro=WSA2
    left=$(printf '%s\n' "$mixer_dump" | awk -v m="$gate_macro" '$0 ~ (m "_RX0 INP0 ") {print $NF;exit}')
    right=$(printf '%s\n' "$mixer_dump" | awk -v m="$gate_macro" '$0 ~ (m "_RX1 INP0 ") {print $NF;exit}')
    [ -n "$left" ] && [ -n "$right" ] || return
    other_inputs=$(printf '%s\n' "$mixer_dump" | awk -v m="$gate_macro" '$0 ~ (m "_RX[01] INP[12] |" m "_RX[01] MIX INP |" m "_RX0 INT0 SIDETONE MIX ") {if($NF!="ZERO") print $NF}')
    [ -z "$other_inputs" ] || return
    if [ "$left" = ZERO ] && [ "$right" = ZERO ]; then GATE_STATUS=idle; return; fi
    detector=
    for registers in /sys/kernel/debug/regmap/*lpass*/*registers; do
        [ -r "$registers" ] || continue
        register_dump=$(cat "$registers" 2>/dev/null) || continue
        detector=$(printf '%s\n' "$register_dump" | awk '$1=="2780:" {print $2;exit}')
        [ -z "$detector" ] || break
    done
    if [ -n "$detector" ]; then
        path_left=$(printf '%s\n' "$register_dump" | awk '$1=="2400:" {print $2;exit}')
        path_right=$(printf '%s\n' "$register_dump" | awk '$1=="2480:" {print $2;exit}')
        case "$path_left:$path_right" in [0-9a-fA-F][0-9a-fA-F]:[0-9a-fA-F][0-9a-fA-F]) ;;
            *) return;;
        esac
        # RX_PATH_CTL bit 5 is set on stream start and cleared on path power-down.
        # A retained mux selection alone cannot prove that a speaker path is powered.
        path_left_on=$((0x$path_left & 32)); path_right_on=$((0x$path_right & 32))
        if [ "$path_left_on" = 0 ] && [ "$path_right_on" = 0 ]; then GATE_STATUS=idle; return; fi
        [ "$left" = ZERO ] || [ "$path_left_on" != 0 ] || return
        [ "$right" = ZERO ] || [ "$path_right_on" != 0 ] || return
        if [ "$left" = RX0 ] && [ "$right" = RX1 ] && [ "$path_left_on" != 0 ] && [ "$path_right_on" != 0 ]; then QUIET_ROUTE_ACTIVE=1; fi
    fi
    case "$detector" in
        00) GATE_STATUS=off_clock_verified;;
        01|02|03) GATE_STATUS=clock_on;;
        *) if mixer_gate_off "$MIXER_HASH"; then GATE_STATUS=configured_off; else GATE_STATUS=original; fi;;
    esac
}

precision_runtime() {
    # Inspect only current output-thread headers. Historical/deep-buffer formats
    # and app track source formats must not certify the primary HAL sink.
    [ -n "${FLINGER_SNAPSHOT:-}" ] || { printf unknown; return; }
    printf '%s\n' "$FLINGER_SNAPSHOT" | awk '
        function finish() {
            if (live && primary) {
                primaries++
                if (standby_n==1 && standby=="no" && rate_n==1 && hal_n==1 && channels_n==1 && mask_n==1 && processing_n==1 && stream_n==1) {
                    complete++
                    if (mixer && fast && rate==48000 && hal=="0x4" && channels==2 && mask ~ /^0x0*3$/ && processing=="0x5") valid++
                }
            }
        }
        function reset() {
            primary=fast=mixer=standby_n=rate_n=hal_n=channels_n=mask_n=processing_n=stream_n=0
            standby=rate=hal=channels=mask=processing=""
        }
        /^Output thread / {
            finish(); reset(); live=1; mixer=($0 ~ /type 0 \(MIXER\):$/); next
        }
        /^(Historical Thread Log|Input thread )/ {finish(); reset(); live=0; next}
        !live {next}
        /^  Standby:/ {standby=$2; standby_n++; next}
        /^  Sample rate:/ {rate=$3; rate_n++; next}
        /^  HAL format:/ {hal=$3; hal_n++; next}
        /^  Channel count:/ {channels=$3; channels_n++; next}
        /^  Channel mask:/ {mask=$3; mask_n++; next}
        /^  Processing format:/ {processing=$3; processing_n++; next}
        /^  AudioStreamOut:/ {
            stream_n++
            primary=($0 ~ /AUDIO_OUTPUT_FLAG_PRIMARY[|)]/)
            fast=($0 ~ /AUDIO_OUTPUT_FLAG_FAST[|)]/)
        }
        END {
            finish()
            if (primaries!=1 || complete!=1) print "unknown"
            else print ((valid==1) ? "verified_pcm24" : "format_mismatch")
        }'
}

quiet_status() {
    QUIET_STATUS=unknown
    [ "$MIXER_SUPPORTED" = 1 ] || { QUIET_STATUS=unsupported; return; }
    QUIET_RAW_LEFT=$(printf '%s\n' "${mixer_dump:-}" | awk '/WSA_RX0 Digital Volume / {value=$NF; count++} END {if(count==1) print value}')
    QUIET_RAW_RIGHT=$(printf '%s\n' "${mixer_dump:-}" | awk '/WSA_RX1 Digital Volume / {value=$NF; count++} END {if(count==1) print value}')
    case "$MIXER_HASH" in
        "$MIXER_ORIGINAL"|"$MIXER_FIXED") QUIET_STATUS=original;;
        "$MIXER_ORIGINAL_QUIET"|"$MIXER_FIXED_QUIET") QUIET_STATUS=configured;;
    esac
    if [ "$enabled" = 1 ]; then
        quiet_expected=$(mixer_profile_hash "${requested_gate:-0}" "$requested_quiet")
        if [ "$requested_quiet" = 1 ] && [ "$MIXER_HASH" != "$quiet_expected" ]; then QUIET_STATUS=pending; REBOOT_REQUIRED=1; fi
        if [ "$requested_quiet" = 0 ] && mixer_is_quiet "$MIXER_HASH"; then QUIET_STATUS=pending; REBOOT_REQUIRED=1; fi
    elif [ "$enabled" = 0 ] && mixer_is_quiet "$MIXER_HASH"; then
        QUIET_STATUS=pending; REBOOT_REQUIRED=1
    fi
    # A route may intentionally select a different gain; retain configured then.
    # Raw 66 alone does not prove the reboot-persistent profile is installed.
    if [ "$QUIET_STATUS" = configured ] && is_owned "$MODULE" && [ "${QUIET_ROUTE_ACTIVE:-0}" = 1 ] &&
        [ "$QUIET_RAW_LEFT" = 66 ] && [ "$QUIET_RAW_RIGHT" = 66 ]; then QUIET_STATUS=active_verified; fi
}

expander_delta_clear() {
    # Persisted calibration overrides can supersede the vendor ACDB. Do not guess
    # whether an unknown entry is relevant to this graph.
    [ ! -L "$ACDB_DELTA" ] || return 1
    if [ ! -e "$ACDB_DELTA" ]; then
        delta_parent=${ACDB_DELTA%/*}
        [ -d "$delta_parent" ] && [ -r "$delta_parent" ] && [ -x "$delta_parent" ]
        return $?
    fi
    [ -d "$ACDB_DELTA" ] || return 1
    delta_entries=$(ls -A "$ACDB_DELTA" 2>/dev/null) || return 1
    [ -z "$delta_entries" ]
}

expander_group_status() {
    mounted_bit=$((EXPANDER_MOUNTED_MASK & $1))
    desired_bit=$((EXPANDER_DESIRED_MASK & $1))
    # Bit 32 belongs to the Exact volume switch: it alone does not make these switches pending.
    if [ "$((EXPANDER_MOUNTED_MASK & 31))" != "$((EXPANDER_DESIRED_MASK & 31))" ] && { [ "$mounted_bit" != 0 ] || [ "$desired_bit" != 0 ]; }; then
        printf pending
    elif [ "${ACDB_SUPERSEDED:-0}" = 1 ] && [ $(($1 & 24)) != 0 ] && [ "$mounted_bit" != 0 ]; then
        # The earlier build's factory DSP change lacks the current Primary edits.
        printf pending
    elif [ "$mounted_bit" != 0 ]; then
        if [ "$EXPANDER_DELTA_STATUS" = clear ]; then printf configured; else printf unknown; fi
    else printf original; fi
}

expander_status() {
    EXPANDER_STATUS=unknown
    EXPANDER_LL_STATUS=unknown
    EXPANDER_ULL_STATUS=unknown
    EXPANDER_MEDIA_STATUS=unknown
    ULL_BASS_BYPASS_STATUS=unknown
    MEDIA_GAIN_UNITY_STATUS=unknown
    EXPANDER_MOUNTED_MASK=unknown
    EXPANDER_DESIRED_MASK=unknown
    if expander_delta_clear; then EXPANDER_DELTA_STATUS=clear; else EXPANDER_DELTA_STATUS=possible_override; fi
    ACDB_SUPERSEDED=0
    if ! EXPANDER_MOUNTED_MASK=$(expander_hash_mask "${ACDB_HASH:-}"); then
        EXPANDER_MOUNTED_MASK=$(acdb_superseded_mask "${ACDB_HASH:-}") || { EXPANDER_MOUNTED_MASK=unknown; return; }
        ACDB_SUPERSEDED=1
    fi
    saved_expander_mask=$(calibration_mask "${requested_expander_ll:-${requested_expander:-0}}" "${requested_expander_ull:-0}" "${requested_expander_media:-0}" "${requested_ull_bass_bypass:-0}" "${requested_media_gain_unity:-0}" "${requested_exact_volume_ull:-0}" "${requested_usb_eq:-0}") || return
    [ "${MODULE_STATUS:-absent}" != conflict ] || return
    if [ "$EXPANDER_MOUNTED_MASK" != 0 ]; then is_owned "$MODULE" || return; fi
    EXPANDER_DESIRED_MASK=0
    if [ "${enabled:-0}" = 1 ]; then
        if [ "${MODULE_STATUS:-absent}" = enabled ] && is_owned "$MODULE"; then
            EXPANDER_DESIRED_MASK=$saved_expander_mask
        elif [ "${MODULE_STATUS:-absent}" != disabled ] && [ "$saved_expander_mask" != 0 ]; then
            EXPANDER_DESIRED_MASK=unknown
            return
        fi
    fi
    [ "$EXPANDER_MOUNTED_MASK" = "$EXPANDER_DESIRED_MASK" ] || REBOOT_REQUIRED=1
    [ "$ACDB_SUPERSEDED" = 0 ] || REBOOT_REQUIRED=1
    EXPANDER_LL_STATUS=$(expander_group_status 1)
    EXPANDER_ULL_STATUS=$(expander_group_status 2)
    EXPANDER_MEDIA_STATUS=$(expander_group_status 4)
    ULL_BASS_BYPASS_STATUS=$(expander_group_status 8)
    if media_gain_unity_supported; then MEDIA_GAIN_UNITY_STATUS=$(expander_group_status 16)
    else MEDIA_GAIN_UNITY_STATUS=unsupported; fi
    EXPANDER_STATUS=$EXPANDER_LL_STATUS # Legacy UI alias is LL-only.
}

exact_volume_group_status() {
    if [ "$EXACT_VOLUME_SUPPORTED" != 1 ]; then printf unsupported; return; fi
    mounted_bit=$((EXACT_VOLUME_MOUNTED_MASK & $1))
    desired_bit=$((EXACT_VOLUME_DESIRED_MASK & $1))
    # Per switch: the other switch changing does not change what this one does after the restart.
    if [ "$mounted_bit" != "$desired_bit" ]; then
        printf pending
    elif [ "$mounted_bit" != 0 ]; then printf configured
    else printf original; fi
}

exact_volume_status() {
    EXACT_VOLUME_MUSIC_STATUS=unknown
    EXACT_VOLUME_ULL_STATUS=unknown
    EXACT_VOLUME_DESIRED_MASK=unknown
    if [ "$EXACT_VOLUME_SUPPORTED" != 1 ]; then
        EXACT_VOLUME_MUSIC_STATUS=unsupported; EXACT_VOLUME_ULL_STATUS=unsupported; return
    fi
    saved_exact_mask=$(exact_volume_mask "$requested_exact_volume_music" "$requested_exact_volume_ull" "${requested_usb_eq:-0}") || return
    [ "${MODULE_STATUS:-absent}" != conflict ] || return
    EXACT_VOLUME_DESIRED_MASK=0
    if [ "${enabled:-0}" = 1 ]; then
        if [ "${MODULE_STATUS:-absent}" = enabled ] && is_owned "$MODULE"; then
            EXACT_VOLUME_DESIRED_MASK=$saved_exact_mask
        elif [ "${MODULE_STATUS:-absent}" != disabled ] && [ "$saved_exact_mask" != 0 ]; then
            EXACT_VOLUME_DESIRED_MASK=unknown
            return
        fi
    fi
    [ "$EXACT_VOLUME_MOUNTED_MASK" = "$EXACT_VOLUME_DESIRED_MASK" ] || REBOOT_REQUIRED=1
    EXACT_VOLUME_MUSIC_STATUS=$(exact_volume_group_status 1)
    EXACT_VOLUME_ULL_STATUS=$(exact_volume_group_status 2)
    # The switch's second half is in the calibration file (mask bit 32): until that is loaded too,
    # the switch is not fully in force.
    case "${EXPANDER_MOUNTED_MASK:-unknown}:${EXPANDER_DESIRED_MASK:-unknown}" in
        *[!0-9:]*) ;;
        *) [ "$((EXPANDER_MOUNTED_MASK & 32))" = "$((EXPANDER_DESIRED_MASK & 32))" ] || EXACT_VOLUME_ULL_STATUS=pending;;
    esac
}

# The USB headphone filter stage is in force when both of its files are loaded: the calibration
# file with the stage (mask bit 64) and the configuration asking for 24 bit on USB (mask bit 4).
usb_eq_status() {
    USB_EQ_STATUS=unsupported
    usb_eq_supported && [ "$EXACT_VOLUME_SUPPORTED" = 1 ] || return 0
    USB_EQ_STATUS=unknown
    case "${EXPANDER_MOUNTED_MASK:-unknown}:${EXPANDER_DESIRED_MASK:-unknown}:${EXACT_VOLUME_MOUNTED_MASK:-unknown}:${EXACT_VOLUME_DESIRED_MASK:-unknown}" in
        *[!0-9:]*) return 0;;
    esac
    usb_eq_mounted=$(((EXPANDER_MOUNTED_MASK & 64) / 64 + (EXACT_VOLUME_MOUNTED_MASK & 4) / 4))
    usb_eq_desired=$(((EXPANDER_DESIRED_MASK & 64) / 64 + (EXACT_VOLUME_DESIRED_MASK & 4) / 4))
    if [ "$usb_eq_mounted" != "$usb_eq_desired" ] || [ "$usb_eq_mounted" = 1 ]; then USB_EQ_STATUS=pending
    elif [ "$usb_eq_mounted" = 2 ]; then USB_EQ_STATUS=configured
    else USB_EQ_STATUS=original; fi
}

module_current_state() {
    is_owned "$MODULE" && [ ! -f "$MODULE/disable" ] && [ ! -f "$MODULE/remove" ] && [ "$(cfg enabled)" = 1 ] || return 0
    module_current=1
    for module_file in backend/dmgaudio.sh:dmgaudio.sh backend/factory_dsp_profiles.sh:factory_dsp_profiles.sh \
        post-fs-data.sh:module/post-fs-data.sh service.sh:module/service.sh; do
        installed=$(file_sha256 "$MODULE/${module_file%%:*}"); shipped=$(file_sha256 "$PAYLOAD/${module_file#*:}")
        [ -n "$shipped" ] || continue
        [ "$installed" = "$shipped" ] || module_current=0
    done
    # The DMG's strip and picker pictures are part of the module too: a build that changes only
    # them is offered like any other change. Compared by the payload's own list of checksums.
    if [ -f "$PAYLOAD/SHA256SUMS" ] && [ "$(wheel_strip_gate)" = yes ]; then
        for module_strip in $WHEEL_STRIP_THEMES; do
            shipped=$(awk -v f="$(wheel_strip_asset "$module_strip")" '$2 == f {print $1; exit}' "$PAYLOAD/SHA256SUMS")
            [ -n "$shipped" ] || continue
            [ "$(file_sha256 "$MODULE/system/$(wheel_strip_rel "$module_strip")")" = "$shipped" ] || module_current=0
        done
    fi
    kv module_current "$module_current"
}

report() {
    if is_root; then ROOT_STATUS=1; else ROOT_STATUS=0; fi
    if has_magisk; then MAGISK_STATUS=1; else MAGISK_STATUS=0; fi
    if support_check; then SUPPORTED=1; else SUPPORTED=0; fi
    MODULE_STATUS=absent
    if [ -e "$MODULE" ]; then
        if ! is_owned "$MODULE"; then MODULE_STATUS=conflict
        elif [ -f "$MODULE/disable" ] || [ -f "$MODULE/remove" ]; then MODULE_STATUS=disabled
        else MODULE_STATUS=enabled; fi
    fi
    requested_volume=$(cfg volume); requested_gate=$(cfg gate); requested_eq=$(cfg eq)
    requested_volume_mode=$(cfg volume_mode); requested_volume_mode=${requested_volume_mode:-recommended}
    requested_volume_curve=$(cfg volume_custom_curve)
    [ "$VOLUME_BUILTIN" != 1 ] || [ "$requested_volume_mode" = custom ] || requested_volume=0
    VOLUME_DESIRED_HASH=$VOLUME_ORIGINAL
    if [ "${requested_volume:-0}" = 1 ]; then
        if [ "$requested_volume_mode" = custom ]; then
            if requested_volume_curve=$(normalize_volume_curve "$requested_volume_curve") &&
               VOLUME_DESIRED_HASH=$(custom_volume_hash "$requested_volume_curve"); then
                VOLUME_EXPECTED="-758 $(printf '%s' "$requested_volume_curve" | tr ',' ' ')"
            else
                VOLUME_DESIRED_HASH=invalid
                SUPPORTED=0; SUPPORT_REASON='Saved custom volume curve is invalid'
            fi
        elif [ "$VOLUME_BUILTIN" != 1 ]; then VOLUME_DESIRED_HASH=$VOLUME_FIXED; fi
    fi
    requested_eq_periodic=$(cfg eq_periodic); requested_eq_periodic=${requested_eq_periodic:-0}
    requested_precision=$(cfg precision); requested_precision=${requested_precision:-0}
    requested_quiet=$(cfg quiet); requested_quiet=${requested_quiet:-0}
    requested_expander_ll=$(expander_choice ll)
    requested_expander_ull=$(expander_choice ull)
    requested_expander_media=$(expander_choice media)
    requested_ull_bass_bypass=$(factory_dsp_choice ull_bass_bypass)
    requested_media_gain_unity=$(factory_dsp_choice media_gain_unity)
    requested_exact_volume_music=$(exact_volume_choice exact_volume_music)
    requested_exact_volume_ull=$(exact_volume_choice exact_volume_ull)
    requested_usb_eq=$(usb_eq_choice)
    requested_game_path=$(cfg game_path); requested_game_path=${requested_game_path:-$FACTORY_GAME_PATH}
    requested_expander=$requested_expander_ll
    enabled=$(cfg enabled)
    REBOOT_REQUIRED=0
    if [ -n "$(cfg pending_boot_id)" ] && [ "$(cfg pending_boot_id)" = "$(boot_id)" ]; then REBOOT_REQUIRED=1; fi
    VOLUME_STATUS=unknown
    case "$VOLUME_HASH" in "$VOLUME_ORIGINAL") VOLUME_STATUS=original;; "$VOLUME_FIXED") VOLUME_STATUS=configured;; esac
    [ "${CUSTOM_VOLUME_MOUNTED:-0}" != 1 ] || VOLUME_STATUS=custom_configured
    if [ "$VOLUME_BUILTIN" = 1 ] && [ "${CUSTOM_VOLUME_MOUNTED:-0}" != 1 ]; then VOLUME_STATUS=firmware_fixed; fi
    PRECISION_STATUS=unknown
    GAME_PATH_STATUS=unknown
    mounted_precision=unknown; mounted_game_path=unknown
    if mounted_policy=$(primary_policy_parts "$PRIMARY_HASH"); then
        mounted_precision=${mounted_policy% *}; mounted_game_path=${mounted_policy#* }
        if [ "$mounted_precision" = 1 ]; then PRECISION_STATUS=configured; else PRECISION_STATUS=original; fi
        if [ "$mounted_game_path" = "$FACTORY_GAME_PATH" ]; then GAME_PATH_STATUS=original; else GAME_PATH_STATUS=configured; fi
    fi
    if [ "$enabled" = 1 ]; then
        if [ "$VOLUME_HASH" != "$VOLUME_DESIRED_HASH" ]; then VOLUME_STATUS=pending; REBOOT_REQUIRED=1; fi
        requested_mixer=$(mixer_profile_hash "${requested_gate:-0}" "$requested_quiet")
        [ "$MIXER_HASH" = "$requested_mixer" ] || REBOOT_REQUIRED=1
        desired_primary=$(primary_policy_hash "$requested_precision" "$requested_game_path") || desired_primary=
        if [ "$PRIMARY_HASH" != "$desired_primary" ]; then
            REBOOT_REQUIRED=1
            [ "$requested_precision" = "$mounted_precision" ] || PRECISION_STATUS=pending
            [ "$requested_game_path" = "$mounted_game_path" ] || GAME_PATH_STATUS=pending
        fi
    elif [ "$enabled" = 0 ]; then
        if [ "$VOLUME_HASH" != "$VOLUME_ORIGINAL" ] || [ "$MIXER_HASH" != "$MIXER_ORIGINAL" ] || [ "$PRIMARY_HASH" != "$PRIMARY_ORIGINAL" ]; then REBOOT_REQUIRED=1; fi
        [ "$mounted_precision" = 0 ] || PRECISION_STATUS=pending
        [ "$mounted_game_path" = "$FACTORY_GAME_PATH" ] || GAME_PATH_STATUS=pending
    fi
    if [ "${DO_PROBE:-0}" = 1 ] && [ -f "$PAYLOAD/probe.dex" ]; then
        probe_result=$(CLASSPATH="$PAYLOAD/probe.dex" app_process /system/bin AudioProbe inspect 2>/dev/null)
        curve_ok=$(printf '%s\n' "$probe_result" | awk -F= -v expected="$VOLUME_EXPECTED" '
            BEGIN {split(expected,e," ")}
            /^curve_[0-9]+=/ {i=substr($1,7)+0; if(NF!=2 || $2 !~ /^-?[0-9]+([.][0-9]+)?$/ || i<0 || i>15 || seen[i]++) bad=1; d=($2+0)-e[i+1]; if(d<0)d=-d; if(i==0){if($2+0>-100)bad=1}else if(d>0.002)bad=1; count++}
            /^probe_error=/ {bad=1}
            /^probe_ok=/ {if($0!="probe_ok=1" || probe_seen++)bad=1}
            END {print ((count==16 && probe_seen==1 && !bad) ? 1 : 0)}')
        if [ "$curve_ok" = 1 ] && [ "$VOLUME_HASH" = "$VOLUME_DESIRED_HASH" ]; then
            if [ "$requested_volume_mode" = custom ] && [ "${requested_volume:-0}" = 1 ]; then VOLUME_STATUS=custom_verified
            elif [ "$VOLUME_BUILTIN" = 1 ]; then VOLUME_STATUS=firmware_fixed_verified
            elif [ "$VOLUME_HASH" = "$VOLUME_FIXED" ]; then VOLUME_STATUS=fixed_verified; fi
        fi
        printf '%s\n' "$probe_result" | grep -E '^(curve_[0-9]+|probe_error)=' || :
    fi
    gate_status
    quiet_status
    expander_status
    exact_volume_status
    usb_eq_status
    # One snapshot serves both observations; it creates neither audio nor effects.
    FLINGER_SNAPSHOT=$(dumpsys media.audio_flinger 2>/dev/null) || FLINGER_SNAPSHOT=
    FLINGER_SNAPSHOT_READY=1
    PRECISION_RUNTIME=$(precision_runtime)
    [ "$PRECISION_SUPPORTED" = 1 ] || PRECISION_STATUS=unsupported
    if [ "$PRECISION_STATUS" = configured ]; then
        case "$PRECISION_RUNTIME" in verified_pcm24|format_mismatch) PRECISION_STATUS=$PRECISION_RUNTIME;; esac
    fi
    EQ_STATUS=$(eq_presence)
    # Pocket DS: no audio effect to look for; the Ayaneo switch itself says on or off.
    if [ "$AYA_EQ_PRESENT" != 1 ]; then
        case "$(setting "$SHARE")" in 0) EQ_STATUS=off;; 1) EQ_STATUS=on;; *) EQ_STATUS=unknown;; esac
    fi
    EQ_MODE=unmanaged
    [ "$enabled" != 1 ] || EQ_MODE=$requested_eq
    kv root "$ROOT_STATUS"; kv supported "$SUPPORTED"; kv firmware "$FIRMWARE"; kv magisk "$MAGISK_STATUS"
    kv firmware_profile "$FIRMWARE_PROFILE"; kv firmware_testing "$FIRMWARE_TESTING"; kv volume_builtin "$VOLUME_BUILTIN"
    kv device_profile "$DEVICE_PROFILE"; kv device_label "$DEVICE_LABEL"
    # Only the FIT Elite lacks these options; other profiles report exactly as before.
    if [ "$FIRMWARE_PROFILE" = fitelite0409 ]; then kv mixer_supported "$MIXER_SUPPORTED"; kv precision_supported "$PRECISION_SUPPORTED"; fi
    kv volume_mode "$requested_volume_mode"; kv volume_custom_curve "$requested_volume_curve"
    if [ "${requested_volume:-0}" = 1 ] || [ "$VOLUME_BUILTIN" = 1 ]; then kv volume_expected_curve "$VOLUME_EXPECTED"; fi
    kv module "$MODULE_STATUS"; kv volume_state "$VOLUME_STATUS"; kv gate_state "$GATE_STATUS"
    kv precision_state "$PRECISION_STATUS"; kv precision_requested "$requested_precision"
    # Set at boot by the module's post-fs-data.sh when this is not the firmware it was made for.
    if [ -e "$MODULE/skip_mount" ]; then kv module_skip_mount 1; else kv module_skip_mount 0; fi
    # After an app update the applied module still runs the backend and boot scripts of the
    # last Apply: say so, so the app can ask for Apply and a restart. Only while applied.
    module_current_state
    kv game_path_factory "$FACTORY_GAME_PATH"; kv game_path_state "$GAME_PATH_STATUS"; kv game_path_requested "$requested_game_path"
    [ "$mounted_game_path" = unknown ] || kv game_path_mounted "$mounted_game_path"
    kv quiet_state "$QUIET_STATUS"; kv quiet_requested "$requested_quiet"
    kv expander_state "$EXPANDER_STATUS"; kv expander_requested "$requested_expander"
    kv expander_ll_state "$EXPANDER_LL_STATUS"; kv expander_ll_requested "$requested_expander_ll"
    kv expander_ull_state "$EXPANDER_ULL_STATUS"; kv expander_ull_requested "$requested_expander_ull"
    kv expander_media_state "$EXPANDER_MEDIA_STATUS"; kv expander_media_requested "$requested_expander_media"
    kv ull_bass_bypass_state "$ULL_BASS_BYPASS_STATUS"; kv ull_bass_bypass_requested "$requested_ull_bass_bypass"
    kv media_gain_unity_state "$MEDIA_GAIN_UNITY_STATUS"; kv media_gain_unity_requested "$requested_media_gain_unity"
    if media_gain_unity_supported; then kv media_gain_unity_supported 1; else kv media_gain_unity_supported 0; fi
    kv expander_mounted_mask "$EXPANDER_MOUNTED_MASK"; kv expander_desired_mask "$EXPANDER_DESIRED_MASK"
    kv acdb_superseded "${ACDB_SUPERSEDED:-0}"
    kv exact_volume_supported "$EXACT_VOLUME_SUPPORTED"; [ -z "$EXACT_VOLUME_REASON" ] || kv exact_volume_reason "$EXACT_VOLUME_REASON"
    kv exact_volume_music_state "$EXACT_VOLUME_MUSIC_STATUS"; kv exact_volume_music_requested "$requested_exact_volume_music"
    kv exact_volume_ull_state "$EXACT_VOLUME_ULL_STATUS"; kv exact_volume_ull_requested "$requested_exact_volume_ull"
    kv exact_volume_mounted_mask "$EXACT_VOLUME_MOUNTED_MASK"; kv exact_volume_desired_mask "$EXACT_VOLUME_DESIRED_MASK"
    kv usb_eq_state "$USB_EQ_STATUS"; kv usb_eq_requested "$requested_usb_eq"
    kv expander_delta_state "$EXPANDER_DELTA_STATUS"
    kv quiet_raw_left "${QUIET_RAW_LEFT:-unknown}"; kv quiet_raw_right "${QUIET_RAW_RIGHT:-unknown}"
    kv eq_state "$EQ_STATUS"; kv eq_mode "$EQ_MODE"; kv reboot_required "$REBOOT_REQUIRED"
    # The loaded files differ from the saved choices, and nothing was applied
    # or restored in this boot: a restart has already not loaded them and
    # another will not either. The module does not hold the saved choices; it
    # was removed, replaced by the stock starter module, or switched off.
    if [ "$REBOOT_REQUIRED" = 1 ] && [ "$(cfg pending_boot_id)" != "$(boot_id)" ]; then kv saved_not_loaded 1
    else kv saved_not_loaded 0; fi
    kv eq_periodic_requested "$requested_eq_periodic"
    kv volume_requested "${requested_volume:-0}"; kv gate_requested "${requested_gate:-0}"; kv eq_desired "${requested_eq:-aya}"
    kv eq_share_value "$(setting "$SHARE")"; kv eq_sentinel_value "$(setting "$SENTINEL")"
    if is_root && is_owned "$BASE" && valid_backup && { [ ! -e "$MODULE" ] || is_owned "$MODULE"; }; then kv can_restore 1; else kv can_restore 0; fi
    [ -z "$SUPPORT_REASON" ] || kv support_reason "$SUPPORT_REASON"
    kv gate_note 'Idle detector status only; amplifier NG2 configuration and audible behavior are not certified by this reading.'
    kv precision_note 'Primary output format only; listening improvement and other route compatibility require separate validation.'
    kv quiet_note 'Quiet speaker mode lowers shared speaker gain and maximum output by 18 dB. Route-specific gains remain unchanged.'
    kv expander_note 'Speaker calibration file status only; live DSP state is not verified. Changes and removal require a restart to reload the calibration database.'
}

daemon_run() {
    is_root && is_owned "$BASE" && is_owned "$MODULE" || exit 1
    # A pid lock prevents duplicate boot/app workers. Commands are verified before signaling.
    if ! mkdir "$STATE/daemon.lock" 2>/dev/null; then
        existing=$(read_value "$STATE/daemon.lock/pid")
        case "$existing" in ''|*[!0-9]*) exit 0;; *)
            if [ -r "/proc/$existing/cmdline" ] && tr '\000' ' ' < "/proc/$existing/cmdline" | grep -Fq "$MODULE/backend/dmgaudio.sh daemon"; then exit 0; fi;;
        esac
        [ ! -L "$STATE/daemon.lock" ] || exit 1
        rm -f "$STATE/daemon.lock/pid"; rmdir "$STATE/daemon.lock" 2>/dev/null && mkdir "$STATE/daemon.lock" || exit 1
    fi
    DAEMON=1
    printf '%s\n' "$$" > "$STATE/daemon.lock/pid"
    printf '%s\n' "$$" > "$STATE/daemon.pid"
    wheel_strip_synced=0
    while [ "$(getprop sys.boot_completed)" != 1 ]; do
        [ ! -f "$MODULE/disable" ] && [ ! -f "$MODULE/remove" ] && [ "$(cfg enabled)" = 1 ] || exit 0
        # As early as Android answers, so GameWindow starts with the strip's pictures in place.
        [ "$wheel_strip_synced" = 1 ] || ! wheel_strip_sync || wheel_strip_synced=1
        sleep 2 & DAEMON_SLEEP=$!; wait "$DAEMON_SLEEP" || :; DAEMON_SLEEP=
    done
    [ "$wheel_strip_synced" = 1 ] || ! wheel_strip_sync || wheel_strip_synced=1
    first_eq_check=1
    while is_owned "$MODULE" && [ ! -f "$MODULE/disable" ] && [ ! -f "$MODULE/remove" ] && [ "$(cfg enabled)" = 1 ]; do
        if try_operation_lock; then
            worker_eq=$(cfg eq)
            worker_periodic=$(cfg eq_periodic); worker_periodic=${worker_periodic:-0}
            case "$worker_eq:$worker_periodic" in aya:[01]|off:[01]) ;; *) release_lock; exit 1;; esac
            support_check || { release_lock; exit 1; }
            check_result=0
            # Apply already checked EQ in this boot. Do not immediately repeat
            # it when its worker starts, or when boot service is started twice.
            if [ "$first_eq_check" != 1 ] || ! eq_check_done "$worker_eq"; then
                enforce_eq "$worker_eq" && record_eq_check "$worker_eq" || check_result=1
            fi
            first_eq_check=0
            release_lock
            if [ "$worker_periodic" = 0 ]; then exit "$check_result"; fi
        fi
        sleep 15 & DAEMON_SLEEP=$!; wait "$DAEMON_SLEEP" || :; DAEMON_SLEEP=
    done
}

# Restore: the app's module off, the tweaks recorded as off, the original EQ settings back,
# the Speaker EQ filters back to stock. Used by Restore and Remove everything.
restore_stock() {
    is_owned "$BASE" || fail 'No app-owned backup is available'
    [ ! -e "$MODULE" ] || is_owned "$MODULE" || fail 'Refusing to modify an unknown module'
    stop_live_speaker_eq
    prepare_state
    mute_for_gain_return 0 || fail 'Cannot verify media is muted; restore did not disable the speaker gain profile'
    [ ! -d "$MODULE" ] || touch "$MODULE/disable" || fail 'Cannot disable own module'
    stop_daemon
    write_config 0 0 aya 0 || fail 'Restore completed but state update failed'
    restore_eq || fail 'EQ backup restoration failed; module remains disabled'
    # Restore wins over an Apply that was killed earlier: its saved module must not come back.
    if is_owned "$ROLLBACK"; then rm -rf "$ROLLBACK" || fail 'Restore completed but an earlier apply transaction remains'; fi
}

stop_live_speaker_eq() {
    live_eq=$BASE/system-eq
    [ -e "$live_eq" ] || [ -L "$live_eq" ] || return 0
    # Run before taking operation.guard: the EQ controller takes the same lock.
    # Never execute a script from an unknown or writable runtime directory.
    [ ! -L "$BASE" ] && is_owned "$BASE" &&
        [ "$(stat -c %u:%a "$BASE" 2>/dev/null)" = 0:700 ] &&
        [ ! -L "$live_eq" ] && [ -d "$live_eq" ] &&
        [ "$(stat -c %u:%a "$live_eq" 2>/dev/null)" = 0:700 ] ||
        fail 'Cannot restore an unrecognized speaker EQ runtime'
    for live_eq_file in owner system_eq.sh dmgaudio.sh; do
        [ ! -L "$live_eq/$live_eq_file" ] && [ -f "$live_eq/$live_eq_file" ] &&
            [ "$(stat -c %u "$live_eq/$live_eq_file" 2>/dev/null)" = 0 ] ||
            fail 'Cannot execute an unprotected speaker EQ controller'
        case "$(stat -c %a "$live_eq/$live_eq_file" 2>/dev/null)" in
            400|500|600|700) :;; *) fail 'Speaker EQ controller permissions are not protected';;
        esac
    done
    [ "$(read_value "$live_eq/owner")" = dmg_system_eq_test_v1 ] ||
        fail 'Cannot restore an unknown speaker EQ runtime'
    /system/bin/sh "$live_eq/system_eq.sh" stop ||
        fail 'Speaker EQ restoration must finish before changing Ayaneo Equalizer or restoring all settings'
}

[ "${DMG_AUDIO_LIBRARY_ONLY:-0}" != 1 ] || return 0

command=${1:-inspect}
case "$command" in
    inspect) [ "$#" -le 1 ] || fail 'Unexpected arguments'; report; kv success 1;;
    overlay-grant)
        # Android blocks "Display over other apps" for apps installed from a file on newer
        # firmware (restricted settings) and otherwise sends the user to Settings. With root the
        # app allows its own overlay and notifications on a supported device; nothing else is changed.
        [ "$#" = 1 ] || fail 'Unexpected arguments'
        is_root || fail 'Root permission is required'
        select_firmware_profile "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" ||
            fail 'Overlay permission through root is only used on a supported device'
        appops set dev.dmgaudio.fix SYSTEM_ALERT_WINDOW allow || fail 'Android refused the overlay permission'
        kv overlay_granted 1
        # The tile's notification (its Stop action), asked by Android 13 and later; optional.
        if [ "$(getprop ro.build.version.sdk)" -ge 33 ] 2>/dev/null; then
            if pm grant dev.dmgaudio.fix android.permission.POST_NOTIFICATIONS >/dev/null 2>&1; then
                kv notifications_granted 1; else kv notifications_granted 0; fi
        fi
        kv success 1;;
    wheel-strip-theme)
        # Pocket DMG only: the app names its theme, and the wheel strip and picker overlay of that
        # theme is switched on in place of the one that was (all are staged with the module).
        # Only this app's own overlays are switched; nothing is written but the theme's name.
        [ "$#" = 2 ] || fail 'Usage: wheel-strip-theme <theme>'
        wheel_strip_known "$2" || fail 'Unknown theme'
        is_root || fail 'Root permission is required'
        select_firmware_profile "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" || DEVICE_PROFILE=unknown
        [ "$DEVICE_PROFILE" = dmg ] || fail 'The wheel strip is only on the Pocket DMG'
        is_owned "$BASE" && [ -d "$STATE" ] && [ ! -L "$STATE" ] || fail 'Apply your selections first'
        if [ "$(read_value "$STATE/wheel_strip_theme")" != "$2" ]; then
            printf '%s\n' "$2" > "$STATE/wheel_strip_theme.tmp" && mv -f "$STATE/wheel_strip_theme.tmp" "$STATE/wheel_strip_theme" ||
                fail 'Cannot save the theme'
        fi
        wheel_strip_sync || fail 'Android did not switch the overlay'
        kv wheel_strip_theme "$2"; kv success 1;;
    volume-bar)
        # Themed volume bar (optional, Pocket S2 Pro and Pocket S mini): this app's own accessibility
        # service, which takes the volume keys and draws the bar. Root adds it to or takes it out of
        # Android's list of enabled services; every other entry (AYA GameWindow's) stays, in order.
        # Switching on is offered on the S2 Pro and the S mini only. Reading and switching off work on any device
        # and firmware, so a firmware or GameWindow update can never leave the bar stuck on.
        [ "$#" = 2 ] || fail 'Usage: volume-bar on|off|status'
        case "$2" in on|off|status) ;; *) fail 'Usage: volume-bar on|off|status';; esac
        is_root || fail 'Root permission is required'
        if [ "$2" = on ]; then
            select_firmware_profile "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" ||
                fail 'The themed volume bar is only offered on a supported device'
            case "$DEVICE_PROFILE:$FIRMWARE_PROFILE" in
                s2pro:s2pro1126|smini:smini0123|ace:ace0728|dmg:0708|dmg:0303|evo:evo0708|fitelite:fitelite0409|ds:ds1226) ;;
                *) fail 'The themed volume bar is not offered on this device yet';;
            esac
        fi
        volume_bar_read || fail "$VOLUME_BAR_ERROR"
        case "$2" in
            on)
                # Android 14 "restricted settings": after an install from a file (every update
                # included) Android refuses an accessibility service of this app and takes the
                # entry out again. The same permission as "Allow restricted settings" in Android's
                # app info, for this app only, and always before the entry is written: an entry
                # Android refuses is removed by Android itself, and on the S2 Pro that removal was
                # seen to take AYA GameWindow's entry with it (2026-12-14).
                appops set dev.dmgaudio.fix ACCESS_RESTRICTED_SETTINGS allow ||
                    fail 'Android refused to allow the volume bar service'
                # The bar's "EQ" opens the Speaker EQ panel, which needs "display over other apps".
                # Until 2026-12-24 only the floating tile's switch gave it, so on a device where the
                # tile was never on (seen on a FIT Elite) "EQ" opened nothing. Optional: the bar works without.
                appops set dev.dmgaudio.fix SYSTEM_ALERT_WINDOW allow || :
                if [ "$VOLUME_BAR_ON" != 1 ]; then
                    volume_bar_before=$VOLUME_BAR_OTHERS
                    settings put secure enabled_accessibility_services "${VOLUME_BAR_OTHERS:+$VOLUME_BAR_OTHERS:}$VOLUME_BAR_COMPONENT" ||
                        fail 'Android refused the volume bar service'
                    settings put secure accessibility_enabled 1 || fail 'Android refused the volume bar service'
                    # Android decides a moment later. Report what it kept, not what was asked for.
                    sleep 1
                    volume_bar_read || fail "$VOLUME_BAR_ERROR"
                    # No other service's entry may be lost by this: what was there a second ago and
                    # what is there now, in order. Also, and first of all, when Android refused ours:
                    # on the S2 Pro that refusal emptied the whole list (2026-12-14).
                    volume_bar_merged=$volume_bar_before
                    for volume_bar_entry in $(printf '%s' "$VOLUME_BAR_OTHERS" | tr ':' ' '); do
                        case ":$volume_bar_merged:" in *":$volume_bar_entry:"*) ;;
                            *) volume_bar_merged="${volume_bar_merged:+$volume_bar_merged:}$volume_bar_entry";; esac
                    done
                    if [ "$VOLUME_BAR_ON" != 1 ]; then
                        if [ "$VOLUME_BAR_OTHERS" != "$volume_bar_merged" ]; then
                            settings put secure enabled_accessibility_services "$volume_bar_merged" ||
                                fail 'Android did not keep the volume bar service, and the other accessibility services could not be put back'
                        fi
                        fail 'Android did not keep the volume bar service'
                    fi
                    if [ "$VOLUME_BAR_OTHERS" != "$volume_bar_merged" ]; then
                        settings put secure enabled_accessibility_services "$volume_bar_merged:$VOLUME_BAR_COMPONENT" ||
                            fail 'Cannot keep the other accessibility services'
                    fi
                fi;;
            off) volume_bar_remove || fail 'Cannot switch the volume bar off';;
        esac
        # The DMG's strip and picker go with the switch. A miss here is put right at the next start.
        # The sync reads the bar's state again; a failed read there must not change this answer.
        volume_bar_answer=$VOLUME_BAR_ON
        [ "$2" = status ] || wheel_strip_sync || :
        kv volume_bar "$volume_bar_answer"; kv success 1;;
    spectrum-tap)
        # Spectrum bars from the speaker DSP's echo reference: the DSP's copy of what goes to the
        # speaker, every path (ULL included) with the EQ in it. Read by EchoTap from this app's own
        # APK, through app_process as root; reads only, nothing saved. A profile is listed here only
        # after music, a Primary game and a ULL game were measured on that device without a click.
        # Any other device answers spectrum_tap=0 and has no bars.
        # SPECTRUM_TAP_GAIN lifts the echo reference to the bars' range (dB).
        # run takes the user's own sensitivity for the bars, a whole number of dB from -16 to 16,
        # added to the device's lift. Display only.
        spectrum_trim=0
        case "$#:${2-}:${3-}" in
            2:check:|2:run:) ;;
            3:run:0|3:run:[1-9]|3:run:1[0-6]|3:run:-[1-9]|3:run:-1[0-6]) spectrum_trim=$3;;
            *) fail 'Usage: spectrum-tap check|run [level -16..16]';;
        esac
        is_root || fail 'Root permission is required'
        SPECTRUM_TAP_GAIN=
        # Set only where the echo reference was measured to follow the volume curve step by step
        # (ACE, 2026-12-13, firmware and custom curve, within 0.3 dB; FIT Elite, 2026-12-13, firmware
        # curve, steps 2 and 8, within 1 dB; DMG 0708, 2026-12-13, custom curve, looped sample, steps
        # 8 and 12 within 0.1 dB, steps 3 to 15 within 2 dB on music). It is the dB added to the lift
        # when the app takes the volume step out of the bars: the lift was chosen at a step that
        # attenuates by about this much.
        SPECTRUM_VOLUME_REFERENCE=
        if select_firmware_profile "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)"; then
            case "$DEVICE_PROFILE:$FIRMWARE_PROFILE" in
                evo:*) SPECTRUM_TAP_GAIN=24;;
                dmg:0303) SPECTRUM_TAP_GAIN=20;;
                dmg:0708) SPECTRUM_TAP_GAIN=20;;
                smini:*) SPECTRUM_TAP_GAIN=24;;
                # Measured 2026-12-12: the firmware curve is loud (-8.6 dB at step 7).
                ace:ace0728) SPECTRUM_TAP_GAIN=12;;
                # Measured 2026-12-13: music at steps 2 and 8 and a ULL game; the firmware curve is
                # loud here too (-7.9 dB at step 8), and the level equals the ACE's.
                fitelite:fitelite0409) SPECTRUM_TAP_GAIN=12;;
                # Measured 2026-12-14: music on the Media path at steps 2 and 8 of a custom curve
                # (-33 and -10.75 dB); the level is within about 2 dB of the FIT Elite's.
                s2pro:s2pro1126) SPECTRUM_TAP_GAIN=12;;
                # Measured 2026-12-28: music at steps 2 and 8 of its firmware curve (25.3 dB apart, the
                # curve says 25.6). Music only, no game measured. The DMG 0303's level: the same volume
                # table, and the one piece of music read about there.
                ds:ds1226) SPECTRUM_TAP_GAIN=20;;
            esac
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != ace:ace0728 ] || SPECTRUM_VOLUME_REFERENCE=-9
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != fitelite:fitelite0409 ] || SPECTRUM_VOLUME_REFERENCE=-8
            # Measured 2026-12-14 (custom curve, music, steps 2 and 8 within 1 dB). The FIT Elite's
            # value: the two read alike, from one piece of music.
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != s2pro:s2pro1126 ] || SPECTRUM_VOLUME_REFERENCE=-8
            # The lift of 20 with -14 puts the same sample about where the ACE shows it.
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != dmg:0708 ] || SPECTRUM_VOLUME_REFERENCE=-14
            # Measured 2026-12-14 (its firmware curve, the app's Media sample, steps 3, 8 and 12 within
            # 0.5 dB). The same sample reads within about 1 dB of the 0708, so it takes the 0708's value.
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != dmg:0303 ] || SPECTRUM_VOLUME_REFERENCE=-14
            # Measured 2026-12-14 (custom curve, the app's Media sample, steps 3, 8 and 12 within
            # 1.5 dB). 24 with -21 equals the ACE's 12 with -9: the two read alike at full scale.
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != evo:evo0708 ] || SPECTRUM_VOLUME_REFERENCE=-21
            # Measured 2026-12-14 (its firmware curve as a custom one, the app's Media sample, steps
            # 3, 8 and 12 within 0.4 dB). The same sample reads about 6.5 dB lower than on the EVO.
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != smini:smini0123 ] || SPECTRUM_VOLUME_REFERENCE=-15
            # Measured 2026-12-28 (its firmware curve, music, steps 2 and 8 within 0.3 dB). The DMG 0303's value.
            [ "$DEVICE_PROFILE:$FIRMWARE_PROFILE" != ds:ds1226 ] || SPECTRUM_VOLUME_REFERENCE=-14
        fi
        if [ -z "$SPECTRUM_TAP_GAIN" ]; then kv spectrum_tap 0; kv success 1; exit 0; fi
        if [ "$2" = check ]; then
            kv spectrum_tap 1
            if [ -n "$SPECTRUM_VOLUME_REFERENCE" ]; then kv spectrum_volume 1; else kv spectrum_volume 0; fi
            kv success 1; exit 0
        fi
        spectrum_apk=$(pm path dev.dmgaudio.fix 2>/dev/null | sed -n 's/^package://p' | head -n 1)
        case "$spectrum_apk" in
            /data/app/*/dev.dmgaudio.fix-*/base.apk) [ -f "$spectrum_apk" ] || fail 'The app was not found';;
            *) fail 'The app was not found';;
        esac
        # One line for the app before the helper's own lines: the curve that is mounted now.
        if [ -n "$SPECTRUM_VOLUME_REFERENCE" ] && spectrum_curve=$(spectrum_mounted_curve); then
            printf 'curve %s %s\n' "$SPECTRUM_VOLUME_REFERENCE" "$spectrum_curve"
        fi
        trap - EXIT
        CLASSPATH="$spectrum_apk" exec app_process /system/bin dev.dmgaudio.fix.EchoTap "$((SPECTRUM_TAP_GAIN + spectrum_trim))";;
    verify)
        [ "$#" = 1 ] || fail 'Unexpected arguments'
        if is_root && ! grep -q ' /sys/kernel/debug debugfs ' /proc/mounts; then
            mount -t debugfs debugfs /sys/kernel/debug >/dev/null 2>&1 && MOUNTED_DEBUG=1
        fi
        DO_PROBE=1; report; kv success 1;;
    apply)
        [ "$#" = 4 ] || [ "$#" = 5 ] || [ "$#" = 6 ] || [ "$#" = 7 ] || [ "$#" = 9 ] || [ "$#" = 10 ] || [ "$#" = 11 ] || [ "$#" = 12 ] || [ "$#" = 14 ] || [ "$#" = 16 ] || [ "$#" = 17 ] || [ "$#" = 18 ] || fail 'Usage: apply <volume 0|1> <gate 0|1> <aya|off> [precision 0|1 [quiet 0|1 [ll 0|1]]] or apply <volume> <gate> <aya|off> <precision> <quiet> <ll> <ull> <media> [eq_periodic 0|1 [recommended|custom [15 comma-separated dB levels [ull_bass_bypass 0|1 media_gain_unity 0|1 [exact_volume_music 0|1 exact_volume_ull 0|1 [game_path ull|primary [usb_eq 0|1]]]]]]]'
        volume=$2; gate=$3; eq=$4
        case "$volume:$gate:$eq" in [01]:[01]:aya|[01]:[01]:off) ;; [01]:[01]:repair) eq=aya;; *) fail 'Invalid option';; esac
        is_root || fail 'Root permission is required'
        has_magisk || fail 'Magisk is required for a reversible vendor overlay'
        support_check || fail "$SUPPORT_REASON"
        validate_payload
        if [ "$#" -ge 11 ]; then volume_mode=${11}; else volume_mode=$(cfg volume_mode); volume_mode=${volume_mode:-recommended}; fi
        case "$volume_mode" in recommended|custom) :;; *) fail 'Invalid volume curve mode';; esac
        if [ "$#" -ge 12 ]; then volume_custom_curve=${12}; else volume_custom_curve=$(cfg volume_custom_curve); fi
        if [ -n "$volume_custom_curve" ] || [ "$volume_mode" = custom ]; then
            volume_custom_curve=$(normalize_volume_curve "$volume_custom_curve") || fail 'Custom curve requires 15 strictly increasing levels from -96 to 0 dB, with at most two decimal places'
        fi
        [ "$VOLUME_BUILTIN" != 1 ] || [ "$volume_mode" = custom ] || volume=0
        [ "$eq" = off ] || stop_live_speaker_eq
        prepare_state
        # An Apply that was killed or lost power left its transaction behind; the lock
        # proves it is not running. Undo it as its own exit trap would have.
        if is_owned "$ROLLBACK"; then
            RECOVERING_AT_APPLY=1; recover_apply; RECOVERING_AT_APPLY=0
            [ ! -e "$ROLLBACK" ] && [ ! -L "$ROLLBACK" ] || fail 'A previous apply transaction needs review'
        fi
        # Staging folders of an Apply that died while copying: ours (owner file) or empty.
        for stale_stage in /data/adb/modules/.dmg_audio_fix.stage.*; do
            [ -d "$stale_stage" ] && [ ! -L "$stale_stage" ] || continue
            if is_owned "$stale_stage" || stage_from_old_build "$stale_stage" || [ -z "$(ls -A "$stale_stage" 2>/dev/null)" ]; then
                rm -rf "$stale_stage" || fail 'An earlier module staging folder needs review'
            fi
        done
        # A partial EQ backup is never used: backup_eq renames it only when complete.
        if [ -d "$STATE/original.new" ] && [ ! -L "$STATE/original.new" ]; then
            rm -rf "$STATE/original.new" || fail 'Incomplete EQ backup needs review'
        fi
        if [ "$#" -ge 5 ]; then precision=$5; else precision=$(cfg precision); precision=${precision:-0}; fi
        case "$precision" in 0|1) ;; *) fail 'Invalid precision option';; esac
        if [ "$#" -ge 6 ]; then quiet=$6; else quiet=$(cfg quiet); quiet=${quiet:-0}; fi
        case "$quiet" in 0|1) ;; *) fail 'Invalid quiet speaker option';; esac
        # Options this device does not have are recorded and staged as off.
        if [ "$MIXER_SUPPORTED" != 1 ]; then gate=0; quiet=0; fi
        [ "$PRECISION_SUPPORTED" = 1 ] || precision=0
        if [ "$#" -ge 7 ]; then expander_ll=$7; else expander_ll=$(expander_choice ll); fi
        if [ "$#" -ge 9 ]; then expander_ull=$8; expander_media=$9;
        else expander_ull=$(expander_choice ull); expander_media=$(expander_choice media); fi
        if [ "$#" -ge 10 ]; then eq_periodic=${10}; else eq_periodic=$(cfg eq_periodic); eq_periodic=${eq_periodic:-0}; fi
        case "$eq_periodic" in 0|1) ;; *) fail 'Invalid periodic EQ option';; esac
        if [ "$#" -ge 14 ]; then ull_bass_bypass=${13}; media_gain_unity=${14}
        else ull_bass_bypass=$(factory_dsp_choice ull_bass_bypass); media_gain_unity=$(factory_dsp_choice media_gain_unity); fi
        if [ "$#" -ge 16 ]; then exact_volume_music=${15}; exact_volume_ull=${16}
        else exact_volume_music=$(exact_volume_choice exact_volume_music); exact_volume_ull=$(exact_volume_choice exact_volume_ull); fi
        if [ "$#" -ge 18 ]; then usb_eq=${18}; else usb_eq=$(usb_eq_choice); fi
        case "$usb_eq" in 0|1) ;; *) fail 'Invalid USB headphone EQ option';; esac
        [ "$usb_eq" = 0 ] || usb_eq_supported || fail 'The USB headphone EQ is not available on this device'
        exact_selected_mask=$(exact_volume_mask "$exact_volume_music" "$exact_volume_ull" "$usb_eq") || fail 'Invalid exact volume option'
        if [ "$#" -ge 17 ]; then game_path=${17}; else game_path=$(cfg game_path); game_path=${game_path:-$FACTORY_GAME_PATH}; fi
        case "$game_path" in ull|primary) ;; *) fail 'Invalid game audio path option';; esac
        if [ "$exact_selected_mask" != 0 ] && [ "$EXACT_VOLUME_SUPPORTED" != 1 ]; then
            if [ "$((exact_selected_mask & 3))" = 0 ]; then
                fail "The USB headphone EQ is not available: ${EXACT_VOLUME_REASON:-unknown audio resource manager configuration}"
            fi
            fail "Exact volume is not available: ${EXACT_VOLUME_REASON:-unknown audio resource manager configuration}"
        fi
        expander_selected_mask=$(calibration_mask "$expander_ll" "$expander_ull" "$expander_media" "$ull_bass_bypass" "$media_gain_unity" "$exact_volume_ull" "$usb_eq") || fail 'Invalid speaker calibration option; Media volume reduction removal requires Pocket EVO'
        if [ "$expander_selected_mask" != 0 ]; then
            expander_delta_clear || fail 'Saved audio calibration overrides are present or unreadable; speaker calibration changes require review'
        fi
        backup_eq
        mute_for_gain_return "$quiet" || fail 'Cannot verify media is muted; speaker gain removal was not staged'
        # The transaction first: if the worker cannot be stopped, its rollback starts it again.
        begin_apply_transaction
        stop_daemon
        snapshot_apply_eq || fail 'Cannot preserve the current EQ settings'
        stage_module "$volume" "$gate" "$precision" "$quiet" "$expander_ll" "$expander_ull" "$expander_media" "$ull_bass_bypass" "$media_gain_unity" "$exact_volume_music" "$exact_volume_ull" "$game_path" "$usb_eq"
        write_config "$volume" "$gate" "$eq" 0 "$precision" "$quiet" "$expander_ll" "$expander_ull" "$expander_media" "$eq_periodic" "$volume_mode" "$volume_custom_curve" "$ull_bass_bypass" "$media_gain_unity" "$exact_volume_music" "$exact_volume_ull" "$game_path" "$usb_eq" || fail 'Cannot record the staged options'
        touch "$ROLLBACK/eq.mutated" || fail 'Cannot record the EQ rollback state'
        enforce_eq "$eq" || fail 'Immediate EQ setting update failed. Restore is available.'
        write_config "$volume" "$gate" "$eq" 1 "$precision" "$quiet" "$expander_ll" "$expander_ull" "$expander_media" "$eq_periodic" "$volume_mode" "$volume_custom_curve" "$ull_bass_bypass" "$media_gain_unity" "$exact_volume_music" "$exact_volume_ull" "$game_path" "$usb_eq" || fail 'Cannot commit the requested options'
        # On disk before the module is enabled: a power cut must not leave it enabled with files
        # that come back empty.
        sync
        rm -f "$MODULE/disable" || fail 'Cannot enable the prepared module'
        APPLY_PENDING=0
        is_owned "$ROLLBACK" && rm -rf "$ROLLBACK"
        sync
        record_eq_check "$eq" || kv eq_check_note 'EQ was verified; its worker will repeat the check because the boot marker could not be saved.'
        start_daemon
        report; kv reboot_required 1; kv success 1
        [ "$MEDIA_MUTED_FOR_GAIN_RETURN" = 0 ] || kv gain_return_note 'Media was muted before scheduling the return to stock speaker gain.'
        if [ "$MEDIA_MUTED_FOR_GAIN_RETURN" = 1 ]; then
            kv summary 'Media was muted before scheduling stock speaker gain. Options staged; restart Android to load the audio policy, mixer and calibration.'
        else kv summary 'Options staged in the app-owned Magisk module. Restart Android to load the audio policy, mixer and calibration. No amplifier protection settings were changed.'; fi;;
    restore)
        [ "$#" = 1 ] || fail 'Unexpected arguments'
        is_root || fail 'Root permission is required'
        restore_stock
        volume_bar_restore
        report; kv reboot_required 1; kv success 1
        [ "$MEDIA_MUTED_FOR_GAIN_RETURN" = 0 ] || kv gain_return_note 'Media was muted before scheduling the return to stock speaker gain.'
        if [ "$MEDIA_MUTED_FOR_GAIN_RETURN" = 1 ]; then
            kv summary 'Media was muted before scheduling stock speaker gain. Module disabled and original EQ settings restored; restart Android to remove audio overlays.'
        else kv summary 'App-owned module disabled and original EQ key values/existence restored. Restart Android to remove existing audio overlays.'; fi;;
    remove-all)
        # "Remove everything from this device": Restore first, in this same call, then what the
        # app placed outside its own data: the state folder (settings, EQ backups, the Speaker
        # EQ helper and its journal), the update folder, staging folders and the module, which
        # is disabled now and deleted by Magisk at the next start. Only folders this app owns.
        [ "$#" = 1 ] || fail 'Unexpected arguments'
        is_root || fail 'Root permission is required'
        for own_module in "$MODULE" "$PENDING_MODULE"; do
            [ ! -e "$own_module" ] && [ ! -L "$own_module" ] || is_owned "$own_module" ||
                fail 'Refusing to remove an unknown module'
        done
        [ ! -L "$UPDATE_DIR" ] || fail 'Refusing to remove an unknown update folder'
        volume_bar_restore
        # The mixer hashes of the quiet speaker profile differ by device (the S mini has its own).
        select_firmware_profile "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" || :
        if [ -e "$BASE" ] || [ -L "$BASE" ]; then
            is_owned "$BASE" || fail 'Refusing to remove an unknown state folder'
            was_quiet=$(cfg quiet)
            if [ ! -e "$MODULE" ] && [ ! -L "$MODULE" ] && [ ! -e "$ROLLBACK" ] && [ ! -L "$ROLLBACK" ] &&
                [ ! -e "$STATE/original" ] && [ ! -L "$STATE/original" ] &&
                [ ! -e "$STATE/original.new" ] && [ ! -L "$STATE/original.new" ]; then
                # Nothing was ever applied: opening the app made the folder, Apply makes the
                # backup. Only the Speaker EQ filters need to go back to stock.
                stop_live_speaker_eq
            else
                restore_stock
                # The quiet speaker profile gives stock speaker gain back only at a restart, and
                # the restart's media mute needs the state folder: keep it until then.
                if [ "$was_quiet" = 1 ] || mixer_is_quiet "$(file_sha256 "$VENDOR_MIXER")"; then
                    report; kv remove_after_restart 1; kv reboot_required 1; kv success 1
                    kv summary 'Restored. The quiet speaker profile is still loaded: restart Android, then use Remove everything again.'
                    exit 0
                fi
                release_lock
            fi
        fi
        if [ -d "$MODULE" ]; then
            touch "$MODULE/disable" && touch "$MODULE/remove" || fail 'Cannot mark the module for removal'
        fi
        rm -rf "$PENDING_MODULE" || fail 'Cannot remove the pending module'
        for stale_stage in "${MODULE%/*}"/.dmg_audio_fix.stage.*; do
            [ -d "$stale_stage" ] && [ ! -L "$stale_stage" ] || continue
            if is_owned "$stale_stage" || stage_from_old_build "$stale_stage"; then
                rm -rf "$stale_stage" || fail 'Cannot remove a module staging folder'
            fi
        done
        rm -rf "$UPDATE_DIR" || fail 'Cannot remove the update folder'
        if [ -e "$BASE" ] || [ -L "$BASE" ]; then
            is_owned "$BASE" && rm -rf "$BASE" || fail 'Cannot remove the state folder'
        fi
        kv removed 1; kv reboot_required 1; kv success 1
        kv summary 'Everything the app placed on this device was removed. Restart Android to unload the audio files; the module is deleted then.';;
    reboot)
        [ "$#" = 1 ] || fail 'Unexpected arguments'; is_root || fail 'Root permission is required'
        # The quiet profile's mixer hashes differ by device (the S mini has its own).
        select_firmware_profile "$(getprop ro.build.display.id)" "$(getprop ro.product.model)" "$(getprop ro.product.device.type)" || :
        if is_owned "$BASE" && is_owned "$MODULE" && mixer_is_quiet "$(file_sha256 "$VENDOR_MIXER")" &&
            { [ "$(cfg quiet)" != 1 ] || [ "$(cfg enabled)" != 1 ] || [ -f "$MODULE/disable" ] || [ -f "$MODULE/remove" ]; }; then
            prepare_state
            mute_for_gain_return 0 || fail 'Cannot verify media is muted; restart cancelled before stock speaker gain returns'
        fi
        kv success 1; reboot;;
    daemon) [ "$#" = 1 ] || exit 1; daemon_run;;
    *) fail 'Unknown command';;
esac
