import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "Theme.js" as T

Column {
    id: catalog
    required property var shop
    required property var profile
    required property bool savedOnly
    property int category: 0
    signal showCart()
    signal browse()
    spacing: 12

    readonly property var categories: ["Все", "Бумага", "Письмо", "Аксессуары"]
    readonly property var groups: [1, 2, 2, 1, 3, 3]
    readonly property var specs: ["А5, в клетку", "Шариковая, 0,5 мм", "Графитовый, HB",
                                  "Самоклеящиеся, 76 мм", "Металлические, 12 шт.", "Для графита"]
    readonly property var products: shop?.products ?? []
    readonly property var favorites: profile?.favorites ?? []
    readonly property string query: normalize(search.text)
    readonly property var results: products.filter(p => {
        if (savedOnly)
            return favorites.includes(p.id)
        const group = groups[p.id - 1]
        return (!category || category === group) &&
            normalize([p.name, p.sku, categories[group], specs[p.id - 1]].join(" ")).includes(query)
    })

    function normalize(value) {
        return value.toLowerCase().replace(/ё/g, "е").replace(/[\s\-·–—]/g, "")
    }

    component Photo: Rectangle {
        required property int productId
        radius: 10
        color: T.surface
        Image {
            anchors.fill: parent
            anchors.margins: 5
            source: "../assets/paper/" + parent.productId + ".svg"
            sourceSize: Qt.size(800, 704)
            fillMode: Image.PreserveAspectFit
        }
    }

    component Favorite: StoreButton {
        required property int productId
        property bool selected: catalog.favorites.includes(productId)
        symbol: "heart"
        solid: selected
        tint: selected ? T.pine : T.ink
        Accessible.name: selected ? "Убрать из избранного" : "В избранное"
        Accessible.checked: selected
        size: 19
        onClicked: catalog.profile.toggleFavorite(productId)
    }

    Column {
        visible: !catalog.savedOnly
        width: parent.width
        spacing: 6
        TextField {
            id: search
            objectName: "search"
            width: parent.width
            height: 46
            placeholderText: "Название или артикул"
            placeholderTextColor: T.muted
            color: T.ink
            font.pixelSize: 15
            leftPadding: 44
            rightPadding: 44
            selectByMouse: true
            onAccepted: focus = false
            background: Rectangle {
                radius: 10
                color: T.surface
                border.width: search.activeFocus ? 1 : 0
                border.color: T.pine
            }
            Glyph {
                anchors.verticalCenter: parent.verticalCenter
                x: 14
                name: "search"
                tint: T.muted
                width: 20
                height: 20
            }
            StoreButton {
                objectName: "clear-search"
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                visible: search.text.length > 0
                symbol: "close"
                Accessible.name: "Очистить поиск"
                size: 17
                onClicked: search.clear()
            }
        }
        Item {
            width: parent.width
            height: 46
            Rectangle { width: parent.width; height: 1; y: parent.height - 1; color: T.line }
            RowLayout {
                anchors.fill: parent
                spacing: 0
                Repeater {
                    model: catalog.categories
                    Button {
                        required property int index
                        required property string modelData
                        readonly property bool selected: catalog.category === index
                        objectName: "filter-" + index
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        Layout.minimumWidth: 42
                        padding: 0
                        Accessible.name: modelData
                        Accessible.selected: selected
                        HoverHandler { cursorShape: Qt.PointingHandCursor }
                        background: Rectangle {
                            color: "transparent"
                            Rectangle {
                                visible: parent.parent.selected
                                anchors.bottom: parent.bottom
                                width: parent.width
                                height: 2
                                color: T.pine
                            }
                        }
                        contentItem: ShopText {
                            text: parent.modelData
                            font.pixelSize: catalog.width < 330 ? 13 : 14
                            font.weight: parent.selected ? Font.DemiBold : Font.Normal
                            color: parent.selected ? T.pine : T.muted
                            horizontalAlignment: Text.AlignHCenter
                        }
                        onClicked: {
                            search.focus = false
                            catalog.category = index
                        }
                    }
                }
            }
        }
    }

    Grid {
        width: parent.width
        columns: 2
        columnSpacing: 12
        rowSpacing: 14
        Repeater {
            model: catalog.results
            Item {
                id: card
                required property var modelData
                width: Math.floor((catalog.width - 12) / 2)
                height: photo.height + 70
                Photo {
                    id: photo
                    width: parent.width
                    height: Math.round(width * 0.96)
                    productId: card.modelData.id
                    opacity: card.modelData.stock > 0 ? 1 : 0.6
                }
                ShopText {
                    y: photo.height + 10
                    width: parent.width
                    text: card.modelData.name
                    font.pixelSize: card.width < 160 ? 13 : 14
                    font.weight: Font.Medium
                }
                Button {
                    anchors.fill: parent
                    objectName: "details-" + card.modelData.id
                    Accessible.name: card.modelData.name + " · " + card.modelData.price
                    background: Rectangle {
                        radius: 10
                        color: parent.down ? T.soft : "transparent"
                        opacity: 0.35
                        border.color: T.pine
                        border.width: parent.visualFocus ? 2 : 0
                    }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    onClicked: {
                        detail.productId = card.modelData.id
                        detail.open()
                    }
                }
                Favorite {
                    objectName: "favorite-" + productId
                    productId: card.modelData.id
                    anchors.right: parent.right
                }
                ShopText {
                    anchors.bottom: parent.bottom
                    height: 44
                    text: card.modelData.price
                    color: T.pine
                    font.pixelSize: card.modelData.qty && card.width < 170 ? 15 : 17
                    font.weight: Font.DemiBold
                }
                ShopText {
                    visible: !card.modelData.stock && !card.modelData.qty
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    height: 44
                    text: "Распродано"
                    color: T.muted
                    font.pixelSize: 13
                }
                QuantityControl {
                    visible: product.stock > 0 || product.qty > 0
                    anchors.right: parent.right
                    anchors.rightMargin: card.modelData.qty ? 0 : -6
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -2
                    width: product.qty ? Math.min(115, card.width - 43) : 48
                    shop: catalog.shop
                    product: card.modelData
                }
            }
        }
    }

    Column {
        width: parent.width
        spacing: 15
        visible: !catalog.results.length
        topPadding: 54
        Glyph {
            anchors.horizontalCenter: parent.horizontalCenter
            name: catalog.savedOnly ? "heart" : "search"
            tint: T.pine
            width: 36
            height: 36
        }
        ShopText {
            width: parent.width
            text: catalog.savedOnly ? "Здесь будут избранные товары" : "Ничего не найдено"
            font.pixelSize: 18
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
        }
        StoreButton {
            objectName: "reset-filters"
            anchors.horizontalCenter: parent.horizontalCenter
            text: catalog.savedOnly ? "В каталог" : "Сбросить фильтры"
            fill: T.pine
            tint: T.paper
            onClicked: {
                search.clear()
                catalog.category = 0
                if (catalog.savedOnly) catalog.browse()
            }
        }
    }

    Popup {
        id: detail
        objectName: "product-detail"
        property int productId: 1
        readonly property var item: catalog.products.find(p => p.id === productId)
        parent: Overlay.overlay
        x: (parent.width - width) / 2
        y: parent.height - height
        modal: true
        focus: true
        padding: 20
        bottomPadding: 24 + SafeArea.margins.bottom
        width: Math.min(430, parent.width)
        height: details.implicitHeight + topPadding + bottomPadding
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: T.ink; opacity: 0.36 }
        background: Rectangle {
            topLeftRadius: 20
            topRightRadius: 20
            color: T.paper
        }
        contentItem: Column {
            id: details
            spacing: 14
            Photo {
                width: parent.width
                height: Math.min(270, (detail.parent?.height ?? 600) * 0.39)
                productId: detail.productId
                Favorite {
                    objectName: "detail-favorite"
                    productId: detail.productId
                    anchors.right: parent.right
                }
                StoreButton {
                    objectName: "close-detail"
                    symbol: "close"
                    size: 20
                    Accessible.name: "Закрыть карточку"
                    onClicked: detail.close()
                }
            }
            ShopText {
                width: parent.width
                text: detail.item?.name ?? ""
                font.pixelSize: 23
                font.weight: Font.DemiBold
            }
            ShopText {
                width: parent.width
                text: (catalog.specs[detail.productId - 1] ?? "") + "   ·   " + (detail.item?.sku ?? "")
                color: T.muted
                font.pixelSize: 14
            }
            RowLayout {
                width: parent.width
                ShopText {
                    Layout.fillWidth: true
                    text: detail.item?.price ?? ""
                    font.weight: Font.DemiBold
                    font.pixelSize: 22
                }
                ShopText {
                    text: detail.item?.stock ? "В наличии " + detail.item.stock + " шт." : "Распродано"
                    color: T.pine
                }
            }
            RowLayout {
                width: parent.width
                spacing: 10
                QuantityControl {
                    prefix: "detail-"
                    primary: true
                    shop: catalog.shop
                    product: detail.item ?? { id: 0, stock: 0, qty: 0, name: "" }
                    Layout.fillWidth: true
                }
                StoreButton {
                    objectName: "detail-cart"
                    visible: (detail.item?.qty ?? 0) > 0
                    text: "К корзине"
                    fill: T.pine
                    tint: T.paper
                    onClicked: {
                        detail.close()
                        catalog.showCart()
                    }
                }
            }
        }
    }
}
