import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Rectangle {
    id: bar
    required property int currentPage
    required property int count
    signal navigate(int page)
    color: T.paper
    implicitHeight: 70
    Rectangle { width: parent.width; height: 1; color: T.line }
    Row {
        width: parent.width
        height: 70
        Repeater {
            model: [{ page: 6, icon: "home", label: "Главная" },
                    { page: 0, icon: "grid", label: "Каталог" },
                    { page: 4, icon: "heart", label: "Избранное" },
                    { page: 1, icon: "bag", label: "Корзина" },
                    { page: 2, icon: "box", label: "Заказы" }]
            Button {
                id: tab
                required property var modelData
                readonly property bool active: bar.currentPage === modelData.page
                objectName: modelData.page === 1 ? "cart" : "page-" + modelData.page
                width: bar.width / 5
                height: parent.height
                padding: 0
                Accessible.name: modelData.label + (modelData.page === 1 ? " " + bar.count : "")
                Accessible.selected: active
                HoverHandler { cursorShape: Qt.PointingHandCursor }
                onClicked: bar.navigate(modelData.page)
                background: Rectangle {
                    color: tab.down || tab.visualFocus ? T.soft : "transparent"
                    Rectangle {
                        opacity: tab.active ? 1 : 0
                        Behavior on opacity { NumberAnimation { duration: 190 } }
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: 24
                        height: 2
                        color: T.ink
                    }
                }
                contentItem: Item {
                    Glyph {
                        id: icon
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 13
                        width: 23
                        height: width
                        name: tab.modelData.icon
                        solid: tab.active && (name === "grid" || name === "heart")
                        tint: tab.active ? T.ink : T.muted
                    }
                    Rectangle {
                        visible: tab.modelData.page === 1 && bar.count > 0
                        x: icon.x + 14
                        y: 7
                        width: Math.max(19, badge.implicitWidth + 8)
                        height: 19
                        radius: 2
                        color: T.ink
                        Connections {
                            target: bar
                            function onCountChanged() { if (bar.count > 0) pulse.restart() }
                        }
                        SequentialAnimation on scale {
                            id: pulse
                            running: false
                            NumberAnimation { to: 1.18; duration: 90 }
                            NumberAnimation { to: 1; duration: 145; easing.type: Easing.OutQuad }
                        }
                        ShopText {
                            id: badge
                            anchors.centerIn: parent
                            text: bar.count
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                            color: T.paper
                        }
                    }
                    ShopText {
                        width: parent.width
                        y: 42
                        text: tab.modelData.label
                        horizontalAlignment: Text.AlignHCenter
                        font.pixelSize: bar.width < 375 ? 10 : 11
                        font.weight: tab.active ? Font.DemiBold : Font.Normal
                        color: tab.active ? T.ink : T.muted
                    }
                }
            }
        }
    }
}
