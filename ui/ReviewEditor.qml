import QtQuick
import QtQuick.Controls
import "Theme.js" as T

Popup {
    id: editor
    required property var reviews
    property int rating: 0
    property bool editing: false
    readonly property int length: Array.from(draft.text.trim()).length
    parent: Overlay.overlay
    width: Math.min(430, parent?.width ?? 390)
    x: ((parent?.width ?? width) - width) / 2
    y: (parent?.height ?? height) - height
    modal: true
    focus: true
    padding: 20
    bottomPadding: 20 + SafeArea.margins.bottom
    background: Rectangle { color: T.paper }
    Overlay.modal: Rectangle { color: "#70000000" }
    closePolicy: reviews?.busy ? Popup.NoAutoClose : Popup.CloseOnEscape
    enter: Transition { NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 170 } }
    exit: Transition { NumberAnimation { property: "opacity"; from: 1; to: 0; duration: 135 } }

    function compose(previous) {
        editing = !!previous
        rating = previous?.rating ?? 0
        draft.text = previous?.text ?? ""
        open()
    }
    onClosed: draft.clear()
    Connections {
        target: editor.reviews ?? null
        function onSaved() { if (editor.visible) editor.close() }
    }

    contentItem: Column {
        spacing: 10
        Item {
            width: parent.width
            height: 42
            ShopText {
                anchors.verticalCenter: parent.verticalCenter
                text: editor.editing ? "Ваш отзыв" : "Оценить товар"
                font.weight: Font.DemiBold
                font.pixelSize: 22
            }
            StoreButton {
                objectName: "close-editor"
                anchors.right: parent.right
                anchors.rightMargin: -10
                anchors.verticalCenter: parent.verticalCenter
                symbol: "close"
                size: 20
                Accessible.name: "Закрыть"
                enabled: !editor.reviews?.busy
                onClicked: editor.close()
            }
        }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            Repeater {
                model: 5
                StoreButton {
                    required property int index
                    objectName: "rating-" + (index + 1)
                    symbol: "star"
                    size: 32
                    solid: index < editor.rating
                    tint: solid ? T.ink : T.muted
                    Accessible.name: "Оценка " + (index + 1) + " из 5"
                    Accessible.selected: editor.rating === index + 1
                    enabled: !editor.reviews?.busy
                    onClicked: editor.rating = index + 1
                }
            }
        }
        ScrollView {
            width: parent.width
            height: Math.min(146, (editor.parent?.height ?? 650) * 0.23)
            clip: true
            TextArea {
                id: draft
                objectName: "review-input"
                placeholderText: "Что понравилось? Что стоит улучшить?"
                placeholderTextColor: T.muted
                wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                color: T.ink
                padding: 14
                font.pixelSize: 16
                readOnly: !!editor.reviews?.busy
                background: Rectangle { color: T.surface; border.width: draft.activeFocus ? 1 : 0 }
            }
        }
        ShopText {
            width: parent.width
            color: T.muted
            font.pixelSize: 13
            text: editor.length + " / 700"
            horizontalAlignment: Text.AlignRight
        }
        ShopText {
            visible: !!text
            width: parent.width
            text: editor.reviews?.error ?? ""
            wrapMode: Text.Wrap
            elide: Text.ElideNone
            font.pixelSize: 14
        }
        StoreButton {
            objectName: "submit-review"
            width: parent.width
            height: 52
            enabled: !editor.reviews?.busy && editor.rating > 0 && editor.length > 0 && editor.length <= 700
            text: editor.reviews?.busy ? "Сохраняем…" : editor.editing ? "Сохранить изменения" : "Опубликовать"
            fill: T.ink
            tint: T.paper
            onClicked: editor.reviews.submit(editor.rating, draft.text)
        }
    }
}
