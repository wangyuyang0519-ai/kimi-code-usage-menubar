#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV_DIR="$SCRIPT_DIR/.venv"
CONFIG_FILE="$SCRIPT_DIR/config.toml"

if [[ ! -f "$CONFIG_FILE" && ! -f "$HOME/Library/Application Support/KimiCodeUsage/config.toml" ]]; then
    echo "错误：找不到配置文件"
    echo "请先复制配置模板并填入你的 Kimi 凭证："
    echo "  mkdir -p \"$HOME/Library/Application Support/KimiCodeUsage\""
    echo "  cp $SCRIPT_DIR/config.example.toml \"$HOME/Library/Application Support/KimiCodeUsage/config.toml\""
    echo "然后编辑该文件填入 authorization、cookie 等字段。"
    exit 1
fi

if [[ ! -d "$VENV_DIR" ]]; then
    echo "正在创建虚拟环境..."
    python3 -m venv "$VENV_DIR"
fi

if ! "$VENV_DIR/bin/python" -c "import PyQt6" 2>/dev/null; then
    echo "正在安装依赖..."
    "$VENV_DIR/bin/pip" install -r "$SCRIPT_DIR/requirements.txt"
fi

exec "$VENV_DIR/bin/python" "$SCRIPT_DIR/app.py"
