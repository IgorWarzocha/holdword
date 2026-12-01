import QtQuick
import QtQuick.Layouts
import qs.Commons
import qs.Commons as Commons
import qs.Ui

Panel {
  id: root
  ipcTarget: "io.github.igorwarzocha.holdword"
  implicitWidth: microphone.implicitWidth
  implicitHeight: microphone.implicitHeight

  HoldwordBackend {
    id: backend
    panelOpen: root.opened
  }

  BarIconButton {
    id: microphone
    anchors.fill: parent
    bar: root.bar
    text: "󰍬"
    tooltipText: "Holdword"
    Accessible.role: Accessible.Button
    Accessible.name: "Holdword"
    Accessible.onPressAction: root.toggle()
    onPressed: function(button) { if (button === Qt.LeftButton) root.toggle() }
  }

  KeyboardPanel {
    id: picker
    anchorItem: microphone
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: picker.loadedContent
    contentWidth: picker.fittedContentWidth(Style.space(288))
    contentHeight: picker.fittedContentHeight(picker.loadedContentHeight)

    content: FocusScope {
      implicitHeight: contentColumn.implicitHeight
      Keys.onEscapePressed: root.close()

      ColumnLayout {
        id: contentColumn
        width: parent.width
        spacing: Style.spacing.sm

        RowLayout {
          Layout.fillWidth: true
          Layout.minimumHeight: cancelButton.implicitHeight

          Text {
            Layout.fillWidth: true
            text: backend.status === "" ? "Holdword" : backend.statuses[backend.status]
            textFormat: Text.PlainText
            wrapMode: Text.WordWrap
            color: backend.status === "recording" ? Commons.Color.urgent : Commons.Color.popups.text
            font.family: Style.font.family
            font.pixelSize: Style.font.body
            font.bold: true
          }

          PanelActionButton {
            id: cancelButton
            visible: backend.canCancel
            enabled: !backend.changing
            focusable: true
            iconText: "󰅖"
            tooltipText: "Cancel dictation"
            foreground: Commons.Color.popups.text
            hoverColor: Commons.Color.urgent
            Accessible.role: Accessible.Button
            Accessible.name: tooltipText
            Accessible.onPressAction: backend.cancel()
            onClicked: backend.cancel()
          }
        }

        PanelSeparator { Layout.fillWidth: true }

        Repeater {
          model: backend.providers

          delegate: Button {
            required property var modelData
            Layout.fillWidth: true
            leftAlign: true
            focusable: true
            enabled: !backend.changing
            foreground: Commons.Color.popups.text
            selected: backend.provider === modelData.id
            text: modelData.name
            iconText: selected ? "󰄬" : "󰄱"
            Accessible.role: Accessible.RadioButton
            Accessible.name: text
            Accessible.checked: selected
            Accessible.onPressAction: backend.chooseProvider(modelData.id)
            onClicked: backend.chooseProvider(modelData.id)
          }
        }

        PanelSeparator { Layout.fillWidth: true }

        AuthSetup {
          Layout.fillWidth: true
          panelOpen: root.opened
          provider: backend.provider
          program: backend.program
        }

        PanelSeparator { Layout.fillWidth: true }

        VocabularyEditor {
          id: vocabularyEditor
          Layout.fillWidth: true
          savedText: backend.vocabulary
          loaded: backend.vocabularyLoaded
          savingBlocked: backend.changing
          needsRepair: backend.vocabularyError !== ""
          onSaveRequested: draft => backend.saveVocabulary(draft)
          Connections {
            target: backend
            function onVocabularySaved(submitted, saved) {
              vocabularyEditor.acceptSaved(submitted, saved)
            }
          }
        }

        Text {
          Layout.fillWidth: true
          visible: text !== ""
          text: backend.actionError || backend.statusError || backend.providerError || backend.vocabularyError
          textFormat: Text.PlainText
          wrapMode: Text.Wrap
          color: Commons.Color.urgent
          font.family: Style.font.family
          font.pixelSize: Style.font.bodySmall
        }
      }
    }
  }
}
