#!/bin/zsh -f
set -eu
umask 077
cd -- "${0:A:h}"
fail() { print -u2 -r -- "$1"; exit 1; }
mode="${1:---start}"
case "$mode" in
  --demo) exec /usr/bin/open "$PWD/demo/start.html" ;;
  --help|-h) echo 'Start.command [--check | --prepare | --agent | --demo]'; exit 0 ;;
  --start|--check|--prepare|--agent) ;;
  *) fail '不支持此参数。请运行 ./Start.command --help' ;;
esac
echo 'PhotoDetox  /  iCloud 照片'
[[ "$(uname -s)" == Darwin ]] || fail '扫描需要在用户自己的 Mac 上运行，不能在云端运行。'
major=$(/usr/bin/sw_vers -productVersion)
(( ${major%%.*} >= 15 )) || fail '请使用 macOS 15 或更新版本。'
/usr/bin/xcrun --find swiftc >/dev/null 2>&1 && /usr/bin/xcrun swiftc --version >/dev/null 2>&1 || fail '未找到 Swift。请先安装 Apple 命令行工具（xcode-select --install）。'
[[ -w . ]] || fail '请将项目解压到可写的本机文件夹后重试。'
unset PYTHONPATH PYTHONHOME VIRTUAL_ENV
runtime="$PWD/.photodetox"
venv="$runtime/env"
py="$venv/bin/python"
export UV_PYTHON_INSTALL_DIR="$runtime/python" UV_CACHE_DIR="$runtime/cache" UV_NO_CONFIG=1
stamp=$(/usr/bin/shasum -a 256 requirements.txt)
ready() {
  [[ -x "$py" && -f "$runtime/ready" && "$(<"$runtime/ready")" == "$stamp" ]] &&
  "$py" -EsB -c 'import sys, cloud, photodetox; from pyicloud.services.photos.service import record_field_value; assert sys.version_info[:2]==(3,12)' >/dev/null 2>&1
}
python312="$(command -v python3.12 || true)"
uvbin="$(command -v uv || true)"
if [[ -x "$runtime/tools/bin/uv" ]]; then uvbin="$runtime/tools/bin/uv"; fi
if ! ready; then
  if [[ "$mode" == --check ]]; then
    echo 'SETUP_NEEDED · 首次启动将自动准备 Python 3.12 和依赖。'
    exit 0
  fi
  echo '正在准备运行环境，首次启动需要联网。'
  mkdir -p "$runtime"
  if [[ -n "$python312" && ( ! -f "$runtime/managed" || ! -x "$py" ) ]]; then
    "$python312" -I -m venv "$venv" || fail '创建项目环境失败。请检查 Python 3.12。'
    "$py" -I -m pip install -q --disable-pip-version-check --only-binary=:all: -r requirements.txt || fail '依赖安装失败，请检查网络后重试。'
  else
    if [[ -z "$uvbin" ]]; then
      /usr/bin/python3 -I -m pip install -q --disable-pip-version-check --only-binary=:all: --no-cache-dir --target "$runtime/tools" uv==0.14.0 || fail '自动准备工具失败。可安装 Python 3.12 后重试。'
      uvbin="$runtime/tools/bin/uv"
    fi
    touch "$runtime/managed"
    if [[ ! -x "$py" ]]; then
      "$uvbin" venv --python 3.12 --managed-python --no-project "$venv" || fail '无法下载 Python 3.12。请检查网络，或在新解压的目录用 Python 3.12 启动。'
    fi
    "$uvbin" pip install --python "$py" --only-binary :all: -q -r requirements.txt || fail '依赖安装失败，请检查网络后重试。'
  fi
  print -r -- "$stamp" > "$runtime/ready"
  ready || fail '依赖检查失败，请在新解压的目录重试。'
fi
vision_stamp="$(/usr/bin/shasum -a 256 fast_vision.swift) $(uname -m) $(/usr/bin/xcrun swiftc --version 2>/dev/null)"
if [[ ! -x "$runtime/vision" || ! -f "$runtime/vision.version" || "$(<"$runtime/vision.version")" != "$vision_stamp" ]]; then
  if [[ "$mode" == --check ]]; then
    echo 'SETUP_NEEDED · 尚需准备图像分析工具。'
    exit 0
  fi
  echo '正在准备 Mac 图像分析工具，首次编译请稍候。'
  /usr/bin/xcrun swiftc -module-cache-path "$runtime/swift-cache" -O fast_vision.swift -o "$runtime/vision-$$" || fail '图像工具编译失败，请检查 Apple 命令行工具版本。'
  mv "$runtime/vision-$$" "$runtime/vision"
  print -r -- "$vision_stamp" > "$runtime/vision.version"
fi
case "$mode" in
  --check|--prepare) echo 'READY · 环境已就绪，未登录。'; exit 0 ;;
  --agent|--start) exec "$py" -EsB web_start.py ;;
esac
