import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Flickable {
    id: signIn
    required property var shop
    readonly property var session: shop?.session
    property bool registering: false
    readonly property bool compact: height < 670
    contentHeight: form.height + 16
    contentWidth: width
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    ScrollBar.vertical: ScrollBar {}

    function reset() {
        registering = false
        reveal.checked = false
        address.clear()
        password.clear()
        signIn.forceActiveFocus()
        contentY = 0
    }

    function submit() {
        if (!primary.enabled) return
        reveal.checked = false
        if (registering) session.register(address.text, password.text)
        else session.login(address.text, password.text)
    }

    component Field: TextField {
        width: parent.width
        height: 50
        enabled: !signIn.session?.busy
        font.pixelSize: 16
        leftPadding: 14
        rightPadding: 14
        color: T.ink
        placeholderTextColor: T.muted
        selectByMouse: true
        onTextEdited: signIn.session.clearError()
        background: Rectangle {
            color: T.surface
            radius: 2
            border.width: parent.activeFocus ? 1 : 0
            border.color: T.ink
        }
    }

    Column {
        id: form
        width: signIn.width
        Item {
            width: parent.width
            height: signIn.compact ? 50 : 62
            Wordmark { anchors.centerIn: parent }
        }
        LookbookPhoto {
            width: parent.width
            visible: height > 0
            height: Math.max(0, Math.min(width * 0.79, signIn.height - (signIn.compact ? 470 : 550))
                - (signIn.session?.error ? 48 : 0))
            shop: signIn.shop
            photoKey: "feature-storage"
        }
        Column {
            x: 24
            width: parent.width - x * 2
            topPadding: signIn.compact ? 14 : 26
            spacing: signIn.compact ? 9 : 13
            ShopText {
                text: signIn.registering ? "Регистрация" : "Вход в аккаунт"
                font.weight: Font.DemiBold
                font.pixelSize: 28
                font.letterSpacing: -0.75
                bottomPadding: 6
            }
            Field {
                id: address
                objectName: "auth-email"
                placeholderText: "Электронная почта"
                Accessible.name: placeholderText
                inputMethodHints: Qt.ImhEmailCharactersOnly | Qt.ImhNoAutoUppercase
                maximumLength: 254
                onAccepted: password.forceActiveFocus()
            }
            Field {
                id: password
                objectName: "auth-password"
                placeholderText: signIn.registering ? "Пароль от 8 символов" : "Пароль"
                Accessible.name: placeholderText
                inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText | Qt.ImhNoAutoUppercase
                echoMode: reveal.checked ? TextInput.Normal : TextInput.Password
                maximumLength: 128
                rightPadding: 50
                onAccepted: signIn.submit()
                StoreButton {
                    id: reveal
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    checkable: true
                    Accessible.name: checked ? "Скрыть пароль" : "Показать пароль"
                    symbol: checked ? "hide" : "eye"
                    size: 20
                }
            }
            ShopText {
                objectName: "auth-error"
                width: parent.width
                text: signIn.session?.error ?? ""
                visible: !!text
                font.pixelSize: 14
                font.weight: Font.Medium
                wrapMode: Text.Wrap
                elide: Text.ElideNone
            }
            StoreButton {
                id: primary
                objectName: "auth-submit"
                width: parent.width
                height: 52
                text: signIn.session?.busy ? "Подождите…" : signIn.registering ? "Зарегистрироваться" : "Войти"
                fill: T.ink
                tint: T.paper
                enabled: !signIn.session?.busy
                onClicked: signIn.submit()
            }
            StoreButton {
                objectName: "auth-switch"
                width: parent.width
                height: 50
                text: signIn.registering ? "Уже есть аккаунт? Войти" : "Создать аккаунт"
                background: Rectangle {
                    color: parent.down ? T.soft : T.paper
                    radius: 2
                    border.color: T.ink
                }
                enabled: !signIn.session?.busy
                onClicked: {
                    signIn.registering = !signIn.registering
                    signIn.session.clearError()
                    password.clear()
                    reveal.checked = false
                    address.forceActiveFocus()
                }
            }
            StoreButton {
                objectName: "auth-guest"
                width: parent.width
                text: "Продолжить как гость"
                enabled: !signIn.session?.busy
                size: 14
                onClicked: signIn.session.guest()
            }
            ShopText {
                width: parent.width
                text: signIn.session?.demo ? "Деморежим. Данные сбросятся после закрытия приложения."
                                           : "Аккаунт хранится на этом устройстве."
                font.pixelSize: 13
                color: T.muted
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                elide: Text.ElideNone
            }
        }
    }
}
