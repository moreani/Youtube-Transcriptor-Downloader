# YouTube Playlist Transcript Downloader

This tool automatically downloads transcripts from all videos in a YouTube playlist and saves each video's transcript as a separate text file.

## What This Tool Does

**NEW: Universal Extractor** - Now supports entire YouTube channels!
- Takes a YouTube **channel**, **playlist**, or **individual video** URL
- Downloads the transcript (subtitles) from each video
- Creates one text file per video with the video title as the filename
- Organizes all files in folders named after the channel/playlist
- Supports date filtering, batch processing, and resume functionality

**Example:** If your playlist has 5 videos, you'll get 5 separate text files.

## Requirements

- **Mac or Windows computer**
- **Python 3.7 or newer** (usually pre-installed on Mac)
- **Internet connection**

## Setup Instructions (One-time only)

### Step 1: Open Terminal (Mac) or Command Prompt (Windows)

**On Mac:**
- Press `Cmd + Space` to open Spotlight
- Type "Terminal" and press Enter

**On Windows:**
- Press `Win + R`
- Type "cmd" and press Enter

### Step 2: Navigate to the Tool Folder

```bash
cd "/path/to/Youtube Transcriptor"
```

Replace `/path/to/Youtube Transcriptor` with the actual path where this folder is located.

### Step 3: Install Required Libraries (One-time setup)

```bash
# Activate the virtual environment
source .venv/bin/activate

# Install required packages (if not already installed)
pip install yt-dlp youtube-transcript-api
```

## How to Use

### Step 1: Get Your Playlist URL

1. Go to YouTube and find the playlist you want
2. Copy the playlist URL from your browser's address bar
   - It should look like: `https://www.youtube.com/playlist?list=XXXXXXXXXX`
   - Or it might be a video URL with `&list=` in it

### Step 2: Run the Tool

#### **Option A: Universal Extractor (RECOMMENDED - Works with channels AND playlists)**

Open Terminal/Command Prompt and run:

```bash
# Navigate to the tool folder
cd "/path/to/Youtube Transcriptor"

# Activate virtual environment
source .venv/bin/activate

# For YouTube CHANNELS (gets ALL videos from the channel)
python universal_transcript_extractor.py "https://www.youtube.com/@ChannelName/videos"

# For PLAYLISTS (also works with the universal extractor)
python universal_transcript_extractor.py "YOUR_PLAYLIST_URL_HERE"
```

#### **Option B: Original Playlist-Only Tool**

```bash
# Navigate to the tool folder
cd "/path/to/Youtube Transcriptor"

# Activate virtual environment
source .venv/bin/activate

# Run the original tool (playlists only)
python playlist_video_transcripts.py "YOUR_PLAYLIST_URL_HERE"
```

**Channel Examples:**
```bash
# Get transcripts from entire channel
python universal_transcript_extractor.py "https://www.youtube.com/@SakatasHomma/videos"

# Limit to first 50 videos from channel
python universal_transcript_extractor.py "https://www.youtube.com/@SakatasHomma/videos" --max-videos 50

# Only videos from 2024
python universal_transcript_extractor.py "https://www.youtube.com/@SakatasHomma/videos" --date-after 20240101
```

**Playlist Example:**
```bash
python universal_transcript_extractor.py "https://www.youtube.com/playlist?list=PLPNW_gerXa4OwtESKVrZF3PSnrNit4ngb"
```

### Step 3: Find Your Files

The tool will create a folder structure like this:
```
Youtube Transcriptor/
└── playlist_transcripts/
    └── Your Playlist Name/
        ├── Video Title 1.txt
        ├── Video Title 2.txt
        └── Video Title 3.txt
```

## Advanced Options

### Universal Extractor Options (Channels & Playlists)

```bash
# Custom output folder
python universal_transcript_extractor.py "CHANNEL_OR_PLAYLIST_URL" --out my_custom_folder

# Different languages
python universal_transcript_extractor.py "CHANNEL_OR_PLAYLIST_URL" --langs es en fr

# Conservative mode (recommended - slower but safer)
python universal_transcript_extractor.py "CHANNEL_OR_PLAYLIST_URL" --conservative

# Ultra-safe mode (slowest but safest for very large channels)
python universal_transcript_extractor.py "CHANNEL_OR_PLAYLIST_URL" --safe-mode

# Manual delay control
python universal_transcript_extractor.py "CHANNEL_OR_PLAYLIST_URL" --delay 5.0 --batch-delay 300

# Date range filtering (for channels)
python universal_transcript_extractor.py "CHANNEL_URL" --date-after 20240101 --date-before 20241231

# Resume interrupted processing
python universal_transcript_extractor.py "CHANNEL_URL" --resume

# Limit number of videos
python universal_transcript_extractor.py "CHANNEL_URL" --max-videos 100
```

### Original Tool Options (Playlists Only)

```bash
# Custom output folder
python playlist_video_transcripts.py "YOUR_PLAYLIST_URL" --out my_custom_folder

# Different languages  
python playlist_video_transcripts.py "YOUR_PLAYLIST_URL" --langs es en fr

# Slower processing (if getting errors)
python playlist_video_transcripts.py "YOUR_PLAYLIST_URL" --delay 2.0
```

## Common Issues & Solutions

### "No module named 'yt_dlp'" Error
**Solution:** Make sure you activated the virtual environment and installed the packages:
```bash
source .venv/bin/activate
pip install yt-dlp youtube-transcript-api
```

### "No transcripts found" for some videos
**Reason:** Some videos don't have transcripts/subtitles available.
**Result:** The tool will create an empty file with "(no transcript)" written inside.

### Files already exist
**Behavior:** The tool will skip videos that already have transcript files and won't overwrite them.

### Playlist URL not working
**Try these formats:**
- Full playlist URL: `https://www.youtube.com/playlist?list=XXXXXXXXXX`
- Video URL with playlist: `https://www.youtube.com/watch?v=YYYYYYYY&list=XXXXXXXXXX`

## What You'll Get

Each text file contains:
- The full transcript/subtitles of one video
- All text from the video in chronological order
- One line per subtitle/caption
- Clean, readable text format

## Tips for Success

1. **Use the full playlist URL** - copy it directly from your browser
2. **Check your internet connection** - the tool needs to download data
3. **Be patient** - processing takes about 30 seconds per video
4. **Don't close the terminal** while the tool is running
5. **Check the output folder** when complete

## File Locations

- **Tool:** `playlist_video_transcripts.py`
- **Output:** `playlist_transcripts/[Playlist Name]/`
- **This guide:** `README.md`

## Need Help?

If you encounter issues:
1. Make sure Python is installed: `python --version`
2. Check your internet connection
3. Verify the playlist URL is correct and public
4. Try running with `--delay 2.0` for slower processing

---

**Note:** This tool only works with public YouTube playlists and videos that have transcripts/subtitles available.# Youtube-transcriptor-v2
