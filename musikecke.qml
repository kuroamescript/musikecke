import QtCore
import QtQuick
import QtQuick.Effects
import QtQuick.Controls
import QtQuick.Window
import org.kde.layershell 1.0 as LayerShell

Window {
    id: win
    width: screen.width
    height: screen.height
    visible: true
    color: "transparent"
    title: "musikecke"
    screen: Qt.application.screens.find(s => s.name === screenName) || Qt.application.screens[0]

    LayerShell.Window.scope: "musikecke"
    // Pinned, the card floats above all windows (e.g. the browser); otherwise it lies on the desktop
    LayerShell.Window.layer: saved.pinned ? LayerShell.Window.LayerTop : LayerShell.Window.LayerBottom
    LayerShell.Window.anchors: LayerShell.Window.AnchorLeft | LayerShell.Window.AnchorRight | LayerShell.Window.AnchorTop | LayerShell.Window.AnchorBottom
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityOnDemand
    LayerShell.Window.exclusionZone: -1

    // Colours of the Marin cherry-blossom theme; card and library share surface, edge and lines
    readonly property color fg: "#ffecf4"
    readonly property color accent: "#ff69a0"
    readonly property color soft: "#ffaacd"
    readonly property color surface: Qt.rgba(28 / 255, 14 / 255, 24 / 255, 0.92)
    readonly property color edge: tint(fg, 0.14)
    readonly property color line: tint(fg, 0.16)
    readonly property real defaultVolume: 70

    function tint(c, alpha) { return Qt.rgba(c.r, c.g, c.b, alpha) }

    // Only the card (or the open library) takes clicks; everything else goes to the desktop below
    readonly property rect inputArea: showLibrary ? Qt.rect(0, 0, width, height) : Qt.rect(root.x, root.y, root.width, root.height)
    onInputAreaChanged: shell.setInputArea(inputArea)
    readonly property string icons: "file:///usr/share/icons/breeze-dark/actions/22/"
    readonly property string statusIcons: "file:///usr/share/icons/breeze-dark/status/22/"
    property bool showLibrary: false
    property int tab: 0
    property string album: ""   // name of the opened album, "" = normal list
    readonly property var tr: language.texts   // UI texts of the current language
    property bool autoplay: false

    function fmt(sec) {   // seconds → m:ss, from one hour on h:mm:ss
        const s = Math.floor(sec), h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60
        const ss = String(s % 60).padStart(2, "0")
        return h > 0 ? h + ":" + String(m).padStart(2, "0") + ":" + ss : m + ":" + ss
    }

    function setVolume(v) {
        player.volume = v
        saved.volume = player.volume
    }

    function toggleLibrary(open) {
        showLibrary = open
        if (!open) return
        search.forceActiveFocus()
        if (library.items.length === 0 && library.status === "") panel.openTab(1)   // empty? show the playlists right away
    }

    // Saved state (~/.config/musikecke/musikecke.conf); position -10000 = default bottom left
    Settings {
        id: saved
        property real x: -10000
        property real y: -10000
        property real volume: win.defaultVolume
        property bool pinned: false
        property string uiLanguage: ""   // "" = system language
    }
    Component.onCompleted: {
        player.volume = saved.volume
        if (saved.uiLanguage) language.set(saved.uiLanguage)
        shell.setInputArea(inputArea)   // onInputAreaChanged does not report the initial value
    }

    // A click on the free desktop closes the library (lies below card and library)
    MouseArea {
        anchors.fill: parent
        enabled: win.showLibrary
        onClicked: win.toggleLibrary(false)
    }

    // The shadow lifts the card off a moving wallpaper. A separate element instead of layer.effect on
    // the card, so it is not recomputed on every change inside it (the time updates 5x per second).
    RectangularShadow {
        anchors.fill: root
        radius: root.radius
        blur: 18
        offset.y: 3
        color: "#a0000000"
    }

    // ---------- player card: cover | title + buttons / timeline ----------
    Rectangle {
        id: root
        width: 600
        height: 96
        radius: 14
        color: win.surface
        border.color: win.edge
        x: saved.x > -10000 ? Math.max(Math.min(saved.x, win.width - width), 0) : 48
        y: saved.y > -10000 ? Math.max(Math.min(saved.y, win.height - height), 0) : win.height - height - 48

        // drag the card anywhere with the mouse (buttons stay clickable)
        DragHandler {
            id: drag
            cursorShape: Qt.ClosedHandCursor
            xAxis.minimum: 0; xAxis.maximum: win.width - root.width
            yAxis.minimum: 0; yAxis.maximum: win.height - root.height
            onActiveChanged: if (!active) { saved.x = root.x; saved.y = root.y }
        }

        // ---------- Cover ----------
        Item {
            id: coverBox
            x: 12; y: 12
            width: 72; height: 72
            Rectangle {   // empty and loading state: a calm surface with a note
                anchors.fill: parent
                radius: 9
                color: win.line
                Text { anchors.centerIn: parent; text: "♪"; color: win.soft; font.pixelSize: 26; visible: cover.status !== Image.Ready }
            }
            Image {
                id: cover
                anchors.fill: parent
                source: player.artUrl
                sourceSize: Qt.size(144, 144)
                fillMode: Image.PreserveAspectCrop
                asynchronous: true
                visible: false
            }
            Rectangle { id: coverMask; anchors.fill: parent; radius: 9; visible: false; layer.enabled: true }
            MultiEffect {
                anchors.fill: parent
                source: cover
                maskEnabled: true
                maskSource: coverMask
                visible: cover.status === Image.Ready
            }
        }

        Rectangle {   // separates image and text, like the line between buttons and volume
            id: coverDivider
            x: coverBox.x + coverBox.width + 12; y: 16
            width: 1; height: 34
            color: win.line
        }

        // ---------- title and subtitle ----------
        Column {
            anchors.left: coverDivider.right; anchors.leftMargin: 14
            anchors.right: controls.left; anchors.rightMargin: 10
            y: 13
            spacing: 1
            Text {
                width: parent.width
                text: player.title || tr.nothingPlaying
                textFormat: Text.PlainText   // external data: never interpret HTML
                color: win.fg
                elide: Text.ElideRight
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }
            Text {
                width: Math.min(implicitWidth, parent.width)
                text: player.error || (player.available ? player.artist : tr.chooseMusic)
                textFormat: Text.PlainText   // external data: never interpret HTML
                color: player.error || !player.available ? win.soft : win.fg
                opacity: player.error || !player.available ? 1 : 0.72
                font.underline: hint.containsMouse
                elide: Text.ElideRight
                font.pixelSize: 12
                MouseArea {   // empty state: the hint opens the library
                    id: hint
                    anchors.fill: parent
                    anchors.margins: -4
                    enabled: !player.available
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: win.toggleLibrary(true)
                }
            }
        }

        // ---------- buttons ----------
        Row {
            id: controls
            anchors.right: parent.right; anchors.rightMargin: 10
            y: 10
            height: 40
            spacing: 4

            IconButton { anchors.verticalCenter: parent.verticalCenter; icon: "media-skip-backward"; label: tr.previous; usable: player.available; onClicked: player.previous() }
            IconButton {
                anchors.verticalCenter: parent.verticalCenter
                round: true
                icon: player.playing ? "media-playback-pause" : "media-playback-start"
                label: player.playing ? tr.pause : tr.play
                usable: player.available
                onClicked: player.playPause()
            }
            IconButton { anchors.verticalCenter: parent.verticalCenter; icon: "media-skip-forward"; label: tr.next; usable: player.available; onClicked: player.next() }

            Item { width: 4; height: 1 }
            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 1; height: 22; color: win.line }
            Item { width: 4; height: 1 }

            // volume: click on the icon = mute, arrow keys/mouse wheel/bar = louder/quieter
            IconButton {
                id: volButton
                property real before: win.defaultVolume
                anchors.verticalCenter: parent.verticalCenter
                base: win.statusIcons
                icon: player.volume <= 0 ? "audio-volume-muted" : player.volume < 34 ? "audio-volume-low" : player.volume < 67 ? "audio-volume-medium" : "audio-volume-high"
                label: player.volume <= 0 ? tr.unmute : tr.mute
                onClicked: {
                    if (player.volume > 0) { before = player.volume; win.setVolume(0) }
                    else win.setVolume(before || win.defaultVolume)
                }
                Keys.onUpPressed: win.setVolume(player.volume + 5)
                Keys.onDownPressed: win.setVolume(player.volume - 5)
            }
            Item {
                anchors.verticalCenter: parent.verticalCenter
                width: 52; height: 22
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width; height: 3; radius: 2
                    color: win.line
                    Rectangle { width: parent.width * player.volume / 100; height: parent.height; radius: 2; color: win.accent }
                }
                Rectangle {   // handle only while in use, otherwise the row stays calm
                    x: parent.width * player.volume / 100 - width / 2
                    anchors.verticalCenter: parent.verticalCenter
                    width: 10; height: 10; radius: 5
                    color: win.fg
                    visible: volArea.containsMouse || volArea.pressed
                }
                MouseArea {
                    id: volArea
                    anchors.fill: parent
                    hoverEnabled: true
                    preventStealing: true   // otherwise dragging would move the whole card
                    cursorShape: Qt.PointingHandCursor
                    onPressed: m => win.setVolume(100 * m.x / width)
                    onPositionChanged: m => { if (pressed) win.setVolume(100 * m.x / width) }
                    onWheel: w => win.setVolume(player.volume + (w.angleDelta.y > 0 ? 5 : -5))
                }
            }
            IconButton {
                anchors.verticalCenter: parent.verticalCenter
                icon: "window-pin"
                checkable: true
                checked: saved.pinned
                label: saved.pinned ? tr.unpin : tr.pin
                onClicked: saved.pinned = !saved.pinned
            }
            IconButton {
                anchors.verticalCenter: parent.verticalCenter
                icon: "overflow-menu"
                label: win.showLibrary ? tr.closeLibrary : tr.openLibrary
                onClicked: win.toggleLibrary(!win.showLibrary)
            }
        }

        // ---------- timeline: elapsed | progress | total length ----------
        Item {
            id: timeline
            anchors.left: coverDivider.left
            anchors.right: parent.right; anchors.rightMargin: 14
            anchors.bottom: parent.bottom; anchors.bottomMargin: 10
            height: 16
            readonly property bool seekable: player.available && !player.loading && player.length > 0

            Text {
                id: elapsed
                width: 58   // fixed width: "Loading …", "0:00" and "1:00:00" don't shift the bar
                anchors.verticalCenter: parent.verticalCenter
                text: player.loading ? tr.loading : player.available ? win.fmt(player.position) : ""
                color: win.fg; opacity: 0.75
                font.pixelSize: 11
                font.features: { "tnum": 1 }   // equal-width digits so the time doesn't jitter
            }
            Item {
                id: bar
                anchors.left: elapsed.right; anchors.leftMargin: 8
                anchors.right: total.left; anchors.rightMargin: 10
                height: parent.height
                readonly property real frac: player.length > 0 ? Math.min(player.position / player.length, 1) : 0
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width; height: 3; radius: 2
                    color: win.line
                    Rectangle { width: parent.width * bar.frac; height: parent.height; radius: 2; color: win.accent }
                }
                Rectangle {   // the handle marks the current playback position
                    x: bar.width * bar.frac - width / 2
                    anchors.verticalCenter: parent.verticalCenter
                    width: seekArea.containsMouse ? 11 : 9; height: width; radius: width / 2
                    color: win.fg
                    visible: timeline.seekable
                }
                MouseArea {
                    id: seekArea
                    anchors.fill: parent
                    enabled: timeline.seekable
                    hoverEnabled: true
                    preventStealing: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: m => player.seek(player.length * Math.max(0, Math.min(m.x / width, 1)))
                }
            }
            Text {
                id: total
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: player.length > 0 ? win.fmt(player.length) : ""
                color: win.fg; opacity: 0.75
                font.pixelSize: 11
                font.features: { "tnum": 1 }
            }
        }
    }

    // ---------- library: search, playlists, liked songs, history ----------
    Rectangle {
        id: panel
        width: 400
        height: 520
        radius: 14
        color: win.surface
        border.color: win.edge
        x: root.x + root.width + 16 + width <= win.width ? root.x + root.width + 16 : Math.max(root.x - width - 16, 0)
        y: Math.max(Math.min(root.y + root.height - height, win.height - height), 0)
        opacity: win.showLibrary ? 1 : 0
        visible: opacity > 0
        scale: win.showLibrary ? 1 : 0.96
        Behavior on opacity { NumberAnimation { duration: 200 } }
        Behavior on scale { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }

        Connections {
            target: library
            function onChanged() {
                if (win.autoplay && library.status === "" && library.items.length > 0) {
                    win.autoplay = false
                    player.play(library.items, 0, false)
                } else if (library.status !== "" && !library.busy) {
                    win.autoplay = false
                }
            }
        }

        // When the mouse rests on a track, fetch its URL already: by the click it is usually ready.
        // The delay avoids requests for every row the mouse merely passes over.
        Timer {
            id: warmTimer
            property string videoId
            interval: 250
            onTriggered: player.warm(videoId)
        }

        function openTab(i) {
            win.autoplay = false
            win.album = ""
            win.tab = i
            if (i === 0) search.text ? library.search(search.text) : library.clear()
            else if (i === 1) library.playlists()
            else if (i === 2) library.likes()
            else if (i === 3) library.history()
        }

        Column {
            anchors.fill: parent
            anchors.margins: 16
            spacing: 12

            TextField {
                id: search
                width: parent.width
                placeholderText: tr.searchPlaceholder
                placeholderTextColor: win.tint(win.fg, 0.45)
                color: win.fg
                font.pixelSize: 15
                leftPadding: 12
                background: Rectangle { radius: 10; color: win.tint(win.fg, 0.07); border.color: search.activeFocus ? win.accent : "transparent" }
                onAccepted: panel.openTab(0)
                Keys.onEscapePressed: win.toggleLibrary(false)
            }

            Item {
                width: parent.width
                height: tabs.height
                Row {
                    id: tabs
                    spacing: 16
                    Repeater {
                        model: tr.tabs
                        Text {
                            required property string modelData
                            required property int index
                            text: modelData
                            color: win.tab === index ? win.accent : win.fg
                            opacity: win.tab === index ? 1 : 0.7
                            font.pixelSize: 13
                            font.weight: win.tab === index ? Font.Bold : Font.Normal
                            MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: panel.openTab(parent.index) }
                        }
                    }
                }
                // language switch: DE | EN, takes effect at once and is saved
                Row {
                    anchors.right: parent.right
                    spacing: 6
                    Repeater {
                        model: [{ code: "de", label: "DE", name: "Deutsch" }, { code: "en", label: "EN", name: "English" }]
                        Text {
                            required property var modelData
                            readonly property bool active: language.code === modelData.code
                            text: modelData.label
                            color: active ? win.accent : win.fg
                            opacity: active ? 1 : 0.6
                            font.pixelSize: 12
                            font.weight: active ? Font.Bold : Font.Normal
                            Accessible.role: Accessible.RadioButton
                            Accessible.name: modelData.name
                            Accessible.checked: active
                            MouseArea {
                                anchors.fill: parent; anchors.margins: -5
                                cursorShape: Qt.PointingHandCursor
                                onClicked: { saved.uiLanguage = parent.modelData.code; language.set(parent.modelData.code) }
                            }
                        }
                    }
                }
            }

            Text {
                visible: win.album !== ""
                width: parent.width
                text: tr.back + "   ·   " + win.album
                textFormat: Text.PlainText   // external data: never interpret HTML
                color: win.soft
                elide: Text.ElideRight
                font.pixelSize: 13
                font.weight: Font.Bold
                MouseArea { anchors.fill: parent; anchors.margins: -6; cursorShape: Qt.PointingHandCursor; onClicked: panel.openTab(win.tab) }
            }

            Text {
                visible: text !== ""
                width: parent.width
                text: library.status
                textFormat: Text.PlainText   // external data: never interpret HTML
                color: win.soft
                wrapMode: Text.Wrap
                font.pixelSize: 13
            }

            ListView {
                id: results
                width: parent.width
                height: parent.height - y
                clip: true
                spacing: 2
                model: library.items
                ScrollBar.vertical: ScrollBar {}

                delegate: Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    // playing (or paused): highlight it, a click does not restart it
                    readonly property bool current: row.modelData.kind === "track" && player.available && row.modelData.videoId === player.videoId
                    width: results.width
                    height: 54
                    radius: 8
                    color: row.current ? win.tint(win.accent, rowMouse.containsMouse ? 0.32 : 0.24)
                         : rowMouse.containsMouse ? win.tint(win.accent, 0.15) : "transparent"

                    Image {
                        id: thumb
                        x: 6; anchors.verticalCenter: parent.verticalCenter
                        width: 42; height: 42
                        source: row.modelData.cover
                        sourceSize: Qt.size(84, 84)
                        fillMode: Image.PreserveAspectCrop
                        asynchronous: true
                    }
                    Column {
                        anchors.left: thumb.right; anchors.leftMargin: 10
                        anchors.right: dur.left; anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        z: 1   // the album click on the artist line lies above the row's play click
                        Text {
                            width: parent.width; text: row.modelData.title; elide: Text.ElideRight; font.pixelSize: 14; textFormat: Text.PlainText
                            color: row.current ? win.accent : win.fg
                            font.weight: row.current ? Font.Bold : Font.Normal
                        }
                        Text {
                            id: artistLine
                            readonly property bool link: (row.modelData.albumId || "") !== "" && win.album === ""
                            width: Math.min(implicitWidth, parent.width); text: row.modelData.artist; color: win.fg; elide: Text.ElideRight; font.pixelSize: 12; textFormat: Text.PlainText
                            opacity: artistMouse.containsMouse ? 1 : 0.6
                            font.underline: artistMouse.containsMouse
                            MouseArea {
                                id: artistMouse
                                anchors.fill: parent
                                enabled: artistLine.link
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {   // open this track's album
                                    win.autoplay = false
                                    win.album = row.modelData.album || row.modelData.artist
                                    library.openAlbum(row.modelData.albumId)
                                }
                            }
                        }
                    }
                    Text {
                        id: dur
                        anchors.right: parent.right; anchors.rightMargin: 8
                        anchors.verticalCenter: parent.verticalCenter
                        readonly property int s: row.modelData.length || 0
                        text: row.current ? (player.playing ? tr.playingNow : tr.paused)
                            : s > 0 ? win.fmt(s) : row.modelData.kind === "playlist" ? "›" : ""
                        color: row.current ? win.accent : win.fg; opacity: row.current ? 1 : 0.6; font.pixelSize: 12
                    }
                    MouseArea {
                        id: rowMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onContainsMouseChanged: {
                            if (containsMouse && row.modelData.kind === "track" && !row.current) {
                                warmTimer.videoId = row.modelData.videoId
                                warmTimer.restart()
                            } else if (warmTimer.videoId === row.modelData.videoId) {
                                warmTimer.stop()
                            }
                        }
                        onClicked: {
                            if (row.modelData.kind === "playlist") {
                                win.autoplay = true   // open the playlist and play from the first track right away
                                library.openPlaylist(row.modelData.id)
                            } else if (row.current) {
                                if (!player.playing) player.playPause()   // paused: resume instead of restarting
                            } else {
                                player.play(library.items, row.index, library.radio)
                            }
                        }
                    }
                }
            }
        }
    }

    // Icon button: mouse, keyboard (Tab, Enter, Space) and screen readers
    component IconButton: Item {
        id: btn
        property string icon
        property string base: win.icons
        property string label            // name for screen readers
        property bool round: false       // filled circle: only for the main play/pause action
        property bool usable: true       // false = not usable right now (nothing loaded)
        property bool checkable: false   // toggle (e.g. pin)
        property bool checked: false
        signal clicked
        width: round ? 36 : 28; height: width
        activeFocusOnTab: usable
        Accessible.role: Accessible.Button
        Accessible.name: label
        Accessible.checkable: checkable
        Accessible.checked: checked
        Accessible.onPressAction: if (usable) clicked()
        Keys.onReturnPressed: if (usable) clicked()
        Keys.onEnterPressed: if (usable) clicked()
        Keys.onSpacePressed: if (usable) clicked()

        Rectangle {   // circle: always for the main action, for toggles only when on
            anchors.fill: parent
            radius: width / 2
            visible: btn.round || btn.checked
            color: win.tint(win.accent, !btn.usable ? 0.12 : hover.pressed ? 0.5 : hover.containsMouse ? 0.4 : 0.28)
        }
        Rectangle {   // focus ring for keyboard use
            anchors.fill: parent
            anchors.margins: -2
            radius: width / 2
            color: "transparent"
            border.color: win.accent
            border.width: 2
            visible: btn.activeFocus
        }
        Image {
            anchors.centerIn: parent
            width: btn.round ? 20 : 18; height: width
            source: btn.base + btn.icon + ".svg"
            sourceSize: Qt.size(44, 44)
            opacity: !btn.usable ? 0.35 : hover.containsMouse ? 1 : 0.85
            scale: btn.usable && hover.pressed ? 0.88 : btn.usable && hover.containsMouse && !btn.round ? 1.1 : 1
            Behavior on scale { NumberAnimation { duration: 120 } }
        }
        MouseArea {
            id: hover
            anchors.fill: parent
            anchors.margins: btn.round ? 0 : -6
            hoverEnabled: true
            cursorShape: btn.usable ? Qt.PointingHandCursor : Qt.ForbiddenCursor
            onClicked: if (btn.usable) btn.clicked()
        }
    }
}
