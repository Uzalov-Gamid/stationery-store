import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Column {
    id: account
    required property var profile
    signal navigate(int page)
    signal saved()
    spacing: 16

    ShopText {
        width: parent.width
        text: account.profile?.displayName || "Гость"
        font.pixelSize: 23
        font.weight: Font.DemiBold
    }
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
                border.color: T.pine
                radius: 10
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
        fill: T.pine
        tint: T.paper
        onClicked: account.save()
    }
    Column {
        width: account.width
        topPadding: 16
        Repeater {
            model: [{ page: 2, label: "Мои заказы", icon: "box" },
                    { page: 4, label: "Избранное", icon: "heart" }]
            StoreButton {
                required property var modelData
                objectName: "profile-page-" + modelData.page
                width: account.width
                height: 58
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
}
