#!/bin/zsh
set -e
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/Library/pnpm:$PATH"

fail() { print -u2 -- "$1"; exit 1; }
for cmd in ffmpeg ffprobe; do
  command -v "$cmd" >/dev/null || fail "缺少 $cmd。请安装 Homebrew 的 ffmpeg。"
done
[[ -x '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome' ]] || command -v chromium >/dev/null || command -v google-chrome >/dev/null || fail '请先将 Google Chrome 安装到「应用程序」。'
if [[ ! -x .venv/bin/quzhou-ip ]]; then
  if command -v uv >/dev/null; then
    [[ -x .venv/bin/python ]] || uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python -e .
  else
    python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || fail '请安装 Python 3.10 以上版本或 uv。'
    [[ -x .venv/bin/python ]] || python3 -m venv .venv
    .venv/bin/python -m pip install -e .
  fi
fi
# Finder doesn't load shell profiles. A cached web build still needs the nvm CLI path.
if [[ -s "$HOME/.nvm/nvm.sh" ]] && { ! command -v codex >/dev/null || ! command -v pnpm >/dev/null; }; then
  source "$HOME/.nvm/nvm.sh" || print -u2 '未能加载 nvm，将使用系统 PATH。'
fi
if [[ ! -f web/dist/index.html ]] || [[ -n $(find web/src web/index.html web/package.json web/pnpm-lock.yaml -newer web/dist/index.html -print -quit) ]]; then
  command -v pnpm >/dev/null || fail '首次构建前请安装 Node.js 22.12+ 和 pnpm。'
  pnpm --dir web install --frozen-lockfile
  pnpm --dir web build
fi
print '衢有礼内容工坊：http://127.0.0.1:8765 ，按 Control+C 停止。'
exec .venv/bin/quzhou-ip studio --host 127.0.0.1 --port 8765 --open
