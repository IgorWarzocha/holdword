#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="${HOME}/.local/bin"
BIN_PATH="${BIN_DIR}/holdword"

mkdir -p "${BIN_DIR}"
WRAPPER="$(mktemp "${BIN_DIR}/.holdword-XXXXXX")"
trap 'rm -f -- "${WRAPPER}"' EXIT
printf '#!/usr/bin/env bash\nexec python3 %q "$@"\n' "${ROOT_DIR}/linux/codex_voice.py" > "${WRAPPER}"
chmod 755 "${WRAPPER}"
mv -fT -- "${WRAPPER}" "${BIN_PATH}"

printf 'Installed %s\n' "${BIN_PATH}"
printf 'See README.md for provider setup and the Hyprland binding.\n'
