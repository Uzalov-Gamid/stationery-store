import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Popup {
    id: sheet
    required property int current
    required property var options
    signal selected(int index)
    parent: Overlay.overlay
    width: Math.min(430, parent?.width ?? 390)
    x: ((parent?.width ?? width) - width) / 2
    y: (parent?.height ?? height) - height
    modal: true
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 160 } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 110 } }
    focus: true
    padding: 18
    bottomPadding: 20 + SafeArea.margins.bottom
    background: Rectangle { color: T.paper }
    Overlay.modal: Rectangle { color: T.ink; opacity: 0.38 }
    contentItem: Column {
        Item {
            width: parent.width
            height: 54
            ShopText {
                anchors.verticalCenter: parent.verticalCenter
                text: "Сортировка"
                font.weight: Font.DemiBold
                font.pixelSize: 20
            }
            StoreButton {
                anchors.right: parent.right
                symbol: "close"
                size: 20
                Accessible.name: "Закрыть"
                onClicked: sheet.close()
            }
        }
        Repeater {
            model: sheet.options
            StoreButton {
                id: choice
                required property string modelData
                required property int index
                objectName: "sort-" + index
                width: parent.width
                height: 54
                Accessible.name: modelData
                Accessible.selected: index === sheet.current
                contentItem: Item {
                    Rectangle { width: parent.width; height: 1; color: T.line }
                    ShopText {
                        anchors.verticalCenter: parent.verticalCenter
                        text: choice.modelData
                        font.weight: choice.index === sheet.current ? Font.DemiBold : Font.Normal
                    }
                    Glyph {
                        anchors.right: parent.right
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        name: "check"
                        visible: choice.index === sheet.current
                    }
                }
                onClicked: {
                    sheet.selected(index)
                    sheet.close()
                }
            }
        }
    }
}
