# Kimi Code Usage

macOS 菜单栏应用，实时显示 Kimi Code 的 **Plan 用量 / 频限明细**，以及本地 Token 消耗统计。现在新增了独立的**仪表盘窗口**，数据可视化更完整。

## 功能

### 菜单栏
- 显示最紧张的限额百分比（Plan 本周 / 频限 / 本地上下文），超过 85% 会加 `!`
- 右键菜单：打开仪表盘、刷新、退出
- 双击菜单栏图标也可打开仪表盘

### 仪表盘窗口
- **Plan 用量**：本周、总套餐额度的进度条
- **频限明细**：各时间窗口的已用 / 上限 / 剩余 / 重置时间
- **本地用量**：本周、今日、当前会话上下文的进度条
- **最近 7 天 Token 趋势图**：柱状图
- 每 30 秒自动刷新

## 数据来源

- **Plan / 频限**：`https://www.kimi.com/apiv2/kimi.gateway.billing.v1.BillingService/GetUsages`
- **本地统计**：
  - `~/.kimi/config.toml`：模型配置和上下文限额
  - `~/.kimi/sessions/*/wire.jsonl`：各会话的 Token 使用记录
  - `~/.kimi/kimi.json`：工作目录映射

## 快速开始

### 1. 配置 Kimi 凭证

**你的 `authorization` 和 `cookie` 是敏感信息，不要提交到 Git。**

凭证放在 macOS 标准位置：

```bash
mkdir -p "$HOME/Library/Application Support/KimiCodeUsage"
cp config.example.toml "$HOME/Library/Application Support/KimiCodeUsage/config.toml"
```

编辑该文件：

```bash
open "$HOME/Library/Application Support/KimiCodeUsage/config.toml"
```

填入浏览器 Network 面板里 `GetUsages` 请求对应的字段：

```toml
[billing]
enabled = true
authorization = "Bearer YOUR_TOKEN_HERE"
cookie = "YOUR_COOKIE_STRING_HERE"
device_id = "YOUR_DEVICE_ID"
session_id = "YOUR_SESSION_ID"
shield_data = "YOUR_SHIELD_DATA"
traffic_id = "YOUR_TRAFFIC_ID"
```

### 2. 获取 .app

#### 方案 A：直接运行已打包好的

```bash
open "/Users/wangyuyang/wyyWorkspace/kimi-code-usage-menubar/dist/Kimi Code Usage.app"
```

然后把它拖到 **应用程序** 文件夹即可。

#### 方案 B：自己重新打包

```bash
cd /Users/wangyuyang/wyyWorkspace/kimi-code-usage-menubar
./build_app.sh
```

打包完成后会生成 `dist/Kimi Code Usage.app`，拖到 **应用程序** 文件夹。

> 首次双击打开可能会提示“无法打开”，去 **系统设置 → 隐私与安全性** 里允许即可。

### 3. 打开仪表盘

启动后，**右键点击菜单栏图标**，选择「📊 打开仪表盘」，或**双击菜单栏图标**。

## 开发模式

```bash
cd /Users/wangyuyang/wyyWorkspace/kimi-code-usage-menubar
./run.sh
```

## 开机自启

1. 打开 **系统设置 → 通用 → 登录项**
2. 点击 **+**，选择 **应用程序 → Kimi Code Usage**

## 项目结构

```
kimi-code-usage-menubar/
├── app.py                 # PyQt6 菜单栏 + 仪表盘入口
├── dashboard.py           # PyQt6 仪表盘窗口
├── billing.py             # 调用 Kimi 计费接口
├── usage.py               # 解析 Kimi CLI 本地会话数据
├── setup.py               # py2app 打包配置
├── build_app.sh           # 一键打包脚本
├── assets/                # 应用图标
│   ├── generate_icon.py
│   ├── icon.png
│   └── icon.icns
├── config.toml            # 开发用凭证（已被 gitignore）
├── config.example.toml    # 凭证配置模板
├── requirements.txt       # 依赖
├── run.sh                 # 命令行启动脚本
└── README.md              # 本文件
```

## 安全提示

- `config.toml` 和 `~/Library/Application Support/KimiCodeUsage/config.toml` 包含登录凭证，**切勿分享、提交到公共仓库**
- 项目 `.gitignore` 已忽略 `config.toml`
- 如果 token 过期，需要重新从浏览器 `GetUsages` 请求复制更新

## 备注

- 仅支持 macOS（依赖 PyQt6 / py2app）
- Plan 与本地数据均每 30 秒自动刷新
- 应用为纯菜单栏形态，不显示 Dock 图标
