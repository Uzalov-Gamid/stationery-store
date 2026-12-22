import QtQuick
import "Theme.js" as T

Item {
    id: control
    required property var product
    required property var shop
    property string prefix: ""
    property bool primary: false
    property bool includePrice: false
    implicitWidth: !product.qty && !primary ? 48 : 118
    implicitHeight: 48
    enabled: !shop?.unconfirmed

    StoreButton {
        anchors.fill: parent
        objectName: control.prefix + "add-" + control.product.id
        visible: !control.product.qty
        enabled: control.product.stock > 0 && !control.shop?.busy
        text: control.product.stock ? "В корзину" : "Нет в наличии"
        Accessible.name: text + " · " + control.product.name
        symbol: control.primary ? "" : "plus"
        size: control.primary ? 15 : 20
        fill: T.ink
        tint: T.paper
        inset: control.primary ? 0 : 7
        corner: 2
        onClicked: control.shop.change(control.product.id, 1)
    }
    Rectangle {
        anchors.fill: parent
        anchors.topMargin: control.primary ? 0 : 5
        anchors.bottomMargin: anchors.topMargin
        visible: control.product.qty > 0
        color: T.soft
        radius: 2
        StoreButton {
            objectName: control.prefix + "decrease-" + control.product.id
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            width: control.includePrice ? 39 : 48
            symbol: "minus"
            size: 18
            Accessible.name: "Убрать одну штуку · " + control.product.name
            tint: T.ink
            enabled: !control.shop?.busy
            onClicked: control.shop.change(control.product.id, -1)
        }
        ShopText {
            anchors.centerIn: parent
            readonly property bool split: control.includePrice
                && (control.product.qty + " × " + control.product.price).length > 13
            text: control.includePrice ? control.product.qty + (split ? " ×\n" : " × ") + control.product.price
                : control.product.qty
            width: parent.width - (control.includePrice ? 66 : 78)
            horizontalAlignment: Text.AlignHCenter
            fontSizeMode: Text.HorizontalFit
            minimumPixelSize: 9
            font.pixelSize: split ? 11 : control.includePrice ? 13 : 15
            color: T.ink
            font.weight: Font.DemiBold
        }
        StoreButton {
            objectName: control.prefix + "increase-" + control.product.id
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: control.includePrice ? 39 : 48
            symbol: "plus"
            size: 18
            Accessible.name: "Добавить ещё · " + control.product.name
            tint: T.ink
            enabled: control.product.qty < control.product.stock && !control.shop?.busy
            onClicked: control.shop.change(control.product.id, 1)
        }
    }
}
