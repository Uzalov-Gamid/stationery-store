import QtQuick
import QtQuick.Controls
import "Theme.js" as T

ApplicationWindow {
    id: win
    required property QtObject shop
    readonly property bool staffOnly: shop?.role === "staff"
    readonly property bool phone: Qt.platform.os === "android" || Qt.platform.os === "ios"
    readonly property bool signedIn: staffOnly || !!shop?.session?.authenticated
    property int page: staffOnly ? 3 : 6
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
    Component.onCompleted: if (staffOnly) shop.visit(page)
    Connections {
        target: win.shop?.session ?? null
        function onSignedIn() {
            login.reset()
            profileView.refresh()
            win.shop.visit(6)
            reveal.restart()
        }
        function onSignedOut() {
            timer.stop()
            win.page = 6
            win.previousPage = 6
            scroll.contentY = 0
            catalog.showFeature(null)
            home.reset()
            profileView.refresh()
            login.reset()
        }
    }
    onClosing: shop?.stop()

    function navigate(next) {
        if (staffOnly || !signedIn || ![0, 1, 2, 4, 5, 6, 7].includes(next))
            return
        if (next === 5 && page !== 5 && page !== 7) previousPage = page
        if (next !== page) {
            scroll.forceActiveFocus()
            page = next
            shop.visit(next)
            reveal.restart()
            timer.stop()
        }
        scroll.contentY = 0
    }

    function back() {
        navigate(page === 7 ? 5 : page === 5 ? previousPage : 6)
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
        enabled: win.signedIn && !win.staffOnly && !detail.visible && !history.editing && win.page !== 6
        onActivated: win.back()
    }

    Item {
        id: screen
        visible: win.signedIn
        objectName: "mobile-viewport"
        width: Math.min(430, parent.width)
        height: parent.height
        anchors.horizontalCenter: parent.horizontalCenter
        readonly property real gutter: width < 360 ? 14 : 18
        Item {
            id: top
            width: parent.width
            height: 60
            Wordmark {
                visible: win.page === 0 || win.page === 6
                x: screen.gutter
                anchors.verticalCenter: parent.verticalCenter
            }
            StoreButton {
                objectName: "toggle-search"
                visible: win.page === 0 || win.page === 6
                anchors.right: parent.right
                anchors.rightMargin: screen.gutter + 34
                anchors.verticalCenter: parent.verticalCenter
                Accessible.name: "Поиск"
                symbol: win.page === 0 && catalog.searchOpen ? "close" : "search"
                size: 22
                onClicked: {
                    scroll.contentY = 0
                    if (win.page === 6) {
                        catalog.showFeature(null)
                        win.navigate(0)
                    }
                    catalog.toggleSearch()
                }
            }
            ShopText {
                visible: win.page !== 0 && win.page !== 6
                x: screen.gutter + (win.page === 5 || win.page === 7 ? 41 : 0)
                anchors.verticalCenter: parent.verticalCenter
                text: ["", "Корзина", "Заказы", "Сборка", "Избранное", "Профиль", "", "Мои отзывы"][win.page]
                font.pixelSize: 26
                font.weight: Font.DemiBold
                font.letterSpacing: -0.5
            }
            StoreButton {
                objectName: "profile"
                visible: !win.staffOnly && win.page !== 5 && win.page !== 7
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
                visible: win.page === 5 || win.page === 7
                x: screen.gutter - 12
                anchors.verticalCenter: parent.verticalCenter
                Accessible.name: "Назад"
                symbol: "back"
                size: 23
                onClicked: win.back()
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
                transform: Translate { y: (1 - body.opacity) * 12 }
                NumberAnimation {
                    id: reveal
                    target: body
                    property: "opacity"
                    from: 0.3
                    to: 1
                    duration: 200
                    easing.type: Easing.OutCubic
                }
                Home {
                    id: home
                    x: -screen.gutter
                    width: screen.width
                    viewport: scroll.height
                    gutter: screen.gutter
                    visible: win.page === 6
                    shop: win.shop
                    onSelectFeature: feature => {
                        catalog.showFeature(feature)
                        win.navigate(0)
                    }
                    onBrowse: {
                        catalog.showFeature(null)
                        win.navigate(0)
                    }
                    onOrders: win.navigate(2)
                }
                Catalog {
                    id: catalog
                    visible: win.page === 0 || win.page === 4
                    savedOnly: win.page === 4
                    width: parent.width
                    shop: win.shop
                    profile: win.shop?.profile
                    onOpenProduct: productId => detail.show(productId)
                    onResetScroll: scroll.contentY = 0
                    onBrowse: win.navigate(0)
                }
                Cart {
                    onOpenProduct: productId => detail.show(productId)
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
                MyReviews {
                    id: history
                    visible: win.page === 7
                    shop: win.shop
                    width: parent.width
                    onOpenProduct: productId => detail.show(productId)
                    onBrowse: {
                        catalog.showFeature(null)
                        win.navigate(0)
                    }
                }
                Profile {
                    id: profileView
                    session: win.shop?.session
                    canLeave: !win.shop?.busy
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
                width: parent.width - 2 * x - checkout.width - 8
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                ShopText { text: "Итого"; font.pixelSize: 13; color: T.muted }
                ShopText {
                    width: parent.width
                    text: win.shop?.total ?? ""
                    font.pixelSize: 21
                    font.weight: Font.DemiBold
                    fontSizeMode: Text.HorizontalFit
                    minimumPixelSize: 11
                }
            }
            StoreButton {
                id: checkout
                objectName: "checkout"
                anchors.right: parent.right
                anchors.rightMargin: screen.gutter
                anchors.verticalCenter: parent.verticalCenter
                width: Math.round(parent.width * 0.53)
                height: 52
                text: win.shop?.busy ? "Оформляем…" : win.shop?.unconfirmed ? "Повторить отправку" : "Оформить заказ"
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
            onNavigate: page => {
                if (page === 0 && catalog.feature) catalog.showFeature(null)
                win.navigate(page)
            }
        }
        ProductPage {
            id: detail
            shop: win.shop
            onShowCart: win.navigate(1)
        }
    }

    SignIn {
        id: login
        visible: !win.signedIn
        width: screen.width
        height: parent.height
        anchors.horizontalCenter: parent.horizontalCenter
        shop: win.shop
    }

    Rectangle {
        parent: Overlay.overlay
        z: 100
        visible: timer.running
        color: T.ink
        radius: 2
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: win.signedIn ? bottom.height + purchaseBar.height + 12 : 12
        width: Math.min(screen.width - 36, tip.implicitWidth + 32)
        height: tip.height + 24
        ShopText {
            id: tip
            objectName: "tip"
            anchors.centerIn: parent
            width: parent.width - 32
            color: T.paper
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }
        Timer { id: timer; interval: 2400 }
    }
}
