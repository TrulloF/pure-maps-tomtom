#!/bin/sh
# Adds the TomTom router to Pure Maps 3.5.1 from Sailfish OS Chum.
# Run as root:  sh install.sh
# Changed files are saved to /usr/share/harbour-pure-maps/.tomtom-orig first;
# uninstall.sh puts them back.
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
D=/usr/share/harbour-pure-maps
B=$D/.tomtom-orig
VER=$(rpm -q --qf '%{VERSION}' harbour-pure-maps 2>/dev/null) || { echo "harbour-pure-maps is not installed"; exit 1; }
[ "$VER" = "3.5.1" ] || { echo "made for harbour-pure-maps 3.5.1, found $VER: nothing changed"; exit 1; }
cd "$HERE/files"
FILES=$(find . -type f | sed 's|^\./||')
# a reinstalled or updated package has its own files again: the backup is stale then
if [ -d "$B" ] && ! rpm -V harbour-pure-maps 2>/dev/null | grep -q "$D/"; then rm -rf "$B" "$B.files"; fi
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
