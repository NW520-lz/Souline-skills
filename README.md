<div align="center">

# SoulLine Skills

**把图片和视频生成能力接入你的 AI Agent**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![Agent Skills](https://img.shields.io/badge/Agent-Skills-6254d9.svg)](https://agentskills.io/)

[SoulLine 平台](https://api.soulnexus.top) · [快速开始](https://api.soulnexus.top/docs/quick-start) · [视频 API 文档](https://api.soulnexus.top/docs/video)

</div>

SoulLine Skills 将 [SoulLine](https://api.soulnexus.top) 的图像与视频生成 API 封装为可移植的 Agent Skill，帮助 Codex、Muse 和其他可运行 Python 的 AI Agent 查询可用模型、准备创作任务、提交生成以及取回成品。

SoulLine Skills is an open-source Agent Skill for discovering available models and generating images or videos through the SoulLine platform. It includes a Python CLI, adapters, and reusable job examples.

## 功能

| 能力 | 说明 |
| --- | --- |
| 模型发现 | 使用当前账号查询 `/v1/models`，核对实际可用的模型 ID。 |
| 文生图 | Nano Banana Pro 文生图，统一保存为 PNG。 |
| 文生视频 | 根据具体模型选择视频接口，异步轮询并下载 MP4。 |
| 参考素材 | 按模型和档案绑定本地图片、视频或音频，通过平台临时存储上传。 |
| 任务恢复 | 异步提交后保留任务 ID，中断时取回已有结果。 |
| 任务预览 | 本地预览提示词、参数、参考素材和输出位置，确认后再提交生成。 |

```mermaid
flowchart LR
    A[AI Agent] --> B[SoulLine Skill]
    B --> C[查询模型与预览任务]
    C --> D[SoulLine API]
    D --> E[生成图片或视频]
    E --> F[保存 PNG / MP4]
    D --> G[异步任务 ID]
    G --> B
```

## 1. 获取 API Key

1. 打开 [SoulLine 平台](https://api.soulnexus.top)，注册或登录。
2. 在账户的 API Key/令牌管理中创建自己的密钥，查看模型、可用额度与计费规则。
3. 在 Agent 能执行命令的环境中设置 `SOULLINE_API_KEY`。也可将 Key 存放于安装后的 Skill 目录 `.secrets/api-key`（纯文本）。

Windows PowerShell（当前终端会话）：

```powershell
$env:SOULLINE_API_KEY = 'YOUR_SOULLINE_API_KEY'
```

macOS / Linux：

```bash
export SOULLINE_API_KEY='YOUR_SOULLINE_API_KEY'
```

请用自己的 Key 替换占位符，并保持密钥只在本地/Agent 的密钥管理器中。API Base URL 是 **`https://api.soulnexus.top/v1`**。模型生成费用和账户额度以平台实时显示为准。

## 2. 导入 AI Agent

本仓库的 Skill 目录为 [`soulline-api/`](soulline-api/)，包含 Agent Skills 格式的 `SKILL.md`、Python 脚本和示例。需要 Python 3.9+、网络以及可访问 SoulLine 的 Key；生图需安装 Pillow。

### Codex

在 Codex 对话中发送：

> 请使用 skill-installer 从 https://github.com/NW520-lz/Souline-skills/tree/main/soulline-api 安装 SoulLine Skill，并安装其 requirements.txt。安装完成后告诉我如何设置 SOULLINE_API_KEY。

也可以手动安装，先执行：

```bash
git clone https://github.com/NW520-lz/Souline-skills.git
cd Souline-skills
python -m pip install -r soulline-api/requirements.txt
```

将完整 `soulline-api` 文件夹复制到 Codex 的个人 Skills 目录（当前环境如使用自定义 `CODEX_HOME`，请使用对应目录）：

```powershell
# Windows PowerShell（默认 Codex 目录）
$skillRoot = Join-Path $HOME '.codex/skills'
New-Item -ItemType Directory -Force -Path $skillRoot | Out-Null
Copy-Item -Path './soulline-api' -Destination $skillRoot -Recurse
```

```bash
# macOS / Linux（默认 Codex 目录）
mkdir -p ~/.codex/skills
cp -R soulline-api ~/.codex/skills/
```

已有同名 Skill 时，先检查旧版本再升级。启动新的 Codex 会话，输入 `$soulline-api`，要求查询当前模型。Codex Skills 说明见 [官方文档](https://developers.openai.com/codex/skills)。

### Muse

对于支持 Agent Skills 导入且可执行 Python 的 Muse 版本：

1. 从 GitHub 下载本仓库，解压后找到 `soulline-api` 文件夹。
2. 在 Muse 的 Skills/自定义技能管理入口导入该目录（若要求 ZIP，将整个 `soulline-api` 文件夹压缩，保留 `SKILL.md` 和 `scripts/` 的相对结构）。
3. 确认执行环境有 Python、Pillow、网络，设置 API Key 后让 Muse 读取 `SKILL.md` 并尝试 `models`。

示例指令：

> 使用 soulline-api Skill 查询我当前可用的图像和视频模型，准备一个 5 秒的视频任务，先展示预览和费用信息，等我确认后提交。

如果使用的 Muse 版本没有 Skills 导入入口，可让 Agent 读取本地克隆目录中的 `soulline-api/SKILL.md`，并用终端命令执行脚本。Muse 的具体导入界面随版本而异，本仓库尚未进行 Muse 实机验收。

### Claude Code 与其他 Agent

Claude Code 可将完整 `soulline-api` 目录复制到 `~/.claude/skills/`，开启新会话后请求使用该 Skill。支持 [Agent Skills](https://agentskills.io/) 的其他 Agent 也可以使用自身的 Skill 安装目录或导入功能。通用方式是让 Agent 读取 `soulline-api/SKILL.md`、访问脚本并运行 Python。只上传 `SKILL.md` 文本无法提供本仓库的脚本执行能力。

## 3. 直接运行（无需 Agent）

在仓库根目录执行命令。先安装依赖，再查询账号实际模型：

```bash
python -m pip install -r soulline-api/requirements.txt
python soulline-api/scripts/soulline.py models
```

### 生成一张图

复制或编辑 `soulline-api/examples/image.json`，指定提示词、模型、尺寸和输出文件。

```bash
python soulline-api/scripts/soulline.py preview soulline-api/examples/image.json
python soulline-api/scripts/soulline.py run soulline-api/examples/image.json
```

示例会生成 `soulline-api/examples/outputs/observatory.png`。当前脚本支持 `Nano-Banana-pro`（文本输入），尺寸 `1024x1024`、`1536x1024`、`1024x1536`。

### 生成一段视频

查看 [`video.json`](soulline-api/examples/video.json)，根据 [视频模型分组](https://api.soulnexus.top/api/docs/video-models) 与 [视频 API 文档](https://api.soulnexus.top/docs/video) 修改模型、时长、画幅和档案参数。示例参数需符合当前模型规则后方可提交。

```bash
python soulline-api/scripts/soulline.py preview soulline-api/examples/video.json
python soulline-api/scripts/soulline.py run soulline-api/examples/video.json
```

成功后文件保存至 `soulline-api/examples/outputs/observatory.mp4`。如果异步生成中途退出，保留原 job 文件与输出文件旁的 `.task.json`，重新执行：

```bash
python soulline-api/scripts/soulline.py collect soulline-api/examples/video.json
```

添加图片参考时，可复制 [`video-reference.json`](soulline-api/examples/video-reference.json)，在同一 job 目录中放入已授权的参考图片，修改对应绑定并先执行预览。文件通过 SoulLine 的 [临时文件存储](https://api.soulnexus.top/docs/file-storage) 上传。

`preview` 只检查本地请求。`run` 会提交生成，可能消耗额度。保留同一个 job 的输出路径与任务记录以恢复异步任务。如果没有任务记录但提交状态不明确，先核对平台任务历史。意外终止时可能遗留 `.run.lock`，确认之前的进程已结束并核对平台任务状态后再清理锁文件。

## 4. 模型与接口

| Profile | 调用路径（相对于 `/v1`） | 输入 |
| --- | --- | --- |
| 图片 `Nano-Banana-pro` | `/images/generations` | 文本 |
| 图片 `Midjourney写实`（历史适配） | `/videos` | 文本、`3:2` |
| 视频 `standard` | `/videos` | 文本 |
| 视频 `media` | `/videos` | 文本及模型支持的图片/视频/音频 |
| 视频 `multi_reference` | `/videos` 或 `/video/generations` | 文本和图片，按引用张数选择路由 |
| 视频 `fixed_30s` | `/videos` | 30 秒档案、JPG/PNG 引用 |

2026-12-20 用现有账户核对，`Nano-Banana-pro`、`Seedance2.5特价满参`、`Seedance2.5特惠满血`、`Seedance2.6专线3` 可见，后面三个列于 `multi_reference` 分组。账户列表出现 `Midjourney`，旧名称 `Midjourney写实` 未出现，其端点兼容性仍需核实后再使用。模型随账户权限、平台配置与时间变化，此次验证仅查询目录与离线预览，未发起付费生成。

## 5. 贡献和开源协议

欢迎通过 Issue 反馈模型适配问题，通过 Pull Request 提交改进。请提供可复现的模型名称、接口路径、参数结构和脱敏错误信息。

代码与本仓库文档采用 [MIT License](LICENSE)，允许使用、复制、修改、再分发及商业使用，需保留原始版权与许可声明。SoulLine 平台 API 服务、模型授权、使用额度及生成内容的权利仍以各自服务条款为准。

**体验平台** · [https://api.soulnexus.top](https://api.soulnexus.top)
