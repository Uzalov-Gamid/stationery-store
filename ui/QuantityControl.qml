import QtQuick
import "Theme.js" as T

Item {
    id: control
    required property var product
    required property var shop
    property string prefix: ""
    property bool primary: false
    implicitWidth: !product.qty && !primary ? 48 : 118
    implicitHeight: 48

    StoreButton {
        anchors.fill: parent
        objectName: control.prefix + "add-" + control.product.id
        visible: !control.product.qty
        enabled: control.product.stock > 0 && !control.shop?.busy
        text: control.product.stock ? "В корзину" : "Нет в наличии"
        Accessible.name: text + " · " + control.product.name
        symbol: control.primary ? "" : "plus"
        size: control.primary ? 15 : 20
        fill: T.pine
        tint: T.paper
        inset: control.primary ? 0 : 7
        corner: control.primary ? 10 : 24
        onClicked: control.shop.change(control.product.id, 1)
    }
    Rectangle {
        anchors.fill: parent
        anchors.topMargin: control.primary ? 0 : 5
        anchors.bottomMargin: anchors.topMargin
        visible: control.product.qty > 0
        color: T.soft
        radius: 10
        StoreButton {
            objectName: control.prefix + "decrease-" + control.product.id
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            symbol: "minus"
            size: 18
            Accessible.name: "Убрать одну штуку · " + control.product.name
            tint: T.pine
            enabled: !control.shop?.busy
            onClicked: control.shop.change(control.product.id, -1)
        }
        ShopText {
            anchors.centerIn: parent
            text: control.product.qty
            color: T.pine
            font.weight: Font.DemiBold
        }
        StoreButton {
            objectName: control.prefix + "increase-" + control.product.id
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            symbol: "plus"
            size: 18
            Accessible.name: "Добавить ещё · " + control.product.name
            tint: T.pine
            enabled: control.product.qty < control.product.stock && !control.shop?.busy
            onClicked: control.shop.change(control.product.id, 1)
        }
    }
}
