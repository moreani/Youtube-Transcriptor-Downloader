#!/usr/bin/env python3
"""
Ultra-Conservative YouTube Playlist Transcript Extractor
Uses multiple strategies with very long delays to avoid rate limiting
"""

import argparse, re, time, sys, json, random
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import yt_dlp
import tempfile
import os

def sanitize(filename: str) -> str:
    return re.sub(r'[\\/*?:"<>|]+', "_", filename)

def normalize_to_playlist_url(url: str) -> str:
    try:
        u = urlparse(url)
        qs = parse_qs(u.query or "")
        if "list" in qs and qs["list"]:
            list_id = qs["list"][0]
            return f"https://www.youtube.com/playlist?list={list_id}"
        return url
    except Exception:
        return url

def get_playlist_info(playlist_url: str):
    """Get playlist info with minimal requests"""
    ydl_opts = {
        'quiet': True,
        'extract_flat': True,
        'no_warnings': True,
        'ignoreerrors': True,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            print("[info] Fetching playlist information...")
            info = ydl.extract_info(playlist_url, download=False)
            entries = info.get('entries', [])
            title = sanitize(info.get('title') or 'Untitled_Playlist')
            return entries, title
        except Exception as e:
            print(f"[error] Failed to get playlist info: {e}")
            return [], "Unknown_Playlist"

def extract_captions_conservative(video_id: str, temp_dir: str, attempt=1):
    """Ultra-conservative caption extraction with multiple strategies"""
    
    video_url = f"https://www.youtube.com/watch?v={video_id}"
    
    # Strategy 1: Try to get just English captions with minimal options
    ydl_opts_minimal = {
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['en'],
        'skip_download': True,
        'outtmpl': os.path.join(temp_dir, f'video_{video_id}.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'ignoreerrors': True,
        'subtitlesformat': 'vtt',
        'socket_timeout': 30,
        'retries': 1,
    }
    
    # Add extra conservative settings for higher attempts
    if attempt > 1:
        ydl_opts_minimal.update({
            'socket_timeout': 60,
            'retries': 0,
            'fragment_retries': 0,
        })
    
    with yt_dlp.YoutubeDL(ydl_opts_minimal) as ydl:
        try:
            print(f"[extract] Attempt {attempt} - Getting video info...")
            info = ydl.extract_info(video_url, download=False)
            
            if not info:
                return None, "No video info"
            
            # Try to process subtitles
            print(f"[extract] Processing subtitles...")
            ydl.process_info(info)
            
            # Look for subtitle files
            possible_files = [
                f'video_{video_id}.en.vtt',
                f'video_{video_id}.en.auto.vtt',
                f'video_{video_id}.auto.vtt',
            ]
            
            for filename in possible_files:
                subtitle_path = Path(temp_dir) / filename
                if subtitle_path.exists():
                    return subtitle_path, "success"
            
            return None, "No subtitle files found"
            
        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg or "Too Many Requests" in error_msg:
                return None, "rate_limited"
            elif "private" in error_msg.lower() or "Private video" in error_msg:
                return None, "private"
            elif "unavailable" in error_msg.lower() or "Sign in if" in error_msg:
                return None, "unavailable"
            else:
                return None, f"error: {error_msg[:50]}"

def parse_vtt_to_text(vtt_file_path):
    """Convert VTT subtitle file to clean text, removing duplicates"""
    try:
        with open(vtt_file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        lines = content.split('\n')
        text_lines = []
        prev_line = ""
        
        for line in lines:
            line = line.strip()
            
            # Skip VTT metadata, timestamps, and formatting
            if (not line or 
                line.startswith('WEBVTT') or 
                line.startswith('NOTE') or
                line.startswith('STYLE') or
                line.startswith('Kind:') or
                line.startswith('Language:') or
                '-->' in line or
                line.isdigit() or
                re.match(r'^\d+$', line)):
                continue
            
            # Clean up text formatting
            clean_line = re.sub(r'<[^>]+>', '', line)  # Remove HTML tags
            clean_line = re.sub(r'\{[^}]+\}', '', clean_line)  # Remove timing codes
            clean_line = clean_line.strip()
            
            # Skip duplicates and very short lines
            if (clean_line and 
                len(clean_line) > 2 and 
                clean_line != prev_line and
                clean_line not in text_lines[-3:]):  # Check last 3 lines for duplicates
                text_lines.append(clean_line)
                prev_line = clean_line
        
        return '\n'.join(text_lines)
        
    except Exception as e:
        print(f"[debug] VTT parsing failed: {e}")
        return ""

def main():
    ap = argparse.ArgumentParser(
        description="Ultra-conservative YouTube playlist transcript extractor"
    )
    ap.add_argument("playlist_url", help="Playlist URL")
    ap.add_argument("--out", default="playlist_transcripts", help="Output folder")
    ap.add_argument("--base-delay", type=int, default=10, help="Base delay between videos (seconds)")
    ap.add_argument("--max-videos", type=int, help="Maximum videos to process")
    ap.add_argument("--start-from", type=int, default=0, help="Start from video number N")
    ap.add_argument("--batch-size", type=int, default=10, help="Videos per batch")
    ap.add_argument("--batch-delay", type=int, default=300, help="Delay between batches (seconds)")
    
    args = ap.parse_args()

    url = normalize_to_playlist_url(args.playlist_url)
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    print(f"[info] Ultra-conservative processing mode")
    print(f"[info] Base delay: {args.base_delay}s per video")
    print(f"[info] Batch size: {args.batch_size} videos")
    print(f"[info] Batch delay: {args.batch_delay}s between batches")
    
    # Get playlist information
    videos, playlist_title = get_playlist_info(url)
    
    if not videos:
        print("[error] No videos found in playlist")
        sys.exit(1)
    
    playlist_dir = outdir / playlist_title
    playlist_dir.mkdir(parents=True, exist_ok=True)
    
    # Apply limits
    if args.start_from > 0:
        videos = videos[args.start_from:]
        print(f"[info] Starting from video #{args.start_from + 1}")
    
    if args.max_videos:
        videos = videos[:args.max_videos]
        print(f"[info] Limited to {args.max_videos} videos")
    
    total_videos = len(videos)
    print(f"[info] Processing {total_videos} videos")
    print(f"[info] Output folder: {playlist_dir}")
    print(f"[info] Estimated time: {(total_videos * args.base_delay + (total_videos // args.batch_size) * args.batch_delay) // 60} minutes")
    
    saved, skipped, failed, rate_limited = 0, 0, 0, 0
    
    with tempfile.TemporaryDirectory() as temp_dir:
        
        for idx, video in enumerate(videos, 1):
            video_id = video.get('id')
            if not video_id:
                print(f"[warn] [{idx}/{total_videos}] Missing video ID, skipping")
                skipped += 1
                continue
            
            original_title = video.get('title', video_id)
            clean_title = sanitize(original_title)
            
            progress = f"[{idx}/{total_videos}]"
            print(f"\n{progress} Processing: {original_title[:60]}...")
            
            # Check if already exists
            output_file = playlist_dir / f"{clean_title}.txt"
            if output_file.exists():
                print(f"[skip] {progress} File already exists")
                skipped += 1
                continue
            
            # Try extraction with retries
            subtitle_path = None
            status = "unknown"
            
            for attempt in range(1, 4):  # 3 attempts max
                print(f"[try] {progress} Extraction attempt {attempt}/3...")
                
                subtitle_path, status = extract_captions_conservative(video_id, temp_dir, attempt)
                
                if subtitle_path:
                    break
                elif status == "rate_limited":
                    wait_time = args.base_delay * (2 ** attempt) + random.randint(30, 120)
                    print(f"[wait] Rate limited, waiting {wait_time}s before retry...")
                    time.sleep(wait_time)
                    rate_limited += 1
                elif status in ["private", "unavailable"]:
                    print(f"[skip] Video is {status}")
                    break
                else:
                    if attempt < 3:
                        wait_time = args.base_delay * attempt
                        print(f"[wait] Attempt failed ({status}), waiting {wait_time}s...")
                        time.sleep(wait_time)
            
            # Process result
            if subtitle_path and subtitle_path.exists():
                transcript_text = parse_vtt_to_text(subtitle_path)
                
                if transcript_text.strip():
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write(transcript_text)
                    
                    word_count = len(transcript_text.split())
                    print(f"[saved] {progress} Success! ({word_count} words)")
                    saved += 1
                else:
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write("(no transcript)\n")
                    print(f"[empty] {progress} Empty transcript")
                    failed += 1
                
                # Clean up
                try:
                    os.unlink(subtitle_path)
                except:
                    pass
            else:
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write("(no transcript)\n")
                print(f"[failed] {progress} {status}")
                failed += 1
            
            # Batch management
            if idx % args.batch_size == 0 and idx < total_videos:
                print(f"\n[batch] Completed batch {idx // args.batch_size}")
                print(f"[batch] Stats so far - Saved: {saved}, Failed: {failed}, Rate Limited: {rate_limited}")
                print(f"[wait] Batch break - waiting {args.batch_delay}s...")
                time.sleep(args.batch_delay)
            else:
                # Regular delay
                if idx < total_videos:
                    delay = args.base_delay + random.randint(0, args.base_delay // 2)
                    print(f"[wait] Waiting {delay}s...")
                    time.sleep(delay)
    
    print(f"\n[COMPLETE] Final Results:")
    print(f"  ✅ Saved: {saved}")
    print(f"  ⏭️  Skipped: {skipped}")
    print(f"  ❌ Failed: {failed}")
    print(f"  🚫 Rate Limited: {rate_limited}")
    print(f"  📁 Output: {playlist_dir.resolve()}")
    
    success_rate = (saved / (saved + failed) * 100) if (saved + failed) > 0 else 0
    print(f"  📊 Success rate: {success_rate:.1f}%")

if __name__ == "__main__":
    main()