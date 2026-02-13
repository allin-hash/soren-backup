#!/usr/bin/env python3
"""
Extract all code blocks from the Opus rebuild markdown file.
"""

import re
import os
from pathlib import Path

def extract_code_blocks(md_file):
    """Extract all code blocks with their filenames from markdown."""
    with open(md_file, 'r', encoding='utf-8') as f:
        content = f.read()

    # Pattern to match ### `filename` followed by ```language
    pattern = r'###\s+`([^`]+)`\s*\n\s*```(\w+)\s*\n(.*?)\n```'

    matches = re.findall(pattern, content, re.DOTALL)

    code_blocks = []
    for filename, language, code in matches:
        code_blocks.append({
            'filename': filename,
            'language': language,
            'code': code
        })

    print(f"Found {len(code_blocks)} code blocks with filenames")
    for block in code_blocks:
        print(f"  - {block['filename']} ({block['language']})")

    return code_blocks

def write_code_blocks(code_blocks, base_dir):
    """Write extracted code blocks to their respective files."""
    base_path = Path(base_dir)

    for block in code_blocks:
        filename = block['filename']
        code = block['code']

        # Determine full path
        filepath = base_path / filename

        # Create parent directories if needed
        filepath.parent.mkdir(parents=True, exist_ok=True)

        # Write the file
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(code)

        print(f"✓ Written: {filepath}")

def main():
    md_file = '/Users/siddhaperformance/Desktop/soren/opus_rebuild_2026-02-11_17-31-27.md'
    base_dir = '/Users/siddhaperformance/Desktop/soren'

    print("Extracting code blocks from Opus rebuild...")
    code_blocks = extract_code_blocks(md_file)

    print("\nWriting files...")
    write_code_blocks(code_blocks, base_dir)

    print("\n✓ Extraction complete!")

if __name__ == '__main__':
    main()
