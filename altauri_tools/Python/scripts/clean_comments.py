#!/usr/bin/env python3
"""
Clean Comments - Remove comments and empty lines from Haxe code.
Safely ignores comment markers inside string literals.

Can clean a single file, or recursively clean an entire folder of
Haxe classes into a new destination tree.
"""

import re
import sys
from pathlib import Path
from typing import Callable, Dict, Any

# Script metadata (required by main.py)
NAME = "Clean Comments"
DESCRIPTION = "Remove comments and blank lines from a Haxe class tree, writing a cleaned copy to a new folder"


def prompt_input(root: Any):
    """
    Ask the user for the source folder (Haxe classes) and the destination
    folder where the cleaned tree should be written.
    Returns a dict for main.py to hand to execute(), or None if cancelled.
    """
    from tkinter import filedialog

    source_dir = filedialog.askdirectory(
        parent=root,
        title="Select source folder containing Haxe classes",
    )
    if not source_dir:
        return None

    output_dir = filedialog.askdirectory(
        parent=root,
        title="Select (or create) the destination folder for the clean tree",
    )
    if not output_dir:
        return None

    return {"source_dir": source_dir, "output_dir": output_dir}


def execute(input_spec: Any, log: Callable[[str], None]) -> Dict[str, Any]:
    """
    Main execution function.
    Accepts either:
      - a single file path (str)          -> cleans that one file
      - {"source_dir": ..., "output_dir": ...} (dict) -> cleans a whole tree
    """
    if isinstance(input_spec, dict):
        source_dir = input_spec.get("source_dir")
        output_dir = input_spec.get("output_dir")
        if not source_dir or not output_dir:
            raise ValueError("Tree cleanup requires source_dir and output_dir")
        return _clean_tree(Path(source_dir), Path(output_dir), log)

    if isinstance(input_spec, str):
        return _clean_single_file(Path(input_spec), log)

    raise TypeError("Input must be a file path or a source/output directory request")


def _clean_single_file(input_path: Path, log: Callable[[str], None]) -> Dict[str, Any]:
    if not input_path.exists():
        raise FileNotFoundError(f"File not found: {input_path}")

    log(f"Reading file: {input_path}")
    content = input_path.read_text(encoding='utf-8')

    log("Removing comments and blank lines...")
    cleaned_content = remove_comments_and_blanks(content)

    output_path = input_path.parent / f"{input_path.stem}_clean{input_path.suffix}"
    log(f"Writing output: {output_path}")
    output_path.write_text(cleaned_content, encoding='utf-8')

    stats = _line_stats(content, cleaned_content)
    stats['input_file'] = str(input_path)
    stats['output_file'] = str(output_path)

    _log_summary(log, stats, output_path.name)
    return stats


def _clean_tree(source_dir: Path, output_dir: Path, log: Callable[[str], None]) -> Dict[str, Any]:
    if not source_dir.is_dir():
        raise NotADirectoryError(f"Source directory not found: {source_dir}")

    source_files = sorted(p for p in source_dir.rglob("*.hx") if p.is_file())
    if not source_files:
        raise ValueError(f"No .hx files found in {source_dir}")

    log(f"Source: {source_dir}")
    log(f"Destination: {output_dir}")
    log(f"Processing {len(source_files)} Haxe files...")

    total_original_lines = 0
    total_cleaned_lines = 0

    for source_file in source_files:
        relative_path = source_file.relative_to(source_dir)
        content = source_file.read_text(encoding='utf-8')
        cleaned_content = remove_comments_and_blanks(content)

        dest_file = output_dir / relative_path
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        dest_file.write_text(cleaned_content, encoding='utf-8')

        total_original_lines += len(content.split('\n'))
        total_cleaned_lines += len(cleaned_content.split('\n'))
        log(f"  {relative_path}")

    removed_lines = total_original_lines - total_cleaned_lines
    percent_removed = (removed_lines / total_original_lines * 100) if total_original_lines else 0

    stats = {
        'source_directory': str(source_dir),
        'output_directory': str(output_dir),
        'files_processed': len(source_files),
        'original_lines': total_original_lines,
        'cleaned_lines': total_cleaned_lines,
        'removed_lines': removed_lines,
        'percent_removed': round(percent_removed, 1),
    }

    log(f"\n{'=' * 60}")
    log(f"CLEANING COMPLETE")
    log(f"{'=' * 60}")
    log(f"  Files processed:    {stats['files_processed']:,}")
    log(f"  Original lines:     {stats['original_lines']:,}")
    log(f"  Lines after clean:  {stats['cleaned_lines']:,}")
    log(f"  Removed (comments/blank): {stats['removed_lines']:,} ({percent_removed:.1f}%)")
    log(f"  Output saved to:    {output_dir}")
    log(f"{'=' * 60}")

    return stats


def _line_stats(content: str, cleaned_content: str) -> Dict[str, Any]:
    original_lines = len(content.split('\n'))
    cleaned_lines = len(cleaned_content.split('\n'))
    removed_lines = original_lines - cleaned_lines
    percent_removed = (removed_lines / original_lines * 100) if original_lines > 0 else 0
    code_lines = sum(1 for line in cleaned_content.split('\n') if line.strip())

    return {
        'original_lines': original_lines,
        'cleaned_lines': cleaned_lines,
        'pure_code_lines': code_lines,
        'removed_lines': removed_lines,
        'percent_removed': round(percent_removed, 1),
    }


def _log_summary(log: Callable[[str], None], stats: Dict[str, Any], output_name: str) -> None:
    log(f"\n{'=' * 60}")
    log(f"CLEANING COMPLETE")
    log(f"{'=' * 60}")
    log(f"  Original lines:     {stats['original_lines']:,}")
    log(f"  Lines after clean:  {stats['cleaned_lines']:,}")
    log(f"  Pure code lines:    {stats['pure_code_lines']:,}")
    log(f"  Removed (comments/blank): {stats['removed_lines']:,} ({stats['percent_removed']:.1f}%)")
    log(f"  Output saved to:    {output_name}")
    log(f"{'=' * 60}")


def remove_comments_and_blanks(content: str) -> str:
    """
    Remove single-line (//), multi-line (/* */) comments, and blank lines.
    Crucially, it preserves '//' or '/*' if they are inside string literals.
    """
    # Regex explanation:
    # Group 1: String literals (double or single quotes, handling escapes)
    # Group 2: Single-line comments
    # Group 3: Multi-line comments
    pattern = r'("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')|(//.*?$)|(/\*.*?\*/)'

    def replacer(match):
        # If Group 1 matched (it's a string), keep it exactly as is
        if match.group(1):
            return match.group(1)
        # If Group 2 or 3 matched (it's a comment), replace with empty string
        return ''

    # Apply regex with MULTILINE (for ^ and $) and DOTALL (for /* ... */)
    no_comments = re.sub(pattern, replacer, content, flags=re.MULTILINE | re.DOTALL)

    # Remove blank lines and lines with only whitespace
    lines = no_comments.split('\n')
    cleaned_lines = [line for line in lines if line.strip() != '']

    return '\n'.join(cleaned_lines)


if __name__ == '__main__':
    # Standalone execution support
    def print_log(msg: str):
        print(msg)

    if len(sys.argv) == 2:
        try:
            result = execute(sys.argv[1], print_log)
            print(f"\nDone! Output: {result['output_file']}")
        except Exception as e:
            print(f"\nERROR: {e}")
            sys.exit(1)
    elif len(sys.argv) == 3:
        try:
            result = execute({"source_dir": sys.argv[1], "output_dir": sys.argv[2]}, print_log)
            print(f"\nDone! Output: {result['output_directory']}")
        except Exception as e:
            print(f"\nERROR: {e}")
            sys.exit(1)
    else:
        print("Usage:")
        print("  python clean_comments.py <input_file>                 (clean one file)")
        print("  python clean_comments.py <source_dir> <output_dir>    (clean a whole tree)")
        sys.exit(1)
