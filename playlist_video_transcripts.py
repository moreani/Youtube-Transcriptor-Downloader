#!/usr/bin/env python3
import argparse, re, time, sys, random
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import yt_dlp
from youtube_transcript_api import YouTubeTranscriptApi, NoTranscriptFound, TranscriptsDisabled, VideoUnavailable
from youtube_transcript_api._errors import VideoUnplayable, IpBlocked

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

def fetch_transcript(video_id: str, langs, max_retries=3):
    """Fetch transcript with retry logic and exponential backoff"""
    for attempt in range(max_retries):
        try:
            api = YouTubeTranscriptApi()
            return api.fetch(video_id, languages=langs)
        except NoTranscriptFound:
            try:
                api = YouTubeTranscriptApi()
                tlist = api.list(video_id)
                for tr in tlist:
                    try:
                        return tr.fetch()
                    except Exception:
                        continue
                return None
            except Exception:
                return None
        except (TranscriptsDisabled, VideoUnavailable, VideoUnplayable):
            return None
        except IpBlocked:
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt) * 60 + random.randint(30, 120)  # 1-3 minutes + random
                print(f"[rate-limit] IP blocked, waiting {wait_time} seconds before retry {attempt + 1}/{max_retries}")
                time.sleep(wait_time)
                continue
            else:
                print(f"[error] IP blocked after {max_retries} retries for video {video_id}")
                return None
        except Exception as e:
            if attempt < max_retries - 1:
                wait_time = (2 ** attempt) * 10 + random.randint(5, 15)
                print(f"[retry] Error {str(e)[:50]}..., waiting {wait_time}s, retry {attempt + 1}/{max_retries}")
                time.sleep(wait_time)
                continue
            else:
                print(f"[error] Failed after {max_retries} retries: {str(e)[:100]}")
                return None
    return None

def main():
    ap = argparse.ArgumentParser(
        description="Create one plain-text transcript (.txt) per video in a YouTube playlist."
    )
    ap.add_argument("playlist_url", help="Playlist URL OR a video URL that includes &list=PLAYLIST_ID")
    ap.add_argument("--out", default="playlist_transcripts", help="Output base folder (default: %(default)s)")
    ap.add_argument("--langs", nargs="*", default=["en","en-US"], help="Preferred languages (default: %(default)s)")
    ap.add_argument("--delay", type=float, default=1.0, help="Delay between requests in seconds (default: %(default)s)")
    ap.add_argument("--batch-size", type=int, default=50, help="Process videos in batches (default: %(default)s)")
    ap.add_argument("--adaptive-delay", action="store_true", help="Increase delay automatically if rate limited")
    ap.add_argument("--max-videos", type=int, help="Maximum number of videos to process")
    args = ap.parse_args()

    url = normalize_to_playlist_url(args.playlist_url)
    outdir = Path(args.out); outdir.mkdir(parents=True, exist_ok=True)

    print(f"[info] Using playlist URL: {url}")
    videos, playlist_title = list_video_entries(url)
    if not videos:
        print("[error] No videos found in this playlist URL.")
        sys.exit(2)

    playlist_dir = outdir / playlist_title
    playlist_dir.mkdir(parents=True, exist_ok=True)
    print(f"[info] Writing transcripts into: {playlist_dir}")

    saved, skipped, rate_limited = 0, 0, 0
    current_delay = args.delay
    total_videos = len(videos)
    
    # Limit videos if specified
    if args.max_videos:
        videos = videos[:args.max_videos]
        print(f"[info] Processing first {len(videos)} videos (limited by --max-videos)")
    
    print(f"[info] Processing {len(videos)} videos in batches of {args.batch_size}")
    
    for idx, e in enumerate(videos, 1):
        vid = e.get("id") or (e.get("url") or "").split("v=")[-1]
        title = sanitize(e.get("title") or vid)
        
        # Progress indicator
        progress = f"[{idx}/{len(videos)}]"
        
        if not vid:
            print(f"[warn] {progress} missing video id, skipping.")
            skipped += 1
            continue

        file_path = playlist_dir / f"{title}.txt"
        if file_path.exists():
            print(f"[skip] {progress} {file_path.name} (already exists)")
            continue

        # Batch progress
        if idx % args.batch_size == 1 and idx > 1:
            print(f"[batch] Starting batch {(idx-1)//args.batch_size + 1}, current delay: {current_delay:.1f}s")
            
        chunks = fetch_transcript(vid, args.langs)
        
        # Check if we got rate limited (no chunks due to IP block)
        if chunks is None and "[error] IP blocked" in sys.stdout:
            rate_limited += 1
            if args.adaptive_delay:
                current_delay = min(current_delay * 1.5, 10.0)  # Max 10 seconds
                print(f"[adaptive] Increasing delay to {current_delay:.1f}s due to rate limiting")
        
        with file_path.open("w", encoding="utf-8") as f:
            if not chunks:
                f.write("(no transcript)\n")
                print(f"[no-tx] {progress} {file_path.name}")
            else:
                for c in chunks:
                    f.write(c.text.replace("\n"," ") + "\n")
                print(f"[saved] {progress} {file_path.name}")
                saved += 1

        # Use current delay (might be adaptive)
        sleep_time = current_delay + random.uniform(0, current_delay * 0.3)  # Add some randomness
        time.sleep(sleep_time)

    print(f"[done] Saved: {saved}, Skipped: {skipped}, Rate Limited: {rate_limited}, Out: {playlist_dir.resolve()}")

if __name__ == "__main__":
    main()
