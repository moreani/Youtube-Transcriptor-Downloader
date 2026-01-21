#!/usr/bin/env python3
"""
Ultra-Slow YouTube Playlist Transcript Extractor
Uses very long delays (60+ seconds) to avoid 429 rate limiting errors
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
    """Get playlist info"""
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

def extract_single_video_transcript(video_id: str, temp_dir: str, min_delay=60):
    """Extract transcript from single video with very long delays"""
    
    video_url = f"https://www.youtube.com/watch?v={video_id}"
    
    # Ultra-conservative settings
    ydl_opts = {
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': ['en'],  # Only English to reduce requests
        'skip_download': True,
        'outtmpl': os.path.join(temp_dir, f'video_{video_id}.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'ignoreerrors': True,
        'subtitlesformat': 'vtt',
        'socket_timeout': 120,  # 2 minute timeout
        'retries': 0,  # No automatic retries
        'fragment_retries': 0,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            print(f"[extract] Getting video metadata...")
            
            # First, just get info without downloading
            info = ydl.extract_info(video_url, download=False)
            
            if not info:
                return None, "No video info"
            
            # Check if subtitles are available before attempting download
            subtitles = info.get('subtitles', {})
            auto_captions = info.get('automatic_captions', {})
            
            if not subtitles.get('en') and not auto_captions.get('en'):
                return None, "No English subtitles available"
            
            print(f"[extract] Subtitles found, waiting {min_delay}s before download...")
            time.sleep(min_delay)  # Long delay before attempting download
            
            print(f"[extract] Downloading subtitles...")
            ydl.process_info(info)
            
            # Check for created files
            possible_files = [
                f'video_{video_id}.en.vtt',
                f'video_{video_id}.en.auto.vtt',  # Auto-generated
            ]
            
            for filename in possible_files:
                subtitle_path = Path(temp_dir) / filename
                if subtitle_path.exists():
                    return subtitle_path, "success"
            
            return None, "No subtitle files created"
            
        except Exception as e:
            error_msg = str(e)
            if "429" in error_msg or "Too Many Requests" in error_msg:
                return None, "rate_limited"
            elif "Private video" in error_msg or "private" in error_msg.lower():
                return None, "private"
            elif "unavailable" in error_msg.lower():
                return None, "unavailable"
            else:
                return None, f"error: {error_msg[:100]}"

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
            
            # Skip VTT metadata and formatting
            if (not line or 
                line.startswith('WEBVTT') or 
                line.startswith('NOTE') or
                line.startswith('STYLE') or
                line.startswith('Kind:') or
                line.startswith('Language:') or
                '-->' in line or
                line.isdigit()):
                continue
            
            # Clean up text
            clean_line = re.sub(r'<[^>]+>', '', line)  # Remove HTML tags
            clean_line = re.sub(r'\{[^}]*\}', '', clean_line)  # Remove timing codes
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
        description="Ultra-slow YouTube transcript extractor with very long delays"
    )
    ap.add_argument("playlist_url", help="Playlist URL")
    ap.add_argument("--out", default="playlist_transcripts", help="Output folder")
    ap.add_argument("--min-delay", type=int, default=90, help="Minimum delay between videos (seconds)")
    ap.add_argument("--max-delay", type=int, default=180, help="Maximum delay between videos (seconds)")
    ap.add_argument("--max-videos", type=int, help="Maximum videos to process from start of playlist")
    
    args = ap.parse_args()

    url = normalize_to_playlist_url(args.playlist_url)
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    print(f"[info] Ultra-slow processing mode")
    print(f"[info] Delay range: {args.min_delay}-{args.max_delay}s per video")
    print(f"[warning] This will be VERY slow but should avoid rate limits")
    
    # Get playlist information
    videos, playlist_title = get_playlist_info(url)
    
    if not videos:
        print("[error] No videos found in playlist")
        sys.exit(1)
    
    playlist_dir = outdir / playlist_title
    playlist_dir.mkdir(parents=True, exist_ok=True)
    
    # Apply max-videos limit to the full playlist if specified
    if args.max_videos:
        print(f"[info] Limited to first {args.max_videos} videos from playlist")
        videos = videos[:args.max_videos]
    
    total_videos = len(videos)
    print(f"[info] Found {total_videos} videos in playlist")
    print(f"[info] Output folder: {playlist_dir}")
    print(f"[info] Checking for existing files...")
    
    saved, skipped, failed = 0, 0, 0
    
    # First pass: scan entire playlist and identify missing transcripts
    videos_to_process = []
    existing_count = 0
    
    print(f"[scan] Scanning all {len(videos)} videos in playlist...")
    
    for idx, video in enumerate(videos, 1):
        video_id = video.get('id')
        if not video_id:
            print(f"[warn] Video #{idx}: Missing video ID, skipping")
            continue
        
        original_title = video.get('title', video_id)
        clean_title = sanitize(original_title)
        output_file = playlist_dir / f"{clean_title}.txt"
        
        if not output_file.exists():
            videos_to_process.append((idx, video))  # Store original position
            print(f"[missing] #{idx}: {original_title[:60]}...")
        else:
            existing_count += 1
            print(f"[exists] #{idx}: {original_title[:60]}... ✓")
    
    total_to_process = len(videos_to_process)
    
    print(f"\n[summary] Existing transcripts: {existing_count}")
    print(f"[summary] Missing transcripts: {total_to_process}")
    print(f"[summary] Total videos in playlist: {len(videos)}")
    
    if total_to_process == 0:
        print("[complete] All files already exist!")
        return
    
    # Calculate estimated time for new videos only
    estimated_time = total_to_process * ((args.min_delay + args.max_delay) // 2) // 60
    print(f"[info] Estimated time: {estimated_time} minutes ({estimated_time//60}h {estimated_time%60}m)")
    
    with tempfile.TemporaryDirectory() as temp_dir:
        
        for process_idx, (original_idx, video) in enumerate(videos_to_process, 1):
            video_id = video.get('id')
            if not video_id:
                print(f"[warn] [{process_idx}/{total_to_process}] Missing video ID, skipping")
                skipped += 1
                continue
            
            original_title = video.get('title', video_id)
            clean_title = sanitize(original_title)
            
            progress = f"[{process_idx}/{total_to_process}]"
            playlist_pos = f"(#{original_idx} in playlist)"
            print(f"\n{progress} {playlist_pos} Processing: {original_title[:60]}...")
            
            output_file = playlist_dir / f"{clean_title}.txt"
            
            # Calculate delay for this video (random within range)
            delay = random.randint(args.min_delay, args.max_delay)
            
            # Try extraction
            subtitle_path, status = extract_single_video_transcript(video_id, temp_dir, delay // 2)
            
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
                
                if status == "rate_limited":
                    print(f"[rate-limited] {progress} Still getting 429 errors")
                    # Double the delay for next video
                    args.min_delay = min(args.min_delay * 2, 300)  # Max 5 minutes
                    args.max_delay = min(args.max_delay * 2, 600)  # Max 10 minutes
                    print(f"[adaptive] Increased delays to {args.min_delay}-{args.max_delay}s")
                elif status == "private":
                    print(f"[skip] {progress} Private video")
                else:
                    print(f"[failed] {progress} {status}")
                
                failed += 1
            
            # Wait before next video (if not last)
            if process_idx < total_to_process:
                final_delay = random.randint(args.min_delay, args.max_delay)
                print(f"[wait] Waiting {final_delay}s before next video...")
                time.sleep(final_delay)
    
    print(f"\n[COMPLETE] Final Results:")
    print(f"  ✅ Saved: {saved}")
    print(f"  ⏭️  Skipped: {skipped}")  
    print(f"  ❌ Failed: {failed}")
    print(f"  📂 Already existed: {existing_count}")
    print(f"  📁 Output: {playlist_dir.resolve()}")
    
    total_processed = saved + failed
    if total_processed > 0:
        success_rate = (saved / total_processed * 100)
        print(f"  📊 Success rate: {success_rate:.1f}% (of new files)")

if __name__ == "__main__":
    main()