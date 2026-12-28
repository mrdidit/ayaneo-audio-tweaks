#!/system/bin/sh
# Headphone EQ over USB, Pocket DMG 0708 only, a trial. It needs the app's option
# "Headphone EQ over USB" applied (the calibration file with the added filter stage and 24 bit on
# the USB outputs). The DSP forgets the curve when the last USB stream closes, so while the EQ is
# on a root worker looks every three seconds and writes the saved curve again when it is missing.
# With no USB sound device plugged in that look is two small reads: no lock, no fingerprints.
# An enable lasts for this boot; the app may ask once per boot for it to be switched on again.
set -u
umask 077
USB_SOURCE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || exit 1
DMG_AUDIO_LIBRARY_ONLY=1
. "$USB_SOURCE/dmgaudio.sh"
unset DMG_AUDIO_LIBRARY_ONLY
USB_RUNTIME=$BASE/usb-eq
USB_OWNER=dmg_usb_eq_trial_v1
USB_FILES='usb_system_eq.sh dmgaudio.sh factory_dsp_profiles.sh usb-eq-native'
USB_ENABLED=0
USB_GAINS='0 0 0 0 0 0 0 0 0 0'
# The level: auto (the boosts' sum down), or manual with half decibels from -48 to 0. "Curve peak"
# arrives as manual, worked out by the app.
USB_MODE=auto
USB_LEVEL=0
USB_BOOT=
USB_TOKEN=none
USB_OUTPUT=
USB_RESULT=1

usb_root_file() {
    [ ! -L "$1" ] && [ -f "$1" ] && [ "$(stat -c %u "$1" 2>/dev/null)" = 0 ] || return 1
    case "$(stat -c %a "$1" 2>/dev/null)" in 400|500|600|700) return 0;; *) return 1;; esac
}
usb_root_dir() {
    [ ! -L "$1" ] && [ -d "$1" ] && [ "$(stat -c %u "$1" 2>/dev/null)" = 0 ] || return 1
    [ "$(stat -c %a "$1" 2>/dev/null)" = 700 ]
}
usb_check_base() {
    if [ -e "$BASE" ] || [ -L "$BASE" ]; then
        usb_root_dir "$BASE" && usb_root_file "$BASE/owner" && is_owned "$BASE" || fail 'Unrecognized, unprotected or symlinked audio state directory'
    fi
}
usb_validate_gains() {
    [ "$#" = 10 ] || return 1
    for usb_gain in "$@"; do
        case "$usb_gain" in -12|-11|-10|-[1-9]|0|[1-9]|1[0-2]) :;; *) return 1;; esac
    done
}
usb_canonical_gains() {
    case "$1" in *[!0-9\ -]*) return 1;; esac
    usb_canonical_text=$1
    # Word splitting is intentional after rejecting every non-gain character.
    set -- $1
    usb_validate_gains "$@" || return 1
    [ "$*" = "$usb_canonical_text" ]
}
usb_validate_level() {
    case "$1" in auto|manual) :;; *) return 1;; esac
    case "$2" in 0|-[1-9]|-[1-3][0-9]|-4[0-8]) :;; *) return 1;; esac
}
# A setting that changes nothing: no band moved and no manual level reduction.
usb_nothing() { [ "$USB_GAINS" = '0 0 0 0 0 0 0 0 0 0' ] && { [ "$USB_MODE" = auto ] || [ "$USB_LEVEL" = 0 ]; }; }
# A USB sound device is plugged in: the kernel lists it as a sound card of its own.
usb_card_present() {
    for usb_card in "${USB_PROC_ASOUND:-/proc/asound}"/card*/usbid; do [ -e "$usb_card" ] && return 0; done
    # A second sign, should a kernel list the device without that file: its line in the card list.
    grep -qi 'usb' "${USB_PROC_ASOUND:-/proc/asound}/cards" 2>/dev/null
}
usb_check_runtime() {
    usb_root_dir "$USB_RUNTIME" && usb_root_file "$USB_RUNTIME/owner" &&
        [ "$(read_value "$USB_RUNTIME/owner")" = "$USB_OWNER" ] || fail 'Unrecognized or unprotected headphone EQ runtime'
    for usb_entry in "$USB_RUNTIME"/* "$USB_RUNTIME"/.[!.]* "$USB_RUNTIME"/..?*; do
        [ -e "$usb_entry" ] || { [ ! -L "$usb_entry" ] || fail 'Symlink in headphone EQ runtime'; continue; }
        usb_root_file "$usb_entry" || fail 'Non-root, unprotected or non-file entry in headphone EQ runtime'
        case "${usb_entry##*/}" in
            owner|config|config.new|files.sha256|usb_system_eq.sh|dmgaudio.sh|factory_dsp_profiles.sh|usb-eq-native) :;;
            *) fail 'Unknown entry in headphone EQ runtime';;
        esac
    done
}
usb_manifest_hash() {
    awk -v name="$2" 'NF == 2 && $2 == name { value=$1; count++ } END { if(count == 1 && length(value) == 64 && value !~ /[^0-9a-f]/) print value; else exit 1 }' "$1"
}
usb_validate_runtime_assets() {
    usb_check_runtime
    usb_root_file "$USB_RUNTIME/files.sha256" || fail 'Headphone EQ asset manifest is missing'
    for usb_name in $USB_FILES; do
        usb_expected=$(usb_manifest_hash "$USB_RUNTIME/files.sha256" "$usb_name") || fail 'Invalid headphone EQ asset manifest'
        [ "$(file_sha256 "$USB_RUNTIME/$usb_name")" = "$usb_expected" ] || fail 'Headphone EQ runtime asset verification failed'
    done
}
# The four files are checked against the app's list, copied into a root-only folder, checked
# again there, and only ever run from there.
usb_stage() {
    if [ -e "$USB_RUNTIME" ] || [ -L "$USB_RUNTIME" ]; then usb_check_runtime
    else
        mkdir -m 700 "$USB_RUNTIME" || fail 'Cannot create headphone EQ runtime'
        printf '%s\n' "$USB_OWNER" > "$USB_RUNTIME/owner" || fail 'Cannot mark headphone EQ runtime'
        sync
    fi
    if [ "$USB_SOURCE" = "$USB_RUNTIME" ]; then usb_validate_runtime_assets; return; fi
    [ -f "$USB_SOURCE/SHA256SUMS" ] && [ ! -L "$USB_SOURCE/SHA256SUMS" ] || fail 'Headphone EQ payload manifest is missing'
    for usb_name in $USB_FILES; do
        [ ! -L "$USB_SOURCE/$usb_name" ] && [ -f "$USB_SOURCE/$usb_name" ] || fail 'Headphone EQ payload is incomplete'
        usb_expected=$(usb_manifest_hash "$USB_SOURCE/SHA256SUMS" "$usb_name") || fail 'Invalid headphone EQ payload manifest'
        [ "$(file_sha256 "$USB_SOURCE/$usb_name")" = "$usb_expected" ] || fail 'Headphone EQ payload checksum mismatch'
    done
    STAGING=$BASE/usb-eq-stage.$$
    [ ! -e "$STAGING" ] && [ ! -L "$STAGING" ] && mkdir -m 700 "$STAGING" || fail 'Cannot stage headphone EQ assets'
    : > "$STAGING/files.sha256"
    for usb_name in $USB_FILES; do
        cp "$USB_SOURCE/$usb_name" "$STAGING/$usb_name" || fail 'Cannot copy headphone EQ asset'
        chmod 700 "$STAGING/$usb_name" || fail 'Cannot protect headphone EQ asset'
        usb_expected=$(usb_manifest_hash "$USB_SOURCE/SHA256SUMS" "$usb_name") || fail 'Invalid headphone EQ payload manifest'
        [ "$(file_sha256 "$STAGING/$usb_name")" = "$usb_expected" ] || fail 'Staged headphone EQ checksum mismatch'
        printf '%s  %s\n' "$usb_expected" "$usb_name" >> "$STAGING/files.sha256"
    done
    for usb_name in $USB_FILES files.sha256; do
        mv -f "$STAGING/$usb_name" "$USB_RUNTIME/$usb_name" || fail 'Cannot install headphone EQ asset'
    done
    rmdir "$STAGING" || fail 'Cannot finish headphone EQ staging'
    STAGING=
    usb_validate_runtime_assets
}
usb_read_config() {
    USB_ENABLED=0; USB_GAINS='0 0 0 0 0 0 0 0 0 0'; USB_BOOT=; USB_TOKEN=none; USB_MODE=auto; USB_LEVEL=0
    [ -f "$USB_RUNTIME/config" ] || return 0
    usb_root_file "$USB_RUNTIME/config" || fail 'Headphone EQ settings are not protected'
    [ "$(wc -c < "$USB_RUNTIME/config")" -le 256 ] || fail 'Invalid headphone EQ settings'
    usb_raw=$(cat "$USB_RUNTIME/config")
    USB_ENABLED=$(printf '%s\n' "$usb_raw" | sed -n 's/^enabled=//p')
    USB_BOOT=$(printf '%s\n' "$usb_raw" | sed -n 's/^boot=//p')
    USB_GAINS=$(printf '%s\n' "$usb_raw" | sed -n 's/^gains=//p')
    USB_TOKEN=$(printf '%s\n' "$usb_raw" | sed -n 's/^token=//p')
    case "$USB_ENABLED" in 0|1) :;; *) fail 'Invalid headphone EQ state';; esac
    case "$USB_BOOT" in ''|*[!a-zA-Z0-9-]*) fail 'Invalid headphone EQ boot identity';; esac
    case "$USB_TOKEN" in ''|*[!a-zA-Z0-9-]*) fail 'Invalid headphone EQ worker identity';; esac
    usb_canonical_gains "$USB_GAINS" || fail 'Invalid headphone EQ gains'
    # Settings saved by the first trial builds have no level lines: automatic.
    USB_MODE=$(printf '%s\n' "$usb_raw" | sed -n 's/^mode=//p'); USB_LEVEL=$(printf '%s\n' "$usb_raw" | sed -n 's/^level=//p')
    if [ -z "$USB_MODE$USB_LEVEL" ]; then USB_MODE=auto; USB_LEVEL=0; fi
    usb_validate_level "$USB_MODE" "$USB_LEVEL" || fail 'Invalid headphone EQ level'
}
usb_save_config() {
    [ ! -L "$USB_RUNTIME/config.new" ] || fail 'Headphone EQ temporary settings are symlinked'
    printf 'enabled=%s\nboot=%s\ngains=%s\ntoken=%s\nmode=%s\nlevel=%s\n' "$USB_ENABLED" "$USB_BOOT" "$USB_GAINS" "$USB_TOKEN" "$USB_MODE" "$USB_LEVEL" > "$USB_RUNTIME/config.new" &&
        chmod 600 "$USB_RUNTIME/config.new" && mv -f "$USB_RUNTIME/config.new" "$USB_RUNTIME/config" || fail 'Cannot save headphone EQ settings'
}
# Device, firmware and the option's two files: all three, or nothing is touched.
usb_supported() {
    support_check || return 1
    if ! usb_eq_supported; then SUPPORT_REASON='The headphone EQ over USB is a trial on the Pocket DMG with firmware 0708 only'; return 1; fi
    # Asked of the two loaded files themselves, as support_check has just fingerprinted them: the
    # calibration with the stage (mask bit 64) and the 24-bit USB configuration (mask bit 4).
    # (0.12.8 asked usb_eq_status here, which only answers inside the full status report.)
    usb_loaded_calibration=$(expander_hash_mask "${ACDB_HASH:-}") || usb_loaded_calibration=
    usb_loaded_configuration=${EXACT_VOLUME_MOUNTED_MASK:-}
    case "$usb_loaded_calibration:$usb_loaded_configuration" in
        :*|*:|*[!0-9:]*) :;;
        *) [ "${EXACT_VOLUME_SUPPORTED:-0}" = 1 ] && [ "$((usb_loaded_calibration & 64))" = 64 ] &&
            [ "$((usb_loaded_configuration & 4))" = 4 ] && return 0;;
    esac
    SUPPORT_REASON='Switch on "Headphone EQ over USB" on the Audio Tweaks page, then Apply and restart'
    return 1
}
usb_native() {
    # Word splitting of the checked gains is intentional.
    USB_OUTPUT=$(LD_LIBRARY_PATH=/vendor/lib64:/apex/com.android.vndk.v33/lib64:/system/lib64 "$USB_RUNTIME/usb-eq-native" "$@" 2>/dev/null)
    USB_RESULT=$?
    USB_NATIVE_STATUS=$(printf '%s\n' "$USB_OUTPUT" | sed -n 's/^usb_eq_status=//p' | tail -n 1)
    [ "$USB_RESULT" = 0 ]
}
usb_report_state() {
    kv usb_eq_enabled "$USB_ENABLED"; kv usb_eq_gains "$(printf '%s' "$USB_GAINS" | tr ' ' ',')"
    kv usb_eq_mode "$USB_MODE"; kv usb_eq_level "$USB_LEVEL"
    usb_this_boot=0; [ -n "$USB_BOOT" ] && [ "$USB_BOOT" = "$(boot_id)" ] && usb_this_boot=1
    kv usb_eq_this_boot "$usb_this_boot"
}
usb_spawn_worker() {
    # Close the inherited global-lock descriptor and all app pipes.
    nohup /system/bin/sh "$USB_RUNTIME/usb_system_eq.sh" worker "$USB_BOOT" "$USB_TOKEN" </dev/null >/dev/null 2>&1 9>&- &
}
usb_worker_tick() {
    # Return 2 only for lock contention, 1 to stop, 0 to continue.
    # First the cheap part, without the audio lock: are these still this worker's settings (they
    # are replaced whole, by a rename), and is a USB sound device plugged in at all?
    usb_check_runtime
    usb_read_config
    if [ "$USB_ENABLED" != 1 ] || [ "$USB_BOOT" != "$USB_WORKER_BOOT" ] || [ "$USB_TOKEN" != "$USB_WORKER_TOKEN" ] || [ "$(boot_id)" != "$USB_WORKER_BOOT" ]; then return 1; fi
    # "Restore" and "Remove everything" take the option out of the app's saved choices (or the
    # whole folder away): the worker ends at this look, not only at the restart both ask for.
    [ "$(usb_eq_choice 2>/dev/null)" = 1 ] || return 1
    usb_card_present || return 0
    try_operation_lock || return 2
    # The files are fingerprinted once for this worker, at its first look with headphones in; the
    # folder's owner, modes and entries are checked at every look (above).
    if [ "$USB_WORKER_VERIFIED" != 1 ]; then usb_validate_runtime_assets; USB_WORKER_VERIFIED=1; fi
    usb_read_config
    if [ "$USB_ENABLED" != 1 ] || [ "$USB_BOOT" != "$USB_WORKER_BOOT" ] || [ "$USB_TOKEN" != "$USB_WORKER_TOKEN" ]; then release_lock; return 1; fi
    # Word splitting of the checked gains is intentional. A route that is still opening or one the
    # helper does not take: nothing was written, look again at the next tick.
    usb_native set "$USB_MODE" "$USB_LEVEL" $USB_GAINS || :
    release_lock
    # The device, its libraries or the loaded files are no longer the ones this was made for.
    [ "$USB_RESULT" != 3 ] || return 1
    return 0
}
usb_worker() {
    [ "$USB_SOURCE" = "$USB_RUNTIME" ] || fail 'Headphone EQ worker must run from its protected runtime'
    USB_WORKER_BOOT=$1; USB_WORKER_TOKEN=$2; USB_WORKER_VERIFIED=0
    while :; do
        usb_worker_tick; usb_tick_result=$?
        [ "$usb_tick_result" != 1 ] || return 0
        sleep 3 & DAEMON_SLEEP=$!; wait "$DAEMON_SLEEP" || :; DAEMON_SLEEP=
    done
}

usb_command=${1:-inspect}
case "$usb_command" in
    inspect) [ "$#" -le 1 ] || fail 'Unexpected headphone EQ arguments';;
    set)
        [ "$#" = 14 ] || fail 'Expected enabled, the level choice, the level and ten headphone EQ gains'
        usb_requested=$2; usb_requested_mode=$3; usb_requested_level=$4; shift 4
        case "$usb_requested" in 0|1) :;; *) fail 'Invalid headphone EQ switch';; esac
        usb_validate_level "$usb_requested_mode" "$usb_requested_level" || fail 'Invalid headphone EQ level'
        usb_validate_gains "$@" || fail 'Invalid headphone EQ gains'
        usb_requested_gains=$*;;
    boot-restore) [ "$#" = 1 ] || fail 'Unexpected headphone EQ boot restore arguments';;
    worker)
        [ "$#" = 3 ] || fail 'Invalid headphone EQ worker arguments'
        case "$2$3" in *[!a-zA-Z0-9-]*) fail 'Invalid headphone EQ worker arguments';; esac;;
    *) fail 'Unknown headphone EQ command';;
esac
is_root || fail 'Root is required for the headphone EQ'
usb_check_base
if [ "$usb_command" = worker ]; then usb_worker "$2" "$3"; exit $?; fi
if [ "$usb_command" != set ] && [ ! -e "$USB_RUNTIME" ] && [ ! -L "$USB_RUNTIME" ]; then
    # Never used on this device: create nothing.
    kv usb_eq_supported "$(support_check >/dev/null 2>&1 && usb_eq_supported && printf 1 || printf 0)"; usb_report_state
    [ "$usb_command" != boot-restore ] || kv usb_eq_boot_restore nothing_saved
    kv usb_eq_status never_used; kv success 1; exit 0
fi
prepare_state
if ! usb_supported; then
    if [ -e "$USB_RUNTIME" ] || [ -L "$USB_RUNTIME" ]; then
        usb_check_runtime; usb_read_config
        if [ "$usb_command" = set ] && [ "$usb_requested" = 0 ] && [ "$USB_ENABLED" = 1 ]; then
            # Off is always taken: the worker stops at its next look.
            USB_ENABLED=0; USB_BOOT=$(boot_id); USB_TOKEN=$$-$(date +%s); usb_save_config
        fi
    fi
    kv usb_eq_supported 0; kv usb_eq_status unsupported; usb_report_state
    kv error "$SUPPORT_REASON"; kv success 0; exit 1
fi
usb_stage
usb_read_config
kv usb_eq_supported 1
if [ "$usb_command" = inspect ]; then
    usb_report_state
    usb_native status || :
    printf '%s\n' "$USB_OUTPUT" | grep -v '^success=' || :
    kv success "$([ "$USB_RESULT" = 0 ] && printf 1 || printf 0)"
    [ "$USB_RESULT" = 0 ]; exit $?
fi
if [ "$usb_command" = boot-restore ]; then
    if [ ! -f "$USB_RUNTIME/config" ] || [ "$USB_ENABLED" != 1 ]; then
        usb_report_state; kv usb_eq_boot_restore nothing_saved; kv success 1; exit 0
    fi
    if [ "$USB_BOOT" = "$(boot_id)" ]; then
        usb_report_state; kv usb_eq_boot_restore already_decided; kv success 1; exit 0
    fi
    usb_requested=1; usb_requested_gains=$USB_GAINS; usb_requested_mode=$USB_MODE; usb_requested_level=$USB_LEVEL
fi
# A new identity stops every earlier worker at its next look, before anything is written.
USB_ENABLED=0; USB_GAINS=$usb_requested_gains; USB_MODE=$usb_requested_mode; USB_LEVEL=$usb_requested_level
USB_BOOT=$(boot_id); USB_TOKEN=$$-$(date +%s)
[ -n "$USB_BOOT" ] || fail 'Cannot identify this boot'
usb_save_config
if [ "$usb_requested" = 1 ] && ! usb_nothing; then
    # Word splitting of the checked gains is intentional.
    usb_native set "$USB_MODE" "$USB_LEVEL" $USB_GAINS || :
    # Headphones not playing yet is no failure: the worker writes the curve when they do.
    case "$USB_RESULT:${USB_NATIVE_STATUS:-}" in
        0:*|5:*|1:unsupported_route|1:unsupported_bit_width|1:unsupported_rate|1:stage_missing) USB_ENABLED=1; usb_save_config; usb_spawn_worker;;
    esac
    [ "$usb_command" != boot-restore ] || kv usb_eq_boot_restore "$([ "$USB_ENABLED" = 1 ] && printf applied || printf failed)"
else
    # Off, or a setting that changes nothing: the stage is switched off where it is running.
    [ "$usb_requested" != 1 ] || { USB_ENABLED=1; usb_save_config; }
    usb_native off || :
fi
usb_report_state
printf '%s\n' "$USB_OUTPUT" | grep -v '^success=' || :
case "$USB_RESULT:${USB_NATIVE_STATUS:-}" in
    0:*) kv success 1; exit 0;;
    5:*|1:unsupported_route|1:unsupported_bit_width|1:unsupported_rate|1:stage_missing)
        # Saved; said plainly why it is not heard yet.
        kv usb_eq_waiting 1; kv success 1; exit 0;;
esac
kv success 0
exit 1
