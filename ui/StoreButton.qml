import QtQuick
import QtQuick.Controls

Button {
    id: action
    property color fill: "transparent"
    property color tint: "#182337"
    property int size: 14
    implicitHeight: 40
    implicitWidth: Math.max(40, contentItem.implicitWidth + 30)
    opacity: enabled ? 1 : 0.48
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    background: Rectangle {
        radius: 11
        color: action.down ? Qt.darker(action.fill, 1.13) : action.fill
        border.width: action.visualFocus ? 2 : 0
        border.color: "#7ba2ff"
        Rectangle {
            anchors.fill: parent
            radius: parent.radius
            color: "#152852"
            opacity: action.hovered ? 0.065 : 0
        }
    }
    contentItem: Text {
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        textFormat: Text.PlainText
        text: action.text
        color: action.tint
        font.pixelSize: action.size
        font.weight: Font.DemiBold
        horizontalAlignment: Text.AlignHCenter
    }
}
