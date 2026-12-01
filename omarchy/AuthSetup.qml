import QtQuick
import QtQuick.Layouts
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

ColumnLayout {
  id: root

  required property bool panelOpen
  required property string provider
  required property string program
  readonly property bool supportsKey: provider === "gemini" || provider === "grok"
  readonly property bool usesEnvironment: state === "environment" || state === "invalid-environment"
  readonly property bool hasCredentials: ["saved", "environment", "codex", "pi", "pi-key", "grok-build",
    "grok-build-cursor"].includes(state)
  readonly property bool showKeyField: supportsKey && !usesEnvironment && state !== ""
    && (editKey || !hasCredentials)
  readonly property color foreground: Commons.Color.popups.text
  property string state: ""
  property bool editKey: false
  property string error: ""
  property string operation: ""
  property string requestedProvider: ""
  property string pendingKey: ""

  visible: provider !== ""
  spacing: Style.spacing.sm

  function reset() {
    keyField.clear()
    editKey = false
    error = ""
    state = ""
    check()
  }

  function check() {
    if (!panelOpen || provider === "" || operation !== "") return
    error = ""
    operation = "check"
    requestedProvider = provider
    runner.stdinEnabled = false
    runner.exec(["/usr/bin/timeout", "6s", "python3", "-B", program, "auth-status", provider])
  }

  function save() {
    if (!showKeyField || operation !== "" || keyField.text.trim() === "") return
    error = ""
    operation = "save"
    requestedProvider = provider
    pendingKey = keyField.text
    runner.stdinEnabled = true
    runner.exec(["/usr/bin/timeout", "6s", "python3", "-B", program, provider + "-key", "--stdin"])
  }

  function toggleKeyEditor() {
    editKey = !editKey
    if (editKey) keyField.forceActiveFocus()
    else keyField.clear()
  }

  function completed(code) {
    const job = operation
    const checkedProvider = requestedProvider
    operation = ""
    pendingKey = ""
    if (!panelOpen || job === "") return
    if (checkedProvider !== provider) {
      Qt.callLater(check)
      return
    }
    if (job === "check") {
      const value = result.text.trim()
      state = code === 0 && ["missing", "saved", "environment", "invalid-saved",
        "invalid-environment", "codex", "pi", "pi-key", "grok-build", "grok-build-cursor", "grok-build-expired",
        "grok-build-foreign", "unavailable"].includes(value) ? value : "unavailable"
    } else if (code === 0) {
      keyField.clear()
      editKey = false
      state = "saved"
      Qt.callLater(check)
    } else {
      error = errors.text.trim().replace(/^error: /, "") || "Could not save the API key."
    }
  }

  onProviderChanged: if (keyField) reset()
  onPanelOpenChanged: if (keyField) reset()
  Component.onCompleted: check()

  Process {
    id: runner
    stdout: StdioCollector { id: result }
    stderr: StdioCollector { id: errors }
    onStarted: {
      if (root.operation !== "save") return
      write(root.pendingKey)
      root.pendingKey = ""
      stdinEnabled = false
    }
    onExited: code => root.completed(code)
    onRunningChanged: if (!running && root.operation !== "") root.completed(-1)
  }

  RowLayout {
    Layout.fillWidth: true

    Text {
      Layout.fillWidth: true
      textFormat: Text.PlainText
      wrapMode: Text.WordWrap
      text: {
        switch (root.state) {
        case "saved": return "API key saved"
        case "environment": return "API key from session"
        case "invalid-environment": return "Invalid session API key"
        case "invalid-saved": return "Invalid saved API key"
        case "codex": return "Codex sign-in found"
        case "pi": return root.provider === "codex" ? "Pi Codex sign-in found" : "Pi xAI sign-in found"
        case "pi-key": return "Pi xAI API key found"
        case "grok-build": return "Grok Build xAI sign-in found"
        case "grok-build-cursor": return "Grok Build sign-in found"
        case "grok-build-expired": return "Grok Build sign-in expired"
        case "grok-build-foreign": return "Unsupported Grok Build sign-in"
        case "missing":
          if (root.provider === "codex") return "No Codex sign-in"
          if (root.provider === "grok") return "No Grok sign-in or API key"
          return "No Gemini API key"
        case "unavailable": return "Could not check credentials"
        default: return "Checking credentials"
        }
      }
      color: root.state === "" || root.hasCredentials ? root.foreground : Commons.Color.urgent
      font.family: Style.font.family
      font.pixelSize: Style.font.body
      font.bold: true
    }

    PanelActionButton {
      visible: root.supportsKey && root.hasCredentials && !root.usesEnvironment
      enabled: root.operation === ""
      focusable: true
      foreground: root.foreground
      iconText: root.editKey ? "󰅖" : "󰏫"
      tooltipText: root.editKey ? "Cancel key edit" : "Add or replace API key"
      Accessible.role: Accessible.Button
      Accessible.name: tooltipText
      Accessible.onPressAction: { if (enabled) root.toggleKeyEditor() }
      onClicked: root.toggleKeyEditor()
    }

    PanelActionButton {
      visible: root.provider !== "gemini" || root.state === "unavailable"
      enabled: root.operation === ""
      focusable: true
      foreground: root.foreground
      iconText: "󰑐"
      tooltipText: "Check credentials again"
      Accessible.role: Accessible.Button
      Accessible.name: tooltipText
      Accessible.onPressAction: { if (enabled) root.check() }
      onClicked: root.check()
    }
  }

  Text {
    Layout.fillWidth: true
    visible: text !== ""
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    text: {
      if (root.state === "invalid-environment")
        return root.provider === "grok" ? "Update XAI_API_KEY in your session." : "Update GOOGLE_API_KEY or GEMINI_API_KEY in your session."
      if (root.state === "" || root.hasCredentials) return ""
      if (root.provider === "codex") return "Run codex login or pi auth login openai-codex."
      if (root.provider === "grok") return "Sign in to Grok Build, run pi auth login xai, or paste an API key."
      return ""
    }
    color: root.foreground
    font.family: Style.font.family
    font.pixelSize: Style.font.bodySmall
  }

  RowLayout {
    Layout.fillWidth: true
    visible: root.showKeyField

    TextField {
      id: keyField
      Layout.fillWidth: true
      enabled: root.operation === ""
      password: true
      foreground: root.foreground
      placeholderText: "Paste API key"
      font.letterSpacing: 0
      inputMethodHints: Qt.ImhHiddenText | Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
      Accessible.name: "API key"
      onAccepted: root.save()
    }

    PanelActionButton {
      enabled: keyField.enabled && keyField.text.trim() !== ""
      foreground: root.foreground
      focusable: true
      iconText: "󰄬"
      tooltipText: "Save API key"
      Accessible.role: Accessible.Button
      Accessible.name: tooltipText
      Accessible.onPressAction: { if (enabled) root.save() }
      onClicked: root.save()
    }
  }

  Text {
    Layout.fillWidth: true
    visible: root.error !== ""
    text: root.error
    textFormat: Text.PlainText
    wrapMode: Text.Wrap
    font.family: Style.font.family
    font.pixelSize: Style.font.bodySmall
    color: Commons.Color.urgent
  }
}
