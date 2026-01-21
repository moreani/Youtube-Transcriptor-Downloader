#!/usr/bin/env python3
"""
Universal YouTube Transcript Extractor
Supports channels, playlists, and individual videos
"""

import argparse, re, time, sys, random, json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled, VideoUnavailable
from youtube_transcript_api._errors import VideoUnplayable, IpBlocked
from datetime import datetime

def sanitize(filename: str) -> str:
    """Clean filename for file system compatibility"""
    return re.sub(r'[\\/\*\?:"<>\|]+', "_", filename)

def detect_url_type(url: str) -> tuple:
    """Detect if URL is a channel, playlist, or individual video"""
    parsed = urlparse(url)
    
    # Channel URLs
    if '@' in url or '/c/' in url or '/channel/' in url or '/user/' in url:
        return 'channel', url
    
    # Playlist URLs
    if 'playlist?list=' in url:
        return 'playlist', url
    
    # Video with playlist
    if 'watch?v=' in url and 'list=' in url:
        qs = parse_qs(parsed.query or "")
        if "list" in qs and qs["list"]:
            list_id = qs["list"][0]
            playlist_url = f"https://www.youtube.com/playlist?list={list_id}"
            return 'playlist', playlist_url
    
    # Individual video
    if 'watch?v=' in url:
        return 'video', url
    
    # Try to guess if it's a channel
    if 'youtube.com' in url:
        return 'channel', url
    
    return 'unknown', url

def get_channel_videos(channel_url: str, max_videos=None, date_after=None, date_before=None):
    """Extract all videos from a YouTube channel"""
    
    ydl_opts = {
        'quiet': True,
        'extract_flat': True,
        'no_warnings': True,
        'ignoreerrors': True,
    }
    
    # Add date filters if specified
    if date_after:
        ydl_opts['dateafter'] = date_after
    if date_before:
        ydl_opts['datebefore'] = date_before
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            print("[info] Fetching channel information... (this may take a while for large channels)")
            info = ydl.extract_info(channel_url, download=False)
            
            if not info:
                return [], "Unknown_Channel"
                
            entries = info.get('entries', [])
            channel_title = sanitize(info.get('title') or info.get('uploader') or 'Unknown_Channel')
            
            # Apply max_videos limit
            if max_videos and len(entries) > max_videos:
                entries = entries[:max_videos]
                print(f"[info] Limited to first {max_videos} videos")
            
            print(f"[info] Found {len(entries)} videos in channel: {channel_title}")
            return entries, channel_title
            
        except Exception as e:
            print(f"[error] Failed to get channel info: {e}")
            return [], "Unknown_Channel"

def get_playlist_videos(playlist_url: str):
    """Extract videos from a YouTube playlist"""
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
            print(f"[info] Found {len(entries)} videos in playlist: {title}")
            return entries, title
        except Exception as e:
            print(f"[error] Failed to get playlist info: {e}")
            return [], "Unknown_Playlist"

def fetch_transcript_robust(video_id: str, langs, max_retries=3):
    """Fetch transcript with robust error handling"""
    for attempt in range(max_retries):
        try:
            api = YouTubeTranscriptApi()
            return api.fetch(video_id, languages=langs), "success"
        except NoTranscriptFound:
            # Try to get any available transcript
            try:
                api = YouTubeTranscriptApi()
                transcript_list = api.list(video_id)
                for transcript in transcript_list:
                    try:
                        return transcript.fetch(), "fallback"
                    except Exception:
                        continue
                return None, "no_transcript"
            except Exception:
                return None, "no_transcript"
        except (TranscriptsDisabled, VideoUnavailable, VideoUnplayable):
            return None, "unavailable"
        except IpBlocked:
            if attempt < max_retries - 1:
                wait_time = min((2 ** attempt) * 60 + random.randint(30, 120), 600)  # Max 10 minutes
                print(f"[rate-limit] IP blocked, waiting {wait_time//60}m {wait_time%60}s (attempt {attempt+1}/{max_retries})")
                time.sleep(wait_time)
                continue
            else:
                return None, "rate_limited"
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt) * 10 + random.randint(5, 15)
                print(f"[retry] Error: {str(e)[:50]}..., waiting {wait_time}s")
                time.sleep(wait_time)
                continue
            else:
                return None, f"error: {str(e)[:50]}"
    
    return None, "failed"

def save_progress(progress_file, processed_videos, stats):
    """Save progress for resume functionality"""
    progress_data = {
        'processed_videos': list(processed_videos),
        'stats': stats,
        'timestamp': datetime.now().isoformat()
    }
    with open(progress_file, 'w', encoding='utf-8') as f:
        json.dump(progress_data, f, indent=2)

def load_progress(progress_file):
    """Load previous progress"""
    try:
        with open(progress_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
            processed_videos = set(data.get('processed_videos', []))
            stats = data.get('stats', {'saved': 0, 'skipped': 0, 'failed': 0, 'rate_limited': 0})
            return processed_videos, stats
    except (FileNotFoundError, json.JSONDecodeError):
        return set(), {'saved': 0, 'skipped': 0, 'failed': 0, 'rate_limited': 0}

def main():
    ap = argparse.ArgumentParser(
        description="Universal YouTube transcript extractor for channels, playlists, and individual videos"
    )
    ap.add_argument("url", help="YouTube URL (channel, playlist, or video)")
    ap.add_argument("--out", default="transcripts", help="Output base folder (default: transcripts)")
    ap.add_argument("--langs", nargs="*", default=["en", "en-US"], help="Preferred languages")
    ap.add_argument("--delay", type=float, default=2.5, help="Base delay between requests (default: 2.5s)")
    ap.add_argument("--min-delay", type=float, help="Minimum delay between requests (overrides --delay)")
    ap.add_argument("--max-delay", type=float, help="Maximum delay between requests (overrides --delay)")
    ap.add_argument("--max-videos", type=int, help="Maximum number of videos to process")
    ap.add_argument("--start-from", type=int, default=0, help="Start from video number N")
    ap.add_argument("--batch-size", type=int, default=20, help="Videos per batch (default: 20)")
    ap.add_argument("--batch-delay", type=int, default=180, help="Seconds between batches (default: 3 minutes)")
    ap.add_argument("--date-after", help="Only videos after this date (YYYYMMDD)")
    ap.add_argument("--date-before", help="Only videos before this date (YYYYMMDD)")
    ap.add_argument("--resume", action="store_true", help="Resume from previous session")
    ap.add_argument("--conservative", action="store_true", help="Use conservative delays to avoid rate limiting")
    ap.add_argument("--safe-mode", action="store_true", help="Ultra-safe mode: maximum delays, smallest batches (recommended for large channels)")
    
    args = ap.parse_args()
    
    # Handle min/max delay parameters
    if args.min_delay is not None or args.max_delay is not None:
        if args.min_delay is None:
            args.min_delay = args.delay * 0.5  # Default to half of base delay
        if args.max_delay is None:
            args.max_delay = args.delay * 2.0  # Default to double base delay
        
        if args.min_delay > args.max_delay:
            print(f"[error] --min-delay ({args.min_delay}) cannot be greater than --max-delay ({args.max_delay})")
            sys.exit(1)
            
        print(f"[info] Using delay range: {args.min_delay}s - {args.max_delay}s")

    # Detect URL type
    url_type, normalized_url = detect_url_type(args.url)
    print(f"[info] Detected URL type: {url_type}")
    print(f"[info] Processing: {normalized_url}")
    
    # Adjust delays for conservative mode
    if args.conservative:
        args.delay = max(args.delay, 4.0)
        args.batch_delay = max(args.batch_delay, 360)  # 6 minutes
        args.batch_size = min(args.batch_size, 15)  # Smaller batches
        print(f"[info] Conservative mode: delay={args.delay}s, batch_delay={args.batch_delay}s, batch_size={args.batch_size}")
    
    # Ultra-safe mode (even more conservative)
    if args.safe_mode:
        args.delay = max(args.delay, 6.0)  # 6 seconds minimum
        args.batch_delay = max(args.batch_delay, 600)  # 10 minutes between batches
        args.batch_size = min(args.batch_size, 10)  # Very small batches
        print(f"[info] SAFE MODE: delay={args.delay}s, batch_delay={args.batch_delay}s, batch_size={args.batch_size}")
        print(f"[info] This will be very slow but minimizes rate limiting risk.")

    # Create output directory
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    # Get videos based on URL type
    if url_type == 'channel':
        videos, source_title = get_channel_videos(
            normalized_url, 
            max_videos=args.max_videos,
            date_after=args.date_after,
            date_before=args.date_before
        )
    elif url_type == 'playlist':
        videos, source_title = get_playlist_videos(normalized_url)
    elif url_type == 'video':
        print("[info] Single video mode not implemented yet. Use existing scripts for single videos.")
        sys.exit(1)
    else:
        print(f"[error] Could not determine URL type for: {args.url}")
        sys.exit(1)

    if not videos:
        print("[error] No videos found")
        sys.exit(1)

    # Create output directory for this source
    source_dir = outdir / source_title
    source_dir.mkdir(parents=True, exist_ok=True)
    progress_file = source_dir / ".progress.json"

    # Handle resume functionality
    processed_videos, stats = set(), {'saved': 0, 'skipped': 0, 'failed': 0, 'rate_limited': 0}
    if args.resume:
        processed_videos, stats = load_progress(progress_file)
        print(f"[resume] Found {len(processed_videos)} previously processed videos")

    # Apply start-from limit
    if args.start_from > 0:
        videos = videos[args.start_from:]
        print(f"[info] Starting from video #{args.start_from + 1}")

    total_videos = len(videos)
    print(f"[info] Processing {total_videos} videos in batches of {args.batch_size}")
    print(f"[info] Output folder: {source_dir}")
    
    estimated_time = (total_videos * args.delay + (total_videos // args.batch_size) * args.batch_delay) // 60
    print(f"[info] Estimated time: {estimated_time} minutes")

    current_delay = args.delay

    for batch_start in range(0, total_videos, args.batch_size):
        batch_end = min(batch_start + args.batch_size, total_videos)
        batch_num = batch_start // args.batch_size + 1
        total_batches = (total_videos + args.batch_size - 1) // args.batch_size
        
        print(f"\n[batch] Starting batch {batch_num}/{total_batches} (videos {batch_start+1}-{batch_end})")
        
        for idx in range(batch_start, batch_end):
            video = videos[idx]
            video_num = args.start_from + idx + 1
            
            # Extract video ID
            video_id = video.get("id")
            if not video_id:
                # Try to extract from URL if available
                video_url = video.get("url", "")
                if "watch?v=" in video_url:
                    video_id = video_url.split("v=")[1].split("&")[0]
                else:
                    print(f"[warn] [{video_num}/{args.start_from + total_videos}] Missing video ID, skipping")
                    stats['skipped'] += 1
                    continue

            original_title = video.get('title', video_id)
            clean_title = sanitize(original_title)
            
            progress = f"[{video_num}/{args.start_from + total_videos}]"
            
            # Skip if already processed
            if video_id in processed_videos:
                print(f"[skip] {progress} {clean_title[:50]}... (already processed)")
                continue

            output_file = source_dir / f"{clean_title}.txt"
            if output_file.exists():
                print(f"[skip] {progress} {clean_title[:50]}... (file exists)")
                processed_videos.add(video_id)
                stats['skipped'] += 1
                continue

            # Fetch transcript
            print(f"[fetch] {progress} {original_title[:60]}...")
            chunks, status = fetch_transcript_robust(video_id, args.langs)
            
            # Handle rate limiting with more aggressive backoff
            if status == "rate_limited":
                stats['rate_limited'] += 1
                current_delay = min(current_delay * 2.0, 15.0)  # Double delay, max 15s
                # Add extra pause after rate limit hit
                extra_pause = random.uniform(30, 90)  # 30-90 seconds
                print(f"[rate-limit] Taking extra {extra_pause:.0f}s pause, then increasing delay to {current_delay:.1f}s")
                time.sleep(extra_pause)

            # Write result
            with output_file.open("w", encoding="utf-8") as f:
                if not chunks:
                    f.write("(no transcript)\n")
                    print(f"[no-tx] {progress} {status}")
                    stats['failed'] += 1
                else:
                    for chunk in chunks:
                        f.write(chunk.text.replace("\n", " ") + "\n")
                    print(f"[saved] {progress} Success ({status}) - {len(chunks)} segments")
                    stats['saved'] += 1

            # Mark as processed
            processed_videos.add(video_id)
            
            # Save progress periodically
            if len(processed_videos) % 10 == 0:
                save_progress(progress_file, processed_videos, stats)

            # Apply delay with more randomization to appear more human-like
            if args.min_delay is not None and args.max_delay is not None:
                # Use min/max delay range
                sleep_time = random.uniform(args.min_delay, args.max_delay)
            else:
                # Use original delay logic
                base_randomization = random.uniform(0.5, 1.5)  # 0.5x to 1.5x multiplier
                sleep_time = current_delay * base_randomization + random.uniform(0, 2.0)
            time.sleep(sleep_time)

        # Inter-batch delay
        if batch_end < total_videos:
            print(f"[wait] Batch complete. Waiting {args.batch_delay}s before next batch...")
            time.sleep(args.batch_delay)

    # Final save and summary
    save_progress(progress_file, processed_videos, stats)
    
    print(f"\n[COMPLETE] Final Results:")
    print(f"  ✅ Saved: {stats['saved']}")
    print(f"  ⏭️  Skipped: {stats['skipped']}")
    print(f"  ❌ Failed: {stats['failed']}")
    print(f"  🚫 Rate Limited: {stats['rate_limited']}")
    print(f"  📁 Output: {source_dir.resolve()}")
    
    success_rate = (stats['saved'] / (stats['saved'] + stats['failed']) * 100) if (stats['saved'] + stats['failed']) > 0 else 0
    print(f"  📊 Success rate: {success_rate:.1f}%")

if __name__ == "__main__":
    main()