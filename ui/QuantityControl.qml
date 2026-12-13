import QtQuick
import QtQuick.Layouts

Item {
    id: control
    required property var product
    required property var shop
    property string prefix: ""
    property bool primary: false
    readonly property color blue: "#224edb"
    implicitWidth: 124
    implicitHeight: 44

    StoreButton {
        anchors.fill: parent
        objectName: control.prefix + "add-" + control.product.id
        visible: !control.product.qty
        enabled: control.product.stock > 0
        text: enabled ? "+  В корзину" : "Нет в наличии"
        Accessible.name: text + " · " + control.product.name
        size: 13
        fill: control.primary && enabled ? control.blue : "#edf2ff"
        tint: control.primary && enabled ? "white" : control.blue
        onClicked: control.shop.change(control.product.id, 1)
    }
    Rectangle {
        anchors.fill: parent
        visible: control.product.qty > 0
        color: "#edf2ff"
        radius: 11
        RowLayout {
            anchors.fill: parent
            spacing: 0
            StoreButton {
                objectName: control.prefix + "decrease-" + control.product.id
                text: "−"
                Accessible.name: "Убрать одну штуку · " + control.product.name
                size: 22
                tint: control.blue
                implicitWidth: 44
                Layout.fillHeight: true
                onClicked: control.shop.change(control.product.id, -1)
            }
            Text {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: control.product.qty
                color: control.blue
                font.pixelSize: 15
                font.bold: true
            }
            StoreButton {
                objectName: control.prefix + "increase-" + control.product.id
                text: "+"
                Accessible.name: "Добавить ещё · " + control.product.name
                size: 21
                tint: control.blue
                implicitWidth: 44
                Layout.fillHeight: true
                enabled: control.product.qty < control.product.stock
                onClicked: control.shop.change(control.product.id, 1)
            }
        }
    }
}
