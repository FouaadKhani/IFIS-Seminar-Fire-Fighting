"""Convert every recording in data/raw to 16 kHz mono 16-bit WAV in data/wav.

Usage:  python src/prep_audio.py [--src data/raw] [--dst data/wav]
Requires ffmpeg on PATH. Originals are never modified.
"""
import argparse
import subprocess
from pathlib import Path

EXTS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma", ".mp4"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default="data/raw")
    ap.add_argument("--dst", default="data/wav")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    src, dst = Path(args.src), Path(args.dst)
    files = sorted(p for p in src.rglob("*") if p.suffix.lower() in EXTS)
    if not files:
        print(f"No audio files found in {src}")
        return

    for p in files:
        out = dst / p.relative_to(src).with_suffix(".wav")
        if out.exists() and not args.overwrite:
            print(f"skip  {out}")
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
               "-i", str(p), "-ac", "1", "-ar", "16000", "-sample_fmt", "s16", str(out)]
        subprocess.run(cmd, check=True)
        print(f"ok    {out}")


if __name__ == "__main__":
    main()
