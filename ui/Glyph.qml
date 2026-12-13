import QtQuick
import "Theme.js" as T

Image {
    id: glyph
    required property string name
    property color tint: T.ink
    property bool solid: false
    width: 22
    height: 22
    sourceSize: Qt.size(width * 3, height * 3)
    source: "data:image/svg+xml," + encodeURIComponent(
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24">' +
        '<path d="' + T.icons[name] + '" fill="' + (solid ? tint : 'none') + '" stroke="' +
        tint + '" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    fillMode: Image.PreserveAspectFit
    smooth: true
}
