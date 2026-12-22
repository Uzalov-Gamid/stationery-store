import QtQuick
import "Theme.js" as T

Column {
    id: section
    required property var reviews
    required property int productId
    readonly property var rows: reviews?.rows ?? []
    readonly property var mine: rows.find(row => row.mine)
    readonly property string score: rows.length
        ? (rows.reduce((sum, row) => sum + row.rating, 0) / rows.length).toFixed(1).replace(".", ",") : ""
    spacing: 14

    function closeEditor() {
        editor.close()
    }

    ShopText {
        text: "Отзывы" + (section.rows.length ? "  ·  " + section.rows.length : "")
        font.pixelSize: 21
        font.weight: Font.DemiBold
    }
    ShopText {
        visible: !section.rows.length
        width: parent.width
        text: section.reviews?.busy ? "Загрузка…" : (section.reviews?.error || "Отзывов пока нет. Поделитесь впечатлением о товаре.")
        font.pixelSize: 15
        color: T.muted
        wrapMode: Text.Wrap
        elide: Text.ElideNone
    }
    StoreButton {
        objectName: "write-review"
        width: section.width
        readonly property bool retry: !!section.reviews?.error && !editor.visible && !section.rows.length
        text: retry ? "Повторить загрузку" : section.mine ? "Изменить отзыв" : "Написать отзыв"
        enabled: !section.reviews?.busy
        background: Rectangle { color: parent.down ? T.soft : T.paper; border.color: T.ink; radius: 2 }
        onClicked: {
            if (retry) section.reviews.load(section.productId)
            else editor.compose(section.mine)
        }
    }
    Repeater {
        model: section.rows
        Column {
            id: review
            required property var modelData
            width: section.width
            spacing: 10
            topPadding: 9
            Rectangle { width: parent.width; height: 1; color: T.line }
            Item {
                width: parent.width
                height: 24
                ShopText {
                    text: review.modelData.mine ? "Ваш отзыв" : "Покупатель"
                    font.weight: Font.DemiBold
                    anchors.verticalCenter: parent.verticalCenter
                }
                ShopText {
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.right: parent.right
                    text: review.modelData.dateLabel
                    color: T.muted
                    font.pixelSize: 13
                }
            }
            Row {
                spacing: 3
                Repeater {
                    model: 5
                    Glyph {
                        required property int index
                        width: 16
                        height: width
                        name: "star"
                        solid: index < review.modelData.rating
                    }
                }
            }
            ShopText {
                objectName: review.modelData.mine ? "my-review" : "buyer-review"
                width: parent.width
                text: review.modelData.text
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                lineHeight: 1.24
            }
        }
    }
    ReviewEditor {
        id: editor
        reviews: section.reviews
    }
}
