import QtQuick
import "Theme.js" as T

Rectangle {
    id: frame
    required property var shop
    required property string photoKey
    color: T.soft
    clip: true
    Image {
        visible: art.opacity < 1
        anchors.fill: parent
        source: "../assets/paper/" + (frame.photoKey === "feature-sale" ? 3 : 1) + ".svg"
        fillMode: Image.PreserveAspectFit
        opacity: 0.6
    }
    Image {
        id: art
        anchors.fill: parent
        source: frame.shop?.photos?.urls[frame.photoKey] ?? ""
        asynchronous: true
        fillMode: Image.PreserveAspectCrop
        mipmap: true
        opacity: status === Image.Ready ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 230 } }
    }
}
