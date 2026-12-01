import QtQuick
import Quickshell.Io

Item {
  id: root

  required property bool panelOpen
  readonly property string program: decodeURIComponent(String(Qt.resolvedUrl("../linux/codex_voice.py")).replace(/^file:\/\//, ""))
  readonly property var providers: [
    { id: "codex", name: "Codex" },
    { id: "gemini", name: "Gemini" },
    { id: "grok", name: "Grok" }
  ]
  readonly property var statuses: ({
    idle: "Ready", recording: "Listening", ready: "Release the hotkey to transcribe",
    transcribing: "Transcribing"
  })
  readonly property bool canCancel: status === "recording" || status === "ready" || status === "transcribing"
  readonly property bool changing: pending !== "" && pending !== "status"
  property string status: ""
  property string provider: ""
  property string statusError: ""
  property string providerError: ""
  property string actionError: ""
  property string pending: ""

  function chooseProvider(id) {
    if (!providers.some(option => option.id === id) || id === provider) return
    run("provider", ["provider", id])
  }

  function cancel() {
    if (canCancel) run("cancel", ["cancel"])
  }

  function refresh() {
    run("status", ["status", "--panel"])
  }

  function run(kind, args) {
    if (!panelOpen || changing) return
    if (pending !== "") {
      // A poll may briefly hold the CLI lock. Preserve the click and let it
      // run ahead of the next poll instead of disabling the picker on a timer.
      if (kind !== "status") queuedAction = { kind: kind, args: args }
      return
    }
    if (kind !== "status") actionError = ""
    pending = kind
    cli.exec(["/usr/bin/timeout", "8s", "python3", "-B", program].concat(args))
  }

  property var queuedAction: null
  onPanelOpenChanged: {
    if (panelOpen) {
      actionError = ""
      refresh()
    } else {
      queuedAction = null
    }
  }

  function completed(exitCode) {
    const kind = pending
    if (kind === "") return
    pending = ""
    const detail = errors.text.trim().replace(/^error: /, "")
    if (kind === "status") {
      if (exitCode === 0) {
        try {
          const snapshot = JSON.parse(output.text)
          if (!Object.prototype.hasOwnProperty.call(statuses, snapshot.status)
              || (snapshot.provider !== null && !providers.some(option => option.id === snapshot.provider)))
            throw new Error("Unexpected response")
          status = snapshot.status
          provider = snapshot.provider || ""
          providerError = String(snapshot.provider_error || "")
          statusError = ""
        } catch (error) {
          status = ""
          statusError = "Could not read Holdword status."
        }
      } else {
        status = ""
        statusError = detail || "Could not read Holdword status."
      }
      if (queuedAction) {
        const action = queuedAction
        queuedAction = null
        Qt.callLater(() => action.kind === "cancel" ? cancel() : run(action.kind, action.args))
      }
    } else {
      if (exitCode !== 0) actionError = detail || "Holdword could not complete the action."
      else if (kind === "provider") {
        provider = output.text.trim()
        providerError = ""
      }
      Qt.callLater(refresh)
    }
  }

  Timer {
    interval: 1200
    repeat: true
    running: root.panelOpen
    onTriggered: root.refresh()
  }

  Process {
    id: cli
    stdout: StdioCollector { id: output }
    stderr: StdioCollector { id: errors }
    onExited: function(exitCode) { root.completed(exitCode) }
    onRunningChanged: if (!running && root.pending !== "") root.completed(-1)
  }
}
