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
import math
import re
import urllib.parse

import poor
from poor.i18n import __
from poor.util import calculate_distance, format_distance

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
    "language": default_language(),
    "max_speed": 0,
    "route_type": "fastest",
    "traffic": 1,
    "type": "car",
    "windingness": "normal",
}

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

URL = ("https://api.tomtom.com/routing/1/calculateRoute/{locations}/json"
       "?key={key}"
       "&instructionsType=tagged"
       "&sectionType=traffic"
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

def route(locations, params):
    """Find route and return its properties as a dictionary."""
    loc = list(map(prepare_endpoint, locations))
    if len(loc) < 2: return None
    conf = poor.conf.routers.tomtom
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
    # The heading only matters (and is only given) when rerouting from the
    # current position; it must not become part of the cache key.
    heading = normalize_heading(params.get("heading", None))
    full_url = url
    if heading is not None:
        full_url += "&vehicleHeading={:d}".format(heading)
    # Live traffic changes the answer, so never serve such a route from cache.
    if not use_traffic:
        with poor.util.silent(KeyError):
            return copy.deepcopy(cache[url])
    result = poor.AttrDict(poor.http.get_json(full_url))
    route = parse_result(result, locations, MODE.get(travel_mode, "car"), conf.language, use_traffic)
    if route and route["x"] and not use_traffic:
        cache[url] = copy.deepcopy(route)
    return route


# ── Parsing ──────────────────────────────────────────────────────────────────

def parse_result(result, locations, mode, language, use_traffic):
    """Convert a TomTom calculateRoute response into a Pure Maps route."""
    routes = result.get("routes") or []
    if not routes: return dict()
    r = routes[0]
    X, Y, location_indexes = [], [], [0]
    for leg in r.get("legs") or []:
        for p in leg.get("points") or []:
            X.append(float(p["longitude"]))
            Y.append(float(p["latitude"]))
        if X: location_indexes.append(len(X) - 1)
    if not X: return dict()
    # One leg per pair of consecutive locations; anything else means TomTom
    # changed the waypoints and the indexes cannot be trusted.
    if len(location_indexes) != len(locations):
        print("TomTom router: {} legs for {} locations".format(
            len(location_indexes) - 1, len(locations)))
        location_indexes = [0] + [-1] * (len(locations) - 2) + [len(X) - 1]
    guidance = r.get("guidance") or {}
    instructions = guidance.get("instructions") or []
    lang = language.replace("-", "_")
    maneuvers = build_maneuvers(instructions, X, Y, lang)
    route = dict(x=X, y=Y,
                 locations=locations,
                 location_indexes=location_indexes,
                 maneuvers=maneuvers,
                 mode=mode,
                 language=lang)
    if use_traffic:
        # Always set, even when 0: its presence is what makes Pure Maps
        # re-request the route periodically while navigating, so jams that
        # appear after departure are picked up.
        summary = r.get("summary") or {}
        route["traffic"] = max(0, int(summary.get("trafficDelayInSeconds", 0) or 0))
    return route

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
    print("TomTom router: unmapped maneuver {!r} (type {!r})".format(man, itype))
    return "continue", __("Continue", lang)
