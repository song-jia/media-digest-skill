# media-digest

An OpenCode skill that automatically downloads, transcribes, and summarizes video and podcast content into structured Markdown notes.

## What it does

Given a URL, the skill will:

1. Download the audio using `yt-dlp` or direct HTTP
2. Transcribe it locally using OpenAI Whisper
3. Auto-classify the content (finance, tech, business, general)
4. Extract structured key points
5. Save a Markdown summary — no confirmation prompts

## Supported platforms

- 小宇宙 (Xiaoyuzhou) — podcast episodes
- Bilibili — videos
- YouTube — videos
- RSS feeds
- Any platform supported by `yt-dlp`

## Requirements

**Python packages:**
```bash
pip install openai-whisper yt-dlp click feedparser requests
```

**Whisper models** are downloaded automatically on first use:
- `small` (~240 MB) — default, good balance of speed and accuracy
- `base` (~74 MB) — faster, lower accuracy
- `medium` (~770 MB) — slower, better accuracy

## Installation

### Install the skill

Download `media-digest.skill` and install it into your OpenCode project:

```
.claude/skills/media-digest/   ← unzip media-digest.skill here
```

Or install globally so all projects can use it.

### Set up scripts

The skill bundles `fetch.py` and `transcribe.py`. Copy them to a location of your choice and configure the default directories inside each script (`DEFAULT_CACHE_DIR`, `DEFAULT_TRANSCRIPTS_DIR`).

## Usage

Simply ask OpenCode to summarize a URL:

```
总结这期播客：https://www.xiaoyuzhoufm.com/episode/xxx
帮我总结这个视频：https://www.bilibili.com/video/BVxxx
Summarize this video: https://www.youtube.com/watch?v=xxx
```

The skill handles the rest automatically and saves a `.md` file to your `output/` directory.

## Monitoring transcription progress

Transcription can take minutes to hours depending on audio length and model size. The skill writes real-time Whisper output to a `.log` file. To watch progress in a separate terminal:

```bash
tail -f transcripts/*_whisper.log
```

## Output format

```markdown
# <Title>

**Date**: YYYY-MM-DD
**Category**: tech | finance-* | business | general
**Source**: <platform>
**URL**: <url>

---

## Core Takeaways
...

## Key Information
...

## <Category-specific section>
...

---

**Transcript**: transcripts/<file>.txt
**Audio cache**: cache/<file>.mp3
```

## Project structure

```
media-digest/
├── SKILL.md           # Skill definition (loaded by OpenCode)
├── scripts/
│   ├── fetch.py       # Audio downloader
│   └── transcribe.py  # Whisper transcriber with real-time log
└── media-digest.skill # Distributable package
```

## License

MIT
