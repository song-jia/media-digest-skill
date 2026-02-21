---
name: media-digest
description: Download, transcribe, and summarize video/podcast URLs into structured Markdown notes. Use when a user provides a URL from Bilibili, Xiaoyuzhou (小宇宙), YouTube, or any yt-dlp-supported platform and wants a summary, key points, or transcript. Triggers on phrases like "总结这个视频", "帮我总结这期播客", "summarize this video", "process this URL", or any request to extract content from a media URL.
compatibility:
  requires:
    - openai-whisper (pip install openai-whisper)
    - yt-dlp (pip install yt-dlp)
    - click, feedparser, requests (pip install click feedparser requests)
---

# Media Digest

Download audio from a media URL, transcribe it with Whisper, classify the content, extract key points, and save a structured Markdown summary — fully automated, no user confirmation required.

## Supported Platforms

- **小宇宙 (Xiaoyuzhou)** — podcast episodes
- **Bilibili** — videos (audio extracted)
- **YouTube** — videos (audio extracted)
- **RSS feeds** — podcast episodes via `--rss` flag
- Any platform supported by `yt-dlp`

## Workflow

### Step 1: Download audio

```bash
cd <project_dir> && source venv/bin/activate
python scripts/fetch.py "<URL>" --output-dir ./cache
```

Note the output file path. For RSS feeds, add `--rss --limit 1`.

### Step 2: Transcribe

```bash
python scripts/transcribe.py "<audio_file>" --model small --output-dir ./transcripts
```

The script prints a log file path. To monitor progress in another terminal:
```bash
tail -f <log_file>
```

Default model is `small`. Use `--model base` for speed, `--model medium` for better accuracy.  
Add `--language en` for English content (default: `zh`).

### Step 3: Read transcript

Read the `.txt` file output by the transcribe step.

### Step 4: Classify and extract key points

Pick the most fitting category:

| Category | Use when content covers |
|---|---|
| `finance-investment` | Investment strategy, stock picks |
| `finance-macro` | Macro economics, policy analysis |
| `finance-industry` | Industry research, sector trends |
| `finance-company` | Company deep-dive, earnings |
| `finance-market` | Market recap, technical analysis |
| `tech` | System architecture, tools, code |
| `business` | Business models, startups, management |
| `general` | Everything else |

Extract based on category:
- **All**: 3–5 core takeaways, key data/numbers, notable quotes
- **Finance**: investment thesis, specific tickers/sectors, risk factors
- **Tech**: architecture decisions, tools used, trade-offs, use cases
- **Business**: business model, market opportunity, competitive landscape

### Step 5: Save Markdown

Save to `./output/YYYY-MM-DD_<slug>.md` using the template below. Save automatically — do not ask the user.

## Output Template

```markdown
# <Title>

**Date**: YYYY-MM-DD  
**Category**: <category>  
**Source**: <platform>  
**URL**: <url>

---

## Core Takeaways

1. ...
2. ...
3. ...

## Key Information

- ...

## <Category-specific section>

[Finance] **Investment thesis**: ... / **Tickers/Sectors**: ... / **Risks**: ...  
[Tech] **Architecture**: ... / **Tools**: ... / **Use cases**: ...  
[Business] **Business model**: ... / **Market**: ... / **Competition**: ...

---

**Transcript**: `transcripts/<filename>.txt`  
**Audio cache**: `cache/<filename>.mp3`

> Auto-generated summary for reference only.[Finance: Not investment advice.]
```

## Scripts

- **`scripts/fetch.py`** — Downloads audio from URLs using yt-dlp or direct HTTP. Run `python scripts/fetch.py --help` for options.
- **`scripts/transcribe.py`** — Transcribes audio with OpenAI Whisper, writing real-time progress to a `.log` file. Requires `PYTHONUNBUFFERED=1` is set automatically. Run `python scripts/transcribe.py --help` for options.

## Dependencies

```bash
pip install openai-whisper yt-dlp click feedparser requests
```

Whisper model files are downloaded automatically on first use (~240 MB for `small`).
