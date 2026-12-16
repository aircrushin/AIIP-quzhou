#!/bin/zsh
set -euo pipefail

ROOT_DIR="${0:A:h:h}"
APP_NAME="衢有礼内容工坊"
EXEC_NAME="QuYouliStudio"
BUNDLE_ID="com.quzhou.quyouli.studio"
APP_VERSION="0.1.0"
OUTPUT_DIR="$ROOT_DIR"
SKIP_WEB_BUILD=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --output-dir)
      [[ $# -ge 2 ]] || { print -u2 -- "--output-dir 需要指定目录路径"; exit 1; }
      OUTPUT_DIR="$2"
      shift 2
      ;;
    --skip-web-build)
      SKIP_WEB_BUILD=1
      shift
      ;;
    -h|--help)
      cat <<'EOF'
Usage: scripts/build_macos_app.sh [--output-dir <dir>] [--skip-web-build]

Builds the native macOS Swift + WKWebView app bundle: 衢有礼内容工坊.app
EOF
      exit 0
      ;;
    *)
      print -u2 -- "未知参数: $1"
      exit 1
      ;;
  esac
done

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$HOME/Library/pnpm:$PATH"
if [[ -s "$HOME/.nvm/nvm.sh" ]] && ! command -v pnpm >/dev/null; then
  source "$HOME/.nvm/nvm.sh" || true
fi

[[ "$(uname -s)" == "Darwin" ]] || { print -u2 -- "仅支持在 macOS 上构建 .app 桌面端。"; exit 1; }
command -v swiftc >/dev/null || { print -u2 -- "缺少 swiftc，请安装 Xcode Command Line Tools。"; exit 1; }
command -v iconutil >/dev/null || { print -u2 -- "缺少 iconutil，请安装 Xcode Command Line Tools。"; exit 1; }

if [[ $SKIP_WEB_BUILD -eq 0 ]]; then
  WEB_WATCH_PATHS=("$ROOT_DIR/web/src" "$ROOT_DIR/web/index.html" "$ROOT_DIR/web/package.json" "$ROOT_DIR/web/pnpm-lock.yaml")
  [[ -f "$ROOT_DIR/web/vite.config.ts" ]] && WEB_WATCH_PATHS+=("$ROOT_DIR/web/vite.config.ts")
  if [[ ! -f "$ROOT_DIR/web/dist/index.html" ]] || [[ -n $(find "${WEB_WATCH_PATHS[@]}" -newer "$ROOT_DIR/web/dist/index.html" -print -quit) ]]; then
    command -v pnpm >/dev/null || { print -u2 -- "构建前端需要 pnpm，请先安装 Node.js 22+ 与 pnpm。"; exit 1; }
    print -- "[1/4] 构建前端界面 (web/dist)..."
    pnpm --dir "$ROOT_DIR/web" build
  else
    print -- "[1/4] 前端构建产物已最新，跳过构建。"
  fi
else
  print -- "[1/4] 跳过前端构建 (--skip-web-build)。"
fi

APP_BUNDLE="$OUTPUT_DIR/${APP_NAME}.app"
TMP_BUILD="$(mktemp -d /tmp/quyouli-desktop-build.XXXXXX)"
trap 'rm -rf "$TMP_BUILD"' EXIT

STAGED_BUNDLE="$TMP_BUILD/${APP_NAME}.app"
CONTENTS_DIR="$STAGED_BUNDLE/Contents"
MACOS_DIR="$CONTENTS_DIR/MacOS"
RESOURCES_DIR="$CONTENTS_DIR/Resources"

mkdir -p "$MACOS_DIR" "$RESOURCES_DIR"

print -- "[2/4] 生成 macOS 应用图标 (AppIcon.icns)..."
ICONSET_DIR="$TMP_BUILD/AppIcon.iconset"
mkdir -p "$ICONSET_DIR"
PYTHON_BIN="$ROOT_DIR/.venv/bin/python"
[[ -x "$PYTHON_BIN" ]] || PYTHON_BIN="$(command -v python3)"

ICON_SRC="$ROOT_DIR/assets/avatar/quyouli_real.png"
[[ -f "$ICON_SRC" ]] || ICON_SRC="$ROOT_DIR/assets/avatar/quyouli_portrait.png"
[[ -f "$ICON_SRC" ]] || { print -u2 -- "未找到头像图标源文件: assets/avatar/quyouli_real.png"; exit 1; }
"$PYTHON_BIN" -c "import PIL" >/dev/null 2>&1 || { print -u2 -- "缺少 Pillow 依赖，请先在 .venv 中安装项目依赖。"; exit 1; }

"$PYTHON_BIN" - "$ICON_SRC" "$ICONSET_DIR" <<'PY'
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps

src_path = Path(sys.argv[1])
iconset_dir = Path(sys.argv[2])

img = Image.open(src_path).convert('RGBA')
w, h = img.size
# Focus upper-center portrait of Xiaoli for a balanced square app icon.
side = min(w, h)
left = (w - side) // 2
top = max(0, int((h - side) * 0.14))
cropped = img.crop((left, top, left + side, top + side))

canvas_size = 1024
margin = 84
inner_size = canvas_size - margin * 2
portrait = ImageOps.fit(cropped, (inner_size, inner_size), method=Image.Resampling.LANCZOS)

# macOS squircle-like rounded mask with subtle celadon-gold rim.
mask = Image.new('L', (inner_size, inner_size), 0)
draw_mask = ImageDraw.Draw(mask)
radius = int(inner_size * 0.225)
draw_mask.rounded_rectangle((0, 0, inner_size - 1, inner_size - 1), radius=radius, fill=255)

icon = Image.new('RGBA', (canvas_size, canvas_size), (0, 0, 0, 0))
shadow = Image.new('RGBA', (canvas_size, canvas_size), (0, 0, 0, 0))
sd = ImageDraw.Draw(shadow)
sd.rounded_rectangle(
    (margin, margin + 10, canvas_size - margin, canvas_size - margin + 10),
    radius=radius,
    fill=(12, 24, 24, 52),
)
icon.alpha_composite(shadow)

tile = Image.new('RGBA', (inner_size, inner_size), (0, 0, 0, 0))
tile.paste(portrait, (0, 0), mask)

border_layer = Image.new('RGBA', (inner_size, inner_size), (0, 0, 0, 0))
bd = ImageDraw.Draw(border_layer)
bd.rounded_rectangle(
    (4, 4, inner_size - 5, inner_size - 5),
    radius=max(1, radius - 4),
    outline=(212, 184, 134, 210),
    width=8,
)
tile.alpha_composite(border_layer)
icon.paste(tile, (margin, margin), mask)

sizes = [
    ('icon_16x16.png', 16),
    ('icon_16x16@2x.png', 32),
    ('icon_32x32.png', 32),
    ('icon_32x32@2x.png', 64),
    ('icon_128x128.png', 128),
    ('icon_128x128@2x.png', 256),
    ('icon_256x256.png', 256),
    ('icon_256x256@2x.png', 512),
    ('icon_512x512.png', 512),
    ('icon_512x512@2x.png', 1024),
]
for filename, px in sizes:
    resized = icon.resize((px, px), Image.Resampling.LANCZOS)
    resized.save(iconset_dir / filename, format='PNG')
PY

iconutil -c icns "$ICONSET_DIR" -o "$RESOURCES_DIR/AppIcon.icns"

print -- "[3/4] 编译原生 macOS 应用二进制 (Swift + WKWebView)..."
ARCH="$(uname -m)"
SOURCES=(
  "$ROOT_DIR/desktop/macos/Sources/WorkspaceResolver.swift"
  "$ROOT_DIR/desktop/macos/Sources/BackendSupervisor.swift"
  "$ROOT_DIR/desktop/macos/Sources/StudioWindowController.swift"
  "$ROOT_DIR/desktop/macos/Sources/AppDelegate.swift"
  "$ROOT_DIR/desktop/macos/Sources/main.swift"
)

swiftc \
  -O \
  -swift-version 5 \
  -parse-as-library \
  -target "${ARCH}-apple-macosx13.0" \
  -framework AppKit \
  -framework WebKit \
  -framework Foundation \
  "${SOURCES[@]}" \
  -o "$MACOS_DIR/$EXEC_NAME"

chmod +x "$MACOS_DIR/$EXEC_NAME"

print -- "[4/4] 写入 Info.plist 并进行本机签名..."
ROOT_DIR_XML="$("$PYTHON_BIN" -c 'import html, sys; print(html.escape(sys.argv[1]))' "$ROOT_DIR")"
cat > "$CONTENTS_DIR/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>zh_CN</string>
  <key>CFBundleDisplayName</key>
  <string>${APP_NAME}</string>
  <key>CFBundleExecutable</key>
  <string>${EXEC_NAME}</string>
  <key>CFBundleIconFile</key>
  <string>AppIcon</string>
  <key>CFBundleIdentifier</key>
  <string>${BUNDLE_ID}</string>
  <key>CFBundleInfoDictionaryVersion</key>
  <string>6.0</string>
  <key>CFBundleName</key>
  <string>${APP_NAME}</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>${APP_VERSION}</string>
  <key>CFBundleVersion</key>
  <string>1</string>
  <key>LSApplicationCategoryType</key>
  <string>public.app-category.video</string>
  <key>LSMinimumSystemVersion</key>
  <string>13.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSSupportsAutomaticGraphicsSwitching</key>
  <true/>
  <key>NSPrincipalClass</key>
  <string>NSApplication</string>
  <key>NSMicrophoneUsageDescription</key>
  <string>用于与「衢有礼」AI 数字人进行实时语音对话。</string>
  <key>NSAppTransportSecurity</key>
  <dict>
    <key>NSAllowsLocalNetworking</key>
    <true/>
  </dict>
  <key>QuYouliProjectRoot</key>
  <string>${ROOT_DIR_XML}</string>
</dict>
</plist>
PLIST

if command -v codesign >/dev/null; then
  codesign --force --deep --sign - "$STAGED_BUNDLE" >/dev/null 2>&1 || print -u2 -- "提示：本机 ad-hoc 签名跳过，应用仍可在本地直接运行。"
fi

mkdir -p "$OUTPUT_DIR"
rm -rf "$APP_BUNDLE"
mv "$STAGED_BUNDLE" "$APP_BUNDLE"

print -- ""
print -- "构建完成：$APP_BUNDLE"
print -- "可直接双击打开，或拖入「应用程序」文件夹使用。"
