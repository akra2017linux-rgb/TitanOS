import QtQuick

Rectangle {
    id: root
    property int stage
    color: "#061423"
    Image {
        anchors.fill: parent
        source: "file:///usr/share/wallpapers/TitanOS/eclipse.jpg"
        fillMode: Image.PreserveAspectCrop
        opacity: 0.46
    }
    Column {
        anchors.centerIn: parent
        spacing: 16
        Image {
            width: Math.min(root.width, root.height) * 0.22
            height: width
            anchors.horizontalCenter: parent.horizontalCenter
            source: "file:///usr/share/pixmaps/titanos.png"
            mipmap: true
        }
        Text {
            text: "TitanOS"
            font.pixelSize: 42
            font.weight: Font.DemiBold
            color: "#f4fbff"
            anchors.horizontalCenter: parent.horizontalCenter
        }
        Rectangle {
            width: 190
            height: 3
            radius: 2
            color: "#325768"
            anchors.horizontalCenter: parent.horizontalCenter
            Rectangle {
                width: parent.width * Math.min(1, (root.stage + 1) / 7)
                height: parent.height
                radius: 2
                color: "#38f4dd"
                Behavior on width { NumberAnimation { duration: 350 } }
            }
        }
        Text {
            text: "Preparando sua área de trabalho…"
            font.pixelSize: 15
            color: "#c0e7f6"
            anchors.horizontalCenter: parent.horizontalCenter
        }
    }
}
