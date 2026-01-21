#!/usr/bin/env python3
"""
Process YouTube videos from Excel file and extract transcripts
Uses yt-dlp method to avoid rate limiting
"""

import pandas as pd
import re
import time
import random
import json
import tempfile
import os
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import yt_dlp
from datetime import datetime

def sanitize(filename: str) -> str:
    """Clean filename for file system compatibility"""
    return re.sub(r'[\\/\*\?:"<>\|]+', "_", filename)

def extract_video_id(url: str) -> str:
    """Extract video ID from YouTube URL"""
    if not url or pd.isna(url):
        return None
    
    url = str(url).strip()
    parsed = urlparse(url)
    
    # Handle youtu.be short URLs
    if 'youtu.be' in url:
        return parsed.path.strip('/')
    
    # Handle regular YouTube URLs
    if 'youtube.com' in url:
        if 'watch?v=' in url:
            qs = parse_qs(parsed.query or "")
            if "v" in qs and qs["v"]:
                return qs["v"][0]
    
    return None

def extract_captions_yt_dlp(video_id: str, temp_dir: str):
    """Extract captions using yt-dlp (more reliable, avoids rate limiting)"""
    
    video_url = f"https://www.youtube.com/watch?v={video_id}"
    
    ydl_opts = {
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
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        try:
            info = ydl.extract_info(video_url, download=False)
            
            if not info:
                return None, "No video info"
            
            # Process subtitles
            ydl.process_info(info)
            
            # Look for subtitle files
            possible_files = [
                f'video_{video_id}.en.vtt',
                f'video_{video_id}.en.auto.vtt',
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
            elif "unavailable" in error_msg.lower():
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
    # Configuration
    excel_file = "Youtube Links.xlsx"
    output_dir = Path("transcripts/Excel_Videos")
    delay_between_videos = 2.0  # seconds
    batch_size = 20  # videos per batch
    batch_delay = 0  # no delay between batches
    
    # Create output directory
    output_dir.mkdir(parents=True, exist_ok=True)
    progress_file = output_dir / ".progress.json"
    
    print(f"[info] Reading Excel file: {excel_file}")
    try:
        df = pd.read_excel(excel_file)
    except Exception as e:
        print(f"[error] Failed to read Excel file: {e}")
        return
    
    print(f"[info] Found {len(df)} rows in Excel file")
    
    # Verify columns exist
    if 'Links' not in df.columns:
        print(f"[error] 'Links' column not found. Available columns: {df.columns.tolist()}")
        return
    
    # Load previous progress if exists
    processed_videos, stats = load_progress(progress_file)
    if processed_videos:
        print(f"[resume] Found {len(processed_videos)} previously processed videos")
    
    total_videos = len(df)
    
    print(f"[info] Processing {total_videos} videos in batches of {batch_size}")
    print(f"[info] Using yt-dlp method to avoid rate limiting")
    
    with tempfile.TemporaryDirectory() as temp_dir:
        for batch_start in range(0, total_videos, batch_size):
            batch_end = min(batch_start + batch_size, total_videos)
            batch_num = batch_start // batch_size + 1
            total_batches = (total_videos + batch_size - 1) // batch_size
            
            print(f"\n[batch] Starting batch {batch_num}/{total_batches} (videos {batch_start+1}-{batch_end})")
            
            for idx in range(batch_start, batch_end):
                row = df.iloc[idx]
                video_num = idx + 1
                
                # Get video link and title
                video_url = row.get('Links')
                title = row.get('Title', f'Video_{idx+1}')
                
                if pd.isna(title) or not str(title).strip():
                    title = f'Video_{idx+1}'
                
                # Extract video ID
                video_id = extract_video_id(video_url)
                
                if not video_id:
                    print(f"[skip] [{video_num}/{total_videos}] Invalid URL: {video_url}")
                    stats['skipped'] += 1
                    continue
                
                # Clean title for filename
                clean_title = sanitize(str(title))
                output_file = output_dir / f"{clean_title}.txt"
                
                progress = f"[{video_num}/{total_videos}]"
                
                # Skip if already processed (from progress file)
                if video_id in processed_videos:
                    print(f"[skip] {progress} {clean_title[:50]}... (already processed)")
                    continue
                
                # Skip if file already exists
                if output_file.exists():
                    print(f"[skip] {progress} {clean_title[:50]}... (file exists)")
                    processed_videos.add(video_id)
                    stats['skipped'] += 1
                    continue
                
                # Fetch transcript using yt-dlp
                print(f"[fetch] {progress} {title[:60]}...")
                subtitle_path, status = extract_captions_yt_dlp(video_id, temp_dir)
                
                # Handle rate limiting
                if status == "rate_limited":
                    stats['rate_limited'] += 1
                    extra_pause = random.uniform(120, 300)
                    delay_between_videos = min(delay_between_videos * 1.5, 20.0)
                    print(f"[rate-limit] Taking extra {extra_pause:.0f}s pause")
                    time.sleep(extra_pause)
                
                # Initialize for remark tracking
                transcript_text = ""
                word_count = 0
                remark = ""
                
                # Write result
                if subtitle_path and subtitle_path.exists():
                    transcript_text = parse_vtt_to_text(subtitle_path)
                    
                    if transcript_text.strip():
                        with open(output_file, 'w', encoding='utf-8') as f:
                            f.write(transcript_text)
                        
                        word_count = len(transcript_text.split())
                        print(f"[saved] {progress} Success! ({word_count} words)")
                        stats['saved'] += 1
                        remark = 'Download transcript'
                    else:
                        with open(output_file, 'w', encoding='utf-8') as f:
                            f.write("(no transcript)\n")
                        print(f"[empty] {progress} Empty transcript")
                        stats['failed'] += 1
                        remark = '❌ Empty transcript'
                    
                    # Clean up temp file
                    try:
                        os.unlink(subtitle_path)
                    except:
                        pass
                else:
                    with open(output_file, 'w', encoding='utf-8') as f:
                        f.write("(no transcript)\n")
                    print(f"[failed] {progress} {status}")
                    stats['failed'] += 1
                    remark = f'❌ {status}'
                
                # Mark as processed and save progress
                processed_videos.add(video_id)
                
                # Update remark in Excel
                if 'Remark' in df.columns:
                    df.at[idx, 'Remark'] = remark
                
                if len(processed_videos) % 5 == 0:
                    save_progress(progress_file, processed_videos, stats)
                    # Save Excel file every 5 videos
                    try:
                        df.to_excel(excel_file, index=False)
                    except Exception as e:
                        print(f"[warn] Failed to save Excel: {e}")
                
                # Apply delay
                sleep_time = delay_between_videos * random.uniform(0.9, 1.3)
                time.sleep(sleep_time)
            
            # Inter-batch delay
            if batch_end < total_videos:
                print(f"[wait] Batch complete. Waiting {batch_delay}s before next batch...")
                time.sleep(batch_delay)
    
        # Final save
        save_progress(progress_file, processed_videos, stats)
        
        # Final Excel save
        try:
            df.to_excel(excel_file, index=False)
            print(f"\n[info] Updated Excel file with remarks")
        except Exception as e:
            print(f"[warn] Failed to save final Excel: {e}")
    
    # Final summary
    print(f"\n[COMPLETE] Final Results:")
    print(f"  ✅ Saved: {stats['saved']}")
    print(f"  ⏭️  Skipped: {stats['skipped']}")
    print(f"  ❌ Failed: {stats['failed']}")
    print(f"  🚫 Rate Limited: {stats['rate_limited']}")
    print(f"  📁 Output: {output_dir.resolve()}")
    
    success_rate = (stats['saved'] / (stats['saved'] + stats['failed']) * 100) if (stats['saved'] + stats['failed']) > 0 else 0
    print(f"  📊 Success rate: {success_rate:.1f}%")

if __name__ == "__main__":
    main()
