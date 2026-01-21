#!/usr/bin/env python3
"""
Advanced YouTube Playlist Transcript Processor for Large Playlists (200+ videos)
Handles rate limiting, uses multiple strategies, and processes in safe batches
"""

import argparse, re, time, sys, random, json
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled, VideoUnavailable
from youtube_transcript_api._errors import VideoUnplayable, IpBlocked
from datetime import datetime

def sanitize(filename: str) -> str:
    return re.sub(r'[\\/*?:"<>|]+', "_", filename)

def save_progress(progress_file, processed_videos):
    """Save progress to resume later"""
    with open(progress_file, 'w') as f:
        json.dump({
            'processed_videos': list(processed_videos),
            'timestamp': datetime.now().isoformat()
        }, f, indent=2)

def load_progress(progress_file):
    """Load previous progress"""
    try:
        with open(progress_file, 'r') as f:
            data = json.load(f)
            return set(data.get('processed_videos', []))
    except (FileNotFoundError, json.JSONDecodeError):
        return set()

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

def list_video_entries(playlist_url: str):
    ydl_opts = {
        "quiet": True,
        "extract_flat": True,
        "skip_download": True,
        "dump_single_json": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(playlist_url, download=False)
    entries = info.get("entries", [])
    title = sanitize(info.get("title") or "Untitled_Playlist")
    return entries, title

def fetch_transcript_robust(video_id: str, langs, max_retries=5):
    """Ultra-robust transcript fetching with multiple fallback strategies"""
    
    # Strategy 1: Direct fetch with retries
    for attempt in range(max_retries):
        try:
            api = YouTubeTranscriptApi()
            return api.fetch(video_id, languages=langs), "direct"
        except NoTranscriptFound:
            break  # No point retrying this
        except (TranscriptsDisabled, VideoUnavailable, VideoUnplayable):
            return None, "unavailable"
        except IpBlocked:
            wait_time = min((2 ** attempt) * 60 + random.randint(60, 180), 600)  # Max 10 minutes
            print(f"[rate-limit] IP blocked, waiting {wait_time//60}m {wait_time%60}s (attempt {attempt+1}/{max_retries})")
            time.sleep(wait_time)
            continue
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt) * 5 + random.randint(5, 20)
                print(f"[retry] {str(e)[:50]}..., waiting {wait_time}s")
                time.sleep(wait_time)
                continue
            else:
                print(f"[error] Failed after {max_retries} attempts: {str(e)[:100]}")
                break
    
    # Strategy 2: Try to list available transcripts and fetch any
    try:
        api = YouTubeTranscriptApi()
        transcript_list = api.list(video_id)
        for transcript in transcript_list:
            try:
                return transcript.fetch(), "fallback"
            except Exception:
                continue
    except Exception:
        pass
    
    return None, "failed"

def main():
    ap = argparse.ArgumentParser(
        description="Advanced processor for large YouTube playlists (200+ videos) with robust rate limiting."
    )
    ap.add_argument("playlist_url", help="Playlist URL")
    ap.add_argument("--out", default="playlist_transcripts", help="Output base folder")
    ap.add_argument("--langs", nargs="*", default=["en","en-US"], help="Preferred languages")
    ap.add_argument("--base-delay", type=float, default=2.0, help="Base delay between requests (default: 2.0s)")
    ap.add_argument("--batch-size", type=int, default=25, help="Videos per batch (default: 25)")
    ap.add_argument("--batch-delay", type=int, default=300, help="Seconds to wait between batches (default: 5 minutes)")
    ap.add_argument("--start-from", type=int, default=0, help="Start processing from video number N")
    ap.add_argument("--max-videos", type=int, help="Maximum videos to process")
    ap.add_argument("--resume", action="store_true", help="Resume from previous session")
    
    args = ap.parse_args()

    url = normalize_to_playlist_url(args.playlist_url)
    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)

    print(f"[info] Processing large playlist: {url}")
    videos, playlist_title = list_video_entries(url)
    
    if not videos:
        print("[error] No videos found in playlist")
        sys.exit(1)
    
    playlist_dir = outdir / playlist_title
    playlist_dir.mkdir(parents=True, exist_ok=True)
    progress_file = playlist_dir / ".progress.json"
    
    # Handle resume functionality
    processed_videos = set()
    if args.resume:
        processed_videos = load_progress(progress_file)
        print(f"[resume] Found {len(processed_videos)} previously processed videos")
    
    # Apply limits and starting point
    if args.start_from > 0:
        videos = videos[args.start_from:]
        print(f"[info] Starting from video #{args.start_from}")
    
    if args.max_videos:
        videos = videos[:args.max_videos]
        print(f"[info] Limited to {args.max_videos} videos")
    
    total_videos = len(videos)
    print(f"[info] Processing {total_videos} videos in batches of {args.batch_size}")
    print(f"[info] Base delay: {args.base_delay}s, Batch delay: {args.batch_delay}s")
    print(f"[info] Output folder: {playlist_dir}")
    
    saved, skipped, failed, rate_limited = 0, 0, 0, 0
    current_delay = args.base_delay
    
    for batch_start in range(0, total_videos, args.batch_size):
        batch_end = min(batch_start + args.batch_size, total_videos)
        batch_num = batch_start // args.batch_size + 1
        total_batches = (total_videos + args.batch_size - 1) // args.batch_size
        
        print(f"\n[batch] Starting batch {batch_num}/{total_batches} (videos {batch_start+1}-{batch_end})")
        
        batch_saved = 0
        batch_start_time = time.time()
        
        for idx in range(batch_start, batch_end):
            video = videos[idx]
            video_num = args.start_from + idx + 1
            
            vid = video.get("id") or (video.get("url") or "").split("v=")[-1]
            title = sanitize(video.get("title") or vid or "unknown")
            
            progress = f"[{video_num}/{args.start_from + total_videos}]"
            
            if not vid:
                print(f"[warn] {progress} Missing video ID, skipping")
                skipped += 1
                continue
            
            # Skip if already processed
            if vid in processed_videos:
                print(f"[skip] {progress} {title[:50]}... (already processed)")
                continue
            
            file_path = playlist_dir / f"{title}.txt"
            if file_path.exists():
                print(f"[skip] {progress} {title[:50]}... (file exists)")
                processed_videos.add(vid)
                continue
            
            # Fetch transcript with robust error handling
            print(f"[fetch] {progress} {title[:60]}...")
            chunks, method = fetch_transcript_robust(vid, args.langs)
            
            # Write result
            with file_path.open("w", encoding="utf-8") as f:
                if not chunks:
                    f.write("(no transcript)\n")
                    print(f"[no-tx] {progress} No transcript available")
                    failed += 1
                else:
                    for c in chunks:
                        f.write(c.text.replace("\n"," ") + "\n")
                    print(f"[saved] {progress} Success ({method}) - {len(chunks)} segments")
                    saved += 1
                    batch_saved += 1
            
            # Mark as processed
            processed_videos.add(vid)
            
            # Save progress periodically
            if len(processed_videos) % 10 == 0:
                save_progress(progress_file, processed_videos)
            
            # Adaptive delay with randomization
            sleep_time = current_delay + random.uniform(0, current_delay * 0.5)
            time.sleep(sleep_time)
        
        # Batch summary
        batch_time = time.time() - batch_start_time
        print(f"[batch] Completed batch {batch_num}: {batch_saved} saved, {batch_time:.1f}s elapsed")
        
        # Inter-batch delay (except for last batch)
        if batch_end < total_videos:
            print(f"[wait] Pausing {args.batch_delay}s before next batch...")
            time.sleep(args.batch_delay)
    
    # Final save and summary
    save_progress(progress_file, processed_videos)
    
    print(f"\n[COMPLETE] Final Results:")
    print(f"  ✅ Saved: {saved}")
    print(f"  ⏭️  Skipped: {skipped}")
    print(f"  ❌ Failed: {failed}")
    print(f"  📁 Output: {playlist_dir.resolve()}")
    print(f"  💾 Progress saved to: {progress_file}")
    
    if failed > 0:
        print(f"\n[tip] {failed} videos had no transcripts - this is normal for many YouTube videos")

if __name__ == "__main__":
    main()