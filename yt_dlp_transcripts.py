#!/usr/bin/env python3
"""
YouTube Playlist Transcript Extractor using yt-dlp
Avoids YouTube API rate limits by extracting captions directly
"""

import argparse, re, time, sys, json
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
    """Get playlist info and video list using yt-dlp"""
    ydl_opts = {
        'quiet': True,
        'extract_flat': True,
        'no_warnings': True,
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(playlist_url, download=False)
            entries = info.get('entries', [])
            title = sanitize(info.get('title') or 'Untitled_Playlist')
            return entries, title
        except Exception as e:
            print(f"[error] Failed to get playlist info: {e}")
            return [], "Unknown_Playlist"

def extract_subtitles_with_ytdlp(video_url: str, temp_dir: str, langs=['en', 'en-US', 'en-GB']):
    """Extract subtitles using yt-dlp - much more reliable than API"""
    
    # yt-dlp options for subtitle extraction
    ydl_opts = {
        'writesubtitles': True,
        'writeautomaticsub': True,  # Include auto-generated subs
        'subtitleslangs': langs,
        'skip_download': True,  # Don't download video
        'outtmpl': os.path.join(temp_dir, '%(title)s.%(ext)s'),
        'quiet': True,
        'no_warnings': True,
        'subtitlesformat': 'vtt',  # WebVTT format
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            # Extract info and subtitles
            info = ydl.extract_info(video_url, download=False)
            
            # Try to download subtitles
            ydl.params['writesubtitles'] = True
            ydl.process_info(info)
            
            # Look for downloaded subtitle files
            video_title = sanitize(info.get('title', 'unknown'))
            subtitle_files = []
            
            for lang in langs:
                # Check for manual subtitles first, then auto-generated
                for suffix in [f'.{lang}.vtt', f'.{lang}.en.vtt', f'.{lang}-orig.vtt']:
                    subtitle_path = Path(temp_dir) / f"{video_title}{suffix}"
                    if subtitle_path.exists():
                        subtitle_files.append((subtitle_path, lang, 'manual'))
                        break
                
                # Check for auto-generated if no manual found
                if not subtitle_files:
                    for suffix in [f'.{lang}.auto.vtt', f'.{lang}.auto.en.vtt']:
                        subtitle_path = Path(temp_dir) / f"{video_title}{suffix}"
                        if subtitle_path.exists():
                            subtitle_files.append((subtitle_path, lang, 'auto'))
                            break
            
            return subtitle_files, video_title
            
        except Exception as e:
            print(f"[debug] yt-dlp extraction failed: {str(e)[:100]}")
            return [], "unknown"

def parse_vtt_to_text(vtt_file_path):
    """Convert VTT subtitle file to plain text"""
    try:
        with open(vtt_file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        lines = content.split('\n')
        text_lines = []
        
        for line in lines:
            line = line.strip()
            # Skip VTT headers, timestamps, and empty lines
            if (not line or 
                line.startswith('WEBVTT') or 
                line.startswith('NOTE') or
                '-->' in line or
                line.isdigit() or
                line.startswith('STYLE')):
                continue
            
            # Clean up the text line
            # Remove VTT formatting tags like <c.colorE5E5E5>
            clean_line = re.sub(r'<[^>]+>', '', line)
            # Remove timing info that might be embedded
            clean_line = re.sub(r'<\d+:\d+:\d+\.\d+><c>', '', clean_line)
            clean_line = clean_line.strip()
            
            if clean_line:
                text_lines.append(clean_line)
        
        return '\n'.join(text_lines)
        
    except Exception as e:
        print(f"[debug] VTT parsing failed: {str(e)}")
        return ""

def main():
    ap = argparse.ArgumentParser(
        description="Extract transcripts from YouTube playlists using yt-dlp (avoids API rate limits)"
    )
    ap.add_argument("playlist_url", help="Playlist URL")
    ap.add_argument("--out", default="playlist_transcripts", help="Output base folder")
    ap.add_argument("--langs", nargs="*", default=["en", "en-US", "en-GB"], help="Preferred subtitle languages")
    ap.add_argument("--delay", type=float, default=1.0, help="Delay between videos in seconds")
    ap.add_argument("--max-videos", type=int, help="Maximum number of videos to process")
    ap.add_argument("--start-from", type=int, default=0, help="Start from video number N")
    
    args = ap.parse_args()

    url = normalize_to_playlist_url(args.playlist_url)
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    print(f"[info] Using yt-dlp method to avoid API rate limits")
    print(f"[info] Processing playlist: {url}")
    
    # Get playlist information
    videos, playlist_title = get_playlist_info(url)
    
    if not videos:
        print("[error] No videos found in playlist")
        sys.exit(1)
    
    playlist_dir = outdir / playlist_title
    playlist_dir.mkdir(parents=True, exist_ok=True)
    
    # Apply start-from and max-videos limits
    if args.start_from > 0:
        videos = videos[args.start_from:]
        print(f"[info] Starting from video #{args.start_from + 1}")
    
    if args.max_videos:
        videos = videos[:args.max_videos]
        print(f"[info] Limited to {args.max_videos} videos")
    
    total_videos = len(videos)
    print(f"[info] Processing {total_videos} videos")
    print(f"[info] Output folder: {playlist_dir}")
    
    saved, skipped, failed = 0, 0, 0
    
    # Create temporary directory for subtitle files
    with tempfile.TemporaryDirectory() as temp_dir:
        
        for idx, video in enumerate(videos, 1):
            video_id = video.get('id')
            if not video_id:
                print(f"[warn] [{idx}/{total_videos}] Missing video ID, skipping")
                skipped += 1
                continue
            
            video_url = f"https://www.youtube.com/watch?v={video_id}"
            original_title = video.get('title', video_id)
            clean_title = sanitize(original_title)
            
            progress = f"[{idx}/{total_videos}]"
            print(f"[fetch] {progress} {original_title[:60]}...")
            
            # Check if file already exists
            output_file = playlist_dir / f"{clean_title}.txt"
            if output_file.exists():
                print(f"[skip] {progress} Already exists")
                skipped += 1
                continue
            
            # Extract subtitles using yt-dlp
            subtitle_files, extracted_title = extract_subtitles_with_ytdlp(
                video_url, temp_dir, args.langs
            )
            
            if not subtitle_files:
                # No subtitles found
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write("(no transcript)\n")
                print(f"[no-tx] {progress} No subtitles available")
                failed += 1
            else:
                # Process the first available subtitle file
                subtitle_path, lang, sub_type = subtitle_files[0]
                transcript_text = parse_vtt_to_text(subtitle_path)
                
                if transcript_text.strip():
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write(transcript_text)
                    print(f"[saved] {progress} Success ({sub_type} {lang}) - {len(transcript_text.split())} words")
                    saved += 1
                else:
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write("(no transcript)\n")
                    print(f"[no-tx] {progress} Empty transcript")
                    failed += 1
                
                # Clean up subtitle files
                for sub_file, _, _ in subtitle_files:
                    try:
                        os.unlink(sub_file)
                    except:
                        pass
            
            # Polite delay
            if idx < total_videos:
                time.sleep(args.delay)
    
    print(f"\n[COMPLETE] Results:")
    print(f"  ✅ Saved: {saved}")
    print(f"  ⏭️  Skipped: {skipped}")
    print(f"  ❌ No subtitles: {failed}")
    print(f"  📁 Output: {playlist_dir.resolve()}")
    
    success_rate = (saved / total_videos * 100) if total_videos > 0 else 0
    print(f"  📊 Success rate: {success_rate:.1f}%")

if __name__ == "__main__":
    main()