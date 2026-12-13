import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Column {
    id: home
    required property var shop
    required property real gutter
    required property real viewport
    readonly property var features: shop?.features ?? []
    readonly property var offer: features.find(f => f.sku === "feature-sale")
    signal selectFeature(var feature)
    signal browse()
    signal orders()

    function reset() {
        stories.setCurrentIndex(0)
        strip.contentX = 0
    }

    Item {
        width: home.width
        height: Math.max(254, Math.round(Math.min(width * 1.08, home.viewport * 0.57)))
        SwipeView {
            id: stories
            objectName: "stories"
            anchors.fill: parent
            clip: true
            Repeater {
                model: home.features.slice(0, 3)
                Button {
                    id: story
                    required property var modelData
                    objectName: modelData.sku
                    padding: 0
                    Accessible.name: modelData.title + ". Смотреть подборку"
                    onClicked: home.selectFeature(modelData)
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    background: LookbookPhoto {
                        shop: home.shop
                        photoKey: story.modelData.sku
                        Rectangle {
                            anchors.fill: parent
                            gradient: Gradient {
                                GradientStop { position: 0; color: "#07000000" }
                                GradientStop { position: 0.3; color: "#11000000" }
                                GradientStop { position: 1; color: "#AC000000" }
                            }
                        }
                    }
                    contentItem: Item {
                        ShopText {
                            x: home.gutter + 3
                            anchors.bottom: cta.top
                            anchors.bottomMargin: 20
                            text: story.modelData.title
                            font.pixelSize: Math.min(42, Math.round(home.width * 0.103))
                            font.weight: Font.DemiBold
                            font.letterSpacing: -1.15
                            lineHeight: 0.99
                            elide: Text.ElideNone
                            color: T.paper
                        }
                        Rectangle {
                            id: cta
                            x: home.gutter + 3
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 24
                            width: label.implicitWidth + 58
                            height: 44
                            radius: 2
                            color: story.down ? T.soft : T.paper
                            ShopText {
                                id: label
                                anchors.verticalCenter: parent.verticalCenter
                                x: 16
                                text: "Смотреть подборку"
                                font.pixelSize: 14
                                font.weight: Font.DemiBold
                            }
                            Glyph {
                                anchors.verticalCenter: parent.verticalCenter
                                anchors.right: parent.right
                                anchors.rightMargin: 14
                                name: "arrow"
                                width: 18
                                height: width
                            }
                        }
                    }
                }
            }
        }
        Row {
            anchors.right: parent.right
            anchors.rightMargin: home.gutter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 23
            Repeater {
                model: stories.count
                StoreButton {
                    required property int index
                    objectName: "story-" + index
                    width: 33
                    height: 44
                    Accessible.name: "Подборка " + (index + 1)
                    contentItem: Item {
                        Rectangle {
                            anchors.centerIn: parent
                            width: 27
                            height: 3
                            color: T.paper
                            opacity: index === stories.currentIndex ? 1 : 0.45
                            Behavior on opacity { NumberAnimation { duration: 180 } }
                        }
                    }
                    onClicked: stories.setCurrentIndex(index)
                }
            }
        }
    }

    Item { width: 1; height: home.gutter }
    StoreButton {
        id: deal
        visible: !!home.offer
        objectName: "feature-sale"
        width: home.width - 2 * home.gutter
        x: home.gutter
        height: 105
        Accessible.name: "Скидка 20% на товары для творчества"
        onClicked: home.selectFeature(home.offer)
        background: Rectangle { color: T.surface }
        contentItem: Item {
            LookbookPhoto {
                anchors.right: parent.right
                width: parent.width * 0.42
                height: parent.height
                shop: home.shop
                photoKey: "feature-sale"
            }
            ShopText {
                id: percent
                x: 14
                y: 13
                text: "−20%"
                font.letterSpacing: -1.8
                font.pixelSize: 36
                font.weight: Font.Bold
            }
            ShopText {
                x: 16
                y: 60
                text: "Для творчества"
                width: parent.width * 0.58 - 20
                font.pixelSize: home.width < 375 ? 15 : 16
                font.weight: Font.Medium
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
            Glyph {
                x: percent.x + percent.width + 12
                y: 24
                width: 20
                height: width
                name: "diagonal"
            }
        }
    }

    Item {
        width: parent.width
        height: 74
        ShopText {
            x: home.gutter
            y: 28
            text: "Подборки"
            font.pixelSize: 24
            font.letterSpacing: -0.5
            font.weight: Font.DemiBold
        }
        StoreButton {
            objectName: "all-catalog"
            anchors.right: parent.right
            anchors.rightMargin: home.gutter - 5
            y: 20
            width: 115
            Accessible.name: "Весь каталог"
            onClicked: home.browse()
            contentItem: Row {
                spacing: 6
                ShopText { height: parent.height; text: "Весь каталог"; font.pixelSize: 14 }
                Glyph { anchors.verticalCenter: parent.verticalCenter; name: "arrow"; width: 17; height: width }
            }
        }
    }
    Flickable {
        id: strip
        objectName: "feature-strip"
        width: parent.width
        height: Math.round(width * 0.42) + 40
        contentWidth: shelf.width + 2 * home.gutter
        contentHeight: height
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        Row {
            id: shelf
            x: home.gutter
            spacing: 12
            Repeater {
                model: home.features.slice(4)
                StoreButton {
                    id: tile
                    required property var modelData
                    objectName: modelData.sku
                    Accessible.name: modelData.title
                    width: Math.round(home.width * 0.42)
                    height: strip.height
                    onClicked: home.selectFeature(modelData)
                    contentItem: Column {
                        spacing: 11
                        LookbookPhoto {
                            width: tile.width
                            height: width
                            shop: home.shop
                            photoKey: tile.modelData.sku
                        }
                        ShopText { text: tile.modelData.title; font.weight: Font.DemiBold }
                    }
                }
            }
        }
    }
    Item { height: 18; width: 1 }
    Rectangle { width: parent.width; height: 1; color: T.line }
    StoreButton {
        objectName: "pickup-orders"
        width: parent.width - home.gutter * 2
        x: home.gutter
        height: 84
        Accessible.name: "Самовывоз. Проверить готовность заказа"
        onClicked: home.orders()
        contentItem: Item {
            Glyph { anchors.verticalCenter: parent.verticalCenter; name: "box"; width: 25; height: 25 }
            Column {
                x: 40
                anchors.verticalCenter: parent.verticalCenter
                spacing: 5
                ShopText { text: "Самовывоз"; font.weight: Font.DemiBold; font.pixelSize: 17 }
                ShopText { text: "Проверить готовность заказа"; font.pixelSize: 14; color: T.muted }
            }
            Glyph { anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; name: "next"; width: 16; height: width }
        }
    }
}
