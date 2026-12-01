import QtQuick
import Quickshell.Io

Item {
  id: root

  required property bool panelOpen
  readonly property string program: decodeURIComponent(String(Qt.resolvedUrl("../cli.py")).replace(/^file:\/\//, ""))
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
  readonly property bool changing: queuedAction !== null || (pending !== "" && pending !== "status")
  property string status: ""
  property string provider: ""
  property string statusError: ""
  property string providerError: ""
  property string actionError: ""
  property string vocabulary: ""
  property string vocabularyError: ""
  property bool vocabularyLoaded: false
  property string pending: ""
  property var pendingInput: null
  property var queuedAction: null
  signal vocabularySaved(string submitted, string saved)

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

  function saveVocabulary(draft) {
    run("vocabulary", ["vocabulary", "--set"], draft)
  }

  function run(kind, args, input = null) {
    if (!panelOpen || changing) return
    if (pending !== "") {
      // A poll may briefly hold the CLI lock. Preserve the click and let it
      // run ahead of the next poll instead of disabling the picker on a timer.
      if (kind !== "status") queuedAction = { kind: kind, args: args, input: input }
      return
    }
    if (kind !== "status") actionError = ""
    pending = kind
    pendingInput = input
    cli.stdinEnabled = input !== null
    cli.exec(["/usr/bin/timeout", "8s", "python3", "-B", program].concat(args))
  }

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
    const submitted = pendingInput
    pendingInput = null
    pending = ""
    const detail = errors.text.trim().replace(/^error: /, "")
    if (kind === "status") {
      if (exitCode === 0) {
        try {
          const snapshot = JSON.parse(output.text)
          if (!Object.prototype.hasOwnProperty.call(statuses, snapshot.status)
              || (snapshot.provider !== null && !providers.some(option => option.id === snapshot.provider))
              || typeof snapshot.vocabulary !== "string")
            throw new Error("Unexpected response")
          status = snapshot.status
          provider = snapshot.provider || ""
          providerError = String(snapshot.provider_error || "")
          vocabulary = snapshot.vocabulary
          vocabularyError = String(snapshot.vocabulary_error || "")
          vocabularyLoaded = true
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
        Qt.callLater(() => action.kind === "cancel" ? cancel() : run(action.kind, action.args, action.input))
      }
    } else {
      if (exitCode !== 0) actionError = detail || "Holdword could not complete the action."
      else if (kind === "provider") {
        provider = output.text.trim()
        providerError = ""
      } else if (kind === "vocabulary") {
        const saved = output.text.replace(/\n$/, "")
        vocabularySaved(submitted, saved)
        vocabulary = saved
        vocabularyError = ""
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
    onStarted: {
      if (root.pendingInput !== null) {
        write(root.pendingInput)
        stdinEnabled = false
      }
    }
    stdout: StdioCollector { id: output }
    stderr: StdioCollector { id: errors }
    onExited: function(exitCode) { root.completed(exitCode) }
    onRunningChanged: if (!running && root.pending !== "") root.completed(-1)
  }
}
