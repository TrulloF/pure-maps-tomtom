#!/bin/sh
# Replaces the TomTom router of Pure Maps 4.1.0 from Sailfish OS Chum with the
# one of pure-maps-tomtom (route warnings, detours around jams).
# Run as root:  sh install.sh
# Changed files are saved to /usr/share/harbour-pure-maps/.tomtom-orig first;
# uninstall.sh puts them back.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
D=/usr/share/harbour-pure-maps
B=$D/.tomtom-orig
VER=$(rpm -q --qf '%{VERSION}' harbour-pure-maps 2>/dev/null) || { echo "harbour-pure-maps is not installed"; exit 1; }
[ "$VER" = "4.1.0" ] || { echo "made for harbour-pure-maps 4.1.0, found $VER: nothing changed"; exit 1; }
# left behind by the patch for 3.5.1 (since 4.0.0 the QML files are in pm/)
if [ -f "$D/qml/TrafficWarningBlock.qml" ] && ! rpm -qf "$D/qml/TrafficWarningBlock.qml" >/dev/null 2>&1; then
    rm -f "$D/qml/TrafficWarningBlock.qml"
    rmdir "$D/qml" 2>/dev/null || true
fi
cd "$HERE/files"
FILES=$(find . -type f | sed 's|^\./||')
# a reinstalled or updated package has its own files again: the backup is stale then
if [ -d "$B" ] && ! rpm -V harbour-pure-maps 2>/dev/null | grep -q "$D/"; then
    # an update leaves the files the patch had added: they are not originals
    for f in $(cat "$B.files" 2>/dev/null); do
        if [ -f "$D/$f" ] && ! rpm -qf "$D/$f" >/dev/null 2>&1; then rm -f "$D/$f"; fi
    done
    rm -rf "$B" "$B.files"
fi
# changed files without a backup: the originals would be lost
if [ ! -d "$B" ] && rpm -V harbour-pure-maps 2>/dev/null | grep -q "$D/"; then
    echo "Pure Maps files are already changed; reinstall harbour-pure-maps first:"
    echo "  pkcon install --allow-reinstall harbour-pure-maps"
    exit 1
fi
for f in $FILES; do
    if [ -f "$D/$f" ] && [ ! -e "$B/$f" ]; then
        mkdir -p "$B/$(dirname "$f")"
        cp -p "$D/$f" "$B/$f"
    fi
    mkdir -p "$D/$(dirname "$f")"
    cp "$f" "$D/$f"
    chmod 644 "$D/$f"
done
echo "$FILES" > "$B.files"
echo "TomTom router installed; restart Pure Maps and enter your TomTom API key in Preferences > API keys"
