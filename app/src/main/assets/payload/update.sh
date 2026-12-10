#!/system/bin/sh
# Installs a downloaded update of the app with root, after the app has checked its checksum,
# package name, version and signature. Usage: update.sh install <apk in the app's cache> <sha256>
# The install runs detached: replacing the package stops the app, and with it the shell that reads
# this script's output. When it succeeds the app is opened again.
set -u
umask 022
PACKAGE=dev.dmgaudio.fix
# Root-only: nothing but root can change the checked file before it is installed.
# Its own folder: the app's state folder must be created by the first Apply, with its owner.
UPDATE_DIR=/data/adb/dmg_audio_fix_update
STAGED=$UPDATE_DIR/dmgaudio-update.apk
RESULT=$UPDATE_DIR/dmgaudio-update.result

fail() { printf 'error=%s\n' "$1"; exit "${2:-1}"; }

sha_of() { sha256sum "$1" 2>/dev/null | { read -r sum _ && printf '%s' "$sum"; }; }

detached() {
    # Streamed through a pipe: the package manager never opens the root-only file itself.
    size=$(wc -c < "$STAGED" | tr -d ' ')
    out=$(cat "$STAGED" | pm install -r -S "$size" 2>&1); code=$?
    rm -f "$STAGED"
    case "$code:$out" in
        0:*Success*)
            printf 'ok\n' > "$RESULT"
            sleep 1
            am start -n "$PACKAGE/.MainActivity" >/dev/null 2>&1 || :
            ;;
        *) printf 'fail %s\n' "$(printf '%s' "$out" | tr '\n' ' ' | cut -c1-300)" > "$RESULT";;
    esac
}

case "${1:-}" in
    detached) detached; exit 0;;
    install) ;;
    *) fail 'Usage: update.sh install <apk> <sha256>' 2;;
esac
[ "$#" = 3 ] || fail 'Usage: update.sh install <apk> <sha256>' 2
source=$2; expected=$3
case "$source" in
    /data/user/[0-9]*/$PACKAGE/cache/update/Ayaneo-Audio-Tweaks-*.apk|/data/data/$PACKAGE/cache/update/Ayaneo-Audio-Tweaks-*.apk) ;;
    *) fail 'Unexpected update file' 2;;
esac
case "$source" in *..*) fail 'Unexpected update file' 2;; esac
case "$expected" in *[!0-9a-f]*|'') fail 'Invalid checksum' 2;; esac
[ "${#expected}" = 64 ] || fail 'Invalid checksum' 2
[ -f "$source" ] || fail 'The downloaded file is missing' 3
[ -d /data/adb ] && [ ! -L /data/adb ] && [ ! -L "$UPDATE_DIR" ] || fail 'Cannot stage the update' 3
{ [ -d "$UPDATE_DIR" ] || mkdir -m 0700 "$UPDATE_DIR"; } && chmod 0700 "$UPDATE_DIR" || fail 'Cannot stage the update' 3
rm -f "$STAGED" "$RESULT"
# Old builds staged here; remove what they may have left.
rm -f /data/local/tmp/dmgaudio-update.apk /data/local/tmp/dmgaudio-update.result
cp "$source" "$STAGED" && chmod 0600 "$STAGED" || { rm -f "$STAGED"; fail 'Cannot stage the update' 3; }
[ "$(sha_of "$STAGED")" = "$expected" ] || { rm -f "$STAGED"; fail 'The staged file does not match the checked download' 3; }
setsid sh "$0" detached </dev/null >/dev/null 2>&1 &
# Wait for the outcome. On success this app is normally stopped before it can read it.
waited=0
while [ "$waited" -lt 180 ]; do
    if [ -f "$RESULT" ]; then
        outcome=$(cat "$RESULT"); rm -f "$RESULT"
        case "$outcome" in
            ok) printf 'install=ok\n'; exit 0;;
            *) printf 'install=failed\nerror=%s\n' "${outcome#fail }"; exit 4;;
        esac
    fi
    sleep 1; waited=$((waited + 1))
done
fail 'The install did not finish in time' 5
