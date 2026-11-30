#!/usr/bin/env python3
"""
Batch convert all MQO files in the extracted folder.
"""

import os
import sys
import subprocess
from pathlib import Path


def find_mqo_files(root_dir: str) -> list:
    """Find all MQO files recursively."""
    mqo_files = []
    for root, dirs, files in os.walk(root_dir):
        for file in files:
            if file.lower().endswith('.mqo'):
                mqo_files.append(os.path.join(root, file))
    return sorted(mqo_files)


def convert_mqo(mqo_path: str, output_base: str, options: list) -> bool:
    """Convert a single MQO file."""
    rel_path = os.path.relpath(mqo_path, "/config/mqo_to_bedrock/extracted2")
    # Create output directory based on relative path
    out_dir = os.path.join(output_base, os.path.splitext(rel_path)[0])
    os.makedirs(out_dir, exist_ok=True)

    # Add texture base dirs option
    texture_dirs = [
        "/config/mqo_to_bedrock/extracted2",
        os.path.dirname(mqo_path)
    ]
    texture_dirs_str = ",".join(texture_dirs)

    cmd = [
        sys.executable, "mqo_to_bedrock.py",
        mqo_path,
        "-o", out_dir,
        "--texture-base-dirs", texture_dirs_str
    ] + options

    print(f"\n{'='*60}")
    print(f"Converting: {rel_path}")
    print(f"Output: {out_dir}")
    print(f"{'='*60}")

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if result.returncode == 0:
            print(result.stdout)
            return True
        else:
            print(f"ERROR: {result.stderr}")
            return False
    except subprocess.TimeoutExpired:
        print("ERROR: Conversion timed out")
        return False
    except Exception as e:
        print(f"ERROR: {e}")
        return False


def main():
    # Configuration
    extracted_dir = "/config/mqo_to_bedrock/extracted2"
    output_base = "/config/mqo_to_bedrock/batch_output"
    options = [
        "--build-atlas",
        "--multi-texture",
        "--normalize-uvs",
        "--texture-width", "256",
        "--texture-height", "256"
    ]

    # Find all MQO files
    mqo_files = find_mqo_files(extracted_dir)
    print(f"Found {len(mqo_files)} MQO files")

    # Convert each
    success = 0
    failed = 0

    for mqo_file in mqo_files:
        if convert_mqo(mqo_file, output_base, options):
            success += 1
        else:
            failed += 1

    print(f"\n{'='*60}")
    print(f"Batch conversion complete!")
    print(f"  Success: {success}")
    print(f"  Failed: {failed}")
    print(f"  Total: {len(mqo_files)}")
    print(f"Output directory: {output_base}")


if __name__ == "__main__":
    main()