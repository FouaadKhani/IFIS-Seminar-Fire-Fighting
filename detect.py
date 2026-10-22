"""Find keywords in word-level transcripts.

Usage:
  python src/detect.py --transcripts transcripts/large-v3_hw
  python src/detect.py --transcripts transcripts/large-v3_hw --threshold 80

Writes to detections/<transcript-run>/:
  <name>.json          detections + audio duration (input for evaluate.py)
  <name>_labels.txt    Audacity labels -> import, correct, save to labels/
  all_detections.csv   everything in one table
"""
import argparse
import csv
import json
from pathlib import Path

from rapidfuzz import fuzz

from common import load_keywords, squash, write_audacity_labels

MAX_NGRAM = 4        # a keyword may be split over up to this many ASR words
MAX_WORD_GAP = 1.5   # seconds; words further apart can't form one keyword
SHORT_EXACT = 5      # variants this short must match exactly


def tokens_from_transcript(data):
    toks = []
    for seg in data["segments"]:
        for w in seg["words"]:
            norm = squash(w["word"])
            if norm:
                toks.append({"norm": norm, "start": w["start"], "end": w["end"],
                             "prob": w["probability"]})
    return toks


def find_candidates(toks, keywords, default_threshold):
    cands = []
    for kw in keywords:
        thr = kw.min_score if kw.min_score is not None else default_threshold
        for variant in kw.variants:
            exact = kw.exact or len(variant) <= SHORT_EXACT
            for i in range(len(toks)):
                best, concat = None, ""
                for n in range(MAX_NGRAM):
                    j = i + n
                    if j >= len(toks):
                        break
                    if n and toks[j]["start"] - toks[j - 1]["end"] > MAX_WORD_GAP:
                        break
                    concat += toks[j]["norm"]
                    if len(concat) > 1.5 * len(variant) + 2:
                        break
                    if exact:
                        score = 100.0 if concat == variant else 0.0
                    else:
                        score = fuzz.ratio(concat, variant)
                    if score >= thr and (best is None or score > best[0]):
                        best = (score, j, concat)
                if best:
                    score, j, concat = best
                    span = toks[i:j + 1]
                    mean_prob = sum(t["prob"] for t in span) / len(span)
                    cands.append({
                        "keyword": kw.id,
                        "start": round(toks[i]["start"], 3),
                        "end": round(toks[j]["end"], 3),
                        "score": round(score, 1),
                        "confidence": round(score / 100 * mean_prob, 3),
                        "matched": concat,
                    })
    return cands


def overlaps(a, b):
    return a["start"] < b["end"] and b["start"] < a["end"]


def suppress(cands):
    """Keep the best hit per overlapping region of the same keyword, and drop a
    hit whose text sits inside an overlapping longer hit
    (e.g. 'atemschutz' inside 'atemschutznotfall')."""
    def inside(a, b):  # a's text is a strict part of b's text
        return a["matched"] in b["matched"] and len(a["matched"]) < len(b["matched"])

    cands = sorted(cands, key=lambda c: (-c["score"], -len(c["matched"])))
    kept = []
    for c in cands:
        if any(overlaps(c, k) and (k["keyword"] == c["keyword"] or inside(c, k))
               for k in kept):
            continue
        kept = [k for k in kept if not (overlaps(c, k) and inside(k, c))]
        kept.append(c)
    return merge_repeats(sorted(kept, key=lambda c: c["start"]))


def merge_repeats(dets, max_gap=MAX_WORD_GAP):
    """'Mayday, Mayday, Mayday' -> one detection spanning all repeats."""
    out = []
    for d in dets:
        prev = next((p for p in reversed(out) if p["keyword"] == d["keyword"]), None)
        if prev and d["start"] - prev["end"] <= max_gap:
            prev["end"] = max(prev["end"], d["end"])
            prev["score"] = max(prev["score"], d["score"])
            prev["confidence"] = max(prev["confidence"], d["confidence"])
        else:
            out.append(dict(d))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--transcripts", required=True, help="e.g. transcripts/large-v3_hw")
    ap.add_argument("--keywords", default="keywords.yaml")
    ap.add_argument("--out-dir", default="detections")
    ap.add_argument("--threshold", type=float, default=85.0,
                    help="default fuzzy score 0-100 (keywords.yaml can override)")
    args = ap.parse_args()

    keywords = load_keywords(args.keywords)
    tdir = Path(args.transcripts)
    out_dir = Path(args.out_dir) / tdir.name
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    for tj in sorted(tdir.glob("*.json")):
        data = json.loads(tj.read_text(encoding="utf-8"))
        dets = suppress(find_candidates(tokens_from_transcript(data), keywords, args.threshold))
        (out_dir / tj.name).write_text(json.dumps(
            {"file": data["file"], "duration": data["duration"], "detections": dets},
            ensure_ascii=False, indent=1), encoding="utf-8")
        write_audacity_labels(out_dir / f"{tj.stem}_labels.txt",
                              [(d["start"], d["end"], d["keyword"]) for d in dets])
        rows += [{"name": tj.stem, **d} for d in dets]
        print(f"{tj.stem}: {len(dets)} detections")

    with open(out_dir / "all_detections.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["name", "keyword", "start", "end",
                                          "score", "confidence", "matched"])
        w.writeheader()
        w.writerows(rows)
    print(f"\n{len(rows)} detections -> {out_dir}")


if __name__ == "__main__":
    main()
