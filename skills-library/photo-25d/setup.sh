#!/usr/bin/env bash
# 装深度模型（Depth Anything V2 Small，Apache-2.0，99MB）和独立的 Python 环境，一次约 1 分钟
set -euo pipefail
HOME_DIR="${PHOTO25D_HOME:-$HOME/.local/share/photo-25d}"; mkdir -p "$HOME_DIR"
[ -x "$HOME_DIR/venv/bin/python" ] || python3 -m venv "$HOME_DIR/venv"
"$HOME_DIR/venv/bin/python" -m pip install -q --disable-pip-version-check onnxruntime numpy opencv-python-headless
M="$HOME_DIR/dav2s.onnx"; SUM=afb6a5c28f3b6bf1618c6e43f02073ef9dfdc70e937502d51603e57b0a1df10c
if ! echo "$SUM  $M" | sha256sum -c --status 2>/dev/null; then
  curl -fL --retry 2 -o "$M.part" https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model.onnx
  echo "$SUM  $M.part" | sha256sum -c --status || { echo "模型校验不对，停止"; rm -f "$M.part"; exit 1; }
  mv "$M.part" "$M"
fi
echo "好了。运行：$HOME_DIR/venv/bin/python photo25d.py 照片.jpg 输出.mp4"
