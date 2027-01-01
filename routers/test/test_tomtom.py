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

import copy
import poor
import poor.test


def point(i):
    return dict(latitude=48.0 + i * 0.001, longitude=11.0 + i * 0.001)

def instr(i, maneuver, offset, time, **kw):
    d = dict(pointIndex=i, point=point(i), maneuver=maneuver,
             routeOffsetInMeters=offset, travelTimeInSeconds=time,
             instructionType="TURN")
    d.update(kw)
    return d

# Two legs (three locations), 12 points in all.
RESPONSE = dict(routes=[dict(
    summary=dict(lengthInMeters=5000, travelTimeInSeconds=600,
                 trafficDelayInSeconds=0),
    legs=[dict(points=[point(i) for i in range(0, 6)]),
          dict(points=[point(i) for i in range(6, 12)])],
    sections=None,
    guidance=dict(instructions=[
        instr(0, "DEPART", 0, 0, instructionType="LOCATION_DEPARTURE",
              message="Leave from <street>Hauptstraße</street>", street="Hauptstraße"),
        # road-name change: no decision point, its time goes to DEPART
        instr(1, "FOLLOW", 300, 30, instructionType="ROAD_CHANGE", street="Nebenstraße"),
        # preview + exit of the same roundabout, 20 m apart
        instr(2, "ROUNDABOUT_RIGHT", 800, 80, message=None, street=None),
        instr(3, "ROUNDABOUT_RIGHT", 820, 85, roundaboutExitNumber=2,
              message="Take the <roundaboutExitNumber>2nd</roundaboutExitNumber> exit onto <street>Ringstraße</street>",
              street="Ringstraße"),
        # straight ahead on a split road, lanes say: keep left
        instr(4, "STRAIGHT", 1500, 150, roadNumbers=["A9"], signpostText="München",
              lanes=[dict(directions=["STRAIGHT"], follow=False),
                     dict(directions=["SLIGHT_LEFT"], follow=True)]),
        instr(5, "WAYPOINT_REACHED", 2500, 250, instructionType="LOCATION_WAYPOINT"),
        instr(7, "MOTORWAY_EXIT_RIGHT", 3000, 300, exitNumber=21, roadNumbers=None),
        instr(8, "TURN_LEFT", 4000, 450, turnAngleInDecimalDegrees=-150.0),
        instr(11, "ARRIVE", 5000, 600, instructionType="LOCATION_ARRIVAL"),
    ]),
)])

LOCATIONS = [(11.0, 48.0), (11.005, 48.005), (11.011, 48.011)]


class TestModule(poor.test.TestCase):

    def setup_method(self, method):
        self.router = poor.Router("tomtom")
        self.provider = self.router._provider

    def parse(self, traffic=True):
        result = poor.AttrDict(RESPONSE)
        return self.provider.parse_result(result, LOCATIONS, "car", "en-GB", traffic)

    def test_geometry_and_locations(self):
        route = self.parse()
        assert len(route["x"]) == 12
        assert route["location_indexes"] == [0, 5, 11]
        assert route["language"] == "en_GB"
        assert route["mode"] == "car"

    def test_traffic_key_always_present_with_traffic(self):
        # Its presence turns on Pure Maps' periodic traffic re-check.
        assert self.parse(traffic=True)["traffic"] == 0
        assert "traffic" not in self.parse(traffic=False)

    def test_maneuvers(self):
        man = self.parse()["maneuvers"]
        icons = [m["icon"] for m in man]
        assert icons == ["depart", "roundabout", "fork-slight-left", "arrive",
                         "off-ramp-slight-right", "turn-sharp-left", "arrive"]
        # Durations add up to TomTom's total travel time.
        assert sum(m["duration"] for m in man) == 600
        # Road-name change folded into the departure maneuver.
        assert man[0]["duration"] == 80
        # Merged roundabout: exit from the second instruction, text without tags.
        assert man[1]["roundabout_exit_count"] == 2
        assert man[1]["narrative"] == "Take the 2nd exit onto Ringstraße"
        assert man[1]["street"] == ["Ringstraße"]
        assert man[1]["duration"] == 70
        # Road number + signpost.
        assert man[2]["street"] == ["A9 → München"]
        # Numeric exitNumber is accepted.
        assert man[4]["sign"]["exit_number"] == ["21"]
        # Maneuvers sit on route vertices.
        assert man[5]["x"] == route_x(self.parse(), 8)

    def test_instruction_between_route_points(self):
        # Halfway between points 1 and 2 (and a jam behind it).
        response = copy.deepcopy(RESPONSE)
        r = response["routes"][0]
        half = dict(latitude=48.0015, longitude=11.0015)
        r["guidance"]["instructions"][1].update(
            maneuver="TURN_LEFT", point=half)
        r["sections"] = [dict(JAM)]
        route = self.provider.parse_result(
            poor.AttrDict(response), LOCATIONS, "car", "en-GB", True)
        assert len(route["x"]) == 13
        assert route["x"][2] == 11.0015
        assert route["location_indexes"] == [0, 6, 12]
        assert route["maneuvers"][1]["x"] == 11.0015
        points = list(zip(route["x"], route["y"]))
        assert all((m["x"], m["y"]) in points for m in route["maneuvers"])
        w = route["warnings"][0]
        assert (w["start"], w["end"]) == (4, 6)
        assert w["line"][0] == [11.003, 48.003]

    def test_heading(self):
        n = self.provider.normalize_heading
        assert n(None) is None
        assert n(float("nan")) is None
        assert n(-90) == 270
        assert n(359.9) == 359

    def test_thrilling_fallback(self):
        f = self.provider.effective_route_type
        near = [dict(lat=48.0, lon=11.0), dict(lat=48.5, lon=11.5)]
        far = [dict(lat=48.0, lon=11.0), dict(lat=60.0, lon=25.0)]
        assert f("thrilling", "car", near) == "thrilling"
        assert f("thrilling", "car", far) == "fastest"
        assert f("eco", "bicycle", near) == "fastest"


def route_x(route, i):
    return route["x"][i]


# A trip along a straight line, points ~1.1 km apart, with a jam caused by
# an accident 3.3-5.6 km ahead and a toll road at the end.
def far_point(i):
    return dict(latitude=48.0 + i * 0.01, longitude=11.0)

def far_route(sections, travel_time=1200, jam=True):
    n = 12
    return dict(routes=[dict(
        summary=dict(lengthInMeters=12000, travelTimeInSeconds=travel_time,
                     trafficDelayInSeconds=600 if jam else 0),
        legs=[dict(points=[far_point(i) for i in range(n)])],
        sections=sections,
        guidance=dict(instructions=[
            dict(pointIndex=0, maneuver="DEPART", routeOffsetInMeters=0,
                 travelTimeInSeconds=0, message="Leave"),
            dict(pointIndex=n-1, maneuver="ARRIVE", routeOffsetInMeters=12000,
                 travelTimeInSeconds=travel_time, message="Arrive"),
        ]))])

JAM = dict(sectionType="TRAFFIC", startPointIndex=3, endPointIndex=5,
           simpleCategory="JAM", magnitudeOfDelay=3, delayInSeconds=600,
           tec=dict(causes=[dict(mainCauseCode=2)]))
TOLL = dict(sectionType="TOLL_ROAD", startPointIndex=9, endPointIndex=11)
FAR_LOCATIONS = [(11.0, 48.0), (11.0, 48.11)]


class TestTraffic(poor.test.TestCase):

    def setup_method(self, method):
        self.router = poor.Router("tomtom")
        self.provider = self.router._provider
        self.provider.reset_trip()
        self.requests = []
        self.answer = None
        def request(full_url, rectangles=None):
            self.requests.append((full_url, rectangles))
            return poor.AttrDict(self.answer)
        self._request = self.provider.request
        self.provider.request = request
        poor.conf.set("routers.tomtom.detours", 1)
        poor.conf.set("routers.tomtom.detour_min_delay", 5)
        poor.conf.set("routers.tomtom.detour_max_extra", 10)
        poor.conf.set("routers.tomtom.traffic", 1)
        poor.conf.set("routers.tomtom.type", "car")

    def teardown_method(self, method):
        self.provider.request = self._request

    def start(self):
        """Plan the trip and start following it, as the navigator does."""
        self.answer = far_route([JAM, TOLL])
        route = self.router.route(FAR_LOCATIONS)
        assert self.router.call("track_route", route)
        return route

    def test_warnings(self):
        route = self.start()
        kinds = [(w["kind"], w["start"], w["end"]) for w in route["warnings"]]
        assert kinds == [("jam", 3, 5), ("toll", 9, 11)]
        jam = route["warnings"][0]
        assert jam["delay"] == 600
        assert jam["cause"] == "Accident"
        assert jam["line"][0] == [11.0, 48.03]

    def test_status_ahead_and_detour_offer(self):
        self.start()
        # The detour avoids the jam and takes 3 min longer than staying.
        self.answer = far_route([TOLL], travel_time=1380, jam=False)
        status = self.router.call("traffic_status", 11.0, 48.0, 0)
        assert status["ahead"][0]["kind"] == "jam"
        assert status["ahead"][0]["text"] == "Traffic jam (Accident), +10 min"
        assert not status["ahead"][0]["inside"]
        # Detour requested once, around the jam, from the current position.
        assert len(self.requests) == 2
        url, rects = self.requests[1]
        assert "/48.000000,11.000000:48.110000,11.000000/" in url
        assert "vehicleHeading=0" in url
        assert rects and rects[0]["southWestCorner"]["latitude"] < 48.03
        assert status["offer"]["text"].endswith("detour +3 min")
        # The same jam is not looked at again.
        status = self.router.call("traffic_status", 11.0, 48.0, 0)
        assert len(self.requests) == 2
        assert status["offer"]["id"] == 1

    def test_accept_detour_keeps_avoiding_jam(self):
        self.start()
        self.answer = far_route([TOLL], travel_time=1380, jam=False)
        status = self.router.call("traffic_status", 11.0, 48.0, 0)
        route = self.router.call("detour_accept", status["offer"]["id"])
        assert route and route["x"]
        assert self.router.call("detour_accept", status["offer"]["id"]) is None
        # Traffic updates while navigating keep avoiding the jam...
        self.router.route(FAR_LOCATIONS, dict(heading=10, voicePrompt=True))
        assert self.requests[-1][1]
        # ...until the user plans a new trip.
        self.router.route(FAR_LOCATIONS)
        assert not self.requests[-1][1]

    def test_detour_too_long_is_advice_only(self):
        self.start()
        self.answer = far_route([TOLL], travel_time=1200 + 15*60, jam=False)
        status = self.router.call("traffic_status", 11.0, 48.0, 0)
        assert status["offer"] is None
        assert "staying is faster" in status["advice"]

    def test_no_detour_when_jam_stays(self):
        self.start()
        self.answer = far_route([JAM, TOLL], travel_time=1260)
        status = self.router.call("traffic_status", 11.0, 48.0, 0)
        assert status["offer"] is None
        assert "no detour found" in status["advice"]

    def test_announce_close_jam_once(self):
        self.start()
        poor.conf.set("routers.tomtom.detours", 0)
        # 1.1 km before the jam
        status = self.router.call("traffic_status", 11.0, 48.02, 0)
        assert "Traffic jam" in status["announce"]
        status = self.router.call("traffic_status", 11.0, 48.0201, 0)
        assert "announce" not in status

    def test_toll_road_not_shown_while_on_it(self):
        self.start()
        status = self.router.call("traffic_status", 11.0, 48.07, 0)
        assert [a["kind"] for a in status["ahead"]] == ["toll"]
        status = self.router.call("traffic_status", 11.0, 48.10, 0)
        assert status["ahead"] == []

    def test_off_route(self):
        self.start()
        status = self.router.call("traffic_status", 12.0, 48.0, 0)
        assert status["ahead"] == []

    def test_on_route_between_distant_points(self):
        # The route points are 1.1 km apart, the position is in the middle.
        self.start()
        poor.conf.set("routers.tomtom.detours", 0)
        assert self.router.call("traffic_status", 11.0, 48.005, 0)["ahead"]
        # 220 m beside the road is still on it, 370 m is not.
        assert self.router.call("traffic_status", 11.003, 48.005, 0)["ahead"]
        assert not self.router.call("traffic_status", 11.005, 48.005, 0)["ahead"]

    def test_locate(self):
        self.start()
        locate = self.provider.locate
        D = self.provider.current["D"]
        T = self.provider.current["T"]
        i, pos = locate(11.0, 48.025)
        assert i == 2 and abs(pos - (D[2] + D[3]) / 2) < 5
        assert abs(self.provider.time_at(i, pos) - (T[2] + T[3]) / 2) < 1
        assert locate(11.0, 48.0) == (0, 0)
        # Beyond the end: at the last point.
        assert locate(11.0, 48.111) == (len(D) - 1, D[-1])
        assert self.provider.time_at(len(D) - 1, D[-1]) == T[-1]

    def test_unknown_call(self):
        assert self.router.call("no_such_function") is None


class TestWarningKinds(poor.test.TestCase):

    def setup_method(self, method):
        self.kind = poor.Router("tomtom")._provider.warning_kind

    def traffic(self, **kw):
        d = dict(sectionType="TRAFFIC", simpleCategory="JAM",
                 magnitudeOfDelay=0, delayInSeconds=0)
        d.update(kw)
        return poor.AttrDict(d)

    def test_roadworks_with_indefinite_delay_is_no_closure(self):
        # Seen on the J2 (2026-12-10) and on the A9: passable roadworks
        # with magnitude 4 ("undefined") and no delay.
        roadworks = dict(magnitudeOfDelay=4, tec=dict(causes=[dict(mainCauseCode=3)]))
        assert self.kind(self.traffic(**roadworks)) == "roadworks"
        assert self.kind(self.traffic(simpleCategory="ROAD_WORK", magnitudeOfDelay=4)) == "roadworks"

    def test_closure_only_by_category(self):
        assert self.kind(self.traffic(simpleCategory="ROAD_CLOSURE", magnitudeOfDelay=4)) == "closure"
        assert self.kind(self.traffic(magnitudeOfDelay=4, delayInSeconds=600)) == "jam"

    def test_hazard_without_delay_is_no_jam(self):
        # 16 km of "object on the road" without delay on the A72.
        hazard = self.traffic(tec=dict(causes=[dict(mainCauseCode=10)]))
        assert self.kind(hazard) == "hazard"

    def test_jam_by_delay(self):
        assert self.kind(self.traffic(delayInSeconds=60)) == "slow"
        assert self.kind(self.traffic(delayInSeconds=200)) == "jam"
        assert self.kind(self.traffic(delayInSeconds=60, magnitudeOfDelay=3)) == "jam"


class TestWarningRules(poor.test.TestCase):
    """Rules ported from the TomTom Locus addon's RouteWarnings.kt."""

    def setup_method(self, method):
        self.provider = poor.Router("tomtom")._provider
        # points ~1.1 km apart along a meridian
        self.X = [11.0] * 12
        self.Y = [48.0 + i * 0.01 for i in range(12)]

    def build(self, *sections):
        return self.provider.build_warnings(list(sections), self.X, self.Y)

    def test_toll_road_inside_vignette_dropped(self):
        w = self.build(dict(sectionType="TOLL_ROAD", startPointIndex=2, endPointIndex=5),
                       dict(sectionType="TOLL_VIGNETTE", startPointIndex=1, endPointIndex=8,
                            countryCode="AUT"),
                       dict(sectionType="TOLL_ROAD", startPointIndex=9, endPointIndex=11))
        assert [(x["kind"], x["start"]) for x in w] == [("vignette", 1), ("toll", 9)]
        assert self.provider.warning_text(w[0]) == "Vignette required (Austria)"

    def test_low_emission_zone_is_point_at_entry(self):
        w = self.build(dict(sectionType="LOW_EMISSION_ZONE", startPointIndex=0, endPointIndex=3),
                       dict(sectionType="LOW_EMISSION_ZONE", startPointIndex=6, endPointIndex=9))
        assert [(x["start"], x["end"]) for x in w] == [(6, 6)]

    def test_tunnels(self):
        short = self.provider.build_warnings(
            [dict(sectionType="TUNNEL", startPointIndex=0, endPointIndex=1)],
            [11.0, 11.0], [48.0, 48.0003])            # ~33 m
        assert short == []
        w = self.build(dict(sectionType="TUNNEL", startPointIndex=2, endPointIndex=3))
        assert w[0]["kind"] == "tunnel" and w[0]["severity"] == "medium"

    def test_severity(self):
        def sev(**kw):
            d = dict(sectionType="TRAFFIC", simpleCategory="JAM", startPointIndex=1,
                     endPointIndex=2, magnitudeOfDelay=0, delayInSeconds=0)
            d.update(kw)
            return self.build(d)[0]["severity"]
        assert sev(delayInSeconds=60) == "low"
        assert sev(delayInSeconds=180) == "medium"
        assert sev(delayInSeconds=60, magnitudeOfDelay=3) == "medium"
        assert sev(delayInSeconds=600) == "high"
        assert sev(simpleCategory="ROAD_WORK", delayInSeconds=200) == "low"
        assert sev(simpleCategory="ROAD_WORK", delayInSeconds=300) == "medium"
        assert sev(simpleCategory="ROAD_CLOSURE", magnitudeOfDelay=4) == "high"

    def test_texts(self):
        w = self.build(dict(sectionType="TRAFFIC", simpleCategory="ROAD_WORK",
                            startPointIndex=1, endPointIndex=2, delayInSeconds=45,
                            tec=dict(causes=[dict(mainCauseCode=5)])))
        # cause wins over "Roadworks", delay shown from 30 s
        assert self.provider.warning_text(w[0]) == "Road blocked, +1 min"

    def test_bar_shows_traffic_before_nearer_tunnel(self):
        route = dict(x=self.X, y=self.Y, maneuvers=[], locations=[], location_indexes=[],
                     warnings=self.build(
                         dict(sectionType="TUNNEL", startPointIndex=2, endPointIndex=3),
                         dict(sectionType="TRAFFIC", simpleCategory="JAM", startPointIndex=8,
                              endPointIndex=9, delayInSeconds=300)))
        self.provider.reset_trip()
        poor.conf.set("routers.tomtom.detours", 0)
        assert self.provider.track_route(route)
        status = self.provider.traffic_status(11.0, 48.0)
        assert [a["kind"] for a in status["ahead"]] == ["jam", "tunnel"]


class TestHiddenWarnings(TestTraffic):
    """Warning types switched off in the settings."""

    def teardown_method(self, method):
        TestTraffic.teardown_method(self, method)
        poor.conf.set("routers.tomtom.warn_traffic", 1)
        poor.conf.set("routers.tomtom.warn_toll", 1)

    def test_hidden_toll_not_shown(self):
        poor.conf.set("routers.tomtom.warn_toll", 0)
        route = self.start()
        toll = [w for w in route["warnings"] if w["kind"] == "toll"][0]
        assert toll["hidden"]
        status = self.router.call("traffic_status", 11.0, 48.07, 0)
        assert status["ahead"] == []

    def test_hidden_jam_not_shown_or_spoken_but_detoured(self):
        poor.conf.set("routers.tomtom.warn_traffic", 0)
        self.start()
        self.answer = far_route([TOLL], travel_time=1380, jam=False)
        # 3.3 km before the jam: no jam shown, but the detour is offered
        status = self.router.call("traffic_status", 11.0, 48.0, 0)
        assert [a["kind"] for a in status["ahead"]] == ["toll"]
        assert status["offer"] is not None
        # 1.1 km before it: not announced
        status = self.router.call("traffic_status", 11.0, 48.02, 0)
        assert "announce" not in status


class TestLog(poor.test.TestCase):

    def setup_method(self, method):
        import tempfile
        self.router = poor.Router("tomtom")
        self.provider = self.router._provider
        self.dir = tempfile.mkdtemp()
        self.saved = (self.provider.LOG_FILE, self.provider.request, poor.key.get,
                      poor.conf.routers.tomtom.log)
        self.provider.LOG_FILE = self.dir + "/tomtom.log"
        self.provider.request = lambda url, rects=None: poor.AttrDict(RESPONSE)
        poor.key.get = lambda name: "SECRET123"

    def teardown_method(self, method):
        import shutil
        (self.provider.LOG_FILE, self.provider.request, poor.key.get,
         poor.conf.routers.tomtom.log) = self.saved
        shutil.rmtree(self.dir)

    def read(self):
        with open(self.provider.LOG_FILE, encoding="utf-8") as f:
            return f.read()

    def test_off_writes_nothing(self):
        import os
        poor.conf.routers.tomtom.log = 0
        self.router.route(LOCATIONS)
        assert not os.path.exists(self.provider.LOG_FILE)

    def test_route_logged_without_key(self):
        poor.conf.routers.tomtom.log = 1
        route = self.router.route(LOCATIONS)
        self.router.call("track_route", route)
        text = self.read()
        assert "new route" in text and "key=***" in text
        assert "got 0.0 km" not in text and "got " in text
        assert "navigating" in text
        assert "SECRET123" not in text

    def test_failed_request_logged_without_key(self):
        poor.conf.routers.tomtom.log = 1
        def fail(url, rects=None):
            raise RuntimeError("HTTP 403 for " + url)
        self.provider.request = fail
        self.router.route(LOCATIONS)
        text = self.read()
        assert "request failed" in text
        assert "SECRET123" not in text

    def test_rotates(self):
        poor.conf.routers.tomtom.log = 1
        self.provider.LOG_MAX_BYTES, saved = 10, self.provider.LOG_MAX_BYTES
        try:
            self.provider.log("one")
            self.provider.log("two")
        finally:
            self.provider.LOG_MAX_BYTES = saved
        assert "two" in self.read()
        with open(self.provider.LOG_FILE + ".1", encoding="utf-8") as f:
            assert "one" in f.read()
