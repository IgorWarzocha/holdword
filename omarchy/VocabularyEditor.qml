import QtQuick
import QtQuick.Controls as Controls
import QtQuick.Layouts
import qs.Commons
import qs.Commons as Commons
import qs.Ui

ColumnLayout {
  id: root

  required property string savedText
  required property bool loaded
  required property bool savingBlocked
  required property bool needsRepair
  property string previousSavedText: ""
  signal saveRequested(string draft)

  function syncSavedText() {
    if (field.text === previousSavedText) field.text = savedText
    previousSavedText = savedText
  }

  function acceptSaved(submitted, saved) {
    if (field.text === submitted) field.text = saved
  }

  onSavedTextChanged: if (field) syncSavedText()
  Component.onCompleted: syncSavedText()
  spacing: Style.spacing.sm

  RowLayout {
    Layout.fillWidth: true

    Text {
      Layout.fillWidth: true
      text: "Vocabulary"
      color: Commons.Color.popups.text
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      font.bold: true
    }

    PanelActionButton {
      enabled: root.loaded && !root.savingBlocked && (field.text !== root.savedText || root.needsRepair)
      focusable: true
      iconText: "󰄬"
      tooltipText: "Save vocabulary"
      foreground: Commons.Color.popups.text
      Accessible.role: Accessible.Button
      Accessible.name: tooltipText
      Accessible.onPressAction: if (enabled) root.saveRequested(field.text)
      onClicked: root.saveRequested(field.text)
    }
  }

  Item {
    Layout.fillWidth: true
    implicitHeight: Style.space(92)

    BorderSurface {
      anchors.fill: parent
      radius: Style.cornerRadius
      color: Style.controlFill(field.activeFocus, field.hovered, field.color, Commons.Color.accent)
      borderSpec: Border.controlSpec(field.activeFocus ? "focus" : "normal", field.color, Commons.Color.accent)
    }

    Controls.ScrollView {
      anchors.fill: parent
      anchors.margins: Style.space(2)
      contentWidth: availableWidth
      clip: true

      Controls.TextArea {
        id: field
        readOnly: !root.loaded
        background: null
        topPadding: Style.spacing.inputPaddingY
        bottomPadding: topPadding
        leftPadding: Style.spacing.controlPaddingX
        rightPadding: leftPadding
        wrapMode: TextEdit.Wrap
        textFormat: TextEdit.PlainText
        color: Commons.Color.popups.text
        selectionColor: Style.selectionFillFor(color, Commons.Color.accent)
        selectedTextColor: color
        placeholderTextColor: Qt.darker(color, 1.6)
        placeholderText: "One word or phrase per line"
        font.family: Style.font.family
        font.pixelSize: Style.font.body
        Accessible.name: "Gemini and Grok vocabulary"
        Keys.onTabPressed: nextItemInFocusChain(true).forceActiveFocus(Qt.TabFocusReason)
        Keys.onBacktabPressed: nextItemInFocusChain(false).forceActiveFocus(Qt.BacktabFocusReason)
      }
    }
  }
}
