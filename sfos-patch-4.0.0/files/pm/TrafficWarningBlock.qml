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

// Next route warning ahead (jam, closure, toll...) and detour offers,
// shown while navigating with a router that provides them.
Rectangle {
    id: block
    anchors.top: notification.visible ? notification.bottom : referenceBlockTop.bottom
    anchors.topMargin: styler.themePaddingLarge
    anchors.horizontalCenter: parent.horizontalCenter
    color: styler.blockBg
    height: column.height + 2*padding
    radius: 0.85 * padding
    visible: !app.modalDialog && app.mode === modes.navigate && (warning || offer)
    width: offer ? maxWidth :
                   Math.min(maxWidth, dot.width + warningRow.spacing + warningLabel.implicitWidth + 2*padding)
    z: 390

    property real maxWidth: parent.width - 2*styler.themeHorizontalPageMargin
    property var  offer: status && status.offer ? status.offer : null
    property real padding: 1.5 * styler.themePaddingMedium
    property var  status: app.navigator ? app.navigator.trafficStatus : null
    property var  warning: status && status.ahead && status.ahead.length > 0 ? status.ahead[0] : null

    // Same colors as the traffic on the map (Map.qml).
    readonly property var levelColors: {
        "low": "#fdd835",
        "medium": "#fb8c00",
        "high": "#e53935",
        "closure": "#b71c1c"
    }
    readonly property var trafficKinds: ["jam", "slow", "closure", "roadworks", "hazard"]

    Column {
        id: column
        anchors.centerIn: parent
        spacing: styler.themePaddingMedium
        width: block.width - 2*block.padding

        Row {
            id: warningRow
            spacing: styler.themePaddingMedium
            visible: block.warning

            Rectangle {
                id: dot
                anchors.verticalCenter: parent.verticalCenter
                color: {
                    var w = block.warning;
                    if (!w || block.trafficKinds.indexOf(w.kind) < 0) return styler.themeSecondaryColor;
                    return block.levelColors[w.kind === "closure" ? "closure" : w.severity] ||
                            styler.themeSecondaryColor;
                }
                height: width
                radius: width / 2
                width: styler.themeFontSizeSmall
            }

            LabelPL {
                id: warningLabel
                anchors.verticalCenter: parent.verticalCenter
                color: styler.themePrimaryColor
                font.pixelSize: styler.themeFontSizeSmall
                text: {
                    if (!block.warning) return "";
                    if (block.warning.inside) return block.warning.text;
                    return app.tr("%1 in %2", block.warning.text, block.warning.dist);
                }
                truncMode: truncModes.fade
                width: Math.min(implicitWidth, block.maxWidth - 2*block.padding - dot.width - warningRow.spacing)
            }
        }

        LabelPL {
            color: styler.themeHighlightColor
            font.pixelSize: styler.themeFontSizeSmall
            text: block.offer ? block.offer.text : ""
            visible: block.offer
            width: column.width
            wrapMode: Text.WordWrap
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            spacing: styler.themePaddingLarge
            visible: block.offer

            ButtonPL {
                preferredWidth: (column.width - styler.themePaddingLarge) / 2
                text: app.tr("Detour")
                onClicked: app.navigator.acceptDetour()
            }

            ButtonPL {
                preferredWidth: (column.width - styler.themePaddingLarge) / 2
                text: app.tr("Stay")
                onClicked: app.navigator.declineDetour()
            }
        }
    }
}
