#!/system/bin/sh
# Experimental speaker EQ. An enable lasts for this boot only; the app may ask
# once per boot for the saved settings to be enabled again (boot-restore).
set -u
umask 077
EQ_SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
DMG_AUDIO_LIBRARY_ONLY=1
. "$EQ_SOURCE/dmgaudio.sh"
unset DMG_AUDIO_LIBRARY_ONLY
EQ_RUNTIME=$BASE/system-eq
EQ_OWNER=dmg_system_eq_test_v1
EQ_ENABLED=0
EQ_VERSION=2
EQ_GAINS='0 0 0 0 0 0 0 0 0 0'
EQ_HEADROOM_MODE=auto
EQ_PREAMP_HALF_DB=0
# Settings version 3 keeps one complete ten-band setting per audio path group.
# EQ_GAINS, EQ_HEADROOM_MODE and EQ_PREAMP_HALF_DB are then the Primary group.
EQ_GAINS_ULL='0 0 0 0 0 0 0 0 0 0'
EQ_HEADROOM_MODE_ULL=auto
EQ_PREAMP_HALF_DB_ULL=0
EQ_GAINS_MEDIA='0 0 0 0 0 0 0 0 0 0'
EQ_HEADROOM_MODE_MEDIA=auto
EQ_PREAMP_HALF_DB_MEDIA=0
EQ_BOOT=
EQ_TOKEN=none
EQ_RESTORE=0
EQ_PENDING=0
EQ_NATIVE_OUTPUT=
EQ_NATIVE_OK=0
EQ_NATIVE_PENDING_COUNT=0
EQ_NATIVE_UNTOUCHED=0
# The worker only (see eq_worker_tick). Empty and 0 everywhere else, so every command the app
# sends runs exactly as before: full checks, full report.
EQ_WORKER_QUIET=0
EQ_WORKER_LIBRARY_PATH=
EQ_WORKER_RAW=
EQ_WORKER_LIGHT_LEFT=0
# Light rounds between two full safety rounds: 19, so a full round about once a minute.
EQ_WORKER_LIGHT_ROUNDS=19
# What the helper is told about its own guard (EQ_GUARD in its environment): nothing for the app's
# commands, "record" in a worker's full round, and in its light rounds the record that round got.
EQ_WORKER_GUARD=
EQ_WORKER_GUARD_RECORD=

eq_root_file() {
    [ ! -L "$1" ] && [ -f "$1" ] && [ "$(stat -c %u "$1" 2>/dev/null)" = 0 ] || return 1
    case "$(stat -c %a "$1" 2>/dev/null)" in 400|500|600|700) return 0;; *) return 1;; esac
}

eq_root_dir() {
    [ ! -L "$1" ] && [ -d "$1" ] && [ "$(stat -c %u "$1" 2>/dev/null)" = 0 ] || return 1
    [ "$(stat -c %a "$1" 2>/dev/null)" = 700 ]
}

eq_check_base() {
    if [ -e "$BASE" ] || [ -L "$BASE" ]; then
        eq_root_dir "$BASE" && eq_root_file "$BASE/owner" && is_owned "$BASE" || fail 'Unrecognized, unprotected or symlinked audio state directory'
    fi
    for eq_entry in "$STATE" "$BASE/operation.guard" "$BASE/operation.lock" "$BASE/operation.lock/pid"; do
        [ ! -L "$eq_entry" ] || fail 'Audio operation lock or state must not be a symbolic link'
        if [ -e "$eq_entry" ]; then
            [ "$(stat -c %u "$eq_entry" 2>/dev/null)" = 0 ] || fail 'Audio state must be root owned'
        fi
    done
}

eq_validate_gains() {
    [ "$#" = 5 ] || return 1
    for eq_gain in "$@"; do
        case "$eq_gain" in -6|-5|-4|-3|-2|-1|0|1|2|3|4|5|6) :;; *) return 1;; esac
    done
}

eq_validate_v2_gains() {
    [ "$#" = 10 ] || return 1
    for eq_gain in "$@"; do
        case "$eq_gain" in -12|-11|-10|-[1-9]|0|[1-9]|1[0-2]) :;; *) return 1;; esac
    done
}

eq_validate_headroom() {
    # peak: the app's Curve peak option. Its level is the curve's highest point,
    # computed by the app and rounded up to 0.5 dB; the helper applies it as manual.
    case "$1" in auto|manual|peak) :;; *) return 1;; esac
    case "$2" in 0|-[1-9]|-[1-3][0-9]|-4[0-8]) :;; *) return 1;; esac
}

# One audio path group of a set-v3 request: preamp mode, level, ten gains.
eq_parse_path() {
    [ "$#" = 12 ] || return 1
    eq_path_mode=$1; eq_path_preamp=$2; shift 2
    eq_validate_headroom "$eq_path_mode" "$eq_path_preamp" || return 1
    eq_validate_v2_gains "$@" || return 1
    eq_path_gains=$*
}

# Saved ten-band gains must be exactly ten canonical values, single-spaced.
eq_canonical_v2_gains() {
    case "$1" in *[!0-9\ -]*) return 1;; esac
    eq_canonical_text=$1
    # Word splitting is intentional after rejecting every non-gain character.
    set -- $1
    eq_validate_v2_gains "$@" || return 1
    [ "$*" = "$eq_canonical_text" ]
}

eq_check_runtime() {
    # A power cut soon after the folder was made can bring its owner file back empty: inside the
    # app's own root-only state folder, a real empty root file is written again.
    if eq_root_dir "$EQ_RUNTIME" && eq_root_file "$EQ_RUNTIME/owner" && [ ! -s "$EQ_RUNTIME/owner" ]; then
        printf '%s\n' "$EQ_OWNER" > "$EQ_RUNTIME/owner" && sync || fail 'Cannot mark speaker EQ runtime'
    fi
    eq_root_dir "$EQ_RUNTIME" && eq_root_file "$EQ_RUNTIME/owner" &&
        [ "$(read_value "$EQ_RUNTIME/owner")" = "$EQ_OWNER" ] || fail 'Unrecognized or unprotected speaker EQ runtime'
    for eq_entry in "$EQ_RUNTIME"/* "$EQ_RUNTIME"/.[!.]* "$EQ_RUNTIME"/..?*; do
        [ -e "$eq_entry" ] || { [ ! -L "$eq_entry" ] || fail 'Symlink in speaker EQ runtime'; continue; }
        eq_root_file "$eq_entry" || fail 'Non-root, unprotected or non-file entry in speaker EQ runtime'
        case "${eq_entry##*/}" in
            owner|config|config.new|files.sha256|system_eq.sh|dmgaudio.sh|factory_dsp_profiles.sh|system-eq-native|audio_policy_volumes.original.xml|journal.bin|journal.tmp) :;;
            *) fail 'Unknown entry in speaker EQ runtime';;
        esac
    done
}

eq_manifest_hash() {
    awk -v name="$2" 'NF == 2 && $2 == name { value=$1; count++ } END { if(count == 1 && length(value) == 64 && value !~ /[^0-9a-f]/) print value; else exit 1 }' "$1"
}

eq_monitor_source() {
    # The app's private APK extraction is sufficient for metadata reads. Never
    # create root state, stage a runtime, read a journal or save EQ settings.
    [ ! -L "$EQ_SOURCE" ] && [ -d "$EQ_SOURCE" ] || fail 'Unprotected route monitor payload directory'
    case "$(stat -c %a "$EQ_SOURCE" 2>/dev/null)" in 500|700|750|755) :;; *) fail 'Unprotected route monitor payload directory';; esac
    eq_source_owner=$(stat -c %u "$EQ_SOURCE" 2>/dev/null)
    case "$eq_source_owner" in ''|*[!0-9]*) fail 'Invalid route monitor payload owner';; esac
    for eq_name in SHA256SUMS system_eq.sh dmgaudio.sh factory_dsp_profiles.sh system-eq-native; do
        eq_entry=$EQ_SOURCE/$eq_name
        [ ! -L "$eq_entry" ] && [ -f "$eq_entry" ] &&
            [ "$(stat -c %u "$eq_entry" 2>/dev/null)" = "$eq_source_owner" ] || fail 'Unprotected route monitor payload file'
        case "$(stat -c %a "$eq_entry" 2>/dev/null)" in 400|500|600|700) :;; *) fail 'Unprotected route monitor payload file';; esac
        [ "$eq_name" != SHA256SUMS ] || continue
        eq_expected=$(eq_manifest_hash "$EQ_SOURCE/SHA256SUMS" "$eq_name") || fail 'Invalid route monitor payload manifest'
        [ "$(file_sha256 "$eq_entry")" = "$eq_expected" ] || fail 'Route monitor payload checksum mismatch'
    done
    [ -x "$EQ_SOURCE/system-eq-native" ] || fail 'Route monitor executable permission is missing'
}

# The FIT Elite (Android 16) has no VNDK: with /vendor/lib64 first, the system
# libbinder_ndk.so binds to the vendor libbinder.so and libagmclient.so cannot load.
# The profile comes from the model, type and build properties, not the caller.
eq_library_path() {
    if [ "$(getprop ro.build.display.id):$(getprop ro.product.model):$(getprop ro.product.device.type)" = '01.00_20260409_private_user:Pocket FIT Elite:' ]; then
        printf '%s' /system/lib64:/vendor/lib64
    else printf '%s' /vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64; fi
}

eq_monitor() {
    # Existing operations have priority. A first-use monitor creates no BASE.
    if [ -d "$BASE" ]; then
        if ! try_operation_lock; then
            kv eq_monitor 1
            if [ "$OPERATION_LOCK_BUSY" = 1 ]; then kv operation_busy 1; fail operation_busy; fi
            fail 'An earlier audio operation was cut off. Restart the device, then try again'
        fi
    fi
    eq_monitor_source
    # The native guard verifies exact model, firmware, vendor library and ACDB
    # hashes. --routes only reads bounded HAL metadata and has an 8-second alarm.
    LD_LIBRARY_PATH=$(eq_library_path) "$EQ_SOURCE/system-eq-native" --routes
}

eq_validate_runtime_assets() {
    eq_check_runtime
    eq_root_file "$EQ_RUNTIME/files.sha256" || fail 'Speaker EQ asset manifest is missing'
    # The five fingerprints the manifest must name, each exactly once and well formed (the rule of
    # eq_manifest_hash), as the lines one sha256sum call over the five files has to print.
    eq_expected=$(awk -v dir="$EQ_RUNTIME" 'BEGIN { count = split("system_eq.sh dmgaudio.sh factory_dsp_profiles.sh system-eq-native audio_policy_volumes.original.xml", names, " ") }
        NF == 2 { value[$2] = $1; seen[$2]++ }
        END { for (i = 1; i <= count; i++) { name = names[i]
            if (seen[name] != 1 || length(value[name]) != 64 || value[name] ~ /[^0-9a-f]/) exit 1
            print value[name] "  " dir "/" name } }' "$EQ_RUNTIME/files.sha256") || fail 'Invalid speaker EQ asset manifest'
    [ -n "$eq_expected" ] && [ "$(sha256sum "$EQ_RUNTIME/system_eq.sh" "$EQ_RUNTIME/dmgaudio.sh" "$EQ_RUNTIME/factory_dsp_profiles.sh" \
        "$EQ_RUNTIME/system-eq-native" "$EQ_RUNTIME/audio_policy_volumes.original.xml" 2>/dev/null)" = "$eq_expected" ] ||
        fail 'Speaker EQ runtime asset verification failed'
}

eq_stage() {
    if [ -e "$EQ_RUNTIME" ] || [ -L "$EQ_RUNTIME" ]; then eq_check_runtime
    else
        mkdir -m 700 "$EQ_RUNTIME" || fail 'Cannot create speaker EQ runtime'
        printf '%s\n' "$EQ_OWNER" > "$EQ_RUNTIME/owner" || fail 'Cannot mark speaker EQ runtime'
        sync
    fi
    if [ "$EQ_SOURCE" = "$EQ_RUNTIME" ]; then eq_validate_runtime_assets; return; fi
    [ -f "$EQ_SOURCE/SHA256SUMS" ] && [ ! -L "$EQ_SOURCE/SHA256SUMS" ] || fail 'Speaker EQ payload manifest is missing'
    # The app deliberately supplies only these runtime files from its full manifest.
    # All are verified before replacing any runtime asset; journals are retained.
    for eq_name in system_eq.sh dmgaudio.sh factory_dsp_profiles.sh system-eq-native config/audio_policy_volumes.original.xml; do
        [ ! -L "$EQ_SOURCE/$eq_name" ] && [ -f "$EQ_SOURCE/$eq_name" ] || fail 'Speaker EQ payload is incomplete'
        eq_expected=$(eq_manifest_hash "$EQ_SOURCE/SHA256SUMS" "$eq_name") || fail 'Invalid speaker EQ payload manifest'
        [ "$(file_sha256 "$EQ_SOURCE/$eq_name")" = "$eq_expected" ] || fail 'Speaker EQ payload checksum mismatch'
    done
    STAGING=$BASE/system-eq-stage.$$
    [ ! -e "$STAGING" ] && [ ! -L "$STAGING" ] && mkdir -m 700 "$STAGING" || fail 'Cannot stage speaker EQ assets'
    : > "$STAGING/files.sha256"
    for eq_name in system_eq.sh dmgaudio.sh factory_dsp_profiles.sh system-eq-native config/audio_policy_volumes.original.xml; do
        eq_flat=${eq_name##*/}
        cp "$EQ_SOURCE/$eq_name" "$STAGING/$eq_flat" || fail 'Cannot copy speaker EQ asset'
        chmod 700 "$STAGING/$eq_flat" || fail 'Cannot protect speaker EQ asset'
        eq_expected=$(eq_manifest_hash "$EQ_SOURCE/SHA256SUMS" "$eq_name") || fail 'Invalid speaker EQ payload manifest'
        [ "$(file_sha256 "$STAGING/$eq_flat")" = "$eq_expected" ] || fail 'Staged speaker EQ checksum mismatch'
        printf '%s  %s\n' "$eq_expected" "$eq_flat" >> "$STAGING/files.sha256"
    done
    for eq_name in system_eq.sh dmgaudio.sh factory_dsp_profiles.sh system-eq-native audio_policy_volumes.original.xml files.sha256; do
        mv -f "$STAGING/$eq_name" "$EQ_RUNTIME/$eq_name" || fail 'Cannot install speaker EQ asset'
    done
    rmdir "$STAGING" || fail 'Cannot finish speaker EQ staging'
    STAGING=
    eq_validate_runtime_assets
}

eq_config_text() {
    printf 'version=%s\nenabled=%s\nboot=%s\ngains=%s\n' "$EQ_VERSION" "$EQ_ENABLED" "$EQ_BOOT" "$EQ_GAINS"
    if [ "$EQ_VERSION" = 2 ] || [ "$EQ_VERSION" = 3 ]; then
        printf 'headroom_mode=%s\npreamp_half_db=%s\n' "$EQ_HEADROOM_MODE" "$EQ_PREAMP_HALF_DB"
    fi
    if [ "$EQ_VERSION" = 3 ]; then
        printf 'gains_ull=%s\nheadroom_mode_ull=%s\npreamp_half_db_ull=%s\n' \
            "$EQ_GAINS_ULL" "$EQ_HEADROOM_MODE_ULL" "$EQ_PREAMP_HALF_DB_ULL"
        printf 'gains_media=%s\nheadroom_mode_media=%s\npreamp_half_db_media=%s\n' \
            "$EQ_GAINS_MEDIA" "$EQ_HEADROOM_MODE_MEDIA" "$EQ_PREAMP_HALF_DB_MEDIA"
    fi
    printf 'token=%s\nrestore_required=%s\nrestore_pending=%s\n' "$EQ_TOKEN" "$EQ_RESTORE" "$EQ_PENDING"
}

# A small text file into EQ_TEXT with the shell alone, as $(cat FILE) gives it: line breaks at
# the end dropped. Refused when longer than 512 characters, every line counted with its line
# break, like the size check it replaces (a last line without one counts as if it had it).
eq_read_small() {
    EQ_TEXT=; eq_small_size=0; eq_small_first=1
    while IFS= read -r eq_small_line || [ -n "$eq_small_line" ]; do
        [ "${#eq_small_line}" -le 512 ] || return 1
        eq_small_size=$((eq_small_size + ${#eq_small_line} + 1))
        [ "$eq_small_size" -le 512 ] || return 1
        if [ "$eq_small_first" = 1 ]; then EQ_TEXT=$eq_small_line; eq_small_first=0
        else EQ_TEXT="$EQ_TEXT
$eq_small_line"; fi
    done < "$1" || return 1
    while :; do case "$EQ_TEXT" in *"
") EQ_TEXT=${EQ_TEXT%"
"};; *) break;; esac; done
}

eq_read_config() {
    EQ_ENABLED=0; EQ_VERSION=2; EQ_GAINS='0 0 0 0 0 0 0 0 0 0'; EQ_HEADROOM_MODE=auto; EQ_PREAMP_HALF_DB=0
    EQ_GAINS_ULL=$EQ_GAINS; EQ_HEADROOM_MODE_ULL=auto; EQ_PREAMP_HALF_DB_ULL=0
    EQ_GAINS_MEDIA=$EQ_GAINS; EQ_HEADROOM_MODE_MEDIA=auto; EQ_PREAMP_HALF_DB_MEDIA=0
    EQ_BOOT=; EQ_TOKEN=none; EQ_RESTORE=0; EQ_PENDING=0
    [ -f "$EQ_RUNTIME/config" ] || return 0
    eq_root_file "$EQ_RUNTIME/config" || fail 'Speaker EQ settings are not protected'
    eq_read_small "$EQ_RUNTIME/config" || fail 'Invalid speaker EQ settings'
    eq_raw=$EQ_TEXT
    eq_text_field "$eq_raw" version; EQ_VERSION=$EQ_FIELD
    eq_text_field "$eq_raw" enabled; EQ_ENABLED=$EQ_FIELD
    eq_text_field "$eq_raw" boot; EQ_BOOT=$EQ_FIELD
    eq_text_field "$eq_raw" gains; EQ_GAINS=$EQ_FIELD
    eq_text_field "$eq_raw" token; EQ_TOKEN=$EQ_FIELD
    eq_text_field "$eq_raw" restore_required; EQ_RESTORE=$EQ_FIELD
    eq_text_field "$eq_raw" restore_pending; EQ_PENDING=$EQ_FIELD
    case "$EQ_VERSION" in
        1) :;;
        2)
            eq_text_field "$eq_raw" headroom_mode; EQ_HEADROOM_MODE=$EQ_FIELD
            eq_text_field "$eq_raw" preamp_half_db; EQ_PREAMP_HALF_DB=$EQ_FIELD
            eq_validate_headroom "$EQ_HEADROOM_MODE" "$EQ_PREAMP_HALF_DB" || fail 'Invalid speaker EQ preamp';;
        3)
            eq_text_field "$eq_raw" headroom_mode; EQ_HEADROOM_MODE=$EQ_FIELD
            eq_text_field "$eq_raw" preamp_half_db; EQ_PREAMP_HALF_DB=$EQ_FIELD
            eq_text_field "$eq_raw" gains_ull; EQ_GAINS_ULL=$EQ_FIELD
            eq_text_field "$eq_raw" headroom_mode_ull; EQ_HEADROOM_MODE_ULL=$EQ_FIELD
            eq_text_field "$eq_raw" preamp_half_db_ull; EQ_PREAMP_HALF_DB_ULL=$EQ_FIELD
            eq_text_field "$eq_raw" gains_media; EQ_GAINS_MEDIA=$EQ_FIELD
            eq_text_field "$eq_raw" headroom_mode_media; EQ_HEADROOM_MODE_MEDIA=$EQ_FIELD
            eq_text_field "$eq_raw" preamp_half_db_media; EQ_PREAMP_HALF_DB_MEDIA=$EQ_FIELD
            eq_validate_headroom "$EQ_HEADROOM_MODE" "$EQ_PREAMP_HALF_DB" &&
                eq_validate_headroom "$EQ_HEADROOM_MODE_ULL" "$EQ_PREAMP_HALF_DB_ULL" &&
                eq_validate_headroom "$EQ_HEADROOM_MODE_MEDIA" "$EQ_PREAMP_HALF_DB_MEDIA" || fail 'Invalid speaker EQ preamp'
            eq_canonical_v2_gains "$EQ_GAINS_ULL" && eq_canonical_v2_gains "$EQ_GAINS_MEDIA" ||
                fail 'Invalid ten-band speaker EQ gains';;
        *) fail 'Unsupported speaker EQ settings version';;
    esac
    case "$EQ_ENABLED:$EQ_RESTORE" in 0:0|0:1|1:0|1:1) :;; *) fail 'Invalid speaker EQ state';; esac
    case "$EQ_PENDING" in 0|1) :;; *) fail 'Invalid speaker EQ restore state';; esac
    case "$EQ_BOOT" in ''|*[!a-zA-Z0-9-]*) fail 'Invalid speaker EQ boot identity';; esac
    case "$EQ_TOKEN" in ''|*[!a-zA-Z0-9-]*) fail 'Invalid speaker EQ worker identity';; esac
    # Word splitting is intentional after rejecting every non-gain character.
    case "$EQ_GAINS" in *[!0-9\ -]*) fail 'Invalid speaker EQ gains';; esac
    set -- $EQ_GAINS
    if [ "$EQ_VERSION" = 1 ]; then eq_validate_gains "$@" || fail 'Invalid legacy speaker EQ gains'
    else eq_validate_v2_gains "$@" || fail 'Invalid ten-band speaker EQ gains'; fi
    [ "$*" = "$EQ_GAINS" ] || fail 'Invalid speaker EQ gains'
    [ "$(eq_config_text)" = "$eq_raw" ] || fail 'Noncanonical speaker EQ settings'
    # A restart destroys the old DSP graph. Keep the slider values, never re-enable.
    if [ "$EQ_BOOT" != "$(boot_id)" ]; then EQ_ENABLED=0; EQ_RESTORE=0; EQ_PENDING=0; fi
}

eq_save_config() {
    [ ! -L "$EQ_RUNTIME/config.new" ] || fail 'Speaker EQ temporary settings are symlinked'
    eq_config_text > "$EQ_RUNTIME/config.new" && chmod 600 "$EQ_RUNTIME/config.new" &&
        mv -f "$EQ_RUNTIME/config.new" "$EQ_RUNTIME/config" || fail 'Cannot save speaker EQ settings'
}

eq_supported() {
    support_check || return 1
    case "$FIRMWARE_PROFILE" in
        0708|0303|evo0708) return 0;;
        # Testing: Media, ULL and Primary (game) stages, like the DMG.
        smini0123) return 0;;
        # Testing: the ULL stages every installed FIT calibration adds, Media and Primary.
        fitelite0409) return 0;;
        # Testing: Primary, both ULL stages and the three Media stages, like the EVO.
        ace0728) return 0;;
        # Testing: both ULL stages, Media and Primary (game), like the S mini.
        s2pro1126) return 0;;
        # Testing: both ULL stages, Media and Primary (game); Media and Primary are off at the factory.
        ds1226) return 0;;
        *) SUPPORT_REASON='Experimental speaker EQ currently supports Pocket DMG 0708/0303, Pocket EVO 0708, Pocket S mini 0123, Pocket FIT Elite 0409, Pocket ACE 0728, Pocket S2 Pro 1126 and Pocket DS 1226'; return 1;;
    esac
}

# Pocket DS (set by the selected profile): its equaliser has no sentinel key, the switch alone counts.
eq_aya_off() {
    [ "$(setting "$SHARE")" = 0 ] || return 1
    [ "${AYA_EQ_PRESENT:-1}" = 0 ] || [ "$(setting "$SENTINEL")" = 0 ]
}

eq_native_unsupported_without_changes() {
    # This exact native completion rejects an unsupported-only route before
    # any known route runs. All remaining ownership must be absent. A timeout,
    # partial failure, missing/duplicate field or any journal record cannot
    # certify that restoration is unnecessary.
    [ "$eq_native_rc" = 7 ] &&
        [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^eq_supported=//p')" = 1 ] &&
        [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^eq_status=//p')" = unsupported_active_route ] &&
        [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^error=//p')" = unsupported_active_speaker_route ] &&
        [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^success=//p')" = 0 ] || return 1
    for eq_untouched_field in eq_active_count eq_changed_count eq_modified_count eq_pilot_active eq_restore_pending_count; do
        [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n "s/^$eq_untouched_field=//p")" = 0 ] || return 1
    done
}

# One field of the helper's answer, into EQ_FIELD, with the shell's own text handling and no
# program started (the worker asks twice every three seconds). Like sed -n 's/^name=//p' in a
# command substitution: the rest of the line after name=, and two or more such lines joined by
# line breaks, so a doubled field never equals a single value. Stricter in one case only: a
# doubled field whose last value is empty keeps its line break here and so matches nothing.
eq_field() { eq_text_field "$EQ_NATIVE_OUTPUT" "$1"; }

# The same for any text: eq_text_field TEXT NAME.
eq_text_field() {
    EQ_FIELD=; eq_field_seen=0; eq_field_rest=$1
    while :; do
        eq_field_line=${eq_field_rest%%"
"*}
        case "$eq_field_line" in "$2="*)
            if [ "$eq_field_seen" = 0 ]; then EQ_FIELD=${eq_field_line#"$2="}
            else EQ_FIELD="$EQ_FIELD
${eq_field_line#"$2="}"; fi
            eq_field_seen=1;;
        esac
        case "$eq_field_rest" in *"
"*) eq_field_rest=${eq_field_rest#*"
"};; *) break;; esac
    done
}

eq_native() {
    EQ_NATIVE_OK=0
    EQ_NATIVE_UNTOUCHED=0
    # Expose the saved request/recovery state even if the executable terminates
    # before producing its own protocol. This does not alter audio or settings.
    # Not in the worker: nobody reads its output (it is started with /dev/null).
    [ "$EQ_WORKER_QUIET" = 1 ] || eq_report_state
    # The root executable lives under /data, so explicitly locate the inspected
    # vendor HIDL client and its Android 13 VNDK dependencies before exec.
    # The worker takes the path its last full round worked out the same way.
    EQ_NATIVE_OUTPUT=$(EQ_GUARD=$EQ_WORKER_GUARD LD_LIBRARY_PATH=${EQ_WORKER_LIBRARY_PATH:-$(eq_library_path)} "$EQ_RUNTIME/system-eq-native" "$@" 2>&1)
    eq_native_rc=$?
    # A worker's full round keeps the helper's guard record for its light rounds: one to six
    # entries of 176 hex digits joined by colons. The helper checks every entry against the
    # file itself before it uses it; anything else here is no record.
    if [ "$EQ_WORKER_GUARD" = record ]; then
        eq_field eq_guard
        case "$EQ_FIELD" in ''|*[!0-9a-f:]*) :;; *) [ "${#EQ_FIELD}" -gt 1061 ] || EQ_WORKER_GUARD_RECORD=$EQ_FIELD;; esac
    fi
    eq_field eq_restore_pending_count; EQ_NATIVE_PENDING_COUNT=$EQ_FIELD
    # Missing, duplicate, signed or malformed pending counts can never certify
    # an OFF operation complete, even if another line claims success.
    eq_pending_valid=0
    case "$EQ_NATIVE_PENDING_COUNT" in
        0) eq_pending_valid=1;;
        [1-9]*) case "$EQ_NATIVE_PENDING_COUNT" in *[!0-9]*) :;; *) [ "${#EQ_NATIVE_PENDING_COUNT}" -gt 8 ] || eq_pending_valid=1;; esac;;
    esac
    eq_field success
    if [ "$eq_native_rc" = 0 ] && [ "$eq_pending_valid" = 1 ] && [ "$EQ_FIELD" = 1 ]; then EQ_NATIVE_OK=1; fi
    if eq_native_unsupported_without_changes; then EQ_NATIVE_UNTOUCHED=1; fi
    [ "$EQ_NATIVE_OK" = 1 ]
}

eq_native_missed_cleanly() {
    # Playback started or stopped while the helper was looking, and it stopped
    # before writing anything: either the route list could not be read (exit 5),
    # or a route went away before its first write and no route was changed
    # (exit 7). The same request can be made again as it is. A request that got
    # as far as its write-ahead is recorded in the journal and answers the next
    # attempt with its own error, never with one of these.
    [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^eq_supported=//p')" = 1 ] &&
        [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^success=//p')" = 0 ] || return 1
    eq_miss_status=$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^eq_status=//p')
    eq_miss_error=$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^error=//p')
    case "$eq_native_rc:$eq_miss_status:$eq_miss_error" in
        5:waiting_for_stable_route:discovery_failed|5:waiting_for_stable_route:identity_or_maps) return 0;;
        7:partial_or_blocked:parameter_read_or_route_changed|7:partial_or_blocked:prewrite_state_changed)
            [ "$(printf '%s\n' "$EQ_NATIVE_OUTPUT" | sed -n 's/^eq_changed_count=//p')" = 0 ] && return 0;;
    esac
    return 1
}

eq_native_mode() {
    if [ "$1" = peak ]; then printf manual; else printf '%s' "$1"; fi
}

eq_apply_requested() {
    # Values have already passed canonical validation; splitting gains is intentional.
    if [ "$EQ_VERSION" = 1 ]; then eq_native --apply $EQ_GAINS
    elif [ "$EQ_VERSION" = 3 ]; then
        # Group order is fixed: Primary, ULL, Media.
        eq_native --apply-v3 "$(eq_native_mode "$EQ_HEADROOM_MODE")" "$EQ_PREAMP_HALF_DB" $EQ_GAINS \
            "$(eq_native_mode "$EQ_HEADROOM_MODE_ULL")" "$EQ_PREAMP_HALF_DB_ULL" $EQ_GAINS_ULL \
            "$(eq_native_mode "$EQ_HEADROOM_MODE_MEDIA")" "$EQ_PREAMP_HALF_DB_MEDIA" $EQ_GAINS_MEDIA
    else eq_native --apply-v2 "$(eq_native_mode "$EQ_HEADROOM_MODE")" "$EQ_PREAMP_HALF_DB" $EQ_GAINS; fi
}

eq_native_pending() {
    [ "$EQ_NATIVE_OK" = 1 ] && [ "$EQ_NATIVE_PENDING_COUNT" -gt 0 ]
}

eq_report_state() {
    kv eq_enabled "$EQ_ENABLED"
    if [ "$EQ_VERSION" = 1 ]; then kv eq_layout legacy5
    elif [ "$EQ_VERSION" = 3 ]; then kv eq_layout ten_paths
    else kv eq_layout ten; fi
    # With per-path settings these three lines are the Primary group's values.
    kv eq_gains "$(printf '%s' "$EQ_GAINS" | tr ' ' ',')"
    kv eq_headroom_mode "$EQ_HEADROOM_MODE"
    kv eq_preamp_half_db "$EQ_PREAMP_HALF_DB"
    if [ "$EQ_VERSION" = 3 ]; then
        kv eq_gains_primary "$(printf '%s' "$EQ_GAINS" | tr ' ' ',')"
        kv eq_headroom_mode_primary "$EQ_HEADROOM_MODE"
        kv eq_preamp_half_db_primary "$EQ_PREAMP_HALF_DB"
        kv eq_gains_ull "$(printf '%s' "$EQ_GAINS_ULL" | tr ' ' ',')"
        kv eq_headroom_mode_ull "$EQ_HEADROOM_MODE_ULL"
        kv eq_preamp_half_db_ull "$EQ_PREAMP_HALF_DB_ULL"
        kv eq_gains_media "$(printf '%s' "$EQ_GAINS_MEDIA" | tr ' ' ',')"
        kv eq_headroom_mode_media "$EQ_HEADROOM_MODE_MEDIA"
        kv eq_preamp_half_db_media "$EQ_PREAMP_HALF_DB_MEDIA"
    fi
    kv eq_restore_required "$EQ_RESTORE"
    kv eq_restore_waiting "$EQ_PENDING"
}

eq_report_native() {
    # Saving settings alone cannot turn a native failure into success. The only
    # exception is OFF with exact proof that no app-owned change needs restoring;
    # its unsupported-route detail remains visible in this native protocol.
    printf '%s\n' "$EQ_NATIVE_OUTPUT" | while IFS= read -r eq_line; do
        case "$eq_line" in eq_*=*|error=*|json=*) printf '%s\n' "$eq_line";; esac
    done
    if [ "$EQ_NATIVE_OK" != 1 ] && ! printf '%s\n' "$EQ_NATIVE_OUTPUT" | grep -q '^error=.'; then
        kv error 'Speaker EQ helper failed; the saved recovery journal was retained'
    fi
    kv eq_no_owned_changes "$EQ_NATIVE_UNTOUCHED"
    eq_report_state
    kv success "$EQ_NATIVE_OK"
}

eq_spawn_worker() {
    # Close the inherited global-lock descriptor and all app pipes. The worker
    # acquires that same lock on each tick, alongside the existing AYA worker.
    nohup /system/bin/sh "$EQ_RUNTIME/system_eq.sh" worker "$EQ_BOOT" "$EQ_TOKEN" </dev/null >/dev/null 2>&1 9>&- &
}

eq_keep_stop() {
    # Why the worker gave up, for a later look: the reason and the helper's last
    # answer, 4 KiB at most. Best effort only: it never fails the worker, changes
    # no setting and is read by nothing. It lies beside the runtime folder, not in
    # it: every build's runtime check refuses a file it does not know, and an
    # older build installed again must still find its folder as it expects it.
    [ ! -L "$BASE/speaker-eq-last-stop.new" ] && [ ! -L "$BASE/speaker-eq-last-stop.txt" ] || return 0
    { printf 'time=%s\nreason=%s\nmisses=%s\nexit=%s\n' "$(date +%s)" "$1" "${EQ_WORKER_MISSES:-0}" "${eq_native_rc:-}"
      printf '%s\n' "${EQ_NATIVE_OUTPUT:-}"; } 2>/dev/null | head -c 4096 > "$BASE/speaker-eq-last-stop.new" 2>/dev/null &&
        chmod 600 "$BASE/speaker-eq-last-stop.new" 2>/dev/null &&
        mv -f "$BASE/speaker-eq-last-stop.new" "$BASE/speaker-eq-last-stop.txt" 2>/dev/null
    return 0
}

# The settings file as it is now, read with the shell alone, against the text the last full
# round checked. Anything else than the same text (changed, missing, a link, unreadable, too
# long) answers "changed", and the round is then a full one.
eq_worker_config_unchanged() {
    [ -n "$EQ_WORKER_RAW" ] && [ ! -L "$EQ_RUNTIME/config" ] && [ -f "$EQ_RUNTIME/config" ] || return 1
    eq_now=; eq_now_lines=0
    while IFS= read -r eq_now_line || [ -n "$eq_now_line" ]; do
        eq_now_lines=$((eq_now_lines + 1))
        [ "$eq_now_lines" -le 32 ] || return 1
        if [ "$eq_now_lines" = 1 ]; then eq_now=$eq_now_line
        else eq_now="$eq_now
$eq_now_line"; fi
    done < "$EQ_RUNTIME/config" || return 1
    [ "$eq_now" = "$EQ_WORKER_RAW" ]
}

eq_worker_tick() {
    # Return 2 only for lock contention, 1 to stop, 0 to continue.
    try_operation_lock || return 2
    # A full safety round first, then about once a minute, and at once when the settings file
    # is not the text the last full round checked (every request of the app saves a new worker
    # identity, so every change of the settings is such a round, and it ends this worker). The
    # light rounds between renew the EQ from the settings that round checked and start only the
    # helper: no fingerprints, no device and Ayaneo equaliser check, no settings parsing.
    if [ "$EQ_WORKER_LIGHT_LEFT" -gt 0 ] && eq_worker_config_unchanged; then
        EQ_WORKER_LIGHT_LEFT=$((EQ_WORKER_LIGHT_LEFT - 1))
        EQ_WORKER_GUARD=$EQ_WORKER_GUARD_RECORD
    else
        EQ_WORKER_LIGHT_LEFT=0; EQ_WORKER_RAW=; EQ_WORKER_LIBRARY_PATH=
        EQ_WORKER_GUARD=record; EQ_WORKER_GUARD_RECORD=
        eq_validate_runtime_assets
        eq_read_config
        if { [ "$EQ_ENABLED" != 1 ] && [ "$EQ_PENDING" != 1 ]; } || [ "$EQ_BOOT" != "$EQ_WORKER_BOOT" ] || [ "$EQ_TOKEN" != "$EQ_WORKER_TOKEN" ] || [ "$(boot_id)" != "$EQ_WORKER_BOOT" ]; then release_lock; return 1; fi
        if ! eq_supported || { [ "$EQ_ENABLED" = 1 ] && ! eq_aya_off; }; then
            EQ_NATIVE_OUTPUT=; eq_native_rc=; eq_keep_stop support_or_ayaneo_eq
            EQ_ENABLED=0; EQ_PENDING=0; EQ_RESTORE=1; eq_save_config; release_lock; return 1
        fi
        # Everything held. eq_read_config left the checked text in eq_raw (the file is there:
        # without it the round ended above with the EQ neither on nor waiting).
        EQ_WORKER_LIBRARY_PATH=$(eq_library_path)
        if [ -f "$EQ_RUNTIME/config" ]; then EQ_WORKER_RAW=$eq_raw; EQ_WORKER_LIGHT_LEFT=$EQ_WORKER_LIGHT_ROUNDS; fi
    fi
    eq_tick_ok=0
    if [ "$EQ_ENABLED" = 1 ]; then eq_apply_requested && eq_tick_ok=1
    else eq_native --restore && eq_tick_ok=1; fi
    if [ "$eq_tick_ok" != 1 ] && eq_native_missed_cleanly && [ "${EQ_WORKER_MISSES:-0}" -lt 4 ]; then
        # Nothing was written. Keep the request and look again at the next tick,
        # a few times in a row at most; playback that never settles still stops it.
        EQ_WORKER_MISSES=$((${EQ_WORKER_MISSES:-0} + 1)); release_lock; return 0
    fi
    if [ "$eq_tick_ok" != 1 ]; then
        eq_keep_stop helper
        EQ_ENABLED=0; EQ_PENDING=0; EQ_RESTORE=1
        [ "$EQ_NATIVE_UNTOUCHED" != 1 ] || EQ_RESTORE=0
        eq_save_config; release_lock; return 1
    fi
    EQ_WORKER_MISSES=0
    if [ "$EQ_ENABLED" = 0 ]; then
        if eq_native_pending; then EQ_PENDING=1; EQ_RESTORE=1
        else EQ_PENDING=0; EQ_RESTORE=0; fi
        eq_save_config
        if [ "$EQ_PENDING" = 0 ]; then release_lock; return 1; fi
    fi
    release_lock
    return 0
}

# Keeps the worker, and so the helper and everything else it starts, on the slowest group of
# cores: the ones with the lowest capacity the kernel reports (cores 0 to 2 on the Pocket DS, the
# two small ones on the S2 Pro, the six slower ones on the FIT Elite). Reads only, then one
# taskset for this shell. Where the cores cannot be told apart, a value is missing or odd, or
# taskset is not there or refuses, nothing is pinned and the worker runs as before.
eq_worker_pin() {
    eq_pin_min=; eq_pin_mask=0; eq_pin_all=0
    for eq_pin_dir in /sys/devices/system/cpu/cpu[0-9]*; do
        eq_pin_cpu=${eq_pin_dir##*/cpu}
        case "$eq_pin_cpu" in ''|*[!0-9]*) return 0;; esac
        [ "${#eq_pin_cpu}" -le 2 ] && [ "$eq_pin_cpu" -le 30 ] || return 0
        [ ! -L "$eq_pin_dir/cpu_capacity" ] && [ -f "$eq_pin_dir/cpu_capacity" ] || return 0
        eq_pin_capacity=
        IFS= read -r eq_pin_capacity < "$eq_pin_dir/cpu_capacity" || [ -n "$eq_pin_capacity" ] || return 0
        case "$eq_pin_capacity" in ''|*[!0-9]*) return 0;; esac
        [ "${#eq_pin_capacity}" -le 6 ] || return 0
        eq_pin_bit=$((1 << eq_pin_cpu)); eq_pin_all=$((eq_pin_all | eq_pin_bit))
        if [ -z "$eq_pin_min" ] || [ "$eq_pin_capacity" -lt "$eq_pin_min" ]; then eq_pin_min=$eq_pin_capacity; eq_pin_mask=$eq_pin_bit
        elif [ "$eq_pin_capacity" -eq "$eq_pin_min" ]; then eq_pin_mask=$((eq_pin_mask | eq_pin_bit)); fi
    done
    [ "$eq_pin_mask" -gt 0 ] && [ "$eq_pin_mask" -ne "$eq_pin_all" ] || return 0
    taskset -p "$(printf '%x' "$eq_pin_mask")" "$$" >/dev/null 2>&1 || :
}

eq_worker() {
    [ "$EQ_SOURCE" = "$EQ_RUNTIME" ] || fail 'Speaker EQ worker must run from its protected runtime'
    EQ_WORKER_BOOT=$1; EQ_WORKER_TOKEN=$2; EQ_WORKER_MISSES=0
    EQ_WORKER_QUIET=1; EQ_WORKER_LIGHT_LEFT=0; EQ_WORKER_RAW=; EQ_WORKER_LIBRARY_PATH=
    EQ_WORKER_GUARD=; EQ_WORKER_GUARD_RECORD=
    eq_worker_pin
    while :; do
        eq_worker_tick; eq_tick_result=$?
        [ "$eq_tick_result" != 1 ] || return 0
        sleep 3 & DAEMON_SLEEP=$!; wait "$DAEMON_SLEEP" || :; DAEMON_SLEEP=
    done
}

eq_command=${1:-inspect}
# Only set-v3 supplies separate ULL and Media settings.
eq_requested_mode_ull=auto; eq_requested_preamp_ull=0; eq_requested_gains_ull='0 0 0 0 0 0 0 0 0 0'
eq_requested_mode_media=auto; eq_requested_preamp_media=0; eq_requested_gains_media='0 0 0 0 0 0 0 0 0 0'
case "$eq_command" in
    inspect) [ "$#" -le 1 ] || fail 'Unexpected speaker EQ arguments';;
    monitor) [ "$#" = 1 ] || fail 'Unexpected route monitor arguments';;
    stop) [ "$#" = 1 ] || fail 'Unexpected speaker EQ stop arguments';;
    set)
        [ "$#" = 7 ] || fail 'Expected enabled and five speaker EQ gains'
        eq_requested=$2; shift 2
        case "$eq_requested" in 0|1) :;; *) fail 'Invalid speaker EQ enabled value';; esac
        eq_validate_gains "$@" || fail 'Speaker EQ gains must be five integers from -6 to 6'
        eq_requested_version=1; eq_requested_mode=auto; eq_requested_preamp=0; eq_requested_gains=$*;;
    set-v2)
        [ "$#" = 14 ] || fail 'Expected enabled, preamp mode, level and ten speaker EQ gains'
        eq_requested=$2; eq_requested_mode=$3; eq_requested_preamp=$4; shift 4
        case "$eq_requested" in 0|1) :;; *) fail 'Invalid speaker EQ enabled value';; esac
        eq_validate_headroom "$eq_requested_mode" "$eq_requested_preamp" || fail 'Speaker EQ preamp must be auto, manual or peak, with level half-decibels from -48 to 0'
        eq_validate_v2_gains "$@" || fail 'Speaker EQ gains must be ten half-decibel integers from -12 to 12'
        eq_requested_version=2; eq_requested_gains=$*;;
    set-v3)
        # enabled, then Primary, ULL and Media: preamp mode, level and ten gains each.
        [ "$#" = 38 ] || fail 'Expected enabled, then preamp mode, level and ten speaker EQ gains for each of Primary, ULL and Media'
        eq_requested=$2; shift 2
        case "$eq_requested" in 0|1) :;; *) fail 'Invalid speaker EQ enabled value';; esac
        for eq_path in Primary ULL Media; do
            eq_parse_path "$1" "$2" "$3" "$4" "$5" "$6" "$7" "$8" "$9" "${10}" "${11}" "${12}" ||
                fail "Speaker EQ $eq_path path needs preamp auto, manual or peak, level half-decibels from -48 to 0, and ten half-decibel gains from -12 to 12"
            case "$eq_path" in
                Primary) eq_requested_mode=$eq_path_mode; eq_requested_preamp=$eq_path_preamp; eq_requested_gains=$eq_path_gains;;
                ULL) eq_requested_mode_ull=$eq_path_mode; eq_requested_preamp_ull=$eq_path_preamp; eq_requested_gains_ull=$eq_path_gains;;
                Media) eq_requested_mode_media=$eq_path_mode; eq_requested_preamp_media=$eq_path_preamp; eq_requested_gains_media=$eq_path_gains;;
            esac
            shift 12
        done
        eq_requested_version=3;;
    boot-restore) [ "$#" = 1 ] || fail 'Unexpected speaker EQ boot restore arguments';;
    worker) [ "$#" = 3 ] || fail 'Invalid speaker EQ worker arguments';;
    *) fail 'Unknown speaker EQ command';;
esac
is_root || fail 'Root is required for speaker EQ'
eq_check_base
if [ "$eq_command" = monitor ]; then eq_monitor; exit $?; fi
if [ "$eq_command" = worker ]; then eq_worker "$2" "$3"; exit $?; fi
if [ "$eq_command" = stop ] && [ ! -e "$EQ_RUNTIME" ] && [ ! -L "$EQ_RUNTIME" ]; then
    eq_report_state; kv success 1; exit 0
fi
if [ "$eq_command" = boot-restore ] && [ ! -e "$EQ_RUNTIME" ] && [ ! -L "$EQ_RUNTIME" ]; then
    # EQ has never been used on this device: create nothing.
    eq_report_state; kv eq_boot_restore nothing_saved; kv success 1; exit 0
fi
prepare_state
# Full device/profile compatibility is checked before staging or invoking native.
if ! eq_supported; then
    if [ -e "$EQ_RUNTIME" ] || [ -L "$EQ_RUNTIME" ]; then
        eq_check_runtime; eq_read_config
        if [ "$eq_command" = stop ] || { { [ "$eq_command" = set ] || [ "$eq_command" = set-v2 ] || [ "$eq_command" = set-v3 ]; } && [ "$eq_requested" = 0 ]; }; then
            EQ_ENABLED=0; EQ_PENDING=0; EQ_RESTORE=1; EQ_BOOT=$(boot_id); EQ_TOKEN=$$-$(date +%s)
            eq_save_config
        fi
    fi
    kv eq_supported 0; kv eq_status unsupported; eq_report_state
    kv error "$SUPPORT_REASON"; kv success 0; exit 1
fi
eq_stage
eq_read_config
if [ "$eq_command" = stop ]; then
    eq_requested=0; eq_requested_version=$EQ_VERSION; eq_requested_gains=$EQ_GAINS
    eq_requested_mode=$EQ_HEADROOM_MODE; eq_requested_preamp=$EQ_PREAMP_HALF_DB
    eq_requested_mode_ull=$EQ_HEADROOM_MODE_ULL; eq_requested_preamp_ull=$EQ_PREAMP_HALF_DB_ULL; eq_requested_gains_ull=$EQ_GAINS_ULL
    eq_requested_mode_media=$EQ_HEADROOM_MODE_MEDIA; eq_requested_preamp_media=$EQ_PREAMP_HALF_DB_MEDIA; eq_requested_gains_media=$EQ_GAINS_MEDIA
fi
if [ "$eq_command" = boot-restore ]; then
    # Re-enable the exact settings saved by the last explicit request. The app
    # decides whether the user wants this; no gains are accepted from the caller.
    if [ ! -f "$EQ_RUNTIME/config" ]; then
        kv eq_supported 1; eq_report_state; kv eq_boot_restore nothing_saved; kv success 1; exit 0
    fi
    if [ "$EQ_BOOT" = "$(boot_id)" ]; then
        # An explicit request, a stop or an earlier boot restore already ran in
        # this boot. Never override it, and never retry a finished attempt.
        kv eq_supported 1; eq_report_state; kv eq_boot_restore already_decided; kv success 1; exit 0
    fi
    eq_requested=1; eq_requested_version=$EQ_VERSION; eq_requested_gains=$EQ_GAINS
    eq_requested_mode=$EQ_HEADROOM_MODE; eq_requested_preamp=$EQ_PREAMP_HALF_DB
    eq_requested_mode_ull=$EQ_HEADROOM_MODE_ULL; eq_requested_preamp_ull=$EQ_PREAMP_HALF_DB_ULL; eq_requested_gains_ull=$EQ_GAINS_ULL
    eq_requested_mode_media=$EQ_HEADROOM_MODE_MEDIA; eq_requested_preamp_media=$EQ_PREAMP_HALF_DB_MEDIA; eq_requested_gains_media=$EQ_GAINS_MEDIA
    if ! eq_aya_off; then
        # The once-per-boot Ayaneo Equalizer check may not have run yet. Nothing
        # was saved or written, so the caller may ask again.
        kv eq_supported 1; eq_report_state; kv eq_boot_restore retry
        fail 'Disable Ayaneo Equalizer in Audio Settings before enabling speaker EQ'
    fi
    # Read-only rehearsal: audio that is still starting or changing must not
    # consume the single apply attempt. Inspection saves and writes nothing.
    if ! eq_native --inspect; then
        kv eq_boot_restore retry; eq_report_native; exit 1
    fi
fi
kv eq_supported 1
eq_report_state
if [ "$eq_command" = inspect ]; then
    eq_native --inspect || :
    # Inspection never starts a worker or changes audio/config. An exact native
    # unsupported-only result with no ownership can dismiss a stale warning in
    # the report; every uncertain or partially modified state retains it.
    if [ "$EQ_NATIVE_UNTOUCHED" = 1 ]; then EQ_RESTORE=0; EQ_PENDING=0; fi
    eq_report_native
    [ "$EQ_NATIVE_OK" = 1 ]; exit $?
fi
if [ "$eq_requested" = 1 ] && ! eq_aya_off; then
    kv eq_supported 1; eq_report_state
    fail 'Disable Ayaneo Equalizer in Audio Settings before enabling speaker EQ'
fi
# Invalidate old workers while holding the global operation lock, before any DSP
# call. A failed or interrupted operation is left disabled with recovery pending.
EQ_ENABLED=0; EQ_VERSION=$eq_requested_version; EQ_GAINS=$eq_requested_gains
EQ_HEADROOM_MODE=$eq_requested_mode; EQ_PREAMP_HALF_DB=$eq_requested_preamp
EQ_GAINS_ULL=$eq_requested_gains_ull; EQ_HEADROOM_MODE_ULL=$eq_requested_mode_ull; EQ_PREAMP_HALF_DB_ULL=$eq_requested_preamp_ull
EQ_GAINS_MEDIA=$eq_requested_gains_media; EQ_HEADROOM_MODE_MEDIA=$eq_requested_mode_media; EQ_PREAMP_HALF_DB_MEDIA=$eq_requested_preamp_media
EQ_BOOT=$(boot_id); EQ_TOKEN=$$-$(date +%s); EQ_RESTORE=1; EQ_PENDING=0
[ -n "$EQ_BOOT" ] || fail 'Cannot identify this boot'
eq_save_config
if [ "$eq_requested" = 1 ]; then
    if eq_apply_requested; then
        EQ_ENABLED=1; EQ_RESTORE=0; eq_save_config; eq_spawn_worker
    elif [ "$EQ_NATIVE_UNTOUCHED" = 1 ]; then
        EQ_RESTORE=0; eq_save_config
    fi
    if [ "$eq_command" = boot-restore ]; then
        if [ "$EQ_ENABLED" = 1 ]; then kv eq_boot_restore applied; else kv eq_boot_restore failed; fi
    fi
else
    if eq_native --restore; then
        if eq_native_pending; then EQ_PENDING=1; EQ_RESTORE=1
        else EQ_RESTORE=0; fi
        eq_save_config
        [ "$EQ_PENDING" != 1 ] || eq_spawn_worker
        if [ "$eq_command" = stop ] && [ "$EQ_PENDING" = 1 ]; then
            EQ_NATIVE_OK=0
            EQ_NATIVE_OUTPUT="$EQ_NATIVE_OUTPUT
error=Speaker EQ restore is waiting for paused playback; resume playback, then retry Restore"
        fi
    elif [ "$EQ_NATIVE_UNTOUCHED" = 1 ]; then
        # An unrelated unsupported route cannot prevent stopping an EQ that
        # owns no routes or unfinished transactions. This never enables EQ.
        EQ_RESTORE=0; eq_save_config; EQ_NATIVE_OK=1
    fi
fi
eq_report_native
[ "$EQ_NATIVE_OK" = 1 ]
