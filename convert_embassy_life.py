#!/usr/bin/env python3
r"""
Embassy Life Jukebox v3 — Windows Audio Matcher & Converter
-----------------------------------------------------------
Scans:   C:\Users\peteh\Downloads\MP3 and WAV from Suno
Outputs: C:\Users\peteh\OneDrive\Documents\GitHub\jukebox\mp3
Reads:   C:\Users\peteh\OneDrive\Documents\GitHub\jukebox\tracks.json

Supports: .mp3, .wav, .m4a (converts .wav and .m4a to 192 kbps .mp3 via ffmpeg).
Preserves already-converted MP3 files in the destination folder.
Prints a full audit report: matched/converted, missing tracks, extra unmatched files.

Usage (PowerShell):
  python convert_embassy_life.py
  (optional override paths: python convert_embassy_life.py "C:\src" "C:\repo")
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

SRC_DIR = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(r"C:\Users\peteh\Downloads\MP3 and WAV from Suno")
REPO_DIR = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(r"C:\Users\peteh\OneDrive\Documents\GitHub\jukebox")
TRACKS_JSON = REPO_DIR / "tracks.json"
OUT_MP3_DIR = REPO_DIR / "mp3"
AUDIO_EXTS = {".mp3", ".wav", ".m4a"}

def norm(s: str) -> str:
    s = s.lower()
    # Remove file extension, leading track numbers, parenthetical tags like (1), (JULY), (SEPT), (NOV), (Walt)
    s = re.sub(r"\.(mp3|wav|m4a)$", "", s)
    s = re.sub(r"^\d+\s*[-_.]*\s*", "", s)
    s = re.sub(r"\b(ft\.?|feat\.?)\b.*", "", s)
    s = re.sub(r"\([^)]*\)", " ", s)
    s = s.replace("’", "").replace("'", "").replace("&", "and")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def check_ffmpeg():
    if shutil.which("ffmpeg") is None:
        print("ERROR: ffmpeg not found in PATH. Install via: winget install Gyan.FFmpeg")
        sys.exit(1)

def main():
    if not TRACKS_JSON.exists():
        print(f"ERROR: Could not find {TRACKS_JSON}")
        sys.exit(1)
    if not SRC_DIR.exists():
        print(f"ERROR: Could not find source folder {SRC_DIR}")
        sys.exit(1)

    OUT_MP3_DIR.mkdir(parents=True, exist_ok=True)
    data = json.loads(TRACKS_JSON.read_text(encoding="utf-8"))
    tracks = data["tracks"]

    # Index all audio files recursively in SRC_DIR
    src_files = [p for p in SRC_DIR.rglob("*") if p.is_file() and p.suffix.lower() in AUDIO_EXTS]
    print(f"Loaded {len(tracks)} tracks from tracks.json")
    print(f"Found {len(src_files)} audio files (.mp3/.wav/.m4a) in {SRC_DIR}\n")

    matched_src = set()
    results_ok = []
    results_skipped = []
    results_missing = []
    need_ffmpeg = False

    # Pre-build normalized source list
    src_index = []
    for p in src_files:
        src_index.append((p, norm(p.stem), norm(p.name)))

    for t in tracks:
        target_name = Path(t["mp3"]).name
        dst = OUT_MP3_DIR / target_name
        if dst.exists() and dst.stat().st_size > 10000:
            results_skipped.append((t["title"], target_name, "already exists in repo/mp3"))
            continue

        candidates = []
        t_norm_title = norm(t["title"])
        t_norm_wav = norm(t.get("sourceWav", "")) if t.get("sourceWav") else ""
        t_norm_target = norm(target_name)

        for p, n_stem, _ in src_index:
            score = 0
            if t_norm_wav and p.name.lower() == t["sourceWav"].lower():
                score = 100
            elif n_stem == t_norm_title and t_norm_title:
                score = 95
            elif t_norm_wav and n_stem == t_norm_wav:
                score = 90
            elif t_norm_target and t_norm_target.endswith(n_stem) and len(n_stem) >= 6:
                score = 80
            elif t_norm_title and len(t_norm_title) >= 5 and (t_norm_title in n_stem or n_stem in t_norm_title):
                score = 70
            if score > 0:
                candidates.append((score, p))

        if not candidates:
            results_missing.append((t["album"], t["title"], target_name, t.get("unpublished", False)))
            continue

        candidates.sort(key=lambda x: (-x[0], 0 if x[1].suffix.lower() == ".wav" else (1 if x[1].suffix.lower() == ".m4a" else 2)))
        best_score, src_path = candidates[0]
        matched_src.add(src_path)

        ext = src_path.suffix.lower()
        if ext == ".mp3":
            shutil.copy2(src_path, dst)
            action = "copied MP3"
        else:
            if not need_ffmpeg:
                check_ffmpeg()
                need_ffmpeg = True
            cmd = ["ffmpeg", "-y", "-i", str(src_path), "-vn", "-codec:a", "libmp3lame", "-b:a", "192k", str(dst)]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            action = f"converted {ext} -> 192k MP3"

        results_ok.append((src_path.name, target_name, action, dst.stat().st_size / 1048576, best_score))
        print(f"  [OK] {src_path.name} -> {target_name} ({action}, score={best_score})")

    extra_files = sorted([p for p in src_files if p not in matched_src], key=lambda x: x.name.lower())

    print("\n" + "=" * 72)
    print("AUDIT REPORT — EMBASSY LIFE JUKEBOX v3")
    print("=" * 72)
    print(f"Already present (preserved): {len(results_skipped)}")
    print(f"Newly matched & saved:       {len(results_ok)}")
    print(f"Missing audio files:         {len(results_missing)}")
    print(f"Extra unmatched source files:{len(extra_files)}")

    if results_missing:
        print("\n--- MISSING AUDIO FILES (listed in sheet/tracks.json, not found) ---")
        for alb, title, target, is_unpub in results_missing:
            tag = " [UNPUBLISHED]" if is_unpub else ""
            print(f"  - [{alb}] {title}{tag}  -> expected: {target}")

    if extra_files:
        print("\n--- EXTRA UNMATCHED FILES IN SOURCE FOLDER ---")
        for p in extra_files:
            print(f"  - {p.relative_to(SRC_DIR)} ({p.stat().st_size/1048576:.2f} MB)")

    total_mp3_mb = sum(f.stat().st_size for f in OUT_MP3_DIR.glob("*.mp3")) / 1048576
    print(f"\nTotal repo mp3/ folder size: {total_mp3_mb:.2f} MB ({total_mp3_mb/1024:.2f} GB)")

if __name__ == "__main__":
    main()
