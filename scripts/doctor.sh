#!/usr/bin/env bash
# Check the developer setup without activating, installing, or opening a port.
set -euo pipefail

source "$(dirname "$0")/common-idf.sh"

failed=0
os="$(uname -s)"
idf_path="${IDF_PATH:-${PROJECT_ROOT}/.tools/esp-idf}"
idf_tools="${IDF_TOOLS_PATH:-${PROJECT_ROOT}/.tools/idf-tools}"

ok() { printf 'OK  %s\n' "$1"; }
missing() {
  printf 'FIX %s\n    %s\n' "$1" "$2"
  failed=1
}

install_fix() {
  local apt_package="$1" fedora_package="$2" arch_package="$3" mac_command="$4"
  if [[ "$os" == Darwin ]]; then
    printf '%s' "$mac_command"
  elif command -v apt-get >/dev/null; then
    printf 'sudo apt-get install %s' "$apt_package"
  elif command -v dnf >/dev/null; then
    printf 'sudo dnf install %s' "$fedora_package"
  elif command -v pacman >/dev/null; then
    printf 'sudo pacman -S --needed %s' "$arch_package"
  else
    printf 'Install %s with your system package manager and put it on PATH.' "$apt_package"
  fi
}

check_tool() {
  local tool="$1"
  shift
  if command -v "$tool" >/dev/null; then
    ok "${tool} ($(command -v "$tool"))"
  else
    missing "${tool} is missing" "$(install_fix "$@")"
  fi
}

python_ready=false
if command -v python3 >/dev/null && python3 -B -c 'import sys; raise SystemExit(sys.version_info < (3, 10))'; then
  python_ready=true
  ok "$(python3 -B --version)"
else
  missing 'Python 3.10 or newer is required' "$(install_fix 'python3 python3-venv' python3 python 'brew install python')"
fi
check_tool curl curl curl curl 'brew install curl'
check_tool tar tar tar tar 'brew install gnu-tar'
check_tool git git git git 'xcode-select --install'
check_tool g++ g++ gcc-c++ gcc 'xcode-select --install'

idf_version=''
if [[ -f "$idf_path/tools/idf.py" ]] && command -v git >/dev/null; then
  idf_version="$(git -C "$idf_path" describe --tags --exact-match 2>/dev/null || true)"
fi
if [[ "$idf_version" == "$IDF_REQUIRED_VERSION" ]]; then
  ok "ESP-IDF $idf_version ($idf_path)"
  envs=()
  for candidate in "$idf_tools"/python_env/idf5.5_py*_env; do
    if [[ -d "$candidate" ]]; then envs+=("$candidate"); fi
  done
  if [[ ${#envs[@]} -eq 1 ]] && "${envs[0]}/bin/python" -B -c 'import rich' 2>/dev/null; then
    ok "ESP-IDF Python environment (${envs[0]})"
  else
    printf -v install_idf 'export IDF_TOOLS_PATH=%q\n    %q esp32s3' \
      "${PROJECT_ROOT}/.tools/idf-tools-fresh" "$idf_path/install.sh"
    missing "ESP-IDF needs one working Python environment under $idf_tools" \
      "Put Python 3.12 on PATH, then run in the shell you will build from:
    $install_idf"
  fi
else
  target="$idf_path"
  if [[ -e "$target" ]]; then target="${PROJECT_ROOT}/.tools/esp-idf-${IDF_REQUIRED_VERSION}"; fi
  printf -v install_idf 'git clone --recursive --branch %q https://github.com/espressif/esp-idf.git %q\n    export IDF_PATH=%q IDF_TOOLS_PATH=%q\n    %q esp32s3' \
    "$IDF_REQUIRED_VERSION" "$target" "$target" "$idf_tools" "$target/install.sh"
  missing "Expected ESP-IDF $IDF_REQUIRED_VERSION at $idf_path (found ${idf_version:-none})" "$install_idf"
fi

if [[ "$os" == Linux && "$python_ready" == true ]]; then
  serial_python=python3
  if [[ -z "${PORT:-}" ]] && ! python3 -B -c 'import serial' 2>/dev/null; then
    serial_python="${PROJECT_ROOT}/.venv/bin/python"
  fi
  if [[ -z "${PORT:-}" ]] && ! "$serial_python" -B -c 'import serial' 2>/dev/null; then
    missing 'Serial autodetection needs pyserial' 'Run make bootstrap, or check a known port with make doctor PORT=/dev/ttyACM0 (substitute your UART1 port).'
  elif serial_report="$(PYTHONPATH="${PROJECT_ROOT}/tools/provision" "$serial_python" -B -m spotify_provision --check-port 2>&1)"; then
    ok "$serial_report"
  else
    missing 'Linux UART1 port check' "$serial_report"
  fi
fi

exit "$failed"
