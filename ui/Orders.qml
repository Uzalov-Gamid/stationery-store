import QtQuick
import QtQuick.Layouts
import "Theme.js" as T

Column {
    id: orders
    required property var shop
    required property bool staffOnly
    signal browse()
    readonly property var entries: shop?.orders ?? []
    spacing: 22

    component Stage: Row {
        id: stage
        required property string label
        required property bool reached
        spacing: 7

        Rectangle {
            width: 18
            height: width
            radius: width / 2
            color: stage.reached ? T.pine : T.paper
            border.color: stage.reached ? T.pine : T.muted
            Glyph {
                anchors.centerIn: parent
                width: 13
                height: width
                name: "check"
                tint: T.paper
                visible: stage.reached
            }
        }
        ShopText {
            text: stage.label
            height: 18
            color: stage.reached ? T.pine : T.muted
            font.pixelSize: 13
            font.weight: Font.Medium
        }
    }

    Column {
        visible: orders.entries.length === 0
        width: orders.width
        topPadding: 72
        spacing: 16
        Glyph {
            anchors.horizontalCenter: parent.horizontalCenter
            name: "box"
            tint: T.pine
            width: 40
            height: width
        }
        ShopText {
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Заказов пока нет"
            font.pixelSize: 20
            font.weight: Font.DemiBold
        }
        ShopText {
            visible: orders.staffOnly
            width: parent.width
            text: "Новые заказы появятся здесь автоматически."
            color: T.muted
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }
        StoreButton {
            objectName: "browse-orders"
            visible: !orders.staffOnly
            anchors.horizontalCenter: parent.horizontalCenter
            text: "Перейти в каталог"
            fill: T.pine
            tint: T.paper
            onClicked: orders.browse()
        }
    }

    Repeater {
        model: orders.entries
        Column {
            id: receipt
            required property var modelData
            required property int index
            width: orders.width
            spacing: 16

            Rectangle {
                visible: receipt.index > 0
                width: parent.width
                height: 1
                color: T.line
            }
            Column {
                width: parent.width
                spacing: 4
                RowLayout {
                    width: parent.width
                    spacing: 8
                    ShopText {
                        Layout.fillWidth: true
                        text: receipt.modelData.title
                        font.pixelSize: 18
                        font.weight: Font.DemiBold
                    }
                    ShopText {
                        text: receipt.modelData.total
                        font.pixelSize: 18
                        font.weight: Font.DemiBold
                    }
                }
                ShopText {
                    text: receipt.modelData.placed
                    font.pixelSize: 13
                    color: T.muted
                }
            }

            RowLayout {
                visible: !orders.staffOnly
                width: parent.width
                spacing: 12
                Accessible.role: Accessible.StaticText
                Accessible.name: receipt.modelData.packed ? "Заказ собран" : "Заказ принят"
                Stage { label: "Принят"; reached: true }
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 1
                    color: receipt.modelData.packed ? T.pine : T.line
                }
                Stage { label: "Собран"; reached: receipt.modelData.packed }
            }

            Column {
                width: parent.width
                spacing: 6
                Repeater {
                    model: receipt.modelData.lines
                    ShopText {
                        required property string modelData
                        width: parent.width
                        text: modelData
                        elide: Text.ElideNone
                        wrapMode: Text.Wrap
                        font.pixelSize: 14
                    }
                }
            }

            Stage {
                visible: orders.staffOnly && receipt.modelData.packed
                label: "Собран"
                reached: true
            }
            StoreButton {
                objectName: "pack-" + receipt.modelData.id
                visible: orders.staffOnly && !receipt.modelData.packed
                enabled: !!orders.shop && !orders.shop.busy
                width: parent.width
                text: "Заказ собран"
                Accessible.name: "Подтвердить сборку · " + receipt.modelData.title
                fill: T.pine
                tint: T.paper
                onClicked: orders.shop?.pack(receipt.modelData.id)
            }
        }
    }
}
