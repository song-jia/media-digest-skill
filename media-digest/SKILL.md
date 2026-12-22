---
name: media-digest
description: Download, transcribe, and summarize one or more video/podcast URLs into structured Markdown notes. Use when a user provides one or more URLs from Bilibili, Xiaoyuzhou (小宇宙), YouTube, or any yt-dlp-supported platform and wants a summary, key points, or transcript. Triggers on phrases like "总结这个视频", "帮我总结这期播客", "summarize this video", "summarize A and B", "process these URLs", or any request to extract content from media URLs.
compatibility:
  requires:
    - openai-whisper (pip install openai-whisper)
    - yt-dlp (pip install yt-dlp)
    - click, feedparser, requests (pip install click feedparser requests)
---

# Media Digest

Download audio from a media URL, transcribe it with Whisper, classify the content, extract key points, and save a structured Markdown summary — fully automated, no user confirmation required.

> **`$SKILL_DIR`** refers to the base directory of this skill (injected at load time). All script paths use `$SKILL_DIR/scripts/` to distinguish them from any `scripts/` directory in the user's project.

When multiple URLs are provided, process each one independently through the full workflow (Steps 1–5), saving a separate Markdown file per URL. Complete all URLs even if one fails — report failures at the end.

## Supported Platforms

- **小宇宙 (Xiaoyuzhou)** — podcast episodes
- **Bilibili** — videos (audio extracted)
- **YouTube** — videos (audio extracted)
- **RSS feeds** — podcast episodes via `--rss` flag
- Any platform supported by `yt-dlp`

## Workflow

> You can start from any step if prerequisite files already exist. For example, if audio is already downloaded, skip Step 1 and run transcribe directly; if a raw transcript already exists, skip Steps 1–2 and go straight to Step 3 for LLM correction.

### Step 1: Download audio

```bash
cd <project_dir> && source venv/bin/activate
python $SKILL_DIR/scripts/fetch.py "<URL>" --output-dir .media-digest/media
```

Note the output file path. For RSS feeds, add `--rss --limit 1`.

### Step 2: Transcribe

```bash
python $SKILL_DIR/scripts/transcribe.py "<audio_file>" --output-dir .media-digest/transcripts
```

The script prints a log file path. To monitor progress in another terminal:
```bash
tail -f <log_file>
```

Default engine is `sensevoice` (SenseVoice-Small via FunASR): roughly one-third the character error
rate of whisper on Chinese, ~20–50× faster, and it outputs punctuation and number normalization
directly. `--engine qwen3` is the accuracy-first option (runs in the isolated qwen-asr venv);
`--engine whisper --model medium` is the legacy fallback.
Add `--language en` for English content (default: `zh`).

### Step 3: LLM-corrected transcript

Read the raw `.txt` transcript from the transcribe step, then use your language understanding to correct speech-to-text errors while preserving the original meaning and style. `sensevoice`/`qwen3` transcripts already contain punctuation and number normalization — keep those as-is. Focus on:

- **Homophones / phonetic errors**: e.g. 算利族令 → 算力租赁, 深藤 → 昇腾, 質譜 → 智谱, 自結 → 字节
- **Proper nouns and technical terms**: company names, product names, industry jargon
- **Contextual nonsense**: words that don't make sense in context but sound similar to the correct word
- **DO NOT** rewrite sentences, add content, or change the speaker's intent

Present the corrected transcript to the user in a collapsible section:

```
## 逐字稿

<details>
<summary>点击展开完整逐字稿</summary>

[corrected transcript text here]

</details>
```

Then save the corrected transcript as a Markdown file to `.media-digest/output/YYYY-MM-DD_<slug>_transcript.md` using this template:

```markdown
# <Title> - 逐字稿

**Date**: YYYY-MM-DD
**Source**: <platform>
**URL**: <url>
**ASR engine**: <engine / model>
**Transcription time**: <elapsed>

---

[corrected transcript text — use paragraphs, not line-by-line formatting]

---

> 逐字稿由 <engine> (<model>) 转录并经 LLM 纠错，仅供参考。
```

Wait for the transcript to finish rendering before moving to the next step.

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

Save to `.media-digest/output/YYYY-MM-DD_<slug>.md` using the template below. Save automatically — do not ask the user.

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

**Transcript**: `.media-digest/output/YYYY-MM-DD_<slug>_transcript.md`
**Audio**: `.media-digest/media/<filename>.mp3`
**Log**: `.media-digest/logs/<filename>_whisper.log`

> Auto-generated summary for reference only.[Finance: Not investment advice.]
```

## Scripts

Skill scripts are located in `$SKILL_DIR/scripts/` (the `scripts/` directory of this skill, not the project root).

- **`$SKILL_DIR/scripts/fetch.py`** — Downloads audio from URLs using yt-dlp or direct HTTP. Run `python $SKILL_DIR/scripts/fetch.py --help` for options.
- **`$SKILL_DIR/scripts/transcribe.py`** — Transcribes audio with `--engine sensevoice` (default, FunASR in-process), `--engine qwen3` (subprocess via `qwen3_worker.py` in the isolated qwen-asr venv), or `--engine whisper` (CLI fallback). Writes a `.log` file per run. Run `python $SKILL_DIR/scripts/transcribe.py --help` for options.
- **`$SKILL_DIR/scripts/qwen3_worker.py`** — Single-file Qwen3-ASR worker executed inside the qwen-asr venv; prints a JSON summary line to stdout.

## Dependencies

```bash
pip install funasr torchaudio yt-dlp click feedparser requests
# optional whisper fallback: pip install openai-whisper
```

SenseVoice-Small (~900 MB) and the fsmn-vad segmentation model download automatically on first use (ModelScope).

Optional `qwen3` engine (accuracy-first, isolated venv to avoid dependency conflicts):
```bash
python3 -m venv .media-digest/bench-venvs/qwen
.media-digest/bench-venvs/qwen/bin/pip install qwen-asr
# Qwen/Qwen3-ASR-1.7B weights (~4.2 GB) download automatically on first use
```
