pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as P5Support
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root
    preferredRepresentation: compactRepresentation

    readonly property string backend: {
        var url = Qt.resolvedUrl(".").toString();
        var match = url.match(/^file:\/\/(.*)\/\.local\/share\/plasma\/plasmoids\//);
        return match ? decodeURIComponent(match[1]) + "/.local/bin/ally-rgb" : "/home/deck/.local/bin/ally-rgb";
    }
    readonly property var modeIds: ["solid", "breathing", "color_cycle", "rainbow", "strobing", "zones", "battery", "disabled"]

    property bool lightingEnabled: true
    property string mode: "solid"
    property int brightness: 80
    property string speed: "medium"
    property string direction: "right"
    property int colorR: 0
    property int colorG: 174
    property int colorB: 255
    property int color2R: 255
    property int color2G: 0
    property int color2B: 128
    property bool sleepAnimation: false
    property bool bootAnimation: false
    property bool chargingAnimation: false
    property bool hidReady: false
    property string statusText: "—"

    function t(pl, en) {
        return Qt.locale().name.indexOf("pl") === 0 ? pl : en;
    }
    function modeName(id) {
        var pl = {
            solid: "Stały",
            breathing: "Oddychanie",
            color_cycle: "Cykl kolorów",
            rainbow: "Tęcza",
            strobing: "Stroboskop",
            zones: "4 strefy",
            battery: "Bateria",
            disabled: "Wyłączony"
        };
        var en = {
            solid: "Static",
            breathing: "Breathing",
            color_cycle: "Color cycle",
            rainbow: "Rainbow",
            strobing: "Strobing",
            zones: "4 zones",
            battery: "Battery",
            disabled: "Off"
        };
        return t(pl[id] || id, en[id] || id);
    }
    function hex(n) {
        var s = Math.max(0, Math.min(255, Math.round(n))).toString(16).toUpperCase();
        return s.length < 2 ? "0" + s : s;
    }
    function colorHex(r, g, b) {
        return "#" + hex(r) + hex(g) + hex(b);
    }
    function currentColorHex() {
        return colorHex(colorR, colorG, colorB);
    }
    function speedName(id) {
        var pl = {
            low: "Niska",
            medium: "Średnia",
            high: "Wysoka"
        };
        var en = {
            low: "Low",
            medium: "Medium",
            high: "High"
        };
        return t(pl[id] || id, en[id] || id);
    }
    function directionName(id) {
        return t(id === "left" ? "Lewo" : "Prawo", id === "left" ? "Left" : "Right");
    }

    P5Support.DataSource {
        id: exec
        engine: "executable"
        connectedSources: []
        onNewData: function (sourceName, data) {
            var out = (data["stdout"] || "").trim();
            try {
                root.applyState(JSON.parse(out));
            } catch (e) {
                root.statusText = root.t("Błąd backendu", "Backend error");
            }
            exec.disconnectSource(sourceName);
        }
        function run(cmd) {
            connectSource(cmd);
        }
    }

    function applyState(j) {
        if (j.settings) {
            var s = j.settings;
            root.lightingEnabled = s.enabled === true;
            root.mode = s.mode || "solid";
            root.brightness = Number(s.brightness || 0);
            root.speed = s.speed || "medium";
            root.direction = s.direction || "right";
            if (s.color) {
                root.colorR = Number(s.color[0] || 0);
                root.colorG = Number(s.color[1] || 0);
                root.colorB = Number(s.color[2] || 0);
            }
            if (s.color2) {
                root.color2R = Number(s.color2[0] || 0);
                root.color2G = Number(s.color2[1] || 0);
                root.color2B = Number(s.color2[2] || 0);
            }
            root.sleepAnimation = s.sleep_animation === true;
            root.bootAnimation = s.boot_animation === true;
            root.chargingAnimation = s.charging_animation === true;
        }
        if (j.hardware) {
            root.hidReady = j.hardware.hid_ready === true;
        }
        root.statusText = j.ok === false ? root.t("Błąd zapisu", "Apply failed") : (root.hidReady ? "HID OK" : root.t("Brak HID", "No HID"));
    }

    function refresh() {
        exec.run(root.backend + " json");
    }
    function run(cmd) {
        exec.run(root.backend + " " + cmd);
        later.restart();
    }
    function setMode(id) {
        root.run("set mode " + id);
    }
    function setColor(which, r, g, b) {
        root.run("set " + which + " " + colorHex(r, g, b));
    }
    function colorChannel(which, channel) {
        if (which === "color2") {
            return channel === "r" ? color2R : (channel === "g" ? color2G : color2B);
        }
        return channel === "r" ? colorR : (channel === "g" ? colorG : colorB);
    }
    function setColorChannel(which, channel, value) {
        if (which === "color2") {
            if (channel === "r")
                color2R = value;
            else if (channel === "g")
                color2G = value;
            else
                color2B = value;
            root.setColor(which, color2R, color2G, color2B);
        } else {
            if (channel === "r")
                colorR = value;
            else if (channel === "g")
                colorG = value;
            else
                colorB = value;
            root.setColor(which, colorR, colorG, colorB);
        }
    }
    function toggleEnabled(on) {
        root.run("set enabled " + (on ? "true" : "false"));
    }

    Timer {
        interval: 5000
        repeat: true
        running: true
        triggeredOnStart: true
        onTriggered: root.refresh()
    }
    Timer {
        id: later
        interval: 1500
        repeat: false
        onTriggered: root.refresh()
    }

    Plasmoid.contextualActions: [
        PlasmaCore.Action {
            text: root.lightingEnabled ? root.t("Wyłącz podświetlenie", "Turn lighting off") : root.t("Włącz podświetlenie", "Turn lighting on")
            icon.name: "preferences-desktop-display"
            onTriggered: root.toggleEnabled(!root.lightingEnabled)
        },
        PlasmaCore.Action {
            text: root.t("Tryb", "Mode")
            enabled: false
        },
        PlasmaCore.Action {
            text: root.modeName("solid")
            checkable: true
            checked: root.mode === "solid"
            onTriggered: root.setMode("solid")
        },
        PlasmaCore.Action {
            text: root.modeName("color_cycle")
            checkable: true
            checked: root.mode === "color_cycle"
            onTriggered: root.setMode("color_cycle")
        },
        PlasmaCore.Action {
            text: root.modeName("rainbow")
            checkable: true
            checked: root.mode === "rainbow"
            onTriggered: root.setMode("rainbow")
        },
        PlasmaCore.Action {
            text: root.modeName("disabled")
            checkable: true
            checked: root.mode === "disabled"
            onTriggered: root.setMode("disabled")
        },
        PlasmaCore.Action {
            text: root.t("Panel sterowania", "Control panel")
            icon.name: "configure"
            onTriggered: {
                console.log("AllyRGB control panel action");
                controlPopup.visible = true;
            }
        },
        PlasmaCore.Action {
            text: root.t("Reinicjalizuj", "Reinitialize")
            icon.name: "view-refresh"
            onTriggered: root.run("reinit")
        }
    ]

    compactRepresentation: MouseArea {
        id: compact
        Layout.minimumWidth: Kirigami.Units.iconSizes.smallMedium
        Layout.minimumHeight: Kirigami.Units.iconSizes.smallMedium
        hoverEnabled: true
        onClicked: controlPopup.visible = true

        Kirigami.Icon {
            anchors.fill: parent
            source: "preferences-desktop-display"
            opacity: root.lightingEnabled ? 1.0 : 0.4
            active: compact.containsMouse
        }
        Rectangle {
            width: Math.max(6, Math.round(parent.width * 0.28))
            height: width
            radius: width / 2
            color: root.currentColorHex()
            border.width: 1
            border.color: Kirigami.Theme.textColor
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            visible: root.lightingEnabled
        }
    }

    fullRepresentation: ControlPanel {
        applet: root
    }

    PlasmaCore.AppletPopup {
        id: controlPopup
        visible: false
        appletInterface: root
        hideOnWindowDeactivate: true

        mainItem: QQC2.ScrollView {
            id: controlScroll
            width: Kirigami.Units.gridUnit * 20
            height: Kirigami.Units.gridUnit * 32
            contentWidth: availableWidth
            contentHeight: panelItem.implicitHeight

            ControlPanel {
                id: panelItem
                applet: root
                width: controlScroll.availableWidth
            }
        }
    }
}
