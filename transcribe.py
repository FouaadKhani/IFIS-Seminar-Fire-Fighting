"""Transcribe WAVs with faster-whisper (word timestamps) -> JSON per file.

Usage:
  python src/transcribe.py                         # large-v3 on GPU, with hotwords
  python src/transcribe.py --no-hotwords           # baseline without keyword biasing
  python src/transcribe.py --model large-v3-turbo  # faster, slightly less accurate
  python src/transcribe.py --compute-type int8_float16   # less VRAM
  python src/transcribe.py --device cpu --compute-type int8

Writes to transcripts/<model>[_hw]/:
  <name>.json           words with start/end/probability (input for detect.py)
  <name>_segments.txt   Audacity label track of the transcript (for labelling)
"""
import argparse
import json
import time
from pathlib import Path

from faster_whisper import WhisperModel

from common import raw_variants, write_audacity_labels


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wav-dir", default="data/wav")
    ap.add_argument("--out-dir", default="transcripts")
    ap.add_argument("--model", default="large-v3")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--compute-type", default="float16",
                    help="float16 | int8_float16 (less VRAM) | int8 (CPU)")
    ap.add_argument("--keywords", default="keywords.yaml")
    ap.add_argument("--no-hotwords", action="store_true")
    ap.add_argument("--beam-size", type=int, default=5)
    args = ap.parse_args()

    hotwords = None if args.no_hotwords else " ".join(raw_variants(args.keywords))
    tag = args.model.replace("/", "_") + ("" if args.no_hotwords else "_hw")
    out_dir = Path(args.out_dir) / tag
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Loading {args.model} on {args.device} ({args.compute_type}) ...")
    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type)

    wav_dir = Path(args.wav_dir)
    for wav in sorted(wav_dir.rglob("*.wav")):
        stem = wav.relative_to(wav_dir).with_suffix("").as_posix().replace("/", "__")
        out_json = out_dir / f"{stem}.json"
        if out_json.exists():
            print(f"skip  {stem}")
            continue

        t0 = time.time()
        segments, info = model.transcribe(
            str(wav),
            language="de",
            word_timestamps=True,
            vad_filter=True,                   # Silero VAD: skips silence/squelch
            beam_size=args.beam_size,
            hotwords=hotwords,
            condition_on_previous_text=False,  # fewer hallucination loops on radio audio
        )
        segs = []
        for s in segments:  # generator: decoding actually happens here
            segs.append({
                "start": s.start, "end": s.end, "text": s.text.strip(),
                "words": [{"start": w.start, "end": w.end, "word": w.word,
                           "probability": w.probability} for w in (s.words or [])],
            })
        elapsed = time.time() - t0

        out_json.write_text(json.dumps({
            "file": str(wav), "duration": info.duration, "model": args.model,
            "hotwords": not args.no_hotwords, "processing_seconds": elapsed,
            "segments": segs,
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        write_audacity_labels(out_dir / f"{stem}_segments.txt",
                              [(s["start"], s["end"], s["text"]) for s in segs])

        rtf = elapsed / info.duration if info.duration else 0
        print(f"ok    {stem}  {info.duration / 60:.1f} min audio, "
              f"{elapsed:.0f} s, RTF {rtf:.3f}")


if __name__ == "__main__":
    main()
