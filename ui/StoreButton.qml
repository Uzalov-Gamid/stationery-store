import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Button {
    id: action
    property color fill: "transparent"
    property color tint: T.ink
    property int size: 15
    property string symbol: ""
    property bool solid: false
    property real corner: 10
    property int inset: 0

    implicitHeight: 48
    implicitWidth: symbol ? 48 : Math.max(48, contentItem.implicitWidth + 32)
    padding: 0
    opacity: enabled ? 1 : 0.48
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    background: Item {
        Rectangle {
            anchors.fill: parent
            anchors.margins: action.inset
            radius: action.corner
            color: action.fill
            border.width: action.visualFocus ? 2 : 0
            border.color: action.tint
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: action.tint
                opacity: action.down ? 0.16 : action.hovered ? 0.05 : 0
            }
        }
    }
    contentItem: ShopText {
        horizontalAlignment: Text.AlignHCenter
        text: action.symbol ? "" : action.text
        font.pixelSize: action.size
        font.weight: Font.DemiBold
        color: action.tint
        Glyph {
            visible: !!action.symbol
            name: action.symbol || "plus"
            tint: action.tint
            solid: action.solid
            width: action.size
            height: width
            anchors.centerIn: parent
        }
    }
}
