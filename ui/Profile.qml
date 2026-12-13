import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Column {
    id: account
    required property var profile
    required property var session
    required property bool canLeave
    signal navigate(int page)
    signal saved()
    spacing: width < 330 ? 10 : 16

    Row {
        width: parent.width
        spacing: 16
        topPadding: 10
        bottomPadding: 10
        Rectangle {
            width: 62
            height: 62
            radius: 31
            color: T.ink
            ShopText {
                anchors.centerIn: parent
                text: Array.from(account.profile?.displayName || account.session?.email || "Г")[0].toUpperCase()
                color: T.paper
                font.pixelSize: 24
                font.weight: Font.DemiBold
            }
        }
        Column {
            anchors.verticalCenter: parent.verticalCenter
            spacing: 4
            width: parent.width - 80
            ShopText {
                width: parent.width
                text: account.profile?.displayName || (account.session?.email ? "Мой аккаунт" : "Гость")
                font.pixelSize: 22
                font.weight: Font.DemiBold
            }
            ShopText {
                objectName: "profile-email"
                width: parent.width
                text: account.session?.email || "Гостевой профиль"
                color: T.muted
                font.pixelSize: 14
            }
        }
    }
    function refresh() { editor.text = account.profile?.displayName ?? "" }
    Column {
        width: parent.width
        spacing: 8
        ShopText {
            text: "Имя в приложении"
            color: T.muted
            font.pixelSize: 14
        }
        TextField {
            id: editor
            objectName: "customer-name"
            width: parent.width
            height: 48
            font.pixelSize: 16
            text: account.profile?.displayName ?? ""
            placeholderText: "Ваше имя"
            placeholderTextColor: T.muted
            maximumLength: 32
            color: T.ink
            leftPadding: 14
            rightPadding: 14
            selectByMouse: true
            onAccepted: account.save()
            background: Rectangle {
                color: T.surface
                border.width: editor.activeFocus ? 1 : 0
                border.color: T.ink
                radius: 2
            }
        }
        ShopText {
            width: parent.width
            text: "Имя видно только на этом устройстве."
            font.pixelSize: 13
            color: T.muted
            wrapMode: Text.Wrap
        }
    }
    function save() {
        if (profile.saveName(editor.text)) {
            editor.text = profile.displayName
            editor.focus = false
            account.saved()
        }
    }
    StoreButton {
        objectName: "save-profile"
        text: "Сохранить"
        width: parent.width
        enabled: editor.text !== (account.profile?.displayName ?? "")
        fill: T.ink
        tint: T.paper
        onClicked: account.save()
    }
    Column {
        width: account.width
        topPadding: account.width < 330 ? 0 : 16
        Repeater {
            model: [{ page: 2, label: "Мои заказы", icon: "box" },
                    { page: 4, label: "Избранное", icon: "heart" },
                    { page: 7, label: "Мои отзывы", icon: "star" }]
            StoreButton {
                required property var modelData
                objectName: "profile-page-" + modelData.page
                width: account.width
                height: account.width < 330 ? 50 : 58
                Accessible.name: modelData.label
                contentItem: Item {
                    Glyph { anchors.verticalCenter: parent.verticalCenter; name: parent.parent.modelData.icon }
                    ShopText {
                        anchors.verticalCenter: parent.verticalCenter
                        x: 36
                        text: parent.parent.modelData.label
                        font.weight: Font.Medium
                    }
                    Glyph {
                        anchors.verticalCenter: parent.verticalCenter
                        anchors.right: parent.right
                        name: "next"
                        tint: T.muted
                        width: 16
                        height: width
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: T.line }
                }
                onClicked: account.navigate(modelData.page)
            }
        }
    }
    StoreButton {
        objectName: "logout"
        width: parent.width
        text: account.session?.email ? "Выйти из аккаунта" : "Войти в аккаунт"
        enabled: account.canLeave && !account.session?.busy
        fill: T.surface
        onClicked: account.session.logout()
    }
}
