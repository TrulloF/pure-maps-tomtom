/* -*- coding: utf-8-unix -*-
 *
 * Copyright (C) 2026 Pure Maps developers
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, either version 3 of the License, or
 * (at your option) any later version.
 *
 * This program is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
 * GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program.  If not, see <http://www.gnu.org/licenses/>.
 */

import QtQuick 2.0
import pm.platform 1.0
import pm 1.0

FormLayoutPL {
    id: settingsBlock
    spacing: styler.themePaddingLarge

    property bool   full: true

    SectionHeaderPL {
        text: app.tr("General options")
        visible: full
    }

    ComboBoxPL {
        id: typeComboBox
        label: app.tr("Type")
        model: [ app.tr("Car"), app.tr("Truck"), app.tr("Motorcycle"), app.tr("Bicycle"), app.tr("Foot") ]
        visible: true
        property var current_key
        property var keys: [ "car", "truck", "motorcycle", "bicycle", "pedestrian" ]
        Component.onCompleted: {
            var key = app.conf.get("routers.tomtom.type");
            var index = typeComboBox.keys.indexOf(key);
            typeComboBox.currentIndex = index > -1 ? index : 0;
            current_key = typeComboBox.keys[typeComboBox.currentIndex];
        }
        onCurrentIndexChanged: {
            var key = typeComboBox.keys[typeComboBox.currentIndex];
            current_key = key;
            app.conf.set("routers.tomtom.type", key);
        }
    }

    ComboBoxPL {
        id: routeTypeComboBox
        label: app.tr("Route type")
        model: [ app.tr("Fastest"), app.tr("Shortest"), app.tr("Eco"), app.tr("Thrilling") ]
        visible: full
        property var current_key
        property var keys: [ "fastest", "shortest", "eco", "thrilling" ]
        Component.onCompleted: {
            var key = app.conf.get("routers.tomtom.route_type");
            var index = routeTypeComboBox.keys.indexOf(key);
            routeTypeComboBox.currentIndex = index > -1 ? index : 0;
            current_key = routeTypeComboBox.keys[routeTypeComboBox.currentIndex];
        }
        onCurrentIndexChanged: {
            var key = routeTypeComboBox.keys[routeTypeComboBox.currentIndex];
            current_key = key;
            app.conf.set("routers.tomtom.route_type", key);
        }
    }

    ComboBoxPL {
        id: windingnessComboBox
        label: app.tr("Windingness")
        model: [ app.tr("Normal"), app.tr("High"), app.tr("Very high") ]
        visible: full && routeTypeComboBox.current_key == "thrilling"
        property var current_key
        property var keys: [ "normal", "high", "veryHigh" ]
        Component.onCompleted: {
            var key = app.conf.get("routers.tomtom.windingness");
            var index = windingnessComboBox.keys.indexOf(key);
            windingnessComboBox.currentIndex = index > -1 ? index : 0;
            current_key = windingnessComboBox.keys[windingnessComboBox.currentIndex];
        }
        onCurrentIndexChanged: {
            var key = windingnessComboBox.keys[windingnessComboBox.currentIndex];
            current_key = key;
            app.conf.set("routers.tomtom.windingness", key);
        }
    }

    LanguageSelector {
        id: langComboBox
        key: app.conf.get("routers.tomtom.language")
        // languages supported by TomTom guidance
        languages: [
            { "key": "ar", "name": app.tr("Arabic") },
            { "key": "af-ZA", "name": app.tr("Afrikaans") },
            { "key": "bg-BG", "name": app.tr("Bulgarian") },
            { "key": "zh-TW", "name": app.tr("Chinese (Taiwan)") },
            { "key": "cs-CZ", "name": app.tr("Czech") },
            { "key": "da-DK", "name": app.tr("Danish") },
            { "key": "nl-NL", "name": app.tr("Dutch") },
            { "key": "en-GB", "name": app.tr("English (United Kingdom)") },
            { "key": "en-US", "name": app.tr("English (United States)") },
            { "key": "fi-FI", "name": app.tr("Finnish") },
            { "key": "fr-FR", "name": app.tr("French") },
            { "key": "de-DE", "name": app.tr("German") },
            { "key": "el-GR", "name": app.tr("Greek") },
            { "key": "hu-HU", "name": app.tr("Hungarian") },
            { "key": "id-ID", "name": app.tr("Indonesian") },
            { "key": "it-IT", "name": app.tr("Italian") },
            { "key": "ko-KR", "name": app.tr("Korean") },
            { "key": "lt-LT", "name": app.tr("Lithuanian") },
            { "key": "ms-MY", "name": app.tr("Malay") },
            { "key": "nb-NO", "name": app.tr("Norwegian") },
            { "key": "pl-PL", "name": app.tr("Polish") },
            { "key": "pt-BR", "name": app.tr("Portuguese (Brazil)") },
            { "key": "pt-PT", "name": app.tr("Portuguese (Portugal)") },
            { "key": "ru-RU", "name": app.tr("Russian") },
            { "key": "sk-SK", "name": app.tr("Slovak") },
            { "key": "sl-SI", "name": app.tr("Slovenian") },
            { "key": "es-ES", "name": app.tr("Spanish (Spain)") },
            { "key": "es-MX", "name": app.tr("Spanish (Mexico)") },
            { "key": "sv-SE", "name": app.tr("Swedish") },
            { "key": "th-TH", "name": app.tr("Thai") },
            { "key": "tr-TR", "name": app.tr("Turkish") }
        ]
        visible: full
        onKeyChanged: app.conf.set("routers.tomtom.language", key)
    }

    SectionHeaderPL {
        text: app.tr("Advanced options")
        visible: full
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Traffic")
        visible: full && (typeComboBox.current_key == "car" || typeComboBox.current_key == "truck" || typeComboBox.current_key == "motorcycle")
        Component.onCompleted: checked = app.conf.get("routers.tomtom.traffic")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.traffic", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Avoid tolls")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.avoid_toll")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.avoid_toll", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Avoid highways")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.avoid_motorway")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.avoid_motorway", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Avoid ferries")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.avoid_ferry")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.avoid_ferry", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Avoid dirt roads")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.avoid_unpaved")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.avoid_unpaved", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Avoid tunnels")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.avoid_tunnel")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.avoid_tunnel", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Avoid car trains")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.avoid_car_train")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.avoid_car_train", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Avoid low emission zones")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.avoid_lez")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.avoid_lez", checked ? 1 : 0);
        }
    }

    ComboBoxPL {
        id: speedComboBox
        label: app.tr("Top speed")
        model: [ app.tr("No limit"), "80 km/h", "90 km/h", "100 km/h", "110 km/h", "120 km/h", "130 km/h", "140 km/h", "160 km/h" ]
        visible: full && (typeComboBox.current_key == "car" || typeComboBox.current_key == "truck" || typeComboBox.current_key == "motorcycle")
        property var current_key
        property var keys: [ 0, 80, 90, 100, 110, 120, 130, 140, 160 ]
        Component.onCompleted: {
            var key = app.conf.get("routers.tomtom.max_speed");
            var index = speedComboBox.keys.indexOf(key);
            speedComboBox.currentIndex = index > -1 ? index : 0;
            current_key = speedComboBox.keys[speedComboBox.currentIndex];
        }
        onCurrentIndexChanged: {
            var key = speedComboBox.keys[speedComboBox.currentIndex];
            current_key = key;
            app.conf.set("routers.tomtom.max_speed", key);
        }
    }

    SectionHeaderPL {
        text: app.tr("Traffic jams")
        visible: full && (typeComboBox.current_key == "car" || typeComboBox.current_key == "truck" || typeComboBox.current_key == "motorcycle")
    }

    TextSwitchPL {
        id: detourSwitch
        anchors.left: parent.left
        anchors.right: parent.right
        description: app.tr("While navigating, offer a detour around a jam ahead when it costs little extra time.")
        text: app.tr("Offer detours")
        visible: full && (typeComboBox.current_key == "car" || typeComboBox.current_key == "truck" || typeComboBox.current_key == "motorcycle")
        Component.onCompleted: checked = app.conf.get("routers.tomtom.detours")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.detours", checked ? 1 : 0);
        }
    }

    ComboBoxPL {
        id: minDelayComboBox
        description: app.tr("Smallest delay of a jam for a detour to be looked for.")
        label: app.tr("Jam delay")
        model: [ app.tr("%1 min", 2), app.tr("%1 min", 3), app.tr("%1 min", 5), app.tr("%1 min", 10), app.tr("%1 min", 15) ]
        visible: full && detourSwitch.checked && (typeComboBox.current_key == "car" || typeComboBox.current_key == "truck" || typeComboBox.current_key == "motorcycle")
        property var keys: [ 2, 3, 5, 10, 15 ]
        Component.onCompleted: {
            var index = minDelayComboBox.keys.indexOf(app.conf.get("routers.tomtom.detour_min_delay"));
            minDelayComboBox.currentIndex = index > -1 ? index : 0;
        }
        onCurrentIndexChanged: app.conf.set("routers.tomtom.detour_min_delay", minDelayComboBox.keys[minDelayComboBox.currentIndex])
    }

    ComboBoxPL {
        id: maxExtraComboBox
        description: app.tr("Most extra trip time a detour may take compared to staying in the jam.")
        label: app.tr("Detour extra time")
        model: [ app.tr("%1 min", 2), app.tr("%1 min", 5), app.tr("%1 min", 10), app.tr("%1 min", 15), app.tr("%1 min", 20), app.tr("%1 min", 30) ]
        visible: full && detourSwitch.checked && (typeComboBox.current_key == "car" || typeComboBox.current_key == "truck" || typeComboBox.current_key == "motorcycle")
        property var keys: [ 2, 5, 10, 15, 20, 30 ]
        Component.onCompleted: {
            var index = maxExtraComboBox.keys.indexOf(app.conf.get("routers.tomtom.detour_max_extra"));
            maxExtraComboBox.currentIndex = index > -1 ? index : 0;
        }
        onCurrentIndexChanged: app.conf.set("routers.tomtom.detour_max_extra", maxExtraComboBox.keys[maxExtraComboBox.currentIndex])
    }

    SectionHeaderPL {
        text: app.tr("Route warnings")
        visible: full
    }

    LabelPL {
        anchors.left: parent.left
        anchors.right: parent.right
        color: styler.themeHighlightColor
        font.pixelSize: styler.themeFontSizeSmall
        text: app.tr("Shown in the warning bar and on the map while navigating. Changes apply from the next route or traffic update.")
        visible: full
        wrapMode: Text.WordWrap
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Traffic jams")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_traffic")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_traffic", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Roadworks")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_roadworks")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_roadworks", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Closures")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_closure")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_closure", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Toll roads")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_toll")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_toll", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Vignette roads")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_vignette")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_vignette", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Low emission zones")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_lez")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_lez", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Ferries")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_ferry")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_ferry", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Tunnels")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_tunnel")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_tunnel", checked ? 1 : 0);
        }
    }

    TextSwitchPL {
        anchors.left: parent.left
        anchors.right: parent.right
        text: app.tr("Unpaved roads")
        visible: full
        Component.onCompleted: checked = app.conf.get("routers.tomtom.warn_unpaved")
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.warn_unpaved", checked ? 1 : 0);
        }
    }

    SectionHeaderPL {
        text: app.tr("Log file")
        visible: full
    }

    TextSwitchPL {
        id: logSwitch
        anchors.left: parent.left
        anchors.right: parent.right
        description: app.tr("Writes what the router asks TomTom, the answers and its decisions while navigating, for looking at a drive afterwards. Holds your positions; stays on the phone.") +
                     (logSwitch.path ? "\n" + logSwitch.path : "")
        text: app.tr("Write a log file")
        visible: full
        property string path: ""
        Component.onCompleted: {
            checked = app.conf.get("routers.tomtom.log");
            py.call("poor.app.router.call", ["log_path"], function(p) {
                if (p) logSwitch.path = p;
            });
        }
        onCheckedChanged: {
            if (!visible) return;
            app.conf.set("routers.tomtom.log", checked ? 1 : 0);
        }
    }
}
