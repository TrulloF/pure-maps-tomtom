# -*- coding: utf-8 -*-

# Copyright (C) 2026 Pure Maps developers
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

"""
Traffic-aware routing using the TomTom Routing API.

https://developer.tomtom.com/routing-api/documentation/tomtom-maps/calculate-route
"""

import copy
import json
import math
import os
import re
import time
import urllib.parse

import poor
from poor.i18n import _, __
from poor.util import calculate_distance, format_distance, format_time

# Languages TomTom offers guidance in (same list as tomtom_settings.qml).
LANGUAGES = ("ar", "af-ZA", "bg-BG", "zh-TW", "cs-CZ", "da-DK", "nl-NL", "en-GB",
             "en-US", "fi-FI", "fr-FR", "de-DE", "el-GR", "hu-HU", "id-ID", "it-IT",
             "ko-KR", "lt-LT", "ms-MY", "nb-NO", "pl-PL", "pt-BR", "pt-PT", "ru-RU",
             "sk-SK", "sl-SI", "es-ES", "es-MX", "sv-SE", "th-TH", "tr-TR")

def default_language():
    """Return the TomTom language closest to the system locale."""
    loc = poor.util.get_default_locale("en_GB").replace("_", "-")
    if loc in LANGUAGES: return loc
    lang = loc.split("-")[0]
    for l in LANGUAGES:
        if l.split("-")[0] == lang: return l
    return "en-GB"

CONF_DEFAULTS = {
    "avoid_car_train": 0,
    "avoid_ferry": 0,
    "avoid_lez": 0,
    "avoid_motorway": 0,
    "avoid_toll": 0,
    "avoid_tunnel": 0,
    "avoid_unpaved": 0,
    "detours": 1,
    "detour_max_extra": 10,
    "detour_min_delay": 5,
    "language": default_language(),
    "log": 0,
    "max_speed": 0,
    "route_type": "fastest",
    "traffic": 1,
    "type": "car",
    "warn_closure": 1,
    "warn_ferry": 1,
    "warn_lez": 1,
    "warn_roadworks": 1,
    "warn_toll": 1,
    "warn_traffic": 1,
    "warn_tunnel": 1,
    "warn_unpaved": 1,
    "warn_vignette": 1,
    "windingness": "normal",
}

# Warning kind -> the type it is switched off with in the settings (as the
# TomTom Locus addon groups them).
WARNING_TYPES = {
    "jam": "traffic",
    "slow": "traffic",
    "hazard": "traffic",
    "roadworks": "roadworks",
    "closure": "closure",
    "toll": "toll",
    "vignette": "vignette",
    "lez": "lez",
    "ferry": "ferry",
    "tunnel": "tunnel",
    "unpaved": "unpaved",
}

def warning_shown(kind):
    """Return whether warnings of `kind` are switched on in the settings."""
    key = "warn_" + WARNING_TYPES.get(kind, kind)
    return bool(poor.conf.routers.tomtom.get(key, 1))

# TomTom travelMode -> Pure Maps mode (selects map style, voice, rerouting rules).
MODE = {
    "car": "car",
    "truck": "car",
    "motorcycle": "car",
    "bicycle": "bicycle",
    "pedestrian": "foot",
}

# Travel modes for which live traffic matters.
TRAFFIC_MODES = ("car", "truck", "motorcycle")

# TomTom rejects routeType=thrilling for a beeline above this.
THRILLING_MAX_KM = 900.0

# Two roundabout instructions closer than this are a preview + exit of the
# same circle and are merged. Distinct roundabouts are always farther apart.
SAME_ROUNDABOUT_MAX_M = 40

# Sections requested with every route. TRAFFIC feeds the jam warnings and
# detours, the others only the route warnings.
SECTION_TYPES = ("traffic", "tollRoad", "tollVignette", "ferry", "tunnel",
                 "unpaved", "lowEmissionZone")

URL = ("https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"
       "?key={key}"
       "&instructionsType=tagged"
       + "".join("&sectionType=" + t for t in SECTION_TYPES) +
       "&travelMode={travel_mode}"
       "&routeType={route_type}"
       "&traffic={traffic}"
       "&language={language}")

ROUNDABOUTS = ("ROUNDABOUT_RIGHT", "ROUNDABOUT_LEFT", "ROUNDABOUT_CROSS")

ORDINALS = {
    "erste": 1, "zweite": 2, "dritte": 3, "vierte": 4,
    "fünfte": 5, "sechste": 6, "siebte": 7, "achte": 8,
    "first": 1, "second": 2, "third": 3, "fourth": 4,
    "fifth": 5, "sixth": 6, "seventh": 7, "eighth": 8,
}

EXIT_TAG = re.compile(r"<exitNumber>(\d+)</exitNumber>", re.IGNORECASE)
ROUNDABOUT_TAG = re.compile(r"<roundaboutExitNumber>([^<]+)</roundaboutExitNumber>", re.IGNORECASE)
ANY_TAG = re.compile(r"<[^>]+>")

cache = {}


def prepare_endpoint(point):
    """Return `point` as a dictionary with `lat`, `lon` and optional `text`."""
    if isinstance(point, (list, tuple)):
        return dict(lat=point[1], lon=point[0])
    if isinstance(point, dict):
        d = dict(lat=point["y"], lon=point["x"])
        if "text" in point: d["text"] = point["text"]
        return d
    geocoder = poor.Geocoder("default")
    results = geocoder.geocode(point, params=dict(limit=1))
    return prepare_endpoint((results[0]["x"], results[0]["y"]))

def normalize_heading(heading):
    """Return heading as 0-359 integer degrees, or None if unusable.

    A guessed heading is worse than none: it pins the departure snap to the
    wrong carriageway. So anything that is not a real bearing is dropped.
    """
    try:
        h = float(heading)
    except (TypeError, ValueError):
        return None
    if math.isnan(h) or math.isinf(h): return None
    return min(359, max(0, int(h % 360.0)))

def effective_route_type(requested, travel_mode, loc):
    """Return a route type TomTom accepts for this request."""
    if travel_mode in ("bicycle", "pedestrian") and requested not in ("fastest", "shortest"):
        return "fastest"
    if requested == "thrilling":
        if travel_mode not in ("car", "motorcycle"):
            return "fastest"
        km = calculate_distance(loc[0]["lon"], loc[0]["lat"],
                                loc[-1]["lon"], loc[-1]["lat"]) / 1000.0
        if km > THRILLING_MAX_KM:
            return "fastest"
    return requested

# ── Log file ─────────────────────────────────────────────────────────────────

# What the router asked, got and decided, for looking at a drive afterwards.
# Off by default (it holds positions). Never contains the API key.
LOG_FILE = os.path.join(poor.DATA_HOME_DIR, "tomtom.log")
LOG_MAX_BYTES = 2 * 1024 * 1024  # then it becomes tomtom.log.1
LOG_POSITION_S = 60              # position line while navigating

def log_path():
    """Return the log file's path, for the settings page."""
    return LOG_FILE

def log(message, *args):
    """Print `message` and append it to the log file if that is on."""
    if args: message = message.format(*args)
    print("TomTom router:", message)
    try:
        if not poor.conf.routers.tomtom.log: return
        os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
        if os.path.exists(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_MAX_BYTES:
            os.replace(LOG_FILE, LOG_FILE + ".1")
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write("{} {}\n".format(time.strftime("%Y-%m-%d %H:%M:%S"), message))
    except Exception as error:
        print("TomTom router: cannot write the log file:", error)

def redact(url):
    """Return `url` without the API key."""
    return re.sub(r"key=[^&]*", "key=***", url)

def describe(route):
    """Return a one-line summary of a parsed route for the log."""
    if not route or not route.get("x"): return "no route"
    D = cumulative_distance(route["x"], route["y"])
    time_s = sum(float(m.get("duration", 0) or 0) for m in route.get("maneuvers") or [])
    kinds = {}
    for w in route.get("warnings") or []:
        k = w["kind"] + ("(hidden)" if w.get("hidden") else "")
        kinds[k] = kinds.get(k, 0) + 1
    return "{:.1f} km, {} min, traffic delay {}, {} maneuvers, warnings: {}".format(
        D[-1] / 1000, round(time_s / 60), route.get("traffic", "-"),
        len(route.get("maneuvers") or []),
        ", ".join("{} {}".format(n, k) for k, n in sorted(kinds.items())) or "none")

def build_url(loc, conf, heading=None):
    """Return the request URL without heading, and with it."""
    travel_mode = conf.type
    use_traffic = bool(conf.traffic) and travel_mode in TRAFFIC_MODES
    route_type = effective_route_type(conf.route_type, travel_mode, loc)
    url = URL.format(
        locations=":".join("{:.6f},{:.6f}".format(p["lat"], p["lon"]) for p in loc),
        key=urllib.parse.quote(poor.key.get("TOMTOM_KEY")),
        travel_mode=travel_mode,
        route_type=route_type,
        traffic="true" if use_traffic else "false",
        language=conf.language)
    if route_type == "thrilling":
        url += "&windingness=" + conf.windingness
    avoid = []
    if conf.avoid_toll: avoid.append("tollRoads")
    if conf.avoid_motorway: avoid.append("motorways")
    if conf.avoid_ferry: avoid.append("ferries")
    if conf.avoid_unpaved: avoid.append("unpavedRoads")
    if conf.avoid_tunnel: avoid.append("tunnels")
    if conf.avoid_car_train: avoid.append("carTrains")
    if conf.avoid_lez: avoid.append("lowEmissionZones")
    for a in avoid:
        url += "&avoid=" + a
    if travel_mode in TRAFFIC_MODES and conf.max_speed and int(conf.max_speed) > 0:
        url += "&vehicleMaxSpeed={:d}".format(int(conf.max_speed))
    full_url = url
    heading = normalize_heading(heading)
    if heading is not None:
        full_url += "&vehicleHeading={:d}".format(heading)
    return url, full_url, use_traffic

def request(full_url, rectangles=None):
    """Request a route, as POST when areas have to be avoided."""
    if not rectangles:
        return poor.AttrDict(poor.http.get_json(full_url))
    body = json.dumps(dict(avoidAreas=dict(rectangles=rectangles)))
    return poor.AttrDict(poor.http.post_json(
        full_url, body, headers={"Content-Type": "application/json"}))

def route(locations, params):
    """Find route and return its properties as a dictionary."""
    loc = list(map(prepare_endpoint, locations))
    if len(loc) < 2: return None
    conf = poor.conf.routers.tomtom
    # Pure Maps passes a heading (and a voice prompt flag) only when
    # rerouting during navigation. A route asked for by the user starts a
    # new trip: forget the jams avoided and the detours offered.
    rerouting = "heading" in params or "voicePrompt" in params
    if not rerouting:
        reset_trip()
    url, full_url, use_traffic = build_url(loc, conf, params.get("heading", None))
    avoid = trip["avoid"] if rerouting else []
    log("{} {}, avoiding {} areas: {}", "reroute" if rerouting else "new route",
        params.get("heading", ""), len(avoid), redact(full_url))
    # Live traffic changes the answer, so never serve such a route from cache.
    if not use_traffic and not avoid:
        with poor.util.silent(KeyError):
            route = copy.deepcopy(cache[url])
            log("from cache: {}", describe(route))
            return route
    try:
        result = request(full_url, avoid)
    except Exception as error:
        log("request failed: {}", redact(str(error)))
        raise
    route = parse_result(result, locations, MODE.get(conf.type, "car"), conf.language, use_traffic)
    if not route or not route.get("x"):
        log("no route in the answer: {}", redact(json.dumps(result)[:500]))
    else:
        log("got {}", describe(route))
    if route and route["x"] and not use_traffic and not avoid:
        cache[url] = copy.deepcopy(route)
    return route


# ── Parsing ──────────────────────────────────────────────────────────────────

def parse_result(result, locations, mode, language, use_traffic):
    """Convert a TomTom calculateRoute response into a Pure Maps route."""
    routes = result.get("routes") or []
    if not routes: return dict()
    r = routes[0]
    guidance = r.get("guidance") or {}
    X, Y, location_indexes, instructions, vertex = build_geometry(
        r.get("legs") or [], guidance.get("instructions") or [])
    if not X: return dict()
    # One leg per pair of consecutive locations; anything else means TomTom
    # changed the waypoints and the indexes cannot be trusted.
    if len(location_indexes) != len(locations):
        log("{} legs for {} locations", len(location_indexes) - 1, len(locations))
        location_indexes = [0] + [-1] * (len(locations) - 2) + [len(X) - 1]
    sections = [move_section(s, vertex) for s in r.get("sections") or []]
    lang = language.replace("-", "_")
    maneuvers = build_maneuvers(instructions, X, Y, lang)
    route = dict(x=X, y=Y,
                 locations=locations,
                 location_indexes=location_indexes,
                 maneuvers=maneuvers,
                 mode=mode,
                 language=lang,
                 warnings=build_warnings(sections, X, Y))
    if use_traffic:
        # Always set, even when 0: its presence is what makes Pure Maps
        # re-request the route periodically while navigating, so jams that
        # appear after departure are picked up.
        summary = r.get("summary") or {}
        route["traffic"] = max(0, int(summary.get("trafficDelayInSeconds", 0) or 0))
    return route

def build_geometry(legs, instructions):
    """Return route line, location indexes, instructions and index map.

    TomTom may place an instruction between two route points; its pointIndex
    is then the point before. Pure Maps needs maneuvers on the route line's
    own points, so such places are added to the line. The instructions come
    back with pointIndex counting the added points; the index map gives the
    new index of each of TomTom's points.
    """
    legs = [leg.get("points") or [] for leg in legs]
    count = sum(len(points) for points in legs)
    instructions = [dict(i) for i in instructions]
    at = {}
    for instr in instructions:
        i = instr.get("pointIndex", None)
        if isinstance(i, int) and 0 <= i < count:
            at.setdefault(i, []).append(instr)
    X, Y, location_indexes, vertex = [], [], [0], []
    for points in legs:
        for p in points:
            X.append(float(p["longitude"]))
            Y.append(float(p["latitude"]))
            vertex.append(len(X) - 1)
            for instr in at.get(len(vertex) - 1, []):
                q = instr.get("point") or {}
                # nothing can follow the last point of the route
                if len(vertex) < count and "longitude" in q and "latitude" in q:
                    x, y = float(q["longitude"]), float(q["latitude"])
                    if (x, y) != (X[-1], Y[-1]):
                        X.append(x)
                        Y.append(y)
                instr["pointIndex"] = len(X) - 1
        if X: location_indexes.append(vertex[-1])
    return X, Y, location_indexes, instructions, vertex

def move_section(section, vertex):
    """Return `section` with its point indexes mapped by `vertex`."""
    section = dict(section)
    for key in ("startPointIndex", "endPointIndex"):
        i = min(max(int(section.get(key, 0) or 0), 0), len(vertex) - 1)
        section[key] = vertex[i]
    return poor.AttrDict(section)

def build_maneuvers(instructions, X, Y, lang):
    """Return Pure Maps maneuvers for TomTom guidance instructions."""
    instructions = [poor.AttrDict(i) for i in instructions]
    kept = [i for k, i in enumerate(instructions)
            if k == 0 or k == len(instructions) - 1 or action_for(i)[0] is not None]
    maneuvers = []
    k = 0
    while k < len(kept):
        instr = kept[k]
        nxt = kept[k+1] if k + 1 < len(kept) else None
        merged = False
        if (instr.get("maneuver") in ROUNDABOUTS and nxt is not None and
            nxt.get("maneuver") in ROUNDABOUTS and
            0 <= offset(nxt) - offset(instr) <= SAME_ROUNDABOUT_MAX_M):
            # Preview + exit of the same circle: one maneuver at the entry,
            # lasting until the instruction after the exit.
            after = kept[k+2] if k + 2 < len(kept) else None
            exit_count = roundabout_exit(nxt) or roundabout_exit(instr) or 1
            m = make_maneuver(instr, after, X, Y, lang,
                              street_source=nxt, exit_count=exit_count)
            merged = True
        else:
            m = make_maneuver(instr, nxt, X, Y, lang)
        maneuvers.append(m)
        k += 2 if merged else 1
    return maneuvers

def offset(instr):
    return int(instr.get("routeOffsetInMeters", 0) or 0)

def travel_time(instr):
    return int(instr.get("travelTimeInSeconds", 0) or 0)

def point_xy(instr, X, Y):
    """Return the maneuver position, on a vertex of the route line."""
    i = instr.get("pointIndex", None)
    if isinstance(i, int) and 0 <= i < len(X):
        return X[i], Y[i]
    p = instr.get("point") or {}
    if "longitude" in p and "latitude" in p:
        return float(p["longitude"]), float(p["latitude"])
    return X[0], Y[0]

def make_maneuver(instr, nxt, X, Y, lang, street_source=None, exit_count=None):
    x, y = point_xy(instr, X, Y)
    icon, default_text = action_for(instr, lang)
    if icon is None:
        # First/last instruction without a mapping of its own.
        icon, default_text = "continue", __("Continue", lang)
    duration = max(0, travel_time(nxt) - travel_time(instr)) if nxt is not None else 0
    length = max(0, offset(nxt) - offset(instr)) if nxt is not None else 0
    src = street_source or instr
    narrative = message_text(src) or message_text(instr) or default_text
    street = display_street(src) or display_street(instr)
    exit_number = text(instr.get("exitNumber"))
    toward = text(src.get("signpostText"))
    m = dict(
        x=float(x),
        y=float(y),
        icon=icon,
        narrative=narrative,
        duration=float(duration),
        street=[street] if street else None,
        sign=dict(
            exit_number=[exit_number] if exit_number else None,
            exit_toward=[toward] if toward else None),
        verbal_alert=narrative,
        verbal_pre=narrative,
    )
    if exit_count:
        m["roundabout_exit_count"] = exit_count
    elif instr.get("maneuver") in ROUNDABOUTS:
        m["roundabout_exit_count"] = roundabout_exit(instr) or None
    if length > 0 and icon not in ("arrive", "arrive-left", "arrive-right"):
        m["verbal_post"] = __("Continue for {distance}", lang).format(
            distance=format_distance(length, short=False, lang=lang))
    return m

def text(value):
    """Return `value` as a stripped string, or None for null/empty.

    TomTom sends some fields (e.g. exitNumber) either as string or integer,
    and sometimes as explicit null.
    """
    if value is None: return None
    s = str(value).strip()
    return s or None

def message_text(instr):
    """Return the instruction message with TomTom's markup tags removed."""
    msg = text(instr.get("message"))
    if not msg: return None
    return re.sub(r"\s+", " ", ANY_TAG.sub("", msg)).strip() or None

def display_street(instr):
    """Road number + signpost, road number, signpost, or street name."""
    numbers = instr.get("roadNumbers") or []
    road = text(numbers[0]) if numbers else None
    sign = text(instr.get("signpostText"))
    if road and sign: return "{} → {}".format(road, sign)
    return road or sign or text(instr.get("street"))

def roundabout_exit(instr):
    """Return the roundabout exit (1-8) of `instr`, or 0 if not known."""
    n = instr.get("roundaboutExitNumber", 0)
    if isinstance(n, int) and n > 0: return min(8, n)
    msg = instr.get("message") or ""
    match = EXIT_TAG.search(msg)
    if match: return min(8, max(1, int(match.group(1))))
    match = ROUNDABOUT_TAG.search(msg)
    if match:
        word = match.group(1).strip().lower()
        if word in ORDINALS: return ORDINALS[word]
        if word.isdigit(): return min(8, max(1, int(word)))
    exit_number = text(instr.get("exitNumber"))
    if exit_number:
        digits = re.match(r"0*(\d+)", exit_number)
        if digits and int(digits.group(1)) > 0:
            return min(8, int(digits.group(1)))
    return 0

def refine_turn(angle):
    """Slight/normal/sharp from TomTom's signed turn angle."""
    mag = abs(float(angle or 0))
    if mag <= 0: return ""
    if mag < 35: return "slight-"
    if mag > 120: return "sharp-"
    return ""

def lane_side(instr):
    """Return "left", "right" or "straight" if the lanes to follow agree."""
    dirs = set()
    for lane in instr.get("lanes") or []:
        if lane.get("follow"):
            dirs.update(lane.get("directions") or [])
    if not dirs: return None
    left = any("LEFT" in d for d in dirs)
    right = any("RIGHT" in d for d in dirs)
    if left and not right: return "left"
    if right and not left: return "right"
    if all(d == "STRAIGHT" for d in dirs): return "straight"
    return None

def action_for(instr, lang=None):
    """Return (icon, fallback narrative) for `instr`.

    Returns (None, None) for instructions that are no decision point (road
    name changes, following the road) and are left out of the maneuvers.
    Their time is then counted in the preceding maneuver.
    """
    man = instr.get("maneuver", "")
    itype = instr.get("instructionType", "")
    if man == "DEPART":
        return "depart", __("Start navigation", lang)
    if man in ("ARRIVE", "WAYPOINT_REACHED", "REACH_VIA_POINT"):
        return "arrive", __("Arrive at your destination", lang)
    if man in ("ARRIVE_LEFT", "WAYPOINT_LEFT"):
        return "arrive-left", __("Arrive at your destination", lang)
    if man in ("ARRIVE_RIGHT", "WAYPOINT_RIGHT"):
        return "arrive-right", __("Arrive at your destination", lang)
    if man in ("FOLLOW_ROAD", "SWITCH_PARALLEL_ROAD", "SWITCH_MAIN_ROAD"):
        return None, None
    if man in ("STRAIGHT", "FOLLOW", "KEEP_STRAIGHT"):
        # A straight-ahead keep on a split road is a decision point if the
        # lanes say which side to take.
        side = lane_side(instr)
        if side in ("left", "right"):
            return "fork-slight-" + side, __("Keep " + side, lang)
        if itype == "ROAD_CHANGE":
            return None, None
        return "continue", __("Continue", lang)
    if man == "TURN_LEFT":
        return "turn-" + refine_turn(instr.get("turnAngleInDecimalDegrees")) + "left", __("Turn left", lang)
    if man == "TURN_RIGHT":
        return "turn-" + refine_turn(instr.get("turnAngleInDecimalDegrees")) + "right", __("Turn right", lang)
    if man in ("TURN_LEFT_SLIGHT", "BEAR_LEFT"):
        return "turn-slight-left", __("Bear left", lang)
    if man in ("TURN_RIGHT_SLIGHT", "BEAR_RIGHT"):
        return "turn-slight-right", __("Bear right", lang)
    if man in ("TURN_LEFT_SHARP", "SHARP_LEFT"):
        return "turn-sharp-left", __("Make a sharp left", lang)
    if man in ("TURN_RIGHT_SHARP", "SHARP_RIGHT"):
        return "turn-sharp-right", __("Make a sharp right", lang)
    if man in ("KEEP_LEFT", "MOTORWAY_KEEP_LEFT"):
        return "fork-slight-left", __("Keep left", lang)
    if man in ("KEEP_RIGHT", "MOTORWAY_KEEP_RIGHT"):
        return "fork-slight-right", __("Keep right", lang)
    if man == "MOTORWAY_EXIT_LEFT":
        return "off-ramp-slight-left", __("Take exit on the left", lang)
    if man in ("MOTORWAY_EXIT_RIGHT", "TAKE_EXIT"):
        return "off-ramp-slight-right", __("Take exit on the right", lang)
    if man == "MOTORWAY_CHANGE_LEFT":
        return "merge-slight-left", __("Keep left", lang)
    if man == "MOTORWAY_CHANGE_RIGHT":
        return "merge-slight-right", __("Keep right", lang)
    if man in ("ENTER_MOTORWAY", "ENTER_FREEWAY", "ENTER_HIGHWAY", "ENTRANCE_RAMP"):
        return "on-ramp-straight", __("Enter highway", lang)
    if man in ("MAKE_UTURN", "TRY_MAKE_UTURN", "U_TURN_LEFT", "U_TURN_RIGHT", "ROUNDABOUT_BACK"):
        return "uturn", __("Make a U-turn", lang)
    if man == "TAKE_FERRY":
        return "ferry", __("Board the ferry", lang)
    if man in ROUNDABOUTS:
        return "roundabout", __("Enter the roundabout", lang)
    log("unmapped maneuver {!r} (type {!r})", man, itype)
    return "continue", __("Continue", lang)


# ── Route warnings ───────────────────────────────────────────────────────────

# TPEG2-TEC main cause codes TomTom attaches to traffic sections, as
# labelled by the TomTom Locus addon.
CAUSES = {
    2: "Accident",
    3: "Roadworks",
    5: "Road blocked",
    6: "Slippery road",
    7: "Aquaplaning",
    9: "Hazard",
    10: "Object on the road",
    11: "Animals on the road",
    12: "People on the road",
    13: "Broken-down vehicle",
    14: "Wrong-way driver",
    15: "Rescue work",
    26: "Slow vehicle",
}

# Warnings caused by traffic, as opposed to properties of the road.
TRAFFIC_KINDS = ("jam", "slow", "closure", "roadworks", "hazard")

# Most points kept per warning for drawing it on the map.
WARNING_MAX_POINTS = 200

def cumulative_distance(X, Y):
    """Return the distance in meters from the start to each point."""
    D = [0.0]
    for i in range(1, len(X)):
        D.append(D[-1] + calculate_distance(X[i-1], Y[i-1], X[i], Y[i]))
    return D

def delay_minutes(section):
    return (int(section.get("delayInSeconds", 0) or 0) + 30) // 60

def cause_codes(section):
    tec = section.get("tec") or {}
    return [c.get("mainCauseCode", 0) for c in tec.get("causes") or []]

def section_cause(section):
    for code in cause_codes(section):
        if code in CAUSES: return CAUSES[code]
    return None

def warning_kind(section):
    """Return the warning kind for a TomTom section, or None to skip it."""
    t = section.get("sectionType", "")
    if t == "TRAFFIC":
        # magnitudeOfDelay 4 is "undefined": TomTom sends it for closures and
        # for long-term roadworks alike (A9 Halle - Munich, mostly without
        # delay), so only the category says closure.
        category = section.get("simpleCategory", "")
        minutes = delay_minutes(section)
        if category == "ROAD_CLOSURE": return "closure"
        if category == "ROAD_WORK" or 3 in cause_codes(section): return "roadworks"
        # A hazard without delay is no jam (16 km of "object on the road"
        # on the A72 without delay).
        if minutes == 0 and section_cause(section): return "hazard"
        if minutes >= 3 or int(section.get("magnitudeOfDelay", 0) or 0) == 3: return "jam"
        return "slow"
    return {"TOLL_ROAD": "toll",
            "TOLL_VIGNETTE": "vignette",
            "FERRY": "ferry",
            "TUNNEL": "tunnel",
            "UNPAVED": "unpaved",
            "LOW_EMISSION_ZONE": "lez"}.get(t, None)

def warning_severity(kind, section, length):
    """Return "low", "medium" or "high", as the TomTom Locus addon rates it."""
    minutes = delay_minutes(section)
    if kind == "closure": return "high"
    if kind == "roadworks": return "medium" if minutes >= 5 else "low"
    if kind in ("jam", "slow"):
        if minutes >= 10: return "high"
        if minutes >= 3 or int(section.get("magnitudeOfDelay", 0) or 0) == 3: return "medium"
        return "low"
    # Locus's car profiles: tunnels under 100 m low, longer ones medium.
    if kind == "tunnel": return "medium" if length >= 100 else "low"
    return "low"

def build_warnings(sections, X, Y):
    """Return route warnings for TomTom route sections.

    Each warning has its kind and severity, its start and end as point
    index and as distance from the route start, the delay for traffic and
    a line for drawing it on the map. The rules follow the TomTom Locus
    addon (RouteWarnings.kt).
    """
    if not X: return []
    D = cumulative_distance(X, Y)
    n = len(X)
    sections = [poor.AttrDict(s) for s in sections]
    # Austrian motorways come as TOLL_ROAD and TOLL_VIGNETTE over the same
    # points (Kufstein - Brenner); the vignette says more, so a toll road
    # inside one is dropped.
    vignettes = [s for s in sections if s.get("sectionType") == "TOLL_VIGNETTE"]
    warnings = []
    for s in sorted(sections, key=lambda s: int(s.get("startPointIndex", 0) or 0)):
        kind = warning_kind(s)
        if kind is None: continue
        start = min(max(int(s.get("startPointIndex", 0) or 0), 0), n - 1)
        end = min(max(int(s.get("endPointIndex", 0) or 0), 0), n - 1)
        if end < start: continue
        if s.get("sectionType") == "TRAFFIC":
            log("traffic section {} mag={} delay={}s tec={} km {:.1f}-{:.1f}",
                s.get("simpleCategory") or "?", s.get("magnitudeOfDelay", 0),
                s.get("delayInSeconds", 0),
                "/".join(str(c) for c in cause_codes(s)) or "-",
                D[start] / 1000, D[end] / 1000)
        if kind == "toll" and any(
                int(v.get("startPointIndex", 0) or 0) <= start and
                end <= int(v.get("endPointIndex", 0) or 0) for v in vignettes):
            continue
        length = D[end] - D[start]
        if kind == "tunnel" and length < 50: continue
        if kind == "lez":
            # A zone is a point at its entry: one covering a whole city would
            # otherwise sit under every jam inside it. A route starting inside
            # a zone gets no warning for it.
            if start == 0: continue
            end = start
        step = max(1, (end - start) // WARNING_MAX_POINTS)
        idx = list(range(start, end + 1, step))
        if idx[-1] != end: idx.append(end)
        warnings.append(dict(
            kind=kind,
            # Hidden warnings are kept: detours still look at hidden jams.
            hidden=not warning_shown(kind),
            severity=warning_severity(kind, s, length),
            start=start,
            end=end,
            start_m=D[start],
            end_m=D[end],
            delay=int(s.get("delayInSeconds", 0) or 0),
            magnitude=int(s.get("magnitudeOfDelay", 0) or 0),
            category=s.get("simpleCategory", None),
            cause=section_cause(s),
            country=s.get("countryCode", None),
            line=[[X[i], Y[i]] for i in idx]))
    warnings.sort(key=lambda w: w["start_m"])
    return warnings

# Countries TomTom reports vignette roads for, by ISO 3166 alpha-3 code.
COUNTRIES = {
    "AUT": "Austria",
    "BGR": "Bulgaria",
    "CHE": "Switzerland",
    "CZE": "Czechia",
    "HUN": "Hungary",
    "MDA": "Moldova",
    "ROU": "Romania",
    "SVK": "Slovakia",
    "SVN": "Slovenia",
}

def warning_text(w, lang=None):
    """Short description of a warning, e.g. "Traffic jam (Accident), +8 min"."""
    t = (lambda x: __(x, lang)) if lang else _
    kind = w["kind"]
    minutes = (int(w.get("delay", 0) or 0) + 30) // 60
    delay = ", +" + t("{:d} min").format(minutes) if minutes > 0 else ""
    if kind in ("jam", "slow"):
        text = t("Traffic jam") if kind == "jam" else t("Slow traffic")
        if w.get("cause"): text += " ({})".format(t(w["cause"]))
        return text + delay
    if kind == "closure": return t("Road closed")
    if kind == "roadworks": return t(w.get("cause") or "Roadworks") + delay
    if kind == "hazard": return t(w.get("cause") or "Hazard")
    if kind == "toll": return t("Toll road")
    if kind == "vignette":
        code = w.get("country") or ""
        country = t(COUNTRIES[code]) if code in COUNTRIES else (code or "?")
        return t("Vignette required ({country})").format(country=country)
    if kind == "ferry": return t("Ferry")
    if kind == "tunnel": return t("Tunnel")
    if kind == "unpaved": return t("Unpaved road")
    if kind == "lez": return t("Low emission zone")
    return kind


# ── Trip state: position along the route, detours ───────────────────────────

# Jams worth a detour must start at least this far ahead, to leave room to
# leave the road before them.
DETOUR_MIN_AHEAD_M = 1500

# An offered detour starts at the position where it was computed; after this
# long it is withdrawn and computed afresh if still worthwhile.
DETOUR_OFFER_TIMEOUT_S = 180

# Announce jams and closures once when this close.
ANNOUNCE_M = 2000

# Padding around a jam for the avoid rectangle, in degrees (~200 m).
AVOID_PAD_DEG = 0.002

# TomTom accepts at most 10 avoid rectangles.
AVOID_MAX = 10

# Length of jam covered by one avoid rectangle.
AVOID_PIECE_M = 3000

# Position farther than this from the route counts as off the route.
OFF_ROUTE_M = 300

trip = {}   # survives route updates of one trip (see reset_trip)
current = {}  # the route being navigated (see track_route)

def reset_trip():
    """Forget everything about the previous trip."""
    trip.clear()
    trip.update(avoid=[], evaluated={}, announced=set(), advised=set(),
                offer=None, offer_count=0, logged_at=0, off_route=False, first=None)
    current.clear()

reset_trip()

def track_route(route):
    """Start following `route`, as set in the navigator.

    Called by the navigator whenever a TomTom route is set: the first
    route, traffic updates, reroutes and accepted detours, also when a
    saved route is restored after a restart.
    """
    current.clear()
    if not route or not route.get("x"): return False
    X = list(route["x"])
    Y = list(route["y"])
    D = cumulative_distance(X, Y)
    current.update(
        X=X, Y=Y, D=D,
        T=time_profile(X, Y, D, route.get("maneuvers") or []),
        warnings=route.get("warnings") or [],
        locations=route.get("locations") or [],
        location_indexes=route.get("location_indexes") or [],
        language=route.get("language", None),
        index=0)
    log("navigating {}", describe(route))
    for w in current["warnings"]:
        log("  warning {} {}{} at {:.1f}-{:.1f} km, delay {} s", w["kind"], w["severity"],
            " hidden" if w.get("hidden") else "", w["start_m"] / 1000, w["end_m"] / 1000,
            w.get("delay", 0))
    return True

def time_profile(X, Y, D, maneuvers):
    """Return the expected time in seconds from the start to each point.

    Maneuvers sit on route points and carry the time to the next maneuver;
    in between, time is interpolated by distance.
    """
    n = len(X)
    marks = []  # (point index, seconds from start)
    j, t = 0, 0.0
    for m in maneuvers:
        x, y = m.get("x"), m.get("y")
        k = j
        while k < n and not (X[k] == x and Y[k] == y):
            k += 1
        if k < n:
            j = k
            marks.append((j, t))
        t += float(m.get("duration", 0) or 0)
    if not marks or marks[0][0] != 0: marks.insert(0, (0, 0.0))
    if marks[-1][0] != n - 1: marks.append((n - 1, max(t, marks[-1][1])))
    T = [0.0] * n
    for (i0, t0), (i1, t1) in zip(marks, marks[1:]):
        span = D[i1] - D[i0]
        for i in range(i0, i1 + 1):
            T[i] = t0 + (t1 - t0) * ((D[i] - D[i0]) / span if span > 0 else 0)
    return T

def time_at(i, pos):
    """Return the expected time in seconds from the start to `pos` meters,
    which is at or after route point i and before the next one."""
    D, T = current["D"], current["T"]
    if i + 1 >= len(D) or D[i+1] <= D[i]: return T[i]
    return T[i] + (T[i+1] - T[i]) * (pos - D[i]) / (D[i+1] - D[i])

def locate(x, y):
    """Return the position on the route nearest to (x, y), or None if off it.

    The position is a tuple of the index of the last route point passed and
    the distance in meters from the start. Distances are measured to the line
    between the route points: on straight roads these can be a kilometer apart.
    """
    X, Y, D = current["X"], current["Y"], current["D"]
    n = len(X)
    cos = math.cos(math.radians(y))
    def nearest(k):
        """Return squared distance to line k, k+1 and the place on it, 0-1."""
        ax, ay = (X[k] - x) * cos, Y[k] - y
        k1 = min(k + 1, n - 1)
        dx, dy = (X[k1] - X[k]) * cos, Y[k1] - Y[k]
        length2 = dx*dx + dy*dy
        t = -(ax*dx + ay*dy) / length2 if length2 > 0 else 0.0
        t = max(0.0, min(1.0, t))
        ax, ay = ax + t*dx, ay + t*dy
        return ax*ax + ay*ay, k, t
    def best(lo, hi):
        d2, k, t = min(map(nearest, range(lo, hi)))
        return math.sqrt(d2) * 111320, k, t
    last = max(1, n - 1)
    i0 = current["index"]
    d, i, t = best(max(0, i0 - 20), min(last, i0 + 400))
    if d > 100:
        d, i, t = best(0, last)
    if d > OFF_ROUTE_M: return None
    if t >= 1:
        i, t = i + 1, 0.0
    current["index"] = i
    return i, D[i] + (t * (D[i+1] - D[i]) if t > 0 else 0)

def jam_key(w):
    """Identify a jam across route updates: the jam's head barely moves."""
    x, y = w["line"][-1]
    return "{:.2f},{:.2f}".format(x, y)

def worth_detour(w, conf):
    if w["kind"] == "closure": return True
    return (w["kind"] in ("jam", "roadworks") and
            w["delay"] >= 60 * int(conf.detour_min_delay))

def rectangle(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return dict(
        southWestCorner=dict(latitude=min(ys) - AVOID_PAD_DEG, longitude=min(xs) - AVOID_PAD_DEG),
        northEastCorner=dict(latitude=max(ys) + AVOID_PAD_DEG, longitude=max(xs) + AVOID_PAD_DEG))

def jam_rectangles(jams, room):
    """Return at most `room` rectangles covering `jams`, nearest first.

    A long jam gets several rectangles along its line: one box around a
    20 km jam would also cover the roads a detour needs.
    """
    rects = []
    for w in jams:
        if len(rects) >= room: break
        line = w["line"]
        pieces = max(1, min(room - len(rects),
                            math.ceil((w["end_m"] - w["start_m"]) / AVOID_PIECE_M)))
        size = math.ceil(len(line) / pieces)
        for k in range(0, len(line), size):
            rects.append(rectangle(line[max(0, k-1):k+size]))
    return rects[:room]

def traffic_status(x, y, heading=None):
    """Return the warnings ahead and any detour offer for the position.

    Called by the navigator every few seconds while navigating. Returns a
    dictionary with `ahead` (the next warnings with their distance), and
    optionally `announce` (text to speak), `advice` (text to show once)
    and `offer` (a detour offer with `id` and `text`).
    """
    if not current: return None
    place = locate(x, y)
    status = dict(ahead=[], offer=None)
    offer = trip["offer"]
    if offer and time.time() - offer["created"] > DETOUR_OFFER_TIMEOUT_S:
        trip["offer"] = offer = None
    if offer: status["offer"] = dict(id=offer["id"], text=offer["text"])
    if (place is None) != trip["off_route"]:
        trip["off_route"] = place is None
        log("{} at {:.5f},{:.5f}", "off the route" if place is None else "back on the route", y, x)
    if place is None: return status
    i, pos = place
    if time.time() - trip["logged_at"] >= LOG_POSITION_S:
        trip["logged_at"] = time.time()
        log("position {:.5f},{:.5f} heading {}, {:.1f} of {:.1f} km", y, x, heading,
            pos / 1000, current["D"][-1] / 1000)
    lang = current["language"]
    # Once on a toll road or the like, saying so all along is noise; traffic
    # stays shown until it is passed.
    ahead = [w for w in current["warnings"]
             if w["end_m"] > pos and (w["start_m"] > pos or w["kind"] in TRAFFIC_KINDS)]
    # The bar shows the first one: traffic ahead matters more than the
    # nearest tunnel or toll road.
    shown = sorted((w for w in ahead if not w.get("hidden")),
                   key=lambda w: (w["kind"] not in TRAFFIC_KINDS, w["start_m"]))
    first = shown[0]["kind"] + str(shown[0]["start_m"]) if shown else None
    if first != trip["first"]:
        trip["first"] = first
        log("warning bar: {}", "{} in {:.1f} km".format(
            warning_text(shown[0]), (shown[0]["start_m"] - pos) / 1000) if shown else "empty")
    for w in shown[:3]:
        dist = max(0, w["start_m"] - pos)
        status["ahead"].append(dict(
            kind=w["kind"],
            severity=w["severity"],
            text=warning_text(w),
            dist=format_distance(dist, short=True) if dist > 0 else "",
            inside=dist <= 0))
    # Speak each jam and closure once, when getting close.
    for w in ahead:
        dist = w["start_m"] - pos
        if dist > ANNOUNCE_M: break
        if w["kind"] not in ("jam", "closure") or dist < 0 or w.get("hidden"): continue
        key = jam_key(w)
        if key in trip["announced"]: continue
        trip["announced"].add(key)
        status["announce"] = __("In {distance}: {warning}", lang).format(
            distance=format_distance(max(dist, 100), short=False, lang=lang),
            warning=warning_text(w, lang))
        log("announce: {}", status["announce"])
        break
    conf = poor.conf.routers.tomtom
    if conf.detours and not trip["offer"]:
        check_detour(i, pos, x, y, heading, ahead, conf, status)
    return status

def check_detour(i, pos, x, y, heading, ahead, conf, status):
    """Look for a detour around the next jam ahead, once per jam."""
    jams = [w for w in ahead
            if worth_detour(w, conf) and w["start_m"] - pos >= DETOUR_MIN_AHEAD_M]
    if not jams: return
    w = jams[0]
    key = jam_key(w)
    seen = trip["evaluated"].get(key, None)
    # Look again only if the jam got markedly worse since.
    if seen is not None and w["delay"] < seen + 300: return
    trip["evaluated"][key] = w["delay"]
    dist = w["start_m"] - pos
    log("looking for a detour around {} in {:.1f} km (delay {} s)", w["kind"], dist / 1000, w["delay"])
    rects = trip["avoid"][:AVOID_MAX]
    rects = rects + jam_rectangles(jams, AVOID_MAX - len(rects))
    # Locations still ahead: the destination and waypoints not passed yet.
    locs = [(x, y)]
    for k, li in enumerate(current["location_indexes"]):
        if k > 0 and (li < 0 or li > i):
            locs.append(current["locations"][k])
    if len(locs) < 2: return
    loc = list(map(prepare_endpoint, locs))
    try:
        url, full_url, use_traffic = build_url(loc, conf, heading)
        result = request(full_url, rects)
        detour = parse_result(result, locs, MODE.get(conf.type, "car"),
                              conf.language, use_traffic)
    except Exception as error:
        log("detour request failed: {}", redact(str(error)))
        return
    if not detour or not detour.get("x"):
        log("no detour route in the answer")
        return
    summary = (result.get("routes") or [{}])[0].get("summary") or {}
    detour_time = float(summary.get("travelTimeInSeconds", 0) or 0)
    remaining = current["T"][-1] - time_at(i, pos)
    extra = detour_time - remaining
    jam = warning_text(w)
    where = format_distance(dist, short=True)
    still_in_jam = any(jam_key(d) == key for d in detour["warnings"])
    log("detour: {}, {:+.0f} s against staying, still in the jam: {}",
        describe(detour), extra, still_in_jam)
    if still_in_jam:
        advise(key, _("{jam} in {distance}: no detour found").format(jam=jam, distance=where), status)
        return
    if extra > 60 * int(conf.detour_max_extra):
        advise(key, _("{jam} in {distance}: detour +{extra}, staying is faster").format(
            jam=jam, distance=where, extra=format_time(extra)), status)
        return
    trip["offer_count"] += 1
    text = _("{jam} in {distance}: detour +{extra}").format(
        jam=jam, distance=where, extra=format_time(max(0, extra)))
    trip["offer"] = dict(id=trip["offer_count"], text=text, route=detour,
                         rects=rects, created=time.time())
    status["offer"] = dict(id=trip["offer_count"], text=text)
    log("offer {}: {}", trip["offer_count"], text)

def advise(key, text, status):
    if key in trip["advised"]: return
    trip["advised"].add(key)
    status["advice"] = text
    log("advice: {}", text)

def detour_accept(offer_id):
    """Take the offered detour: return its route and keep avoiding the jam."""
    offer = trip["offer"]
    if not offer or offer["id"] != offer_id: return None
    trip["offer"] = None
    trip["avoid"] = offer["rects"]
    log("offer {} accepted", offer_id)
    return offer["route"]

def detour_decline(offer_id):
    """Stay on the route; the jam is offered again only if it gets worse."""
    offer = trip["offer"]
    if offer and offer["id"] == offer_id:
        trip["offer"] = None
        log("offer {} declined", offer_id)
    return True
