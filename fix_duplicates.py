#!/usr/bin/env python3
"""
Fix duplicate lines in existing transcript files
"""

import re
from pathlib import Path

def clean_transcript_file(file_path):
    """Remove duplicate lines from a transcript file"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        lines = content.split('\n')
        clean_lines = []
        prev_line = ""
        
        for line in lines:
            line = line.strip()
            
            # Skip empty lines and metadata
            if not line or line.startswith('Kind:') or line.startswith('Language:'):
                continue
            
            # Skip if it's the same as the previous line (duplicate)
            if line != prev_line and line not in clean_lines[-3:]:
                clean_lines.append(line)
                prev_line = line
        
        # Write cleaned content back
        cleaned_content = '\n'.join(clean_lines)
        
        # Only update if content actually changed
        if cleaned_content != content.strip():
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(cleaned_content)
            return True
        return False
        
    except Exception as e:
        print(f"Error processing {file_path}: {e}")
        return False

def main():
    transcript_dir = Path("playlist_transcripts/Huberman Lab")
    
    if not transcript_dir.exists():
        print("No transcript directory found")
        return
    
    txt_files = list(transcript_dir.glob("*.txt"))
    
    # Filter out files that are too small (likely just "(no transcript)")
    large_files = [f for f in txt_files if f.stat().st_size > 100]
    
    print(f"Found {len(large_files)} transcript files to clean")
    
    fixed_count = 0
    for file_path in large_files:
        print(f"Processing: {file_path.name[:60]}...")
        
        if clean_transcript_file(file_path):
            fixed_count += 1
            print(f"  ✅ Fixed duplicates")
        else:
            print(f"  ⏭️ No changes needed")
    
    print(f"\n[COMPLETE] Fixed {fixed_count} files out of {len(large_files)} total")

if __name__ == "__main__":
    main()