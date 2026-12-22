# TomTom router for Pure Maps 3.5.1 on Sailfish OS

The TomTom router of this fork (branch `tomtom-router`) as a patch for the released **harbour-pure-maps 3.5.1 from Sailfish OS Chum**. The branch itself is based on Pure Maps' development version; `files/` holds the same changes on top of 3.5.1 (only the QML import lines differ), plus the compiled German translations.

Install (copy this folder to `~/pure-maps-tomtom` on the phone first):

    devel-su sh ~/pure-maps-tomtom/install.sh

Then restart Pure Maps, enter your own free TomTom API key (https://developer.tomtom.com) in Preferences → API keys, and choose TomTom as router.

Remove:

    devel-su sh ~/pure-maps-tomtom/uninstall.sh

The installer checks the package version and keeps the original files in `/usr/share/harbour-pure-maps/.tomtom-orig`. A Pure Maps update replaces the patched files; install the patch again only if it matches the new version.

GPL-3.0, like Pure Maps. Not affiliated with TomTom or the Pure Maps project.
