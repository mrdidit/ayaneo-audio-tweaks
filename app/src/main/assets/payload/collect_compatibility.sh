#!/system/bin/sh
# Standalone evidence export: never sources the controller or changes audio state.
# Only the app-created destination below may be written. Runs via su -mm.
set -u
umask 022

fail() { printf 'success=0\nerror=%s\n' "$*"; exit 1; }
[ "$(id -u)" = 0 ] || fail 'Root access is required for a compatibility report.'
[ "$#" = 1 ] || fail 'Expected one private export directory.'
PAYLOAD=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P) || fail 'Cannot locate payload.'
FILES=$(CDPATH= cd -- "$PAYLOAD/.." && pwd -P) || fail 'Cannot locate app files.'
[ "$PAYLOAD" = "$FILES/payload" ] || fail 'Unexpected payload location.'
REQUESTED=$1
[ -d "$REQUESTED" ] && [ ! -L "$REQUESTED" ] || fail 'Export directory must already exist and not be a symlink.'
NAME=${REQUESTED##*/}
case "$NAME" in compatibility-*) ;; *) fail 'Unexpected export directory name.';; esac
case "$NAME" in *[!a-zA-Z0-9-]*) fail 'Invalid export directory name.';; esac
DEST=$(CDPATH= cd -- "$REQUESTED" && pwd -P) || fail 'Cannot resolve export directory.'
[ "$DEST" = "$FILES/$NAME" ] || fail 'Export directory must be a direct child of app files.'
[ -z "$(find "$DEST" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ] || fail 'Export directory must be empty.'
APP_OWNER=$(stat -c '%u:%g' "$DEST" 2>/dev/null) || fail 'Cannot inspect export owner.'
PARENT_OWNER=$(stat -c '%u:%g' "$FILES" 2>/dev/null) || fail 'Cannot inspect app owner.'
case "$APP_OWNER" in *[!0-9:]*|0:*|*:0|:*) fail 'Export directory must belong to the app.';; esac
[ "$APP_OWNER" = "$PARENT_OWNER" ] || fail 'Export owner does not match the app.'
PARTIAL=0
COPIED_BYTES=0
REPORT=$DEST/report.txt
SOURCES=$DEST/sources.tsv
mkdir "$DEST/vendor" "$DEST/gamewindow" "$DEST/snapshots" "$DEST/state" || fail 'Cannot create report directories.'
# App-owned directories permit cleanup even if collection is interrupted later.
chown "$APP_OWNER" "$DEST/vendor" "$DEST/gamewindow" "$DEST/snapshots" "$DEST/state" || fail 'Cannot assign report directories to the app.'
printf 'Ayaneo Audio Tweaks firmware compatibility evidence\nFormat: 2\n\nThis report does not establish compatibility or enable unsupported firmware.\nFiles are current mounted copies, which may include existing module overlays.\nNo settings, audio parameters, playback, apps or modules were changed.\nNo personal app data, account details, serial number or Android ID is collected.\n\n' > "$REPORT" || fail 'Cannot write report.'
printf 'export_file\toriginal_device_path\tbytes\n' > "$SOURCES"

note() { printf '%s\n' "$*" >> "$REPORT"; }
missing() { PARTIAL=1; note "Unavailable: $*"; }
# Pipe readers cap diagnostic output without limiting the command's unrelated
# runtime/cache files (app_process may open an existing ART cache). FIFO paths
# are private and removed before a successful report can be archived.
capture() {
    capture_name=$1; shift
    capture_file=$DEST/snapshots/$capture_name.txt
    capture_error=$DEST/snapshots/$capture_name.stderr.txt
    capture_out_pipe=$DEST/snapshots/$capture_name.stdout.pipe
    capture_err_pipe=$DEST/snapshots/$capture_name.stderr.pipe
    if ! command -v timeout >/dev/null 2>&1; then
        missing "$capture_name (timeout command unavailable; snapshot skipped)"
        return 1
    fi
    if ! mkfifo "$capture_out_pipe" "$capture_err_pipe"; then
        missing "$capture_name (cannot create bounded output pipes)"
        return 1
    fi
    head -c 2097152 < "$capture_out_pipe" > "$capture_file" &
    capture_out_pid=$!
    head -c 65536 < "$capture_err_pipe" > "$capture_error" &
    capture_err_pid=$!
    timeout -k 1 8 "$@" > "$capture_out_pipe" 2> "$capture_err_pipe"
    capture_rc=$?
    wait "$capture_out_pid" || capture_rc=1
    wait "$capture_err_pid" || capture_rc=1
    rm -f "$capture_out_pipe" "$capture_err_pipe"
    if [ "$(stat -c '%s' "$capture_file")" -ge 2097152 ] || [ "$(stat -c '%s' "$capture_error")" -ge 65536 ]; then
        missing "$capture_name (output size limit reached; snapshot may be incomplete)"
        return 1
    fi
    if [ "$capture_rc" != 0 ]; then
        missing "$capture_name (exit $capture_rc; snapshot may be incomplete)"
        return 1
    fi
    return 0
}
copy_evidence() {
    evidence_source=$1; evidence_relative=$2; evidence_limit=$3
    if [ ! -f "$evidence_source" ] || [ -L "$evidence_source" ]; then
        missing "$evidence_source (missing, unreadable, or symlink)"; return 1
    fi
    evidence_size=$(stat -c '%s' "$evidence_source" 2>/dev/null) || { missing "$evidence_source (size unavailable)"; return 1; }
    case "$evidence_size" in ''|*[!0-9]*) missing "$evidence_source (invalid size)"; return 1;; esac
    if [ "$evidence_size" -gt "$evidence_limit" ]; then
        missing "$evidence_source (exceeds export size limit)"; return 1
    fi
    if [ "$((COPIED_BYTES + evidence_size))" -gt 167772160 ]; then
        missing "$evidence_source (combined file export exceeds 160 MiB)"; return 1
    fi
    # Size may change between stat and copy. Limit this copy to its measured size.
    # Android mksh counts 512-byte blocks; some host shells use 1024.
    evidence_blocks=$(( (evidence_size + 511) / 512 ))
    [ "$evidence_blocks" -gt 0 ] || evidence_blocks=1
    if (ulimit -f "$evidence_blocks"; timeout -k 1 12 cp "$evidence_source" "$DEST/$evidence_relative") 2>/dev/null; then :
    else
        evidence_rc=$?
        rm -f "$DEST/$evidence_relative"
        missing "$evidence_source (copy failed or timed out, exit $evidence_rc)"; return 1
    fi
    evidence_actual=$(stat -c '%s' "$DEST/$evidence_relative" 2>/dev/null)
    if [ "$evidence_actual" != "$evidence_size" ]; then
        rm -f "$DEST/$evidence_relative"
        missing "$evidence_source (size changed during collection)"; return 1
    fi
    COPIED_BYTES=$((COPIED_BYTES + evidence_actual))
    printf '%s\t%s\t%s\n' "$evidence_relative" "$evidence_source" "$evidence_actual" >> "$SOURCES"
    return 0
}

# A file some firmware does not have: its absence is recorded, and is not a gap in the report.
copy_optional() {
    if [ ! -e "$1" ] && [ ! -L "$1" ]; then note "Not present: $1"; return 1; fi
    copy_evidence "$@"
}

note '=== Device and firmware ==='
for prop in ro.product.model ro.product.device.type ro.product.manufacturer ro.product.brand ro.product.name ro.product.device ro.build.display.id ro.build.id ro.build.version.incremental ro.build.fingerprint ro.vendor.build.fingerprint ro.build.version.release ro.build.version.sdk ro.build.version.security_patch ro.vendor.build.security_patch ro.product.cpu.abi ro.boot.hardware.sku; do
    value=$(getprop "$prop" 2>/dev/null)
    if [ -z "$value" ]; then
        value='(not set)'
        case "$prop" in ro.product.model|ro.product.device.type|ro.build.display.id) missing "Required firmware property $prop";; esac
    fi
    note "$prop=$value"
done
if capture kernel-release uname -r; then note "kernel_release=$(cat "$DEST/snapshots/kernel-release.txt")"; fi
capture kernel-version uname -v || :
capture magisk-version magisk -v || :
note ''
note '=== Ayaneo Equalizer saved values ==='
for key in ayaneo/share/equalizer_enabled ayaneo/setting/equalizer_enabled; do
    case "$key" in ayaneo/share/*) key_label=eq-share;; *) key_label=eq-startup;; esac
    if capture "$key_label" settings --user 0 get system "$key"; then
        note "$key=$(cat "$DEST/snapshots/$key_label.txt")"
    fi
done

note ''
note '=== Mounted audio files ==='
copy_evidence /vendor/etc/audio_policy_volumes.xml vendor/audio_policy_volumes.xml 16777216 || :
copy_evidence /vendor/etc/default_volume_tables.xml vendor/default_volume_tables.xml 16777216 || :
copy_evidence /vendor/etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml vendor/mixer_paths_kalama_qrd_dvt.xml 16777216 || :
copy_evidence /vendor/etc/audio/sku_kalama_qssi/audio_policy_configuration.xml vendor/audio_policy_configuration.xml 16777216 || :
copy_evidence /vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb vendor/QRD_DVT_acdb_cal.acdb 16777216 || :
# Which speaker path a stream takes, and the graph keys Speaker EQ looks up.
copy_optional /vendor/etc/audio/sku_kalama/resourcemanager_kalama_qrd.xml vendor/resourcemanager_kalama_qrd.xml 16777216 || :
copy_optional /vendor/etc/usecaseKvManager.xml vendor/usecaseKvManager.xml 16777216 || :
# Pocket FIT Elite (sun platform, AIDL audio HAL): its own file paths, on that model only.
if [ "$(getprop ro.product.model 2>/dev/null)" = 'Pocket FIT Elite' ]; then
    copy_optional /vendor/etc/audio/audio_module_config_primary.xml vendor/audio_module_config_primary.xml 16777216 || :
    copy_optional /vendor/etc/audio/sku_sun/mixer_paths_sun_qrd_sku2.xml vendor/mixer_paths_sun_qrd_sku2.xml 16777216 || :
    copy_optional /vendor/etc/audio/sku_sun/resourcemanager_sun_qrd_sku2.xml vendor/resourcemanager_sun_qrd_sku2.xml 16777216 || :
    copy_optional /vendor/etc/acdbdata/sun_qrd_sku2/QRD_sun_sku2_acdb_cal.acdb vendor/QRD_sun_sku2_acdb_cal.acdb 16777216 || :
fi

note ''
note '=== Audio libraries Speaker EQ depends on ==='
# Speaker EQ runs only against the exact builds of these four libraries it was
# checked with. A firmware with other builds needs them reviewed first.
for library in libagmclient.so libagm.so libar-gsl.so vendor.qti.hardware.AGMIPC@1.0-impl.so; do
    if copy_evidence "/vendor/lib64/$library" "vendor/$library" 33554432; then
        note "$library=$(sha256sum "$DEST/vendor/$library" | awk '{print $1}')"
    fi
done
if [ -f /vendor/bin/hw/android.hardware.audio.service_64 ] && [ ! -L /vendor/bin/hw/android.hardware.audio.service_64 ]; then
    note 'audio_service_64=present'
else
    note 'audio_service_64=absent'
fi

note ''
note '=== This app: module and saved choices ==='
# The app's own files only: which tweaks are saved, and what its module overlays.
OWN_BASE=/data/adb/dmg_audio_fix
for own_module in /data/adb/modules/dmg_audio_fix /data/adb/modules_update/dmg_audio_fix; do
    case "$own_module" in */modules_update/*) own_label=own_module_update;; *) own_label=own_module;; esac
    if [ -L "$own_module" ]; then note "$own_label=symlink (not read)"; PARTIAL=1; continue; fi
    if [ ! -d "$own_module" ]; then note "$own_label=absent"; continue; fi
    own_state=enabled
    [ ! -e "$own_module/disable" ] || own_state=disabled
    [ ! -e "$own_module/remove" ] || own_state=removal_pending
    note "$own_label=$own_state"
    if [ -f "$own_module/module.prop" ] && [ ! -L "$own_module/module.prop" ]; then
        head -c 65536 "$own_module/module.prop" | awk -F= '$1=="id" || $1=="version" || $1=="versionCode" {print "  " $0}' >> "$REPORT"
    fi
    # Names and hashes of what the module puts over the firmware; the files themselves are the mounted copies above.
    find "$own_module" -type f ! -name module.prop 2>/dev/null | head -n 64 | while IFS= read -r own_file; do
        case "$own_file" in *[!a-zA-Z0-9/._@+-]*) continue;; esac
        printf '  %s %s\n' "$(sha256sum "$own_file" 2>/dev/null | awk '{print $1}')" "${own_file#"$own_module"/}" >> "$REPORT"
    done
done
if [ -d "$OWN_BASE" ] && [ ! -L "$OWN_BASE" ] && [ ! -L "$OWN_BASE/state" ] && [ ! -L "$OWN_BASE/system-eq" ]; then
    copy_optional "$OWN_BASE/state/config" state/tweaks-config.txt 65536 || :
    copy_optional "$OWN_BASE/state/service.log" state/boot-service-log.txt 1048576 || :
    copy_optional "$OWN_BASE/system-eq/config" state/speaker-eq-config.txt 65536 || :
    if [ -e "$OWN_BASE/operation.lock" ]; then note 'operation_lock=present'; else note 'operation_lock=absent'; fi
else
    note 'own_state=absent'
fi

note ''
note '=== GameWindow package ==='
# Package output is filtered before it enters the report; no permission or account dump.
if capture gamewindow-package-raw dumpsys -t 5 package com.ayaneo.gamewindow; then
    awk '/^[ \t]*versionCode=|^[ \t]*versionName=/ {print; n++; if(n >= 8) exit}' "$DEST/snapshots/gamewindow-package-raw.txt" > "$DEST/gamewindow/package-metadata.txt"
    [ -s "$DEST/gamewindow/package-metadata.txt" ] || missing 'GameWindow version metadata'
fi
rm -f "$DEST/snapshots/gamewindow-package-raw.txt" "$DEST/snapshots/gamewindow-package-raw.stderr.txt"
# Only pm-reported APKs under known Android install roots are eligible. Reject
# traversal, unusual characters and any symlink in the path; never follow pm to
# private app data or a different extension.
valid_apk_path() {
    case "$1" in /data/app/*.apk|/system/app/*.apk|/system/priv-app/*.apk|/system_ext/app/*.apk|/system_ext/priv-app/*.apk|/product/app/*.apk|/product/priv-app/*.apk|/vendor/app/*.apk|/vendor/priv-app/*.apk) ;; *) return 1;; esac
    case "$1" in *[!a-zA-Z0-9/._+=@~-]*|*/../*|*/./*|*//*|*/..|*/.) return 1;; esac
    apk_component=$1
    while [ "$apk_component" != / ]; do
        [ ! -L "$apk_component" ] || return 1
        apk_component=${apk_component%/*}; [ -n "$apk_component" ] || apk_component=/
    done
    return 0
}
APK_COUNT=0
APK_TOTAL=0
if capture gamewindow-paths-raw pm path com.ayaneo.gamewindow; then
    while IFS= read -r package_line; do
        case "$package_line" in package:*) apk_path=${package_line#package:};; '') continue;; *) missing 'Unexpected GameWindow package-path response'; continue;; esac
        if ! valid_apk_path "$apk_path"; then missing 'GameWindow APK path rejected by export allowlist'; continue; fi
        APK_COUNT=$((APK_COUNT + 1))
        if [ "$APK_COUNT" -gt 32 ]; then missing 'GameWindow has more than 32 APK paths'; break; fi
        apk_size=$(stat -c '%s' "$apk_path" 2>/dev/null)
        case "$apk_size" in ''|*[!0-9]*) missing 'GameWindow APK size unavailable'; continue;; esac
        if [ "$apk_size" -gt 134217728 ] || [ "$((APK_TOTAL + apk_size))" -gt 268435456 ]; then missing 'GameWindow APK export size limit reached'; continue; fi
        APK_TOTAL=$((APK_TOTAL + apk_size))
        copy_evidence "$apk_path" "gamewindow/apk-$APK_COUNT.apk" 134217728 || :
    done < "$DEST/snapshots/gamewindow-paths-raw.txt"
fi
rm -f "$DEST/snapshots/gamewindow-paths-raw.txt" "$DEST/snapshots/gamewindow-paths-raw.stderr.txt"
[ "$APK_COUNT" -gt 0 ] || missing 'GameWindow APK not found'
note "GameWindow APK paths accepted: $APK_COUNT"

note ''
note '=== Audio snapshots ==='
capture tinymix tinymix || :
if capture audio-flinger dumpsys -t 5 media.audio_flinger; then
    if [ ! -s "$DEST/snapshots/audio-flinger.txt" ] || grep -Eiq 'DUMP TIMEOUT|timed out|Can.t find service|Error dumping service|Permission Denial|FAILED_TRANSACTION' "$DEST/snapshots/audio-flinger.txt"; then
        missing 'AudioFlinger returned an empty, error or timeout response'
    fi
fi
if [ -f "$PAYLOAD/probe.dex" ] && [ ! -L "$PAYLOAD/probe.dex" ]; then
    CLASSPATH=$PAYLOAD/probe.dex
    export CLASSPATH
    capture speaker-volume-curve app_process /system/bin AudioProbe inspect || :
else
    missing 'Bundled read-only volume probe'
fi

note ''
note '=== Calibration override directory ==='
DELTA=/data/vendor/audio/acdbdata/delta
if [ ! -d "${DELTA%/*}" ] || [ -L "${DELTA%/*}" ]; then missing 'ACDB delta parent unavailable'; note 'acdb_delta=unknown'
elif [ -L "$DELTA" ]; then note 'acdb_delta=symlink (contents not collected)'; PARTIAL=1
elif [ ! -e "$DELTA" ]; then note 'acdb_delta=absent'
elif [ ! -d "$DELTA" ]; then note 'acdb_delta=present_not_directory'; PARTIAL=1
else
    if delta_entry=$(find "$DELTA" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null); then
        if [ -n "$delta_entry" ]; then note 'acdb_delta=present_nonempty (contents not collected)'
        else note 'acdb_delta=empty'; fi
    else missing 'ACDB delta directory could not be inspected'; note 'acdb_delta=unknown'; fi
fi

note ''
note '=== Modules with overlays for the five collected audio files ==='
OVERLAYS=0
MODULE_COUNT=0
for modules in /data/adb/modules /data/adb/modules_update; do
    for module in "$modules"/*; do
        [ -d "$module" ] && [ ! -L "$module" ] || continue
        module_name=${module##*/}
        case "$module_name" in *[!a-zA-Z0-9._-]*) continue;; esac
        MODULE_COUNT=$((MODULE_COUNT + 1))
        if [ "$MODULE_COUNT" -gt 128 ]; then missing 'Module scan limited to 128 directories'; break; fi
        module_found=0
        for prefix in system/vendor vendor; do
            for relative in etc/audio_policy_volumes.xml etc/default_volume_tables.xml etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml etc/audio/sku_kalama_qssi/audio_policy_configuration.xml etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb; do
                overlay=$module/$prefix/$relative
                [ -e "$overlay" ] || [ -L "$overlay" ] || continue
                if [ "$module_found" = 0 ]; then
                    OVERLAYS=$((OVERLAYS + 1)); module_found=1
                    note "module=$modules/$module_name"
                    module_state=enabled
                    [ ! -e "$module/disable" ] || module_state=disabled
                    [ ! -e "$module/remove" ] || module_state=removal_pending
                    case "$modules" in */modules_update) module_state=update_pending;; esac
                    note "state=$module_state"
                    if [ -f "$module/module.prop" ] && [ ! -L "$module/module.prop" ]; then
                        head -c 65536 "$module/module.prop" | awk -F= '$1=="id" || $1=="name" || $1=="version" || $1=="versionCode" {print}' >> "$REPORT"
                    fi
                fi
                note "overlay=$prefix/$relative"
            done
        done
    done
done
note "relevant_module_count=$OVERLAYS"
note ''
note '=== Relevant mounted paths (source paths omitted) ==='
awk '$2=="/vendor" || $2=="/vendor/etc" || $2=="/vendor/etc/audio" || $2=="/vendor/etc/audio/sku_kalama" || $2=="/vendor/etc/audio/sku_kalama_qssi" || $2=="/vendor/etc/acdbdata" || $2=="/vendor/etc/acdbdata/kalama_qrd_dvt" || $2=="/vendor/etc/audio_policy_volumes.xml" || $2=="/vendor/etc/default_volume_tables.xml" || $2=="/vendor/etc/audio/sku_kalama/mixer_paths_kalama_qrd_dvt.xml" || $2=="/vendor/etc/audio/sku_kalama_qssi/audio_policy_configuration.xml" || $2=="/vendor/etc/acdbdata/kalama_qrd_dvt/QRD_DVT_acdb_cal.acdb" {print "target=" $2 " filesystem=" $3; n++; if(n>=128) exit}' /proc/mounts >> "$REPORT" 2>/dev/null || missing 'Relevant mount metadata'
note ''
note "partial=$PARTIAL"
note 'See sources.tsv for original paths and SHA256SUMS for the collected file hashes.'
note 'The app adds its own files under app/ after this: status, Speaker EQ state, route check, settings, presets and session log.'
# Destination started empty and no device files are executed or sourced. Hash
# relative paths only, then transfer ownership back to the creating Android app.
(cd "$DEST" && find . -type f ! -name SHA256SUMS -exec sha256sum {} \; > SHA256SUMS) || fail 'Cannot hash collected evidence.'
find "$DEST" -type d -exec chmod 0755 {} \; || fail 'Cannot set report directory permissions.'
find "$DEST" -type f -exec chmod 0644 {} \; || fail 'Cannot set report file permissions.'
chown -R "$APP_OWNER" "$DEST" || fail 'Cannot return report ownership to the app.'
COUNT=$(find "$DEST" -type f | wc -l | tr -d ' ')
printf 'success=1\ncompatibility_partial=%s\ncompatibility_file_count=%s\nsummary=Compatibility evidence collected; firmware support has not changed.\n' "$PARTIAL" "$COUNT"
