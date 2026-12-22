# media-digest

一个 Agent Skill，可自动下载、转录视频和播客内容，并生成结构化的 Markdown 笔记。兼容所有支持 Agent Skill 协议的工具。

## 功能

给定一个 URL，该 skill 会：

1. 使用 `yt-dlp` 或直接 HTTP 下载音频
2. 本地语音转文字（默认 SenseVoice-Small，可选 Qwen3-ASR / whisper）
3. 自动分类内容（金融、科技、商业、通用）
4. 提取结构化要点
5. 保存 Markdown 摘要——无需手动确认

## 支持平台

- 小宇宙——播客节目
- Bilibili——视频
- YouTube——视频
- RSS 订阅源
- 所有 `yt-dlp` 支持的平台

## 环境要求

### 配置 CUDA 版 PyTorch（可选，但推荐）

Whisper 底层依赖 PyTorch。若你的机器有 NVIDIA GPU，安装 CUDA 版 PyTorch 可显著加速转录。

1. 确认 NVIDIA 驱动正常（能看到显卡信息）：

```bash
nvidia-smi
```

2. 安装 CUDA 版 PyTorch（推荐 `cu121`；不需要单独安装 CUDA Toolkit）：

```bash
pip install --upgrade pip
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
```

3. 验证 CUDA 是否可用：

```bash
python -c "import torch; print('torch', torch.__version__); print('cuda', torch.version.cuda); print('is_available', torch.cuda.is_available()); print('device', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'cpu')"
```

4. 再安装本 skill 的其余依赖（避免 pip 先装 CPU 版 torch）：

**Python 依赖：**
```bash
pip install funasr torchaudio yt-dlp click feedparser requests
# 可选 whisper 回退：pip install openai-whisper
```

参考：PyTorch 官方安装页会给出与你系统匹配的命令：https://pytorch.org/get-started/locally/

**SenseVoice-Small**（约 900 MB）与 fsmn-vad 切分模型首次使用时自动下载（ModelScope）。

可选 `qwen3` 引擎（精度优先，独立 venv 避免依赖冲突）：
```bash
python3 -m venv .media-digest/bench-venvs/qwen
.media-digest/bench-venvs/qwen/bin/pip install qwen-asr
# Qwen/Qwen3-ASR-1.7B 权重（约 4.2 GB）首次使用时自动下载
```

**Whisper 模型**（回退引擎）在首次使用时自动下载：
- `base`（约 74 MB）——最快，精度较低
- `medium`（约 1.5 GB）——默认，速度与精度均衡
- `large`（约 3 GB）——最慢，精度最高

## 安装

### 安装 skill

将 `media-digest` 目录复制到你的项目根目录下的 `.claude/skills/`：

```
.claude/skills/media-digest/
```

也可以全局安装，供所有项目使用。

## 使用方法

直接让 OpenCode 总结一个 URL：

```
总结这期播客：https://www.xiaoyuzhoufm.com/episode/xxx
帮我总结这个视频：https://www.bilibili.com/video/BVxxx
Summarize this video: https://www.youtube.com/watch?v=xxx
```

skill 会自动处理后续所有步骤，并将 `.md` 文件保存到 `.media-digest/output/` 目录。所有输出文件均存放在项目根目录下的 `.media-digest/` 中，不会与项目现有文件冲突：

```
.media-digest/
├── media/        # 下载的音频文件
├── transcripts/  # 转录文本
├── logs/         # Whisper 转录日志
└── output/       # 生成的 Markdown 摘要
```

## 监控转录进度

默认的 SenseVoice 引擎为非自回归模型，CPU 上约 20–50× 实时，1 小时音频约 1–3 分钟完成。每个引擎会把输出写入各自的 `.log` 文件（`_sensevoice.log` / `_qwen3.log` / `_whisper.log`）。在另一个终端中查看进度：

```bash
tail -f .media-digest/logs/*.log
```

## 输出格式

```markdown
# <标题>

**Date**: YYYY-MM-DD
**Category**: tech | finance-* | business | general
**Source**: <平台>
**URL**: <url>

---

## Core Takeaways
...

## Key Information
...

## <分类专项>
...

---

**Transcript**: .media-digest/transcripts/<file>.txt
**Audio**: .media-digest/media/<file>.mp3
**Log**: .media-digest/logs/<file>_<engine>.log
```

## 项目结构

```
media-digest/
├── SKILL.md           # Skill 定义
├── scripts/
│   ├── fetch.py       # 音频下载器
│   ├── transcribe.py  # 转录器（sensevoice/qwen3/whisper 三引擎）
│   └── qwen3_worker.py  # qwen3 引擎的独立 venv 子进程 worker
```

## 许可证

MIT
