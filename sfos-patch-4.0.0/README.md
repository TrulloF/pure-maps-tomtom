# TomTom router for Pure Maps 4.0.0 on Sailfish OS

Pure Maps 4.0.0 from Sailfish OS Chum has a TomTom router of its own. This patch replaces it with the router of this fork (branch `tomtom-router`): route warnings for jams, closures, roadworks and other incidents (switchable per type, shown on the map and announced during navigation), detour checks around jams, more avoid options, and German texts. Pure Maps' TomTom maps and search stay as they are; both use the same API key.

`files/` holds the changed files of the branch as they are installed (`qml/` is `pm/` in the package), the German translations compiled from `po/de_DE.po`, and the package's `pm/qmldir` with the new `TrafficWarningBlock` added.

Install (copy this folder to `~/pure-maps-tomtom` on the phone first):

    devel-su sh ~/pure-maps-tomtom/install.sh

Then restart Pure Maps, enter your own free TomTom API key (https://developer.tomtom.com) in Preferences → API keys if you have not yet, and choose TomTom as router.

For looking at a drive afterwards, switch on "Write a log file" at the end of the TomTom router settings. The log is `~/.local/share/io.github.rinigus/PureMaps/tomtom.log` (at 2 MB it moves to `tomtom.log.1`). It holds positions and routes, never the API key.

Remove:

    devel-su sh ~/pure-maps-tomtom/uninstall.sh

The installer checks the package version and keeps the original files in `/usr/share/harbour-pure-maps/.tomtom-orig`. It also removes the file the patch for 3.5.1 left behind. A Pure Maps update replaces the patched files; install the patch again only if it matches the new version.

GPL-3.0, like Pure Maps. Not affiliated with TomTom or the Pure Maps project.
