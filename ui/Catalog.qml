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
    property bool searchOpen: false
    property bool listMode: false
    property int sortMode: 0
    signal showCart()
    signal browse()
    signal resetScroll()
    readonly property var categories: ["Все", "Бумага", "Письмо", "Офис", "Хранение"]
    readonly property var sorts: ["По умолчанию", "Сначала дешевле", "Сначала дороже", "По названию"]
    readonly property var products: shop?.inventory ?? []
    readonly property var favorites: profile?.favorites ?? []
    readonly property string query: normalize(search.text)
    readonly property var results: {
        const rows = products.filter(p => {
            if (savedOnly) return favorites.includes(p.id)
            if (category && categories[category] !== p.category) return false
            return !query || normalize([p.name, p.sku, p.brand, p.category, p.description].join(" ")).includes(query)
        })
        if (sortMode === 1) rows.sort((a,b) => a.price_kopecks - b.price_kopecks)
        if (sortMode === 2) rows.sort((a,b) => b.price_kopecks - a.price_kopecks)
        if (sortMode === 3) rows.sort((a,b) => a.name.toLowerCase().localeCompare(b.name.toLowerCase()))
        return rows
    }

    function normalize(value) {
        return value.toLowerCase().replace(/ё/g, "е").replace(/[\s\-·–—]/g, "")
    }
    function amount(n) {
        const ending = n % 100
        return n + " " + (ending >= 11 && ending <= 14 ? "товаров"
            : n % 10 === 1 ? "товар" : [2,3,4].includes(n % 10) ? "товара" : "товаров")
    }
    function toggleSearch() {
        searchOpen = !searchOpen
        if (searchOpen) search.forceActiveFocus()
        else {
            search.clear()
            search.focus = false
        }
    }
    function reset() {
        search.clear()
        category = 0
        if (savedOnly) browse()
    }
    function withQuantity(product) {
        return Object.assign({}, product, {qty: shop?.quantities[product.id] ?? 0})
    }

    component Favorite: StoreButton {
        required property int productId
        readonly property bool selected: catalog.favorites.includes(productId)
        symbol: "heart"
        solid: selected
        Accessible.name: selected ? "Убрать из избранного" : "В избранное"
        Accessible.checked: selected
        size: 19
        onClicked: catalog.profile.toggleFavorite(productId)
    }

    TextField {
        id: search
        objectName: "search"
        visible: catalog.searchOpen && !catalog.savedOnly
        width: parent.width
        height: 46
        placeholderText: "Название, бренд или артикул"
        placeholderTextColor: T.muted
        color: T.ink
        font.pixelSize: 15
        leftPadding: 14
        rightPadding: 45
        selectByMouse: true
        onAccepted: focus = false
        onTextChanged: catalog.resetScroll()
        background: Rectangle { radius: 2; color: T.surface }
        StoreButton {
            objectName: "clear-search"
            anchors.right: parent.right
            visible: search.text.length > 0
            symbol: "close"
            Accessible.name: "Очистить"
            size: 16
            onClicked: search.clear()
        }
    }

    Item {
        visible: !catalog.savedOnly
        width: parent.width
        height: 45
        Rectangle { width: parent.width; height: 1; y: parent.height - 1; color: T.line }
        RowLayout {
            anchors.fill: parent
            spacing: 0
            Repeater {
                model: catalog.categories
                Button {
                    id: filter
                    required property int index
                    required property string modelData
                    readonly property bool chosen: catalog.category === index
                    objectName: "filter-" + index
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    Layout.minimumWidth: 40
                    padding: 0
                    Accessible.name: modelData
                    Accessible.selected: chosen
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    background: Rectangle {
                        color: "transparent"
                        Rectangle {
                            anchors.bottom: parent.bottom
                            visible: filter.chosen
                            width: parent.width
                            height: 2
                            color: T.ink
                        }
                    }
                    contentItem: ShopText {
                        text: filter.modelData
                        font.pixelSize: catalog.width < 330 ? 13 : 14
                        font.weight: filter.chosen ? Font.DemiBold : Font.Normal
                        color: filter.chosen ? T.ink : T.muted
                        horizontalAlignment: Text.AlignHCenter
                    }
                    onClicked: {
                        search.focus = false
                        catalog.category = index
                        catalog.resetScroll()
                    }
                }
            }
        }
    }
    Item {
        width: parent.width
        height: 50
        ShopText {
            objectName: "result-count"
            anchors.verticalCenter: parent.verticalCenter
            text: catalog.amount(catalog.results.length)
            font.pixelSize: 13
            color: T.muted
        }
        StoreButton {
            id: sort
            objectName: "sort"
            anchors.right: view.left
            height: parent.height
            width: sortText.implicitWidth + 32
            Accessible.name: "Сортировка"
            contentItem: Item {
                Glyph {
                    anchors.verticalCenter: parent.verticalCenter
                    name: "sort"
                    width: 18
                    height: width
                }
                ShopText {
                    id: sortText
                    x: 24
                    anchors.verticalCenter: parent.verticalCenter
                    text: catalog.sortMode ? catalog.sorts[catalog.sortMode] : "Сортировка"
                    font.pixelSize: 13
                    font.weight: Font.Medium
                }
            }
            onClicked: sorter.open()
        }
        StoreButton {
            id: view
            objectName: "view-mode"
            anchors.right: parent.right
            anchors.rightMargin: -10
            width: 42
            height: parent.height
            symbol: catalog.listMode ? "grid" : "rows"
            Accessible.name: catalog.listMode ? "Сетка" : "Список"
            size: 20
            onClicked: {
                catalog.listMode = !catalog.listMode
                catalog.resetScroll()
            }
        }
    }
    SortSheet {
        id: sorter
        current: catalog.sortMode
        options: catalog.sorts
        onSelected: index => {
            catalog.sortMode = index
            catalog.resetScroll()
        }
    }

    Grid {
        id: grid
        width: parent.width
        columns: catalog.listMode ? 1 : 2
        columnSpacing: 0
        rowSpacing: 0
        Repeater {
            model: catalog.results
            Item {
                id: card
                required property var modelData
                required property int index
                readonly property bool row: catalog.listMode
                readonly property var item: catalog.withQuantity(modelData)
                readonly property int inset: card.row ? 0 : 11
                readonly property real textLeft: row ? photo.width + 12 : inset
                readonly property real textTop: row ? 16 : photo.height + 5
                width: grid.width / grid.columns
                height: row ? 148 : photo.height + 107
                Rectangle { width: parent.width; height: 1; color: T.line }
                Rectangle { visible: card.index % grid.columns === 1; height: parent.height; width: 1; color: T.line }
                ProductPhoto {
                    id: photo
                    product: card.item
                    shop: catalog.shop
                    x: card.row ? 0 : 8
                    y: card.row ? 12 : 5
                    width: card.row ? Math.round(card.width * 0.32) : card.width - 16
                    height: card.row ? 120 : Math.round(card.width * 0.90)
                    opacity: card.item.stock ? 1 : 0.55
                }
                ShopText {
                    x: card.textLeft
                    y: card.textTop
                    text: card.item.brand.toUpperCase()
                    color: T.muted
                    font.pixelSize: 11
                    font.letterSpacing: 1.15
                    font.weight: Font.Medium
                }
                ShopText {
                    x: card.textLeft
                    y: card.textTop + 18
                    width: card.width - x - (card.row ? 27 : card.inset)
                    text: card.item.name
                    font.pixelSize: card.row ? 16 : catalog.width < 330 ? 13 : 14
                    font.weight: Font.Medium
                    maximumLineCount: 2
                    wrapMode: Text.Wrap
                }
                ShopText {
                    visible: card.row
                    x: card.textLeft
                    y: card.textTop + 61
                    text: card.item.stock ? "В наличии " + card.item.stock + " шт." : "Распродано"
                    color: T.muted
                    font.pixelSize: 12
                }
                Button {
                    objectName: "details-" + card.item.id
                    anchors.fill: parent
                    Accessible.name: card.item.name + " · " + card.item.price
                    background: Rectangle {
                        color: parent.down ? T.soft : "transparent"
                        opacity: 0.35
                        border.color: T.ink
                        border.width: parent.visualFocus ? 2 : 0
                    }
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    onClicked: {
                        search.focus = false
                        detail.productId = card.item.id
                        detail.open()
                    }
                }
                Favorite {
                    objectName: "favorite-" + productId
                    productId: card.item.id
                    anchors.right: parent.right
                    anchors.rightMargin: card.row ? -9 : -2
                }
                ShopText {
                    x: card.textLeft
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 3
                    height: 48
                    text: card.item.price
                    visible: !card.item.qty || card.row
                    font.pixelSize: 16
                    font.weight: Font.DemiBold
                }
                ShopText {
                    visible: !card.row && !card.item.stock && !card.item.qty
                    anchors.right: parent.right
                    anchors.rightMargin: 7
                    anchors.bottom: parent.bottom
                    height: 52
                    text: "Нет в наличии"
                    color: T.muted
                    font.pixelSize: 11
                }
                QuantityControl {
                    visible: product.stock > 0 || product.qty > 0
                    anchors.right: parent.right
                    anchors.rightMargin: card.row ? 0 : product.qty ? 5 : 2
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 3
                    includePrice: !card.row
                    width: !product.qty ? 48 : card.row ? 108 : card.width - 10
                    shop: catalog.shop
                    product: card.item
                }
            }
        }
    }
    Rectangle { width: parent.width; height: 1; visible: grid.height > 0; color: T.line }
    Column {
        visible: !catalog.results.length
        width: parent.width
        spacing: 15
        topPadding: 42
        ShopText {
            width: parent.width
            text: catalog.savedOnly ? "В избранном пока пусто" : "Ничего не найдено"
            font.pixelSize: 18
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
        }
        StoreButton {
            objectName: "reset-filters"
            anchors.horizontalCenter: parent.horizontalCenter
            text: catalog.savedOnly ? "В каталог" : "Сбросить фильтры"
            fill: T.ink
            tint: T.paper
            onClicked: catalog.reset()
        }
    }

    Popup {
        id: detail
        objectName: "product-detail"
        property int productId: 0
        readonly property var product: catalog.products.find(p => p.id === productId)
        readonly property var item: product ? catalog.withQuantity(product) :
            ({ id: 0, name: "", sku: "", brand: "", qty: 0, stock: 0, price: "", category: "" })
        parent: Overlay.overlay
        x: ((parent?.width ?? width) - width) / 2
        y: (parent?.height ?? height) - height
        modal: true
        focus: true
        padding: 18
        bottomPadding: 20 + SafeArea.margins.bottom
        width: Math.min(430, parent?.width ?? 390)
        height: Math.min(parent?.height ?? 740, details.implicitHeight + topPadding + bottomPadding)
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: T.ink; opacity: 0.42 }
        background: Rectangle { color: T.paper }
        contentItem: Column {
            id: details
            spacing: 12
            Item {
                width: parent.width
                height: Math.min(300, (detail.parent?.height ?? 640) * 0.39)
                ProductPhoto {
                    anchors.fill: parent
                    product: detail.item
                    shop: catalog.shop
                }
                Favorite {
                    objectName: "detail-favorite"
                    productId: detail.item.id
                    anchors.right: parent.right
                }
                StoreButton {
                    objectName: "close-detail"
                    symbol: "close"
                    size: 22
                    Accessible.name: "Закрыть карточку"
                    onClicked: detail.close()
                }
            }
            Rectangle { width: parent.width; height: 1; color: T.line }
            ShopText {
                width: parent.width
                text: detail.item.brand.toUpperCase() + "     /     " + detail.item.sku
                color: T.muted
                font.pixelSize: 12
                font.letterSpacing: 0.6
            }
            ShopText {
                width: parent.width
                text: detail.item.name
                font.pixelSize: 22
                font.weight: Font.DemiBold
                wrapMode: Text.Wrap
            }
            ShopText {
                width: parent.width
                text: detail.item.description ?? ""
                color: T.muted
                font.pixelSize: 14
                lineHeight: 1.15
                wrapMode: Text.Wrap
            }
            RowLayout {
                width: parent.width
                ShopText {
                    Layout.fillWidth: true
                    text: detail.item.price
                    font.weight: Font.DemiBold
                    font.pixelSize: 22
                }
                ShopText {
                    text: detail.item.stock ? "В наличии " + detail.item.stock + " шт." : "Распродано"
                    font.pixelSize: 14
                }
            }
            RowLayout {
                width: parent.width
                spacing: 10
                QuantityControl {
                    prefix: "detail-"
                    primary: true
                    shop: catalog.shop
                    product: detail.item
                    Layout.fillWidth: true
                }
                StoreButton {
                    objectName: "detail-cart"
                    visible: detail.item.qty > 0
                    text: "К корзине"
                    fill: T.ink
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
