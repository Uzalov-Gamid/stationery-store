import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Column {
    id: catalog
    required property QtObject shop
    property int category: 0
    signal showCart()

    readonly property color ink: "#182337"
    readonly property color muted: "#57657a"
    readonly property color blue: "#224edb"
    readonly property bool narrow: width < 545
    readonly property bool singleRow: width >= 850
    readonly property var categories: ["Все", "Бумага", "Письмо", "Аксессуары"]
    readonly property var styles: [
        { group: 1, color: "#e8efff", caption: "В клетку  ·  A5" },
        { group: 2, color: "#e4f1f4", caption: "Шариковая  ·  0,5 мм" },
        { group: 2, color: "#fff0d6", caption: "Графитовый  ·  HB" },
        { group: 1, color: "#f7e7ed", caption: "Самоклеящиеся  ·  76 мм" },
        { group: 3, color: "#ebe9f8", caption: "Металл  ·  12 шт." },
        { group: 3, color: "#e4f3ea", caption: "Для графита  ·  1 шт." }
    ]
    readonly property var products: shop?.products ?? []
    readonly property var results: products.filter(product => {
        const look = styleFor(product)
        if (category && look.group !== category)
            return false
        const title = [product.name, product.sku, categories[look.group], look.caption].join(" ")
        return normalized(title).includes(query)
    })
    readonly property string query: normalized(search.text)
    spacing: narrow ? 12 : 20

    function styleFor(product) {
        return styles[(product.id - 1) % styles.length]
    }

    function normalized(value) {
        return value.toLowerCase().replace(/ё/g, "е").replace(/[\s\-·–—]/g, "")
    }

    function resetFilters() {
        search.clear()
        category = 0
    }

    component Title: Text {
        color: catalog.ink
        textFormat: Text.PlainText
        font.pixelSize: 15
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    component Stock: Title {
        required property int amount
        text: amount ? amount + " в наличии" : "Распродано"
        color: amount ? "#277354" : "#9F435B"
        font.pixelSize: catalog.narrow ? 11 : 12
        font.weight: Font.Medium
    }

    component Cover: Rectangle {
        required property var product
        property int inset: 5
        color: catalog.styleFor(product).color
        radius: catalog.narrow ? 10 : 13
        Image {
            anchors.fill: parent
            anchors.margins: parent.inset
            source: "../assets/" + parent.product.id + ".svg"
            fillMode: Image.PreserveAspectFit
            sourceSize: Qt.size(550, 350)
        }
    }

    Item {
        width: parent.width
        height: filters.y + filters.height
        Title {
            id: heading
            text: "Каталог"
            font.pixelSize: catalog.narrow ? 26 : 33
            font.bold: true
            height: catalog.narrow ? 32 : 44
        }
        Title {
            anchors.right: parent.right
            anchors.verticalCenter: heading.verticalCenter
            visible: catalog.narrow
            color: catalog.muted
            font.pixelSize: 13
            text: "Показано " + catalog.results.length + " из " + catalog.products.length
        }
        TextField {
            id: search
            objectName: "search"
            x: catalog.narrow ? 0 : catalog.singleRow ? 184 : parent.width - width
            y: catalog.narrow ? 42 : 0
            width: catalog.narrow ? parent.width
                                  : catalog.singleRow ? filters.x - x - 24 : parent.width * 0.59
            height: 44
            leftPadding: 42
            rightPadding: clearButton.visible ? 42 : 12
            font.pixelSize: 14
            color: catalog.ink
            placeholderText: "Название или артикул"
            placeholderTextColor: "#69778b"
            Accessible.name: "Поиск товаров по названию или артикулу"
            selectByMouse: true
            Keys.onEscapePressed: clear()
            onAccepted: {
                focus = false
                Qt.inputMethod.hide()
            }
            background: Rectangle {
                radius: 12
                color: "white"
                border.color: search.activeFocus ? catalog.blue : "#dae0eb"
                border.width: search.activeFocus ? 2 : 1
            }
            Image {
                x: 13
                anchors.verticalCenter: parent.verticalCenter
                source: "../assets/search.svg"
                width: 20
                height: 20
                sourceSize: Qt.size(40, 40)
            }
            StoreButton {
                id: clearButton
                objectName: "clear-search"
                anchors.right: parent.right
                width: 42
                height: 44
                visible: search.text.length > 0
                text: "×"
                Accessible.name: "Очистить поиск"
                size: 20
                tint: catalog.muted
                onClicked: search.clear()
            }
        }
        Row {
            id: filters
            x: catalog.singleRow ? parent.width - width : 0
            y: catalog.singleRow ? 0 : search.y + search.height + 10
            spacing: catalog.narrow ? 5 : 6
            Repeater {
                model: catalog.categories
                StoreButton {
                    required property int index
                    required property string modelData
                    property bool selected: catalog.category === index
                    objectName: "filter-" + index
                    text: modelData
                    Accessible.selected: selected
                    implicitWidth: catalog.narrow
                        ? (catalog.width - 15) * [0.16, 0.24, 0.25, 0.35][index]
                        : contentItem.implicitWidth + 26
                    implicitHeight: 44
                    fill: selected ? catalog.ink : "white"
                    tint: selected ? "white" : catalog.muted
                    size: catalog.width < 345 ? 12 : 14
                    onClicked: catalog.category = index
                }
            }
        }
    }

    Grid {
        id: grid
        visible: catalog.results.length > 0
        width: parent.width
        columns: width < 790 ? 2 : 3
        spacing: catalog.narrow ? 10 : 18
        Repeater {
            model: catalog.results
            Rectangle {
                id: card
                required property var modelData
                readonly property bool small: width < 258
                readonly property int inset: small ? 10 : 17
                color: "white"
                radius: small ? 15 : 19
                border.color: preview.hovered ? "#a5bbea" : "#e6e9f0"
                width: (grid.width - grid.spacing * (grid.columns - 1)) / grid.columns
                height: preview.height + (small ? 131 : 137)

                Button {
                    id: preview
                    objectName: "details-" + card.modelData.id
                    Accessible.name: "Открыть товар · " + card.modelData.name
                    x: card.small ? 7 : 10
                    y: x
                    width: parent.width - x * 2
                    height: card.small ? Math.min(140, Math.round(width * 0.69)) : 148
                    HoverHandler { cursorShape: Qt.PointingHandCursor }
                    background: Cover {
                        product: card.modelData
                        border.color: catalog.blue
                        border.width: preview.visualFocus ? 2 : 0
                    }
                    onClicked: {
                        detail.productId = card.modelData.id
                        detail.open()
                    }
                }
                Title {
                    id: nameLabel
                    x: card.inset
                    y: preview.y + preview.height + (card.small ? 6 : 12)
                    width: card.width - 2 * x
                    height: card.small ? 36 : 24
                    text: card.modelData.name
                    font.pixelSize: card.small ? 14 : 17
                    font.weight: Font.DemiBold
                    wrapMode: Text.Wrap
                    maximumLineCount: card.small ? 2 : 1
                }
                Title {
                    visible: !card.small
                    x: card.inset
                    y: nameLabel.y + nameLabel.height + 3
                    width: stockLabel.x - x - 6
                    text: catalog.styleFor(card.modelData).caption
                    color: catalog.muted
                    font.pixelSize: 13
                }
                Stock {
                    id: stockLabel
                    anchors.right: parent.right
                    anchors.rightMargin: card.inset
                    y: nameLabel.y + nameLabel.height + (card.small ? 6 : 3)
                    amount: card.modelData.stock
                }
                Title {
                    x: card.inset
                    y: card.small ? stockLabel.y - 6 : purchase.y
                    height: card.small ? 25 : 44
                    font.pixelSize: card.small ? 17 : 20
                    font.bold: true
                    text: card.modelData.price
                }
                QuantityControl {
                    id: purchase
                    anchors.right: parent.right
                    anchors.rightMargin: card.inset
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: card.small ? 10 : 14
                    width: card.small ? card.width - 2 * card.inset : implicitWidth
                    product: card.modelData
                    shop: catalog.shop
                }
            }
        }
    }

    Column {
        visible: !grid.visible && catalog.visible
        width: parent.width
        spacing: 10
        topPadding: 24
        Title {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Ничего не найдено"
            font.bold: true
            font.pixelSize: 20
        }
        Title {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Измените запрос или выберите другую категорию"
            width: parent.width
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            color: catalog.muted
            font.pixelSize: 14
        }
        StoreButton {
            objectName: "reset-filters"
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Сбросить фильтры"
            fill: catalog.blue
            tint: "white"
            implicitHeight: 44
            onClicked: catalog.resetFilters()
        }
    }

    Popup {
        id: detail
        objectName: "product-detail"
        property int productId: 1
        readonly property var item: catalog.products.find(p => p.id === productId)
        parent: Overlay.overlay
        anchors.centerIn: parent
        modal: true
        focus: true
        padding: 18
        width: Math.min(410, catalog.width)
        height: details.implicitHeight + topPadding + bottomPadding
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: "#71182337" }
        background: Rectangle { radius: 22; color: "white" }
        contentItem: Column {
            id: details
            spacing: 12
            Cover {
                width: parent.width
                height: Math.min(220, width * 0.62)
                inset: 20
                product: detail.item ?? { id: 1 }
                StoreButton {
                    objectName: "close-detail"
                    anchors.right: parent.right
                    anchors.margins: 6
                    y: 6
                    text: "×"
                    Accessible.name: "Закрыть карточку"
                    size: 20
                    fill: "white"
                    width: 42
                    height: 42
                    onClicked: detail.close()
                }
            }
            Title {
                width: parent.width
                text: detail.item?.name ?? ""
                font.pixelSize: 22
                font.bold: true
                wrapMode: Text.Wrap
            }
            Title {
                width: parent.width
                text: detail.item ? catalog.styleFor(detail.item).caption : ""
                color: catalog.muted
            }
            Title {
                width: parent.width
                text: "Артикул  ·  " + (detail.item?.sku ?? "")
                color: catalog.muted
                font.pixelSize: 14
            }
            RowLayout {
                width: parent.width
                Title {
                    Layout.fillWidth: true
                    text: detail.item?.price ?? ""
                    font.bold: true
                    font.pixelSize: 22
                }
                Stock { amount: detail.item?.stock ?? 0; font.pixelSize: 14 }
            }
            RowLayout {
                width: parent.width
                spacing: 8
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
                    fill: catalog.blue
                    tint: "white"
                    implicitHeight: 44
                    onClicked: {
                        detail.close()
                        catalog.showCart()
                    }
                }
            }
        }
    }
}
