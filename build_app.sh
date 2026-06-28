#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV_DIR="$SCRIPT_DIR/.venv"

if [[ ! -d "$VENV_DIR" ]]; then
    echo "创建虚拟环境..."
    python3 -m venv "$VENV_DIR"
fi

if ! "$VENV_DIR/bin/python" -c "import py2app, PIL, PyQt6" 2>/dev/null; then
    echo "安装依赖..."
    "$VENV_DIR/bin/pip" install -r requirements.txt
fi

# Ensure icon exists
if [[ ! -f "$SCRIPT_DIR/assets/icon.icns" ]]; then
    echo "生成应用图标..."
    "$VENV_DIR/bin/python" "$SCRIPT_DIR/assets/generate_icon.py"
fi

# Clean previous build
rm -rf "$SCRIPT_DIR/build" "$SCRIPT_DIR/dist"

# Build .app
echo "正在打包 .app..."
"$VENV_DIR/bin/python" setup.py py2app

APP_PATH="$SCRIPT_DIR/dist/Kimi Code Usage.app"

if [[ -d "$APP_PATH" ]]; then
    echo ""
    echo "✅ 打包完成: $APP_PATH"
    echo ""
    echo "后续步骤："
    echo "1. 把应用拖到 '应用程序' 文件夹"
    echo "2. 首次运行前，把凭证放入 ~/Library/Application Support/KimiCodeUsage/config.toml"
    echo "   cp $SCRIPT_DIR/config.example.toml ~/Library/Application Support/KimiCodeUsage/config.toml"
    echo "3. 编辑该文件填入你的 authorization、cookie 等字段"
    echo "4. 双击 'Kimi Code Usage.app' 启动"
else
    echo "❌ 打包失败，请检查上面的错误信息"
    exit 1
fi
