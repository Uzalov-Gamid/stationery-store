import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Flickable {
    id: signIn
    required property var shop
    readonly property var session: shop?.session
    property bool registering: false
    property string preview: ""
    onRegisteringChanged: preview = ""
    readonly property bool compact: height < 670
    contentHeight: form.height + 16
    contentWidth: width
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    ScrollBar.vertical: ScrollBar {}

    function reset() {
        preview = ""
        registering = false
        reveal.checked = false
        address.clear()
        password.clear()
        signIn.forceActiveFocus()
        contentY = 0
    }

    function submit() {
        if (!primary.enabled) return
        preview = ""
        reveal.checked = false
        if (registering) session.register(address.text, password.text)
        else session.login(address.text, password.text)
    }

    component Field: TextField {
        width: parent.width
        height: signIn.compact ? 46 : 50
        enabled: !signIn.session?.busy
        font.pixelSize: 16
        leftPadding: 14
        rightPadding: 14
        color: T.ink
        placeholderTextColor: T.muted
        selectByMouse: true
        onTextEdited: {
            signIn.preview = ""
            signIn.session.clearError()
        }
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
            id: brand
            width: parent.width
            height: signIn.compact ? 46 : 62
            Wordmark { anchors.centerIn: parent }
        }
        LookbookPhoto {
            width: parent.width
            readonly property real room: signIn.height - brand.height - fields.height
                                         - (signIn.compact ? 16 : 32)
            visible: room >= 90
            height: visible ? Math.min(width * 0.79, room) : 0
            shop: signIn.shop
            photoKey: "feature-storage"
        }
        Column {
            id: fields
            x: signIn.width < 375 ? 18 : 24
            width: parent.width - x * 2
            topPadding: signIn.compact ? 10 : 26
            spacing: signIn.compact ? 7 : 13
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
                height: signIn.compact ? 46 : 50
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
            Item {
                width: parent.width
                height: signIn.compact ? 24 : 30
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width
                    height: 1
                    color: T.line
                }
                Rectangle {
                    anchors.centerIn: parent
                    color: T.paper
                    width: Math.min(parent.width, caption.implicitWidth + 24)
                    height: parent.height
                    ShopText {
                        id: caption
                        objectName: signIn.preview ? "auth-provider-hint" : "auth-options"
                        anchors.fill: parent
                        text: signIn.preview
                            ? "Вход через " + signIn.preview + " пока недоступен"
                            : "Другие способы входа · скоро"
                        horizontalAlignment: Text.AlignHCenter
                        font.pixelSize: 13
                        color: signIn.preview ? T.ink : T.muted
                        Accessible.role: Accessible.StaticText
                        Accessible.name: text
                    }
                }
            }
            Row {
                id: providers
                width: parent.width
                spacing: 9
                Repeater {
                    model: [{ key: "google", label: "Google", file: "google.png" },
                            { key: "apple", label: "Apple", file: "apple.svg" },
                            { key: "yandex", label: "Яндекс", file: "yandex.svg" }]
                    StoreButton {
                        id: provider
                        required property var modelData
                        objectName: "auth-" + modelData.key
                        width: (providers.width - 2 * providers.spacing) / 3
                        height: 48
                        enabled: !signIn.session?.busy
                        Accessible.name: "Вход через " + modelData.label + " пока недоступен"
                        background: Rectangle {
                            color: provider.down ? T.soft : T.paper
                            radius: 2
                            border.color: provider.visualFocus || provider.hovered ? T.ink : T.line
                            Behavior on border.color { ColorAnimation { duration: 130 } }
                        }
                        contentItem: Item {
                            Row {
                                anchors.centerIn: parent
                                spacing: 7
                                Image {
                                    width: 19
                                    height: 19
                                    source: "../assets/auth/" + provider.modelData.file
                                    sourceSize: Qt.size(76, 76)
                                    fillMode: Image.PreserveAspectFit
                                    mipmap: true
                                }
                                ShopText {
                                    height: 19
                                    text: provider.modelData.label
                                    font.pixelSize: signIn.width < 375 ? 13 : 14
                                    font.weight: Font.Medium
                                }
                            }
                        }
                        onClicked: {
                            reveal.checked = false
                            signIn.preview = modelData.label
                        }
                    }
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
