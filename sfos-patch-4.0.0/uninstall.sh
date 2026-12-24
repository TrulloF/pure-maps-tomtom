#!/bin/sh
# Removes the TomTom router again and restores the saved original files.
# Run as root:  sh uninstall.sh
set -e
D=/usr/share/harbour-pure-maps
B=$D/.tomtom-orig
[ -f "$B.files" ] || { echo "not installed"; exit 0; }
for f in $(cat "$B.files"); do
    if [ -f "$B/$f" ]; then cp -p "$B/$f" "$D/$f"; else rm -f "$D/$f"; fi
done
rm -rf "$B" "$B.files"
echo "original Pure Maps restored; restart Pure Maps"
