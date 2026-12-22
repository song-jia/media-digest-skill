#!/usr/bin/env python3
"""
qwen3_worker.py - Qwen3-ASR 单文件转录 worker

由 transcribe.py 以子进程方式调用（在独立的 qwen-asr venv 内运行），
转录完成后向 stdout 输出一行 JSON 摘要（耗时与文本长度）。

使用方式：
    python qwen3_worker.py <audio_file> --output <out.txt> [--model Qwen/Qwen3-ASR-1.7B] [--language Chinese]
"""

import argparse
import json
import os
import time
from pathlib import Path

# huggingface.co 直连经常不可达，默认走公共镜像；已显式设置时尊重现值
os.environ.setdefault('HF_ENDPOINT', 'https://hf-mirror.com')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('audio_file')
    ap.add_argument('--model', default='Qwen/Qwen3-ASR-1.7B')
    ap.add_argument('--language', default=None,
                    help='语言名（如 Chinese/English），缺省自动检测')
    ap.add_argument('--output', required=True)
    args = ap.parse_args()

    import torch
    from qwen_asr import Qwen3ASRModel

    if torch.backends.mps.is_available():
        device, dtype = 'mps', torch.bfloat16
    elif torch.cuda.is_available():
        device, dtype = 'cuda', torch.bfloat16
    else:
        device, dtype = 'cpu', torch.float32

    model = Qwen3ASRModel.from_pretrained(
        args.model,
        dtype=dtype,
        device_map=device,
        max_new_tokens=2048,
    )
    t0 = time.perf_counter()
    kwargs = {'audio': args.audio_file}
    if args.language:
        kwargs['language'] = args.language
    results = model.transcribe(**kwargs)
    elapsed = time.perf_counter() - t0

    text = results[0].text if results else ''
    Path(args.output).write_text(text, encoding='utf-8')
    print(json.dumps({'elapsed_seconds': round(elapsed, 2), 'text_length': len(text)}))


if __name__ == '__main__':
    main()
