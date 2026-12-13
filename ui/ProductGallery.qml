import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Column {
    id: gallery
    required property var shop
    required property var product
    required property real availableHeight
    readonly property var urls: shop?.photos?.urls ?? ({})
    readonly property var frames: [product.sku].concat((product.angles ?? []).filter(key => !!urls[key]))
    spacing: 8

    function reset() {
        photos.currentIndex = 0
        photos.positionViewAtBeginning()
    }

    ListView {
        id: photos
        objectName: "photo-gallery"
        clip: true
        width: parent.width
        // На коротком экране оставляем место для остатка и оценки над кнопкой.
        height: Math.round(Math.min(width, gallery.availableHeight * 0.415,
            gallery.frames.length > 1 ? Math.max(156, gallery.availableHeight - 358) : width))
        orientation: ListView.Horizontal
        snapMode: ListView.SnapOneItem
        boundsBehavior: Flickable.StopAtBounds
        highlightRangeMode: ListView.StrictlyEnforceRange
        preferredHighlightBegin: 0
        preferredHighlightEnd: width
        highlightMoveDuration: 245
        highlightMoveVelocity: -1
        model: gallery.frames
        delegate: Item {
            id: slide
            required property int index
            required property string modelData
            width: photos.width
            height: photos.height
            ProductPhoto {
                visible: slide.index === 0
                anchors.fill: parent
                product: gallery.product
                framed: true
                shop: gallery.shop
            }
            Image {
                visible: slide.index !== 0
                anchors.fill: parent
                source: visible ? gallery.urls[slide.modelData] ?? "" : ""
                asynchronous: true
                fillMode: Image.PreserveAspectFit
                mipmap: true
                opacity: status === Image.Ready ? 1 : 0
                Behavior on opacity { NumberAnimation { duration: 180 } }
            }
            TapHandler {
                enabled: photos.count > 1
                onTapped: photos.currentIndex = (slide.index + 1) % photos.count
            }
            HoverHandler { enabled: photos.count > 1; cursorShape: Qt.PointingHandCursor }
        }
    }

    Row {
        anchors.horizontalCenter: parent.horizontalCenter
        visible: gallery.frames.length > 1
        spacing: 9
        Repeater {
            model: gallery.frames
            StoreButton {
                id: thumb
                required property int index
                required property string modelData
                objectName: "angle-" + index
                height: 48
                width: height
                Accessible.name: "Фото " + (index + 1)
                Accessible.selected: index === photos.currentIndex
                onClicked: photos.currentIndex = index
                background: Rectangle {
                    color: T.paper
                    border.color: thumb.index === photos.currentIndex ? T.ink : T.line
                    Behavior on border.color { ColorAnimation { duration: 130 } }
                }
                contentItem: Image {
                    source: gallery.urls[thumb.modelData] ?? ""
                    fillMode: Image.PreserveAspectFit
                    mipmap: true
                    asynchronous: true
                    scale: 0.86
                }
            }
        }
    }
}
