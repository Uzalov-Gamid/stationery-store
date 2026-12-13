import QtQuick
import QtQuick.Controls
import "Theme.js" as T

ApplicationWindow {
    id: win
    required property QtObject shop
    readonly property bool staffOnly: shop?.role === "staff"
    readonly property bool phone: Qt.platform.os === "android" || Qt.platform.os === "ios"
    property int page: staffOnly ? 3 : 0
    property int previousPage: 0
    property alias category: catalog.category
    width: 390
    height: 844
    minimumWidth: phone ? 0 : 340
    maximumWidth: phone ? 16777215 : 430
    minimumHeight: phone ? 0 : 520
    maximumHeight: phone ? 16777215 : 932
    visible: true
    title: staffOnly ? "Лист · Сотрудник" : "Лист · Покупатель"
    color: T.paper
    Component.onCompleted: shop.visit(page)
    onClosing: shop?.stop()

    function navigate(next) {
        if (staffOnly || ![0, 1, 2, 4, 5].includes(next))
            return
        if (next === 5 && page !== 5) previousPage = page
        if (next !== page) {
            scroll.forceActiveFocus()
            page = next
            shop.visit(next)
            timer.stop()
        }
        scroll.contentY = 0
    }

    function notify(message) {
        tip.text = message
        timer.restart()
    }
    Connections {
        target: win.shop
        function onPurchased() { win.navigate(2) }
        function onMessage(message) { win.notify(message) }
    }
    Shortcut {
        sequences: [StandardKey.Back, "Escape"]
        enabled: !win.staffOnly && win.page !== 0
        onActivated: win.navigate(win.page === 5 ? win.previousPage : 0)
    }

    Item {
        id: screen
        objectName: "mobile-viewport"
        width: Math.min(430, parent.width)
        height: parent.height
        anchors.horizontalCenter: parent.horizontalCenter
        readonly property real gutter: width < 360 ? 14 : 18
        Item {
            id: top
            width: parent.width
            height: 60
            Row {
                visible: win.page === 0
                x: screen.gutter
                anchors.verticalCenter: parent.verticalCenter
                spacing: 10
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 3
                    Repeater {
                        model: 3
                        Rectangle {
                            width: 5
                            height: 22
                            color: T.ink
                            transform: Shear { xFactor: -0.22; origin.y: 11 }
                        }
                    }
                }
                ShopText {
                    text: "ЛИСТ"
                    font.pixelSize: 27
                    font.weight: Font.Black
                    font.letterSpacing: -1
                }
            }
            StoreButton {
                objectName: "toggle-search"
                visible: win.page === 0
                anchors.right: parent.right
                anchors.rightMargin: screen.gutter + 34
                anchors.verticalCenter: parent.verticalCenter
                Accessible.name: "Поиск"
                symbol: catalog.searchOpen ? "close" : "search"
                size: 22
                onClicked: {
                    scroll.contentY = 0
                    catalog.toggleSearch()
                }
            }
            ShopText {
                visible: win.page !== 0
                x: screen.gutter + (win.page === 5 ? 41 : 0)
                anchors.verticalCenter: parent.verticalCenter
                text: ["", "Корзина", "Заказы", "Сборка", "Избранное", "Профиль"][win.page]
                font.pixelSize: 26
                font.weight: Font.DemiBold
                font.letterSpacing: -0.5
            }
            StoreButton {
                objectName: "profile"
                visible: !win.staffOnly && win.page !== 5
                anchors.right: parent.right
                anchors.rightMargin: screen.gutter - 10
                anchors.verticalCenter: parent.verticalCenter
                Accessible.name: "Профиль"
                readonly property string username: win.shop?.profile?.displayName ?? ""
                symbol: username ? "" : "user"
                text: Array.from(username).slice(0, 1).join("").toUpperCase()
                tint: T.ink
                fill: username ? T.soft : "transparent"
                inset: 5
                corner: 2
                width: 48
                size: username ? 17 : 23
                onClicked: win.navigate(5)
            }
            StoreButton {
                objectName: "back-profile"
                visible: win.page === 5
                x: screen.gutter - 12
                anchors.verticalCenter: parent.verticalCenter
                Accessible.name: "Назад"
                symbol: "back"
                size: 23
                onClicked: win.navigate(win.previousPage)
            }
            ShopText {
                visible: win.staffOnly
                anchors.right: parent.right
                anchors.rightMargin: screen.gutter
                anchors.verticalCenter: parent.verticalCenter
                text: "В работе  ·  " + (win.shop?.orders ?? []).filter(o => !o.packed).length
                color: T.ink
                font.weight: Font.Medium
            }
        }
        Flickable {
            id: scroll
            objectName: "scroll"
            anchors.top: top.bottom
            anchors.bottom: purchaseBar.top
            width: parent.width
            clip: true
            contentWidth: width
            contentHeight: body.height + 26
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            Column {
                id: body
                width: parent.width - screen.gutter * 2
                x: screen.gutter
                Catalog {
                    id: catalog
                    visible: win.page === 0 || win.page === 4
                    savedOnly: win.page === 4
                    width: parent.width
                    shop: win.shop
                    profile: win.shop?.profile
                    onShowCart: win.navigate(1)
                    onResetScroll: scroll.contentY = 0
                    onBrowse: win.navigate(0)
                }
                Cart {
                    visible: win.page === 1
                    width: parent.width
                    shop: win.shop
                    onBrowse: win.navigate(0)
                }
                Orders {
                    visible: win.page === 2 || win.page === 3
                    width: parent.width
                    shop: win.shop
                    staffOnly: win.staffOnly
                    onBrowse: win.navigate(0)
                }
                Profile {
                    visible: win.page === 5
                    width: parent.width
                    profile: win.shop?.profile
                    onNavigate: page => win.navigate(page)
                    onSaved: win.notify("Имя сохранено")
                }
            }
        }
        Rectangle {
            id: purchaseBar
            anchors.bottom: bottom.top
            width: parent.width
            visible: win.page === 1 && (win.shop?.count ?? 0) > 0
            height: visible ? 92 : 0
            color: T.paper
            Rectangle { width: parent.width; height: 1; color: T.line }
            Column {
                x: screen.gutter
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                ShopText { text: "Итого"; font.pixelSize: 13; color: T.muted }
                ShopText { text: win.shop?.total ?? ""; font.pixelSize: 21; font.weight: Font.DemiBold }
            }
            StoreButton {
                objectName: "checkout"
                anchors.right: parent.right
                anchors.rightMargin: screen.gutter
                anchors.verticalCenter: parent.verticalCenter
                width: Math.round(parent.width * 0.53)
                height: 52
                text: win.shop?.busy ? "Оформляем…" : "Оформить заказ"
                fill: T.ink
                tint: T.paper
                enabled: !win.shop?.busy
                onClicked: win.shop.checkout()
            }
        }
        BottomBar {
            id: bottom
            visible: !win.staffOnly
            height: visible ? 70 : 0
            anchors.bottom: parent.bottom
            width: parent.width
            currentPage: win.page
            count: win.shop?.count ?? 0
            onNavigate: page => win.navigate(page)
        }
        Rectangle {
            visible: timer.running
            color: T.ink
            radius: 2
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: purchaseBar.top
            anchors.bottomMargin: 12
            width: Math.min(parent.width - 36, tip.implicitWidth + 32)
            height: tip.height + 24
            ShopText {
                id: tip
                anchors.centerIn: parent
                width: parent.width - 32
                color: T.paper
                wrapMode: Text.Wrap
                horizontalAlignment: Text.AlignHCenter
            }
            Timer { id: timer; interval: 2400 }
        }
    }
}
