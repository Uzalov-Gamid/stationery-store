import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Theme.js" as T

Popup {
    id: detail
    objectName: "product-detail"
    required property var shop
    property int productId: 0
    readonly property var product: (shop?.inventory ?? []).find(p => p.id === productId)
    readonly property var item: product ? Object.assign({}, product, {qty: shop?.quantities[productId] ?? 0})
        : ({id: 0, name: "", sku: "", brand: "", qty: 0, stock: 0, price: "", oldPrice: "", category: ""})
    readonly property real gutter: width < 360 ? 15 : 20
    signal showCart()
    parent: Overlay.overlay
    x: ((parent?.width ?? width) - width) / 2
    width: Math.min(430, parent?.width ?? 390)
    height: parent?.height ?? 740
    padding: 0
    topPadding: SafeArea.margins.top
    bottomPadding: SafeArea.margins.bottom
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: "#38000000" }
    background: Rectangle { color: T.paper }
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 185; easing.type: Easing.OutCubic }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 155; easing.type: Easing.InQuad }
    }

    function dismiss() {
        reviews.closeEditor()
        close()
    }
    function show(id) {
        productId = id
        if (!product) return
        shop.openProduct(id)
        gallery.reset()
        scroll.contentY = 0
        open()
    }
    onProductChanged: {
        if (visible && productId && !product) {
            dismiss()
            shop?.message("Товар снят с продажи")
        }
    }
    onClosed: {
        afterSave.stop()
        jump.stop()
        shop?.reviews?.load(0)
        productId = 0
    }
    function toReviews() {
        jump.to = Math.min(Math.max(0, scroll.contentHeight - scroll.height), reviews.mapToItem(body, 0, -16).y)
        jump.restart()
    }
    Connections {
        target: detail.shop?.reviews ?? null
        function onSaved() { if (detail.visible) afterSave.restart() }
    }
    Timer {
        id: afterSave
        interval: 130
        onTriggered: if (detail.visible) detail.toReviews()
    }
    contentItem: Item {
        clip: true
        transform: Translate { x: (1 - detail.opacity) * 90 }
        Item {
            id: header
            width: parent.width
            height: 56
            StoreButton {
                objectName: "close-detail"
                anchors.verticalCenter: parent.verticalCenter
                x: 5
                symbol: "back"
                size: 23
                Accessible.name: "Назад"
                onClicked: detail.close()
            }
            ShopText {
                anchors.centerIn: parent
                text: "О товаре"
                font.weight: Font.DemiBold
                font.pixelSize: 17
            }
            StoreButton {
                objectName: "detail-favorite"
                anchors.verticalCenter: parent.verticalCenter
                anchors.right: parent.right
                anchors.rightMargin: 5
                symbol: "heart"
                solid: (detail.shop?.profile?.favorites ?? []).includes(detail.productId)
                size: 22
                Accessible.name: solid ? "Убрать из избранного" : "В избранное"
                onClicked: detail.shop.profile.toggleFavorite(detail.productId)
            }
            Rectangle { width: parent.width; height: 1; color: T.line; anchors.bottom: parent.bottom }
        }
        Flickable {
            id: scroll
            objectName: "detail-scroll"
            width: parent.width
            anchors.top: header.bottom
            anchors.bottom: footer.top
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            contentWidth: width
            contentHeight: body.height + 26
            onMovementStarted: jump.stop()
            ScrollBar.vertical: ScrollBar {}
            NumberAnimation {
                id: jump
                target: scroll
                property: "contentY"
                duration: 310
                easing.type: Easing.OutCubic
            }
            Column {
                id: body
                width: parent.width
                spacing: detail.height < 625 ? 14 : 22
                ProductGallery {
                    id: gallery
                    width: parent.width
                    shop: detail.shop
                    product: detail.item
                    availableHeight: detail.height
                }
                Column {
                    x: detail.gutter
                    width: parent.width - x * 2
                    spacing: 12
                    ShopText {
                        width: parent.width
                        text: [detail.item.brand, detail.item.category].filter(Boolean).join("     /     ").toUpperCase()
                        wrapMode: Text.Wrap
                        color: T.muted
                        font.letterSpacing: 1.3
                        font.weight: Font.Medium
                        font.pixelSize: 12
                    }
                    ShopText {
                        objectName: "detail-title"
                        width: parent.width
                        text: detail.item.name
                        font.weight: Font.DemiBold
                        font.pixelSize: detail.width < 375 ? 23 : 26
                        font.letterSpacing: -0.55
                        wrapMode: Text.Wrap
                        elide: Text.ElideNone
                    }
                    Item {
                        width: parent.width
                        height: 29
                        Row {
                            spacing: 6
                            anchors.verticalCenter: parent.verticalCenter
                            Glyph {
                                name: "check"
                                visible: !!detail.item.stock
                                width: 17
                                height: width
                                anchors.verticalCenter: parent.verticalCenter
                            }
                            ShopText {
                                objectName: "detail-stock"
                                text: detail.item.stock ? "В наличии " + detail.item.stock + " шт." : "Распродано"
                                font.pixelSize: 14
                                font.weight: Font.Medium
                            }
                        }
                        StoreButton {
                            objectName: "see-reviews"
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            Accessible.name: "К отзывам"
                            width: summary.implicitWidth + 4
                            height: 42
                            onClicked: detail.toReviews()
                            contentItem: Row {
                                id: summary
                                spacing: 5
                                Glyph {
                                    name: "star"
                                    solid: !!reviews.score
                                    width: 16
                                    height: width
                                    anchors.verticalCenter: parent.verticalCenter
                                }
                                ShopText {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: reviews.score ? reviews.score + " (" + reviews.rows.length + ")"
                                        : detail.shop?.reviews?.error ? "Отзывы" : "Нет отзывов"
                                    font.pixelSize: 14
                                }
                                Glyph {
                                    anchors.verticalCenter: parent.verticalCenter
                                    name: "next"; width: 14; height: width
                                }
                            }
                        }
                    }
                    Rectangle { width: parent.width; height: 1; color: T.line }
                    ShopText {
                        visible: !!detail.item.description
                        topPadding: 6
                        text: "Описание"
                        font.weight: Font.DemiBold
                        font.pixelSize: 18
                    }
                    ShopText {
                        visible: !!detail.item.description
                        width: parent.width
                        text: detail.item.description ?? ""
                        wrapMode: Text.Wrap
                        elide: Text.ElideNone
                        font.pixelSize: 15
                        lineHeight: 1.25
                    }
                }
                Column {
                    x: detail.gutter
                    width: parent.width - 2 * x
                    spacing: 12
                    ShopText {
                        text: "Характеристики"
                        font.pixelSize: 18
                        font.weight: Font.DemiBold
                    }
                    Repeater {
                        model: (detail.item.facts ?? []).concat([["Артикул", detail.item.sku]])
                        RowLayout {
                            id: row
                            required property var modelData
                            width: parent.width
                            spacing: 12
                            ShopText {
                                text: row.modelData[0]
                                Layout.preferredWidth: row.width * 0.41
                                Layout.alignment: Qt.AlignTop
                                font.pixelSize: 14
                                color: T.muted
                                wrapMode: Text.Wrap
                                elide: Text.ElideNone
                            }
                            ShopText {
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignTop
                                text: row.modelData[1]
                                font.pixelSize: 14
                                wrapMode: Text.Wrap
                                elide: Text.ElideNone
                                horizontalAlignment: Text.AlignRight
                            }
                        }
                    }
                }
                Rectangle { width: parent.width; height: 8; color: T.surface }
                ReviewList {
                    id: reviews
                    productId: detail.productId
                    reviews: detail.shop?.reviews
                    x: detail.gutter
                    width: parent.width - x * 2
                }
            }
        }
        Item {
            id: footer
            anchors.bottom: parent.bottom
            width: parent.width
            height: 84
            Rectangle { width: parent.width; height: 1; color: T.line }
            RowLayout {
                anchors.verticalCenter: parent.verticalCenter
                x: detail.gutter
                width: parent.width - x * 2
                spacing: 12
                Column {
                    visible: detail.item.qty === 0
                    Layout.preferredWidth: Math.max(105, implicitWidth)
                    spacing: 2
                    Row {
                        visible: !!detail.item.oldPrice
                        spacing: 7
                        ShopText {
                            text: detail.item.oldPrice
                            font.pixelSize: 13
                            font.strikeout: true
                            color: T.muted
                        }
                        ShopText { text: "−20%"; font.pixelSize: 13; font.weight: Font.DemiBold }
                    }
                    ShopText {
                        objectName: "detail-price"
                        text: detail.item.price
                        font.weight: Font.DemiBold
                        font.pixelSize: 23
                    }
                }
                QuantityControl {
                    prefix: "detail-"
                    primary: true
                    shop: detail.shop
                    product: detail.item
                    Layout.preferredHeight: 52
                    Layout.fillWidth: true
                }
                StoreButton {
                    objectName: "detail-cart"
                    visible: detail.item.qty > 0
                    text: "К корзине"
                    Layout.preferredHeight: 52
                    Layout.preferredWidth: parent.width * 0.48
                    fill: T.ink
                    tint: T.paper
                    onClicked: {
                        detail.close()
                        detail.showCart()
                    }
                }
            }
        }
    }
}
