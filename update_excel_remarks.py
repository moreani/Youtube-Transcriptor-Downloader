#!/usr/bin/env python3
"""
Update Excel file remarks for videos that have already been downloaded
"""

import pandas as pd
import re
from pathlib import Path

def sanitize(filename: str) -> str:
    """Clean filename for file system compatibility"""
    return re.sub(r'[\\/\*\?:"<>\|]+', "_", filename)

def main():
    excel_file = "Youtube Links.xlsx"
    output_dir = Path("transcripts/Excel_Videos")
    
    print(f"[info] Reading Excel file: {excel_file}")
    df = pd.read_excel(excel_file)
    
    print(f"[info] Found {len(df)} rows")
    
    # Ensure Remark column exists
    if 'Remark' not in df.columns:
        df['Remark'] = ''
        print("[info] Created 'Remark' column")
    
    updated = 0
    
    for idx in range(len(df)):
        title = df.at[idx, 'Title']
        
        if pd.isna(title) or not str(title).strip():
            title = f'Video_{idx+1}'
        
        # Clean title for filename
        clean_title = sanitize(str(title))
        transcript_file = output_dir / f"{clean_title}.txt"
        
        # Check if transcript file exists
        if transcript_file.exists():
            # Read file to check if it has content
            try:
                with open(transcript_file, 'r', encoding='utf-8') as f:
                    content = f.read().strip()
                
                if content and content != "(no transcript)":
                    # Update remark if not already set
                    current_remark = df.at[idx, 'Remark']
                    if pd.isna(current_remark) or str(current_remark).strip() == '':
                        df.at[idx, 'Remark'] = 'Download transcript'
                        updated += 1
                        print(f"[update] #{idx+1}: {title[:50]}... -> 'Download transcript'")
                    else:
                        print(f"[skip] #{idx+1}: {title[:50]}... (already has remark: {current_remark})")
                else:
                    # Update remark for empty transcripts
                    current_remark = df.at[idx, 'Remark']
                    if pd.isna(current_remark) or str(current_remark).strip() == '':
                        df.at[idx, 'Remark'] = 'Issue: No transcript available'
                        updated += 1
                        print(f"[update] #{idx+1}: {title[:50]}... -> 'Issue: No transcript available'")
                    else:
                        print(f"[skip] #{idx+1}: {title[:50]}... (already has remark)")
            except Exception as e:
                print(f"[error] #{idx+1}: Failed to read file: {e}")
        else:
            print(f"[missing] #{idx+1}: {title[:50]}... (no transcript file)")
    
    # Save updated Excel file
    if updated > 0:
        print(f"\n[save] Updating {updated} remarks in Excel file...")
        df.to_excel(excel_file, index=False)
        print(f"[success] Excel file updated!")
    else:
        print(f"\n[info] No updates needed")

if __name__ == "__main__":
    main()
