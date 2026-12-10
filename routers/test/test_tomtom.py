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
