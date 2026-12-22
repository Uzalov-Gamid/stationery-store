import QtQuick
import "Theme.js" as T

Column {
    id: history
    required property var shop
    readonly property var model: shop?.myReviews
    readonly property var rows: model?.rows ?? []
    readonly property var products: shop?.inventory ?? []
    readonly property bool editing: editor.visible
    onVisibleChanged: if (!visible) editor.close()
    signal openProduct(int productId)
    signal browse()

    Column {
        visible: !history.rows.length || !!history.model?.error
        width: parent.width
        topPadding: history.rows.length ? 18 : 58
        bottomPadding: 20
        spacing: 15
        Glyph {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "star"
            width: 36
            height: width
        }
        ShopText {
            objectName: "reviews-state"
            width: parent.width
            text: history.model?.busy ? "Загрузка…" : history.model?.error || "Вы ещё не оставляли отзывов"
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: 18
            font.weight: Font.DemiBold
            wrapMode: Text.Wrap
            elide: Text.ElideNone
        }
        ShopText {
            visible: !history.model?.busy && !history.model?.error
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(parent.width, 286)
            text: "Откройте товар и нажмите «Написать отзыв» под характеристиками."
            color: T.muted
            horizontalAlignment: Text.AlignHCenter
            lineHeight: 1.18
            wrapMode: Text.Wrap
            elide: Text.ElideNone
        }
        StoreButton {
            objectName: "reviews-browse"
            visible: !history.model?.busy
            anchors.horizontalCenter: parent.horizontalCenter
            text: history.model?.error ? "Повторить загрузку" : "В каталог"
            fill: T.ink
            tint: T.paper
            onClicked: {
                if (history.model.error) history.model.refresh()
                else history.browse()
            }
        }
    }

    Repeater {
        model: history.rows
        Column {
            id: entry
            required property var modelData
            readonly property int pid: modelData.product_id
            readonly property var product: history.products.find(p => p.id === pid)
            width: history.width
            spacing: 9
            topPadding: 12
            StoreButton {
                objectName: "review-product-" + entry.pid
                width: parent.width
                height: 74
                enabled: !!entry.product
                Accessible.name: entry.product?.name ?? "Товар недоступен"
                onClicked: history.openProduct(entry.pid)
                contentItem: Item {
                    ProductPhoto {
                        shop: history.shop
                        product: entry.product ?? ({ id: entry.pid, sku: "", category: "" })
                        width: 68
                        height: width
                        anchors.verticalCenter: parent.verticalCenter
                    }
                    Column {
                        x: 80
                        width: parent.width - x - 24
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 5
                        ShopText {
                            text: (entry.product?.brand ?? "").toUpperCase()
                            color: T.muted
                            font.pixelSize: 11
                            font.letterSpacing: 1.05
                        }
                        ShopText {
                            width: parent.width
                            text: entry.product?.name ?? "Товар недоступен"
                            font.weight: Font.DemiBold
                            font.pixelSize: 16
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                        }
                    }
                    Glyph {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.right: parent.right
                        name: "next"
                        width: 16
                        height: width
                        tint: T.muted
                    }
                }
            }
            Item {
                width: parent.width
                height: 24
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 3
                    Repeater {
                        model: 5
                        Glyph {
                            required property int index
                            name: "star"
                            solid: index < entry.modelData.rating
                            width: 17
                            height: width
                        }
                    }
                }
                ShopText {
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    text: entry.modelData.dateLabel
                    color: T.muted
                    font.pixelSize: 13
                }
            }
            ShopText {
                objectName: "review-text-" + entry.pid
                width: parent.width
                text: entry.modelData.text
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                lineHeight: 1.2
            }
            StoreButton {
                objectName: "review-edit-" + entry.pid
                text: "Изменить отзыв"
                size: 14
                fill: T.surface
                height: 44
                enabled: !!entry.product && !history.model?.busy
                onClicked: {
                    history.shop.reviews.load(entry.pid)
                    editor.compose(entry.modelData)
                }
            }
            Item { width: 1; height: 1 }
            Rectangle { width: parent.width; height: 1; color: T.line }
        }
    }
    ReviewEditor {
        id: editor
        reviews: history.shop?.reviews
        onClosed: if (history.visible) history.shop?.reviews?.clear()
    }
}
