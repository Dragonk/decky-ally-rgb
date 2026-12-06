import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

ColumnLayout {
    id: panel
    property var applet

    spacing: Kirigami.Units.smallSpacing
    Component.onCompleted: console.log("AllyRGB control panel loaded")

    RowLayout {
        Layout.fillWidth: true
        QQC2.Label {
            text: "Ally RGB"
            font.bold: true
        }
        Item {
            Layout.fillWidth: true
        }
        QQC2.Label {
            text: applet.statusText
            opacity: 0.65
        }
    }

    RowLayout {
        Layout.fillWidth: true
        QQC2.Switch {
            checked: applet.lightingEnabled
            onClicked: applet.toggleEnabled(checked)
        }
        QQC2.Label {
            text: applet.t("Podświetlenie włączone", "Lighting enabled")
            Layout.fillWidth: true
        }
    }

    QQC2.Label {
        text: applet.t("Tryb", "Mode")
        font.bold: true
    }
    GridLayout {
        columns: 2
        Layout.fillWidth: true
        Repeater {
            model: applet.modeIds
            QQC2.Button {
                required property string modelData
                Layout.fillWidth: true
                text: applet.modeName(modelData)
                checkable: true
                checked: applet.mode === modelData
                onClicked: applet.setMode(modelData)
            }
        }
    }

    RowLayout {
        Layout.fillWidth: true
        QQC2.Label {
            text: applet.t("Jasność", "Brightness")
        }
        QQC2.Slider {
            Layout.fillWidth: true
            from: 0
            to: 100
            stepSize: 1
            value: applet.brightness
            onMoved: applet.brightness = Math.round(value)
            onPressedChanged: {
                if (!pressed)
                    applet.run("set brightness " + applet.brightness);
            }
        }
        QQC2.Label {
            text: applet.brightness + "%"
        }
    }

    QQC2.Label {
        text: applet.t("Prędkość", "Speed")
        font.bold: true
    }
    RowLayout {
        Layout.fillWidth: true
        Repeater {
            model: ["low", "medium", "high"]
            QQC2.Button {
                required property string modelData
                Layout.fillWidth: true
                text: applet.speedName(modelData)
                checkable: true
                checked: applet.speed === modelData
                onClicked: applet.run("set speed " + modelData)
            }
        }
    }

    QQC2.Label {
        text: applet.t("Kierunek", "Direction")
        font.bold: true
    }
    RowLayout {
        Layout.fillWidth: true
        Repeater {
            model: ["left", "right"]
            QQC2.Button {
                required property string modelData
                Layout.fillWidth: true
                text: applet.directionName(modelData)
                checkable: true
                checked: applet.direction === modelData
                onClicked: applet.run("set direction " + modelData)
            }
        }
    }

    QQC2.Label {
        text: applet.t("Kolor", "Colour")
        font.bold: true
    }
    QQC2.TabBar {
        id: colorTabs
        Layout.fillWidth: true
        QQC2.TabButton {
            text: applet.t("Kolor 1", "Colour 1")
        }
        QQC2.TabButton {
            text: applet.t("Kolor 2", "Colour 2")
        }
    }
    StackLayout {
        Layout.fillWidth: true
        currentIndex: colorTabs.currentIndex

        ColumnLayout {
            Layout.fillWidth: true
            RowLayout {
                Layout.fillWidth: true
                Rectangle {
                    Layout.preferredHeight: Kirigami.Units.gridUnit * 1.4
                    radius: Kirigami.Units.smallSpacing
                    color: applet.colorHex(applet.colorR, applet.colorG, applet.colorB)
                    border.width: 1
                    border.color: Kirigami.Theme.textColor
                }
                QQC2.Label {
                    text: applet.colorHex(applet.colorR, applet.colorG, applet.colorB)
                    Layout.fillWidth: true
                }
            }
            RowLayout {
                Layout.fillWidth: true
                QQC2.Label {
                    text: "R"
                }
                QQC2.Slider {
                    Layout.fillWidth: true
                    from: 0
                    to: 255
                    stepSize: 1
                    value: applet.colorR
                    onMoved: applet.colorR = Math.round(value)
                    onPressedChanged: {
                        if (!pressed)
                            applet.setColor("color", applet.colorR, applet.colorG, applet.colorB);
                    }
                }
                QQC2.Label {
                    text: applet.colorR
                }
            }
            RowLayout {
                Layout.fillWidth: true
                QQC2.Label {
                    text: "G"
                }
                QQC2.Slider {
                    Layout.fillWidth: true
                    from: 0
                    to: 255
                    stepSize: 1
                    value: applet.colorG
                    onMoved: applet.colorG = Math.round(value)
                    onPressedChanged: {
                        if (!pressed)
                            applet.setColor("color", applet.colorR, applet.colorG, applet.colorB);
                    }
                }
                QQC2.Label {
                    text: applet.colorG
                }
            }
            RowLayout {
                Layout.fillWidth: true
                QQC2.Label {
                    text: "B"
                }
                QQC2.Slider {
                    Layout.fillWidth: true
                    from: 0
                    to: 255
                    stepSize: 1
                    value: applet.colorB
                    onMoved: applet.colorB = Math.round(value)
                    onPressedChanged: {
                        if (!pressed)
                            applet.setColor("color", applet.colorR, applet.colorG, applet.colorB);
                    }
                }
                QQC2.Label {
                    text: applet.colorB
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            RowLayout {
                Layout.fillWidth: true
                Rectangle {
                    Layout.preferredHeight: Kirigami.Units.gridUnit * 1.4
                    radius: Kirigami.Units.smallSpacing
                    color: applet.colorHex(applet.color2R, applet.color2G, applet.color2B)
                    border.width: 1
                    border.color: Kirigami.Theme.textColor
                }
                QQC2.Label {
                    text: applet.colorHex(applet.color2R, applet.color2G, applet.color2B)
                    Layout.fillWidth: true
                }
            }
            RowLayout {
                Layout.fillWidth: true
                QQC2.Label {
                    text: "R"
                }
                QQC2.Slider {
                    Layout.fillWidth: true
                    from: 0
                    to: 255
                    stepSize: 1
                    value: applet.color2R
                    onMoved: applet.color2R = Math.round(value)
                    onPressedChanged: {
                        if (!pressed)
                            applet.setColor("color2", applet.color2R, applet.color2G, applet.color2B);
                    }
                }
                QQC2.Label {
                    text: applet.color2R
                }
            }
            RowLayout {
                Layout.fillWidth: true
                QQC2.Label {
                    text: "G"
                }
                QQC2.Slider {
                    Layout.fillWidth: true
                    from: 0
                    to: 255
                    stepSize: 1
                    value: applet.color2G
                    onMoved: applet.color2G = Math.round(value)
                    onPressedChanged: {
                        if (!pressed)
                            applet.setColor("color2", applet.color2R, applet.color2G, applet.color2B);
                    }
                }
                QQC2.Label {
                    text: applet.color2G
                }
            }
            RowLayout {
                Layout.fillWidth: true
                QQC2.Label {
                    text: "B"
                }
                QQC2.Slider {
                    Layout.fillWidth: true
                    from: 0
                    to: 255
                    stepSize: 1
                    value: applet.color2B
                    onMoved: applet.color2B = Math.round(value)
                    onPressedChanged: {
                        if (!pressed)
                            applet.setColor("color2", applet.color2R, applet.color2G, applet.color2B);
                    }
                }
                QQC2.Label {
                    text: applet.color2B
                }
            }
        }
    }

    QQC2.Label {
        text: applet.t("Sen i zasilanie", "Sleep & power")
        font.bold: true
    }
    QQC2.Switch {
        text: applet.t("Animacja podczas snu", "Sleep animation")
        checked: applet.sleepAnimation
        onClicked: applet.run("set sleep_animation " + checked)
    }
    QQC2.Switch {
        text: applet.t("Animacja boot/shutdown", "Boot / shutdown animation")
        checked: applet.bootAnimation
        onClicked: applet.run("set boot_animation " + checked)
    }
    QQC2.Switch {
        text: applet.t("Animacja podczas ładowania", "Charging animation while asleep")
        checked: applet.chargingAnimation
        onClicked: applet.run("set charging_animation " + checked)
    }

    RowLayout {
        Layout.fillWidth: true
        QQC2.Button {
            Layout.fillWidth: true
            text: applet.t("Reinicjalizuj", "Reinitialize")
            onClicked: applet.run("reinit")
        }
        QQC2.Button {
            Layout.fillWidth: true
            text: applet.t("Odśwież", "Refresh")
            onClicked: applet.refresh()
        }
    }
}
