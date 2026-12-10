#!/system/bin/sh
# Stock companion: no overlays, worker, EQ changes or app-state initialization.
ACTIVE=/data/adb/modules/dmg_audio_fix
OWNER=dmg_audio_fix_v1
reject() { abort "$* This stock module makes no audio changes. Use the APK to manage an existing configured installation."; }
owned() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ -f "$1/owner" ] && [ ! -L "$1/owner" ] &&
        [ "$(cat "$1/owner")" = "$OWNER" ]
}
stock_hash() {
    [ "$(sha256sum "$1" 2>/dev/null | awk '{print $1}')" = "$2" ] || reject 'Mounted audio configuration is not the supported stock version.'
}

[ "${BOOTMODE:-false}" = true ] || reject 'Install through the Magisk app while Android is running.'
command -v magisk >/dev/null 2>&1 && magisk -v >/dev/null 2>&1 || reject 'Magisk is required.'
# Select a complete model/type/build profile: equal build names do not imply
# interchangeable calibration, and no mixture of profile-specific files is valid.
case "$(getprop ro.product.model)|$(getprop ro.product.device.type)|$(getprop ro.build.display.id)" in
    'Pocket DMG|AR02|01.00_20250708_private_user')
        TABLE_STOCK=2f393725cde400638434bdbd5af18d662393a8c826449819b3cf527fecbbe651
        PRIMARY_STOCK=c3bbaf29e8e2260995182698cd518824e879fc4120b2401c4cec4ee6750d2c7d
        ACDB_STOCK=5ea49e3636a83421e52a1eaaa201e59c4b915e9332924cbb283c6bb0da3eee1f
        MIXER_STOCK=fa5720736e0beaa105b93269226762448b4081cebc3958963c49f7577a87d988
        ;;
    'Pocket DMG|AR02|01.00_20260303_private_user')
        TABLE_STOCK=700b3e3979801bc09875e948bfae489d4c488e8b17911e8dcc2eebbfd17bb4ec
        PRIMARY_STOCK=1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef
        ACDB_STOCK=28d2e528e44bf9abb5167c6cc065f9e7ed1a9329b2c28a5288b9f35c72298a34
        MIXER_STOCK=fa5720736e0beaa105b93269226762448b4081cebc3958963c49f7577a87d988
        ;;
    'Pocket EVO|AR07|01.00_20250708_private_user')
        TABLE_STOCK=a006bfcb33c6faa633bd8de92f3fe63a3953b2263e24588063fbcec6ffbb5292
        PRIMARY_STOCK=c3bbaf29e8e2260995182698cd518824e879fc4120b2401c4cec4ee6750d2c7d
        ACDB_STOCK=2567cbcdd251d3824b5136eb67e6ad685540bccf51703c87dd10f8409018f857
        MIXER_STOCK=fa5720736e0beaa105b93269226762448b4081cebc3958963c49f7577a87d988
        ;;
    # Pocket S mini 0123: same kalama paths; its own table, mixer and calibration.
    'Pocket S mini|AR16|01.00_20260123_private_user')
        TABLE_STOCK=3c3f7a62c1bab688d607ae552dfe608d3408f51d5d60f6e807167b11a92484b0
        PRIMARY_STOCK=1831b7a1fd5327c348902e3791f4f418d05ce742058d85d6fed96517701d4aef
        ACDB_STOCK=d0784691497210bd506b8ea0d08df85d659bdc090248d66fe45614bfd6be100c
        MIXER_STOCK=883018c133186660d7dd06a97a65052c992e6b8444e325f12eff468a452720c6
        ;;
    *) reject 'Unsupported device or firmware.';;
esac
[ ! -L /data/adb/modules ] && [ ! -L /data/adb/modules_update ] || reject 'Unrecognized module directories.'
case "$MODPATH" in "$ACTIVE"|/data/adb/modules_update/dmg_audio_fix) ;; *) reject 'Unexpected module installation path.';; esac
owned "$MODPATH" || reject 'Unrecognized archive ownership.'

# Never replace configured content: even disabled overlays may remain mounted.
if [ -e "$ACTIVE" ] || [ -L "$ACTIVE" ]; then
    owned "$ACTIVE" || reject 'Existing module ownership is unrecognized.'
    for entry in "$ACTIVE"/* "$ACTIVE"/.[!.]* "$ACTIVE"/..?*; do
        [ -e "$entry" ] || [ -L "$entry" ] || continue
        [ ! -L "$entry" ] && [ -f "$entry" ] || reject 'An existing configured module must be managed in the APK.'
        case "${entry##*/}" in
            module.prop|owner|customize.sh|README.txt|README.md|SHA256SUMS) ;;
            *) reject 'An existing configured module must be managed in the APK.';;
        esac
    done
fi
for parent in /data/adb/modules /data/adb/modules_update; do
    for candidate in "$parent"/*; do
        [ -d "$candidate" ] || continue
        if [ "$candidate" = "$ACTIVE" ] || [ "$candidate" = "$MODPATH" ]; then
            owned "$candidate" || reject 'Unrecognized module ownership.'
            continue
        fi
        for prefix in system/vendor vendor; do
            for relative in etc/audio_policy_volumes.xml etc/default_volume_tables.xml etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml etc/audio/sku_kalama_qssi/audio_policy_configuration.xml etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb; do
                [ ! -e "$candidate/$prefix/$relative" ] && [ ! -L "$candidate/$prefix/$relative" ] || reject "Overlapping audio module: ${candidate##*/}."
            done
        done
    done
done
stock_hash /vendor/etc/default_volume_tables.xml "$TABLE_STOCK"
stock_hash /vendor/etc/audio_policy_volumes.xml 6732440a6237e80159e71cd4b861d94b9aed6908070a43786f9e216bfbb3f2c7
stock_hash /vendor/etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml "$MIXER_STOCK"
stock_hash /vendor/etc/audio/sku_kalama_qssi/audio_policy_configuration.xml "$PRIMARY_STOCK"
stock_hash /vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb "$ACDB_STOCK"

set_perm_recursive "$MODPATH" 0 0 0755 0644 u:object_r:system_file:s0 || reject 'Cannot set module permissions.'
ui_print '- Stock defaults: all audio fixes remain off; no EQ or audio settings changed.'
ui_print '- Use the Ayaneo Audio Tweaks APK to select and Apply optional fixes.'
