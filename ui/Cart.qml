import QtQuick
import "Theme.js" as T

Column {
    id: cart
    required property var shop
    signal browse()
    signal openProduct(int productId)

    Column {
        visible: !cart.shop?.count
        width: parent.width
        topPadding: 72
        spacing: 16
        Glyph {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "bag"
            tint: T.ink
            width: 40
            height: width
        }
        ShopText {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Корзина пока пуста"
            font.pixelSize: 20
            font.weight: Font.DemiBold
        }
        StoreButton {
            objectName: "browse-cart"
            anchors.horizontalCenter: parent.horizontalCenter
            text: "В каталог"
            fill: T.ink
            tint: T.paper
            onClicked: cart.browse()
        }
    }

    Repeater {
        model: (cart.shop?.products ?? []).filter(p => p.qty)
        Item {
            id: row
            required property var modelData
            width: cart.width
            height: 128
            Rectangle {
                y: 12
                height: 100
                width: row.width < 330 ? 82 : 100
                color: T.paper
                radius: 2
                ProductPhoto {
                    anchors.fill: parent
                    product: row.modelData
                    shop: cart.shop
                }
                StoreButton {
                    anchors.fill: parent
                    objectName: "cart-detail-" + row.modelData.id
                    Accessible.name: row.modelData.name
                    onClicked: cart.openProduct(row.modelData.id)
                }
            }
            Item {
                x: row.width < 330 ? 94 : 114
                width: parent.width - x
                height: parent.height
                ShopText {
                    y: 14
                    width: parent.width
                    text: row.modelData.name
                    font.weight: Font.DemiBold
                    font.pixelSize: 16
                }
                ShopText {
                    y: 40
                    text: row.modelData.price + " за шт." + (row.modelData.oldPrice ? "    −20%" : "")
                    font.pixelSize: 13
                    color: T.muted
                }
                QuantityControl {
                    id: quantity
                    y: 66
                    product: row.modelData
                    shop: cart.shop
                }
                ShopText {
                    y: 66
                    height: 48
                    anchors.right: parent.right
                    anchors.left: quantity.right
                    anchors.leftMargin: 5
                    horizontalAlignment: Text.AlignRight
                    fontSizeMode: Text.HorizontalFit
                    minimumPixelSize: 10
                    text: row.modelData.subtotal
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                }
            }
            Rectangle {
                anchors.bottom: parent.bottom
                width: parent.width
                height: 1
                color: T.line
            }
        }
    }
}
