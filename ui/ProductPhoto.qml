import QtQuick
import "Theme.js" as T

Item {
    id: photo
    required property var product
    required property var shop
    property bool framed: false
    readonly property string local: product.custom ? "" : shop?.photos?.urls[product.sku] ?? ""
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
    Rectangle {
        visible: !!photo.product.custom
        anchors.fill: image
        color: T.surface
        radius: 2
    }
    Column {
        visible: image.status !== Image.Ready
        anchors.centerIn: parent
        width: image.width - 12
        spacing: photo.framed ? 12 : 6
        Glyph {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "box"
            width: photo.product.custom ? (photo.framed ? 56 : photo.width > 116 ? 36 : 24) : 22
            height: width
            tint: photo.product.custom ? T.ink : T.muted
        }
        ShopText {
            visible: photo.width > 116 && (!photo.product.custom || !!photo.product.brand)
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: photo.product.category
            color: T.muted
            font.pixelSize: photo.framed ? 15 : 12
        }
        ShopText {
            visible: !!photo.product.custom && photo.width > 116
            objectName: "placeholder-sku-" + photo.product.id
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: photo.product.sku
            color: T.muted
            font.letterSpacing: 0.8
            font.pixelSize: photo.framed ? 13 : 11
        }
    }
}
