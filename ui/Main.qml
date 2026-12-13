import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    required property QtObject shop
    width: 1060
    height: 800
    minimumWidth: 340
    minimumHeight: 520
    visible: true
    title: "Лист — магазин канцтоваров"
    color: "#f6f7fa"

    readonly property color ink: "#182337"
    readonly property color muted: "#57657a"
    readonly property color blue: "#224edb"
    readonly property bool compact: width < 720
    readonly property int marginX: compact ? 16 : 40
    readonly property var papers: ["#e8efff", "#e4f1f4", "#fff0d6", "#f7e7ed", "#ebe9f8", "#e4f3ea"]
    readonly property var categories: [1, 2, 2, 1, 3, 3]
    readonly property var captions: ["В клетку  ·  A5", "Шариковая  ·  0,5 мм", "Графитовый  ·  HB",
                                     "Самоклеящиеся  ·  76 мм", "Металл  ·  12 шт.", "Для графита  ·  1 шт."]
    property int page: 0
    property int category: 0
    property var orders: []

    function navigate(next) {
        page = next
        shop.refresh()
        scroll.contentY = 0
    }
    Connections {
        target: win.shop
        function onChanged() {
            if (win.page >= 2)
                win.orders = win.shop.history(win.page === 3)
        }
        function onMessage(message) {
            tip.text = message
            timeout.restart()
        }
    }

    component LabelText: Text {
        color: win.ink
        font.pixelSize: 15
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    component Action: Button {
        id: action
        property color fill: "transparent"
        property color tint: win.ink
        property int size: 14
        implicitHeight: 40
        implicitWidth: Math.max(40, contentItem.implicitWidth + 30)
        opacity: enabled ? 1 : 0.48
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        background: Rectangle {
            radius: 11
            color: action.down ? Qt.darker(action.fill, 1.13) : action.fill
            border.width: action.visualFocus ? 2 : 0
            border.color: "#7ba2ff"
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                color: "#152852"
                opacity: action.hovered ? 0.065 : 0
            }
        }
        contentItem: LabelText {
            text: action.text
            color: action.tint
            font.pixelSize: action.size
            font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
        }
    }
    component Stepper: Rectangle {
        id: stepper
        required property var product
        color: "#edf2ff"
        radius: 10
        implicitHeight: 36
        implicitWidth: 104
        RowLayout {
            anchors.fill: parent
            spacing: 0
            Action {
                objectName: "decrease-" + stepper.product.id
                text: "−"
                Accessible.name: "Убрать одну штуку · " + stepper.product.name
                size: 20
                tint: win.blue
                implicitWidth: 34
                implicitHeight: 36
                onClicked: win.shop.change(stepper.product.id, -1)
            }
            LabelText {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                text: stepper.product.qty
                color: win.blue
                font.bold: true
            }
            Action {
                objectName: "increase-" + stepper.product.id
                text: "+"
                Accessible.name: "Добавить ещё · " + stepper.product.name
                size: 20
                tint: win.blue
                implicitWidth: 34
                implicitHeight: 36
                enabled: stepper.product.qty < stepper.product.stock
                onClicked: win.shop.change(stepper.product.id, 1)
            }
        }
    }

    header: Rectangle {
        color: "white"
        height: win.compact ? 112 : 76
        Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#e5e9ef" }
        Row {
            x: win.marginX
            y: win.compact ? 15 : 21
            spacing: 10
            Rectangle {
                y: 1
                width: 32
                height: 32
                radius: 9
                color: win.blue
                Rectangle {
                    anchors.centerIn: parent
                    width: 16
                    height: 20
                    radius: 3
                    rotation: 12
                    color: "white"
                    Repeater {
                        model: 3
                        Rectangle {
                            required property int index
                            x: 3
                            y: 5 + index * 4
                            width: index === 2 ? 6 : 10
                            height: 1.6
                            color: win.blue
                        }
                    }
                }
            }
            LabelText { text: "Лист"; font.pixelSize: 26; font.bold: true; height: 34 }
        }
        Row {
            x: win.compact ? (parent.width - width) / 2 : win.marginX + 152
            y: win.compact ? 62 : 18
            spacing: 3
            Repeater {
                model: ["Каталог", "Мои заказы", "Сборка"]
                Action {
                    required property int index
                    required property string modelData
                    property int destination: [0, 2, 3][index]
                    objectName: "page-" + destination
                    text: modelData
                    fill: win.page === destination ? "#edf2ff" : "transparent"
                    tint: win.page === destination ? win.blue : win.muted
                    onClicked: win.navigate(destination)
                }
            }
        }
        Action {
            objectName: "cart"
            anchors.right: parent.right
            anchors.rightMargin: win.marginX
            y: win.compact ? 12 : 18
            fill: win.blue
            tint: "white"
            text: "Корзина   ·   " + (win.shop?.count ?? 0)
            onClicked: win.navigate(1)
        }
    }

    Flickable {
        id: scroll
        anchors.fill: parent
        clip: true
        contentWidth: width
        contentHeight: body.height + 52
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Column {
            id: body
            width: parent.width - win.marginX * 2
            x: win.marginX
            y: win.compact ? 16 : 27
            spacing: win.compact ? 15 : 23
            Item {
                width: parent.width
                height: heading.height + (win.compact && filters.visible ? 52 : 0)
                LabelText {
                    id: heading
                    text: ["Каталог", "Корзина", "Мои заказы", "Сборка заказов"][win.page]
                    font.pixelSize: win.compact ? 26 : 33
                    font.weight: Font.Bold
                    height: 42
                }
                Row {
                    id: filters
                    visible: win.page === 0
                    x: win.compact ? 0 : parent.width - width
                    y: win.compact ? 52 : 3
                    spacing: 5
                    Repeater {
                        model: ["Все", "Бумага", "Письмо", "Аксессуары"]
                        Action {
                            required property int index
                            required property string modelData
                            objectName: "filter-" + index
                            text: modelData
                            implicitWidth: contentItem.implicitWidth + (win.compact ? 16 : 26)
                            implicitHeight: 36
                            fill: win.category === index ? win.ink : "white"
                            tint: win.category === index ? "white" : win.muted
                            size: win.compact ? 12 : 14
                            onClicked: win.category = index
                        }
                    }
                }
            }

            Grid {
                id: grid
                visible: win.page === 0
                width: parent.width
                columns: width < 485 ? 1 : width < 790 ? 2 : 3
                spacing: 18
                Repeater {
                    model: win.shop?.products ?? []
                    Rectangle {
                        id: card
                        required property var modelData
                        readonly property int variant: (modelData.id - 1) % 6
                        visible: !win.category || win.categories[variant] === win.category
                        color: "white"
                        radius: 19
                        border.color: "#e6e9f0"
                        width: (grid.width - grid.spacing * (grid.columns - 1)) / grid.columns
                        height: 280
                        Rectangle {
                            id: cover
                            x: 10
                            y: 10
                            width: parent.width - 20
                            height: 148
                            radius: 13
                            color: win.papers[card.variant]
                            Image {
                                anchors.fill: parent
                                anchors.margins: 5
                                source: "../assets/" + (card.variant + 1) + ".svg"
                                fillMode: Image.PreserveAspectFit
                                sourceSize.width: 440
                                sourceSize.height: 280
                            }
                        }
                        LabelText {
                            x: 18; y: 172
                            width: card.width - 36
                            text: card.modelData.name
                            font.pixelSize: 17
                            font.weight: Font.DemiBold
                        }
                        LabelText {
                            x: 18; y: 198
                            width: card.width - 36
                            text: win.captions[card.variant]
                            color: win.muted
                            font.pixelSize: 13
                        }
                        LabelText {
                            x: 18; y: 228; height: 36
                            font.pixelSize: 20
                            font.weight: Font.Bold
                            text: card.modelData.price
                        }
                        Action {
                            objectName: "add-" + card.modelData.id
                            anchors.right: parent.right
                            anchors.rightMargin: 16
                            y: 228
                            implicitHeight: 36
                            implicitWidth: 110
                            visible: !card.modelData.qty
                            enabled: card.modelData.stock > 0
                            text: enabled ? "+  В корзину" : "Нет в наличии"
                            size: 13
                            fill: "#edf2ff"
                            tint: win.blue
                            onClicked: win.shop.change(card.modelData.id, 1)
                        }
                        Stepper {
                            product: card.modelData
                            anchors.right: parent.right
                            anchors.rightMargin: 16
                            y: 228
                            visible: card.modelData.qty > 0
                        }
                    }
                }
            }

            Column {
                visible: win.page === 1 && (win.shop?.count ?? 0) > 0
                width: parent.width
                spacing: 10
                Repeater {
                    model: win.shop?.products ?? []
                    Rectangle {
                        id: line
                        required property var modelData
                        visible: modelData.qty > 0
                        width: parent.width
                        height: win.compact ? 114 : 90
                        color: "white"
                        radius: 16
                        Image {
                            x: 10; y: 15; width: 74; height: 58
                            source: "../assets/" + modelData.id + ".svg"
                            fillMode: Image.PreserveAspectFit
                        }
                        LabelText {
                            x: 94; y: win.compact ? 16 : 20
                            width: line.width - (win.compact ? 102 : 375)
                            text: line.modelData.name
                            font.weight: Font.DemiBold
                        }
                        LabelText {
                            x: 94; y: win.compact ? 42 : 48
                            text: line.modelData.price + " за шт."
                            color: win.muted
                            font.pixelSize: 13
                        }
                        Stepper {
                            x: win.compact ? 18 : parent.width - 260
                            y: win.compact ? 68 : 27
                            product: line.modelData
                        }
                        LabelText {
                            anchors.right: parent.right
                            anchors.rightMargin: 22
                            y: win.compact ? 75 : 34
                            text: line.modelData.subtotal
                            font.weight: Font.Bold
                            font.pixelSize: 18
                        }
                    }
                }
                RowLayout {
                    width: parent.width
                    height: 72
                    LabelText {
                        Layout.fillWidth: true
                        text: "Итого   " + (win.shop?.total ?? "")
                        font.bold: true
                        font.pixelSize: win.compact ? 17 : 23
                    }
                    Action {
                        objectName: "checkout"
                        text: "Оформить заказ"
                        fill: win.blue
                        tint: "white"
                        implicitHeight: 46
                        enabled: (win.shop?.count ?? 0) > 0
                        onClicked: if (win.shop.checkout()) win.navigate(2)
                    }
                }
            }

            Repeater {
                model: win.page >= 2 ? win.orders : []
                Rectangle {
                    id: receipt
                    required property var modelData
                    width: body.width
                    height: receiptText.height + 40
                    color: "white"
                    radius: 16
                    Column {
                        id: receiptText
                        width: parent.width - 40
                        x: 20; y: 20
                        spacing: 12
                        RowLayout {
                            width: parent.width
                            LabelText {
                                Layout.fillWidth: true
                                text: receipt.modelData.title
                                font.bold: true
                                font.pixelSize: 19
                            }
                            LabelText {
                                text: receipt.modelData.packed ? "Собран" : "Новый"
                                color: receipt.modelData.packed ? "#137049" : win.blue
                                font.weight: Font.DemiBold
                            }
                        }
                        LabelText { text: receipt.modelData.placed; color: win.muted; font.pixelSize: 13 }
                        Repeater {
                            model: receipt.modelData.lines
                            LabelText {
                                required property string modelData
                                width: receiptText.width
                                text: modelData
                                wrapMode: Text.Wrap
                            }
                        }
                        Rectangle { width: parent.width; height: 1; color: "#e5e9ef" }
                        RowLayout {
                            width: parent.width
                            LabelText {
                                Layout.fillWidth: true
                                text: receipt.modelData.total
                                font.bold: true
                                font.pixelSize: 19
                            }
                            Action {
                                objectName: "pack-" + receipt.modelData.id
                                visible: win.page === 3 && !receipt.modelData.packed
                                text: "Заказ собран"
                                fill: win.blue
                                tint: "white"
                                onClicked: win.shop.pack(receipt.modelData.id)
                            }
                        }
                    }
                }
            }
            Column {
                width: parent.width
                spacing: 15
                visible: win.page === 1 ? (win.shop?.count ?? 0) === 0 : win.page >= 2 && win.orders.length === 0
                LabelText {
                    text: win.page === 1 ? "Корзина пока пуста" : "Заказов пока нет"
                    color: win.muted
                }
                Action { text: "Перейти в каталог"; fill: win.blue; tint: "white"; onClicked: win.navigate(0) }
            }
        }
    }
    Rectangle {
        visible: timeout.running
        color: win.ink
        radius: 12
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 18
        width: Math.min(win.width - 36, tip.implicitWidth + 40)
        height: tip.height + 24
        LabelText {
            id: tip
            anchors.centerIn: parent
            width: parent.width - 32
            color: "white"
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }
        Timer { id: timeout; interval: 2600 }
    }
}
