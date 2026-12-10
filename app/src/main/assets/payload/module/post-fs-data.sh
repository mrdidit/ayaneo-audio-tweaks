#!/system/bin/sh
# The audio files in this module were made for one firmware. Before Magisk mounts
# them, check that this is still that device and firmware; after a firmware update
# they are left unmounted (skip_mount) until the app applies its tweaks again.
MODDIR=${0%/*}
[ -f "$MODDIR/identity" ] || exit 0
current="build=$(getprop ro.build.display.id)
model=$(getprop ro.product.model)
type=$(getprop ro.product.device.type)"
if [ "$(cat "$MODDIR/identity")" = "$current" ]; then rm -f "$MODDIR/skip_mount"
else touch "$MODDIR/skip_mount"; fi
