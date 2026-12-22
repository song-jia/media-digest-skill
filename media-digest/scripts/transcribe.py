#!/usr/bin/env python3
"""
transcribe.py - 音频转文字

默认使用 SenseVoice-Small (FunASR) 转录，可选 Qwen3-ASR（精度优先）或 whisper（回退）。

使用方式：
    python transcribe.py <audio_file>
    python transcribe.py <audio_file> --engine qwen3
    python transcribe.py <audio_file> --engine whisper --model medium
    python transcribe.py <audio_file> --output-dir ./transcripts
"""

import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

import click


# 默认输出目录（相对于运行时工作目录，即用户项目根目录）
DEFAULT_TRANSCRIPTS_DIR = Path(".media-digest") / "transcripts"
DEFAULT_LOGS_DIR = Path(".media-digest") / "logs"

# 可用引擎：sensevoice（默认）、qwen3（精度优先）、whisper（回退）
ENGINES = ['sensevoice', 'qwen3', 'whisper']
DEFAULT_ENGINE = 'sensevoice'

WHISPER_MODELS = ['tiny', 'base', 'small', 'medium', 'large']
SENSEVOICE_DEFAULT_MODEL = 'iic/SenseVoiceSmall'
QWEN3_DEFAULT_MODEL = 'Qwen/Qwen3-ASR-1.7B'
# qwen3 引擎跑在独立 venv 里（避免依赖冲突），用环境变量或默认路径定位解释器
QWEN3_PYTHON_ENV = 'QWEN_ASR_PYTHON'
QWEN3_PYTHON_DEFAULT = Path('.media-digest/bench-venvs/qwen/bin/python')

SENSEVOICE_LANGS = {'auto', 'zh', 'en', 'yue', 'ja', 'ko'}
SENSEVOICE_TAG_RE = re.compile(r'<\|[^|]*\|>')
# 我们的 --language 取值 -> Qwen3-ASR 的语言名；未命中的走自动检测
QWEN3_LANGS = {'zh': 'Chinese', 'en': 'English'}


def transcribe_with_sensevoice(
    audio_file: Path,
    output_dir: Path,
    model: str,
    language: str,
    logs_dir: Optional[Path] = None
) -> dict:
    """
    使用 FunASR SenseVoice-Small 转录（进程内调用，非自回归，CPU 上 ~20-50x 实时）

    Returns:
        dict: 包含 text, filepath 等信息
    """
    try:
        from funasr import AutoModel
    except ImportError:
        raise Exception("funasr 未安装，请执行: pip install funasr torchaudio")

    output_dir.mkdir(parents=True, exist_ok=True)
    if logs_dir is None:
        logs_dir = DEFAULT_LOGS_DIR
    logs_dir.mkdir(parents=True, exist_ok=True)

    stem = audio_file.stem
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file = logs_dir / f"{stem}_{timestamp}_sensevoice.log"
    output_file = output_dir / f"{stem}.txt"
    lang = language if language in SENSEVOICE_LANGS else 'auto'

    click.echo(f"正在转录: {audio_file.name}")
    click.echo(f"使用引擎: SenseVoice-Small ({model})")
    click.echo(f"日志文件: {log_file}")

    start_time = datetime.now()
    asr = AutoModel(
        model=model,
        vad_model='fsmn-vad',
        vad_kwargs={'max_single_segment_time': 30000},
        device='cpu',
        disable_update=True,
        disable_pbar=True,
        log_level='ERROR',
    )
    res = asr.generate(
        input=str(audio_file),
        cache={},
        language=lang,
        use_itn=True,
        batch_size_s=300,
        merge_vad=True,
        merge_length_s=15,
    )
    elapsed = datetime.now() - start_time

    text = SENSEVOICE_TAG_RE.sub('', res[0]['text']).strip() if res else ''
    if not text:
        raise Exception("转录结果为空，详见日志: " + str(log_file))

    output_file.write_text(text, encoding='utf-8')
    log_file.write_text(
        f"engine: sensevoice\nmodel: {model}\nlanguage: {lang}\n"
        f"audio: {audio_file}\nelapsed_seconds: {elapsed.total_seconds():.1f}\n"
        f"text_length: {len(text)}\n",
        encoding='utf-8'
    )

    return {
        'source_file': str(audio_file),
        'transcript_file': str(output_file),
        'engine': 'sensevoice',
        'model': model,
        'language': lang,
        'text': text,
        'text_length': len(text),
        'elapsed_seconds': elapsed.total_seconds()
    }


def transcribe_with_qwen3(
    audio_file: Path,
    output_dir: Path,
    model: str,
    language: str,
    logs_dir: Optional[Path] = None
) -> dict:
    """
    使用 Qwen3-ASR 转录（独立 venv 子进程，精度优先，速度约 5x 实时）

    解释器查找顺序：环境变量 QWEN_ASR_PYTHON -> .media-digest/bench-venvs/qwen/bin/python
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    if logs_dir is None:
        logs_dir = DEFAULT_LOGS_DIR
    logs_dir.mkdir(parents=True, exist_ok=True)

    py = os.environ.get(QWEN3_PYTHON_ENV) or ''
    if not py or not Path(py).exists():
        if QWEN3_PYTHON_DEFAULT.exists():
            py = str(QWEN3_PYTHON_DEFAULT)
        else:
            raise Exception(
                "未找到 qwen-asr 环境。请创建独立 venv 并安装:\n"
                "  python3 -m venv .media-digest/bench-venvs/qwen\n"
                "  .media-digest/bench-venvs/qwen/bin/pip install qwen-asr\n"
                f"或用环境变量 {QWEN3_PYTHON_ENV} 指定解释器路径"
            )

    stem = audio_file.stem
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file = logs_dir / f"{stem}_{timestamp}_qwen3.log"
    output_file = output_dir / f"{stem}.txt"

    # 默认模型 ID 时优先用本地已下载的权重目录，避免走网络
    local_weights = Path('.media-digest/models/Qwen3-ASR-1.7B')
    if model == QWEN3_DEFAULT_MODEL and (local_weights / 'config.json').exists():
        model = str(local_weights)

    worker = Path(__file__).parent / 'qwen3_worker.py'
    cmd = [
        py, str(worker),
        str(audio_file),
        '--model', model,
        '--output', str(output_file),
    ]
    if language in QWEN3_LANGS:
        cmd += ['--language', QWEN3_LANGS[language]]

    click.echo(f"正在转录: {audio_file.name}")
    click.echo(f"使用引擎: Qwen3-ASR ({model})")
    click.echo(f"解释器: {py}")
    click.echo(f"日志文件: {log_file}")
    click.echo("监控命令: tail -f " + str(log_file))
    click.echo("")

    env = os.environ.copy()
    env['PYTHONUNBUFFERED'] = '1'

    start_time = datetime.now()
    with open(log_file, 'w', encoding='utf-8') as lf:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            env=env,
            bufsize=1
        )
        last_line = ''
        for line in process.stdout:
            lf.write(line)
            lf.flush()
            if line.strip():
                last_line = line.strip()
        process.wait()
    elapsed = datetime.now() - start_time

    if process.returncode != 0:
        raise Exception(f"转录失败，详见日志: {log_file}")
    if not output_file.exists():
        raise Exception("转录完成但找不到输出文件")

    text = output_file.read_text(encoding='utf-8')

    return {
        'source_file': str(audio_file),
        'transcript_file': str(output_file),
        'engine': 'qwen3',
        'model': model,
        'language': language,
        'text': text,
        'text_length': len(text),
        'elapsed_seconds': elapsed.total_seconds()
    }


def transcribe_with_whisper(
    audio_file: Path,
    output_dir: Path,
    model: str = 'medium',
    language: str = 'zh',
    logs_dir: Optional[Path] = None
) -> dict:
    """
    使用 openai-whisper 转录（回退引擎，自回归，速度慢且中文错字率高）
    """
    if not shutil.which('whisper'):
        raise Exception("未找到 whisper CLI，请安装: pip install openai-whisper")

    output_dir.mkdir(parents=True, exist_ok=True)
    if logs_dir is None:
        logs_dir = DEFAULT_LOGS_DIR
    logs_dir.mkdir(parents=True, exist_ok=True)

    stem = audio_file.stem
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file = logs_dir / f"{stem}_{timestamp}_whisper.log"

    cmd = [
        'whisper',
        str(audio_file),
        '--model', model,
        '--language', language,
        '--output_dir', str(output_dir),
        '--output_format', 'txt',
        '--verbose', 'True'
    ]

    click.echo(f"正在转录: {audio_file.name}")
    click.echo(f"使用引擎: whisper ({model})")
    click.echo("提示：whisper 为回退引擎，速度慢、中文错字率高，建议改用默认的 sensevoice 引擎")
    click.echo(f"日志文件: {log_file}")
    click.echo("监控命令: tail -f " + str(log_file))
    click.echo("")

    env = os.environ.copy()
    env['PYTHONUNBUFFERED'] = '1'
    # Windows 控制台常见默认编码为 gbk。强制 whisper 子进程用 UTF-8 输出，避免日志乱码。
    # PYTHONUTF8 在 Python 3.7+ 中开启 UTF-8 模式；同时设置 PYTHONIOENCODING 可兼容更旧版本
    # 的 Python 以及其他解释器，并进一步确保标准输入输出统一使用 UTF-8。
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'

    start_time = datetime.now()

    with open(log_file, 'w', encoding='utf-8') as lf:
        process = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding='utf-8',
            errors='replace',
            env=env,
            bufsize=1  # 行缓冲
        )

        for line in process.stdout:
            lf.write(line)
            lf.flush()
        process.wait()

    elapsed = datetime.now() - start_time

    returncode = process.returncode
    if returncode != 0:
        raise Exception(f"转录失败，详见日志: {log_file}")

    # whisper 默认输出文件名是 {原文件名}.txt
    default_output = output_dir / f"{stem}.txt"

    if not default_output.exists():
        # 查找可能的输出文件
        txt_files = list(output_dir.glob(f"{stem}*.txt"))
        if txt_files:
            default_output = txt_files[0]
        else:
            raise Exception("转录完成但找不到输出文件")

    # 读取转录文本
    text = default_output.read_text(encoding='utf-8')

    return {
        'source_file': str(audio_file),
        'transcript_file': str(default_output),
        'engine': 'whisper',
        'model': model,
        'language': language,
        'text': text,
        'text_length': len(text),
        'elapsed_seconds': elapsed.total_seconds()
    }


@click.command()
@click.argument('audio_file', type=click.Path(exists=True))
@click.option('--output-dir', '-o', default=None, help='转录文本输出目录')
@click.option('--logs-dir', default=None, help='日志输出目录')
@click.option('--engine', '-e', default=DEFAULT_ENGINE, type=click.Choice(ENGINES),
              help=f'转录引擎 (默认: {DEFAULT_ENGINE})。sensevoice=快速+中文准确；qwen3=精度优先（需独立 venv）；whisper=回退')
@click.option('--model', '-m', default=None,
              help='模型：sensevoice 用 ModelScope ID 或本地目录 (默认 iic/SenseVoiceSmall)；'
                   'qwen3 用 HF/ModelScope ID (默认 Qwen/Qwen3-ASR-1.7B)；'
                   'whisper 用 tiny/base/small/medium/large (默认 medium)')
@click.option('--language', '-l', default='zh', help='音频语言')
@click.option('--print-text', is_flag=True, help='打印转录文本到终端')
def main(audio_file: str, output_dir: str, logs_dir: str, engine: str, model: str, language: str, print_text: bool):
    """
    将音频文件转录为文字

    AUDIO_FILE: 音频文件路径 (mp3, m4a, wav 等)
    """
    audio_path = Path(audio_file)
    output_path = Path(output_dir) if output_dir else DEFAULT_TRANSCRIPTS_DIR
    logs_path = Path(logs_dir) if logs_dir else DEFAULT_LOGS_DIR

    if model is None:
        model = {
            'sensevoice': SENSEVOICE_DEFAULT_MODEL,
            'qwen3': QWEN3_DEFAULT_MODEL,
            'whisper': 'medium',
        }[engine]
    if engine == 'whisper' and model not in WHISPER_MODELS:
        raise click.BadParameter(f"whisper 引擎的模型必须是 {'/'.join(WHISPER_MODELS)}", param_hint='--model')

    runners = {
        'sensevoice': transcribe_with_sensevoice,
        'qwen3': transcribe_with_qwen3,
        'whisper': transcribe_with_whisper,
    }

    try:
        result = runners[engine](audio_path, output_path, model, language, logs_path)

        click.echo(f"\n✓ 转录完成")
        click.echo(f"  引擎: {result['engine']} ({result['model']})")
        click.echo(f"  输出文件: {result['transcript_file']}")
        click.echo(f"  文本长度: {result['text_length']} 字符")
        if 'elapsed_seconds' in result:
            mins, secs = divmod(int(result['elapsed_seconds']), 60)
            click.echo(f"  耗时: {mins}分{secs}秒")

        if print_text:
            click.echo(f"\n{'='*50}")
            click.echo(result['text'])
            click.echo(f"{'='*50}")

    except Exception as e:
        click.echo(f"✗ 错误: {e}", err=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
