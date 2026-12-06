#!/system/bin/sh
MODDIR=${0%/*}
exec sh "$MODDIR/backend/dmgaudio.sh" daemon
