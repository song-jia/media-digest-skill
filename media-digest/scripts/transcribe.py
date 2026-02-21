#!/usr/bin/env python3
"""
transcribe.py - 音频转文字

使用 whisper 将音频文件转录为文本。

使用方式：
    python transcribe.py <audio_file>
    python transcribe.py <audio_file> --model base
    python transcribe.py <audio_file> --output-dir ./transcripts
"""

import subprocess
import sys
import os
import json
import shutil
from pathlib import Path
from datetime import datetime
from typing import Optional

import click


# 默认输出目录（相对于运行时工作目录，即用户项目根目录）
DEFAULT_TRANSCRIPTS_DIR = Path(".media-digest") / "transcripts"
DEFAULT_LOGS_DIR = Path(".media-digest") / "logs"

# Whisper 模型大小选项
WHISPER_MODELS = ['tiny', 'base', 'small', 'medium', 'large']


def check_whisper_installed() -> Optional[str]:
    """
    检查 whisper 安装情况，返回可用的命令
    
    Returns:
        Optional[str]: 'whisper' 或 'whisper-cpp' 或 None
    """
    # 检查 openai-whisper (Python 版)
    #
    # Windows 上如果终端编码是 gbk，`whisper --help` 可能在输出帮助时触发
    # UnicodeEncodeError，导致 returncode != 0（但 whisper 实际可用）。这里用
    # `shutil.which` 作为更稳妥的可用性判断。
    if shutil.which('whisper'):
        return 'whisper'
    
    # 检查 whisper.cpp
    try:
        result = subprocess.run(['whisper-cpp', '--help'], capture_output=True)
        if result.returncode == 0:
            return 'whisper-cpp'
    except FileNotFoundError:
        pass
    
    # 检查 whisper.cpp 的另一个常见名称
    try:
        result = subprocess.run(['main', '--help'], capture_output=True)
        # whisper.cpp 的 main 程序
        if b'whisper' in result.stdout.lower() or b'whisper' in result.stderr.lower():
            return 'whisper-cpp-main'
    except FileNotFoundError:
        pass
    
    return None


def transcribe_with_whisper(
    audio_file: Path,
    output_dir: Path,
    model: str = 'base',
    language: str = 'zh',
    logs_dir: Optional[Path] = None
) -> dict:
    """
    使用 openai-whisper 转录音频
    
    Returns:
        dict: 包含 text, filepath 等信息
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    if logs_dir is None:
        logs_dir = DEFAULT_LOGS_DIR
    logs_dir.mkdir(parents=True, exist_ok=True)
    
    # 生成输出文件名
    stem = audio_file.stem
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    # 日志文件路径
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
    click.echo(f"使用模型: {model}")
    click.echo(f"提示：转录过程可能需要几分钟到几十分钟，请耐心等待...")
    click.echo(f"日志文件: {log_file}")
    click.echo(f"监控命令: tail -f {log_file}")
    click.echo("")
    
    # 将 stdout/stderr 同时写入日志文件，方便在另一个终端监控进度
    # PYTHONUNBUFFERED=1 强制子进程（whisper 也是 Python）关闭输出缓冲，实现实时写入
    env = os.environ.copy()
    env['PYTHONUNBUFFERED'] = '1'
    # Windows 控制台常见默认编码为 gbk。强制 whisper 子进程用 UTF-8 输出，避免日志乱码。
    # PYTHONUTF8 在 Python 3.7+ 中开启 UTF-8 模式；同时设置 PYTHONIOENCODING 可兼容更旧版本
    # 的 Python 以及其他解释器，并进一步确保标准输入输出统一使用 UTF-8。
    env['PYTHONUTF8'] = '1'
    env['PYTHONIOENCODING'] = 'utf-8'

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
        'model': model,
        'language': language,
        'text': text,
        'text_length': len(text)
    }


def transcribe_with_whisper_cpp(
    audio_file: Path,
    output_dir: Path,
    model: str = 'base',
    language: str = 'zh'
) -> dict:
    """
    使用 whisper.cpp 转录音频
    
    注意：whisper.cpp 需要先将音频转换为 16kHz WAV 格式
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    stem = audio_file.stem
    output_file = output_dir / f"{stem}.txt"
    
    # whisper.cpp 模型路径（需要用户配置）
    model_path = os.environ.get('WHISPER_CPP_MODEL', f'models/ggml-{model}.bin')
    
    cmd = [
        'whisper-cpp',
        '-m', model_path,
        '-l', language,
        '-otxt',
        '-of', str(output_dir / stem),
        '-f', str(audio_file)
    ]
    
    click.echo(f"正在转录: {audio_file.name}")
    click.echo(f"使用模型: {model}")
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        raise Exception(f"转录失败: {result.stderr}")
    
    if not output_file.exists():
        raise Exception("转录完成但找不到输出文件")
    
    text = output_file.read_text(encoding='utf-8')
    
    return {
        'source_file': str(audio_file),
        'transcript_file': str(output_file),
        'model': model,
        'language': language,
        'text': text,
        'text_length': len(text)
    }


@click.command()
@click.argument('audio_file', type=click.Path(exists=True))
@click.option('--output-dir', '-o', default=None, help='转录文本输出目录')
@click.option('--logs-dir', default=None, help='日志输出目录')
@click.option('--model', '-m', default='small', 
              type=click.Choice(WHISPER_MODELS), help='Whisper 模型大小')
@click.option('--language', '-l', default='zh', help='音频语言')
@click.option('--print-text', is_flag=True, help='打印转录文本到终端')
def main(audio_file: str, output_dir: str, logs_dir: str, model: str, language: str, print_text: bool):
    """
    将音频文件转录为文字
    
    AUDIO_FILE: 音频文件路径 (mp3, m4a, wav 等)
    """
    audio_path = Path(audio_file)
    output_path = Path(output_dir) if output_dir else DEFAULT_TRANSCRIPTS_DIR
    logs_path = Path(logs_dir) if logs_dir else DEFAULT_LOGS_DIR
    
    # 检查 whisper 安装
    whisper_cmd = check_whisper_installed()
    
    if not whisper_cmd:
        click.echo("✗ 错误: 未找到 whisper", err=True)
        click.echo("\n请安装 whisper:")
        click.echo("  pip install openai-whisper")
        click.echo("  # 或")
        click.echo("  brew install whisper-cpp")
        sys.exit(1)
    
    try:
        if whisper_cmd == 'whisper':
            result = transcribe_with_whisper(audio_path, output_path, model, language, logs_path)
        else:
            result = transcribe_with_whisper_cpp(audio_path, output_path, model, language)
        
        click.echo(f"\n✓ 转录完成")
        click.echo(f"  输出文件: {result['transcript_file']}")
        click.echo(f"  文本长度: {result['text_length']} 字符")
        
        if print_text:
            click.echo(f"\n{'='*50}")
            click.echo(result['text'])
            click.echo(f"{'='*50}")
            
    except Exception as e:
        click.echo(f"✗ 错误: {e}", err=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
