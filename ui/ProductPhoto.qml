import QtQuick
import "Theme.js" as T

Item {
    id: photo
    required property var product
    required property var shop
    property bool framed: false
    readonly property string local: shop?.photos?.urls[product.sku] ?? ""
    readonly property string asset: product.illustration
        ? "../assets/paper/" + product.illustration + ".svg" : local
    Image {
        id: image
        objectName: "photo-" + photo.product.id
        anchors.fill: parent
        anchors.margins: photo.framed ? 0 : Math.round(Math.min(parent.width, parent.height) * 0.045)
        source: photo.asset
        fillMode: Image.PreserveAspectFit
        sourceSize: Qt.size(500, 500)
        asynchronous: true
        mipmap: true
        smooth: true
    }
    Column {
        visible: image.status !== Image.Ready
        anchors.centerIn: parent
        spacing: 6
        Glyph {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "box"
            tint: T.muted
        }
        ShopText {
            visible: photo.width > 116
            anchors.horizontalCenter: parent.horizontalCenter
            text: photo.product.category
            color: T.muted
            font.pixelSize: 12
        }
    }
}
