import QtQuick
import "Theme.js" as T

Row {
    id: mark
    property color ink: T.ink
    spacing: 10
    Row {
        anchors.verticalCenter: parent.verticalCenter
        spacing: 3
        Repeater {
            model: 3
            Rectangle {
                width: 5
                height: 22
                color: mark.ink
                transform: Shear { xFactor: -0.22; origin.y: 11 }
            }
        }
    }
    ShopText {
        text: "ЛИСТ"
        font.pixelSize: 27
        font.weight: Font.Black
        font.letterSpacing: -1
        color: mark.ink
    }
}
