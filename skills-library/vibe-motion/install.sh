#!/usr/bin/env bash
# 从上游克隆 vibe-motion 的工具（锁定已读过代码的提交），再链接进 ~/.claude/skills。
# 上游大多没写开源许可，本仓库又是公开的，所以这里只存安装脚本，不存副本。
# 用法：bash skills-library/vibe-motion/install.sh          安装，可重复执行
#       bash skills-library/vibe-motion/install.sh colorize  再装 colorize 需要的 OpenGL 依赖（要 root）
set -u
ROOT="${VIBE_MOTION_DIR:-$HOME/.cache/vibe-motion}"
DEST="$HOME/.claude/skills"
mkdir -p "$ROOT" "$DEST"
failed=0

# get <仓库> <提交> [只取这些目录…]
get() {
  local name=$1 sha=$2 dir="$ROOT/$1"; shift 2
  [ "$(git -C "$dir" rev-parse HEAD 2>/dev/null)" = "$sha" ] && return 0
  if [ ! -d "$dir/.git" ]; then
    git init -q "$dir" && git -C "$dir" remote add origin "https://github.com/vibe-motion/$name.git" || return 1
  fi
  if [ $# -gt 0 ]; then git -C "$dir" sparse-checkout set "$@" || return 1; fi
  git -C "$dir" fetch -q --depth 1 --filter=blob:none origin "$sha" &&
    git -C "$dir" checkout -q --detach "$sha"
}
link() {
  if [ -f "$1/SKILL.md" ]; then ln -sfn "$1" "$DEST/$2" && echo "装好 $2"
  else echo "没装上 $2" >&2; failed=1; fi
}

get dance 11986f6fd1e746648b86e226799c5c121062b3d6
get sound 5cedc7e0fd0f2021221198184c778c50d5228fdd
get fisheye-motion c163ee8c20ffcbba384e792ff0bc26618a392aba
get remotion-code-motion-explainer d93c64393ae4c2a5485a3f8ddf4413c1e6fbe994 references assets/shot-library
get skills f558ec411484b7b20893dff0a1d4408dd386044c colorize perspective-illusion \
  disney-animation-rule-skill fisheye-motion remotion-3d-ticker remotion-candlestick light-spotlight-render

# 上游的渲染脚本写死了 Mac 的显卡接口，在 Linux 上改用软件渲染
if [ "$(uname)" = Linux ]; then
  sed -i 's/--use-angle=metal/--use-angle=swiftshader/' "$ROOT"/skills/perspective-illusion/templates/render*.mjs 2>/dev/null
fi

link "$ROOT/dance" dance
link "$ROOT/sound" sound
link "$ROOT/skills/colorize" colorize
link "$ROOT/skills/perspective-illusion" perspective-illusion
link "$ROOT/skills/disney-animation-rule-skill" disney-animation-rules
link "$ROOT/skills/fisheye-motion" fisheye-motion
# remotion-code-motion-explainer（镜头库）和 3d-ticker、candlestick、light-spotlight 只当素材取用，不装成 skill，免得抢触发。

if [ "${1:-}" = colorize ]; then
  python3 -m pip install -q moderngl numpy Pillow || failed=1
  if [ "$(uname)" = Linux ]; then
    apt-get update -q >/dev/null && apt-get install -y -q libegl1 libgl1 libgl1-mesa-dri >/dev/null || failed=1
    egl="$(ldconfig -p | awk '/libEGL\.so\.1/ {print $NF; exit}')"
    # moderngl 找的是不带版本号的文件名
    if [ -n "$egl" ]; then ln -sf libEGL.so.1 "$(dirname "$egl")/libEGL.so"; else failed=1; fi
  fi
fi
exit $failed
