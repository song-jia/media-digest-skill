#!/usr/bin/env python3
"""
fetch.py - 下载音视频内容

支持平台：
- B站 (bilibili.com)
- 小宇宙 (xiaoyuzhoufm.com)
- YouTube
- 其他 yt-dlp 支持的平台

使用方式：
    python fetch.py <url>
    python fetch.py <url> --output-dir ./cache
"""

import subprocess
import sys
import os
import re
import json
from pathlib import Path
from urllib.parse import urlparse

import click
import feedparser
import requests


# 默认输出目录
DEFAULT_CACHE_DIR = Path(__file__).parent.parent / "cache"


def sanitize_filename(name: str) -> str:
    """清理文件名，移除非法字符"""
    name = re.sub(r'[<>:"/\\|?*]', '', name)
    name = re.sub(r'\s+', '_', name)
    return name[:100]  # 限制长度


def detect_platform(url: str) -> str:
    """检测 URL 所属平台"""
    domain = urlparse(url).netloc.lower()
    
    if 'bilibili.com' in domain or 'b23.tv' in domain:
        return 'bilibili'
    elif 'xiaoyuzhoufm.com' in domain:
        return 'xiaoyuzhou'
    elif 'youtube.com' in domain or 'youtu.be' in domain:
        return 'youtube'
    elif 'douyin.com' in domain:
        return 'douyin'
    else:
        return 'generic'


def fetch_with_ytdlp(url: str, output_dir: Path) -> dict:
    """
    使用 yt-dlp 下载音频
    
    Returns:
        dict: 包含 title, filename, filepath 等信息
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 先获取视频信息
    info_cmd = [
        'yt-dlp',
        '--dump-json',
        '--no-download',
        url
    ]
    
    result = subprocess.run(info_cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise Exception(f"获取视频信息失败: {result.stderr}")
    
    info = json.loads(result.stdout)
    title = info.get('title', 'unknown')
    video_id = info.get('id', 'unknown')
    duration = info.get('duration', 0)
    
    # 生成安全的文件名
    safe_title = sanitize_filename(title)
    output_template = str(output_dir / f"{safe_title}__{video_id}.%(ext)s")
    
    # 下载音频
    download_cmd = [
        'yt-dlp',
        '-x',  # 提取音频
        '--audio-format', 'mp3',
        '--audio-quality', '0',  # 最佳质量
        '-o', output_template,
        url
    ]
    
    click.echo(f"正在下载: {title}")
    result = subprocess.run(download_cmd, capture_output=True, text=True)
    
    if result.returncode != 0:
        raise Exception(f"下载失败: {result.stderr}")
    
    # 查找下载的文件
    expected_file = output_dir / f"{safe_title}__{video_id}.mp3"
    if not expected_file.exists():
        # 尝试查找匹配的文件
        files = list(output_dir.glob(f"*{video_id}*"))
        if files:
            expected_file = files[0]
        else:
            raise Exception("下载完成但找不到文件")
    
    return {
        'title': title,
        'video_id': video_id,
        'duration': duration,
        'platform': detect_platform(url),
        'source_url': url,
        'filepath': str(expected_file),
        'filename': expected_file.name
    }


def fetch_xiaoyuzhou_episode(url: str, output_dir: Path) -> dict:
    """
    下载小宇宙单集播客
    
    小宇宙页面包含音频直链，可以直接提取下载
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # 尝试用 yt-dlp（小宇宙有时支持）
    try:
        return fetch_with_ytdlp(url, output_dir)
    except Exception:
        pass
    
    # 备用方案：解析页面获取音频链接
    headers = {
        'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
    }
    
    resp = requests.get(url, headers=headers)
    resp.raise_for_status()
    
    # 尝试从页面提取音频 URL 和标题
    # 小宇宙的音频链接通常在 JSON 数据中
    audio_match = re.search(r'"enclosure":\s*{\s*"url":\s*"([^"]+)"', resp.text)
    title_match = re.search(r'"title":\s*"([^"]+)"', resp.text)
    
    if not audio_match:
        raise Exception("无法从页面提取音频链接，请检查 URL")
    
    audio_url = audio_match.group(1)
    title = title_match.group(1) if title_match else "xiaoyuzhou_episode"
    
    safe_title = sanitize_filename(title)
    output_file = output_dir / f"{safe_title}.mp3"
    
    click.echo(f"正在下载: {title}")
    
    # 下载音频
    audio_resp = requests.get(audio_url, headers=headers, stream=True)
    audio_resp.raise_for_status()
    
    with open(output_file, 'wb') as f:
        for chunk in audio_resp.iter_content(chunk_size=8192):
            f.write(chunk)
    
    return {
        'title': title,
        'platform': 'xiaoyuzhou',
        'source_url': url,
        'filepath': str(output_file),
        'filename': output_file.name
    }


def fetch_from_rss(rss_url: str, output_dir: Path, limit: int = 1) -> list:
    """
    从 RSS 订阅下载最新的播客
    
    Args:
        rss_url: RSS 订阅地址
        output_dir: 输出目录
        limit: 下载最新几集
    
    Returns:
        list: 下载结果列表
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    
    feed = feedparser.parse(rss_url)
    results = []
    
    for entry in feed.entries[:limit]:
        title = entry.get('title', 'unknown')
        
        # 查找音频链接
        audio_url = None
        for link in entry.get('links', []):
            if link.get('type', '').startswith('audio/'):
                audio_url = link.get('href')
                break
        
        # 备用：检查 enclosures
        if not audio_url:
            for enc in entry.get('enclosures', []):
                if enc.get('type', '').startswith('audio/'):
                    audio_url = enc.get('href')
                    break
        
        if not audio_url:
            click.echo(f"跳过（无音频链接）: {title}")
            continue
        
        safe_title = sanitize_filename(title)
        ext = audio_url.split('.')[-1].split('?')[0][:4] or 'mp3'
        output_file = output_dir / f"{safe_title}.{ext}"
        
        if output_file.exists():
            click.echo(f"跳过（已存在）: {title}")
            continue
        
        click.echo(f"正在下载: {title}")
        
        resp = requests.get(audio_url, stream=True)
        resp.raise_for_status()
        
        with open(output_file, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        
        results.append({
            'title': title,
            'platform': 'rss',
            'source_url': audio_url,
            'filepath': str(output_file),
            'filename': output_file.name
        })
    
    return results


@click.command()
@click.argument('url')
@click.option('--output-dir', '-o', default=None, help='输出目录')
@click.option('--rss', is_flag=True, help='作为 RSS 订阅处理')
@click.option('--limit', default=1, help='RSS 模式下载最新几集')
def main(url: str, output_dir: str, rss: bool, limit: int):
    """
    下载音视频内容
    
    URL: 视频/播客链接，或 RSS 订阅地址
    """
    output_path = Path(output_dir) if output_dir else DEFAULT_CACHE_DIR
    
    try:
        if rss:
            results = fetch_from_rss(url, output_path, limit)
            for r in results:
                click.echo(f"✓ 已保存: {r['filepath']}")
        else:
            platform = detect_platform(url)
            
            if platform == 'xiaoyuzhou':
                result = fetch_xiaoyuzhou_episode(url, output_path)
            else:
                result = fetch_with_ytdlp(url, output_path)
            
            click.echo(f"✓ 已保存: {result['filepath']}")
            
            # 输出 JSON 信息（便于脚本调用）
            click.echo(f"\n文件信息:")
            click.echo(f"  标题: {result['title']}")
            click.echo(f"  平台: {result['platform']}")
            click.echo(f"  路径: {result['filepath']}")
            
    except Exception as e:
        click.echo(f"✗ 错误: {e}", err=True)
        sys.exit(1)


if __name__ == '__main__':
    main()
