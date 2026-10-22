"""Compare detections against hand-corrected labels.

Ground truth: labels/<name>.txt -- Audacity label track, label text = keyword id
from keywords.yaml. Only files that have a label file are evaluated.

Usage:
  python src/evaluate.py --detections detections/large-v3_hw
  python src/evaluate.py --detections detections/large-v3_hw --sweep
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from common import read_audacity_labels


def match_file(gts, dets, tol):
    """Greedy one-to-one matching per keyword; returns per-keyword tp/fp/fn."""
    stats = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    for kw in {g[2] for g in gts} | {d["keyword"] for d in dets}:
        g_kw = [g for g in gts if g[2] == kw]
        used = [False] * len(g_kw)
        for d in sorted((d for d in dets if d["keyword"] == kw),
                        key=lambda d: -d["confidence"]):
            hit = next((i for i, g in enumerate(g_kw) if not used[i]
                        and d["start"] < g[1] + tol and g[0] - tol < d["end"]), None)
            if hit is None:
                stats[kw]["fp"] += 1
            else:
                used[hit] = True
                stats[kw]["tp"] += 1
        stats[kw]["fn"] += used.count(False)
    return stats


def evaluate(pairs, tol, min_conf):
    total = defaultdict(lambda: {"tp": 0, "fp": 0, "fn": 0})
    hours = 0.0
    for gts, det in pairs:
        dets = [d for d in det["detections"] if d["confidence"] >= min_conf]
        hours += det["duration"] / 3600
        for kw, s in match_file(gts, dets, tol).items():
            for k in s:
                total[kw][k] += s[k]
    return total, hours


def summarize(s, hours):
    tp, fp, fn = s["tp"], s["fp"], s["fn"]
    rec = tp / (tp + fn) if tp + fn else float("nan")
    prec = tp / (tp + fp) if tp + fp else float("nan")
    return rec, prec, (fp / hours if hours else float("nan"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--detections", required=True)
    ap.add_argument("--labels", default="labels")
    ap.add_argument("--tolerance", type=float, default=1.0, help="seconds")
    ap.add_argument("--min-confidence", type=float, default=0.0)
    ap.add_argument("--sweep", action="store_true",
                    help="show recall / false alarms across confidence thresholds")
    args = ap.parse_args()

    pairs = []
    for lf in sorted(Path(args.labels).glob("*.txt")):
        dj = Path(args.detections) / f"{lf.stem}.json"
        if not dj.exists():
            print(f"warning: no detections for {lf.name}")
            continue
        pairs.append((read_audacity_labels(lf), json.loads(dj.read_text(encoding="utf-8"))))
    if not pairs:
        print("No labelled files found -- put corrected labels in labels/<name>.txt")
        return

    total, hours = evaluate(pairs, args.tolerance, args.min_confidence)
    print(f"Evaluated {len(pairs)} files, {hours * 60:.1f} min of audio\n")
    print(f"{'keyword':22} {'TP':>4} {'FP':>4} {'FN':>4} {'recall':>7} {'prec':>6} {'FA/h':>6}")
    agg = {"tp": 0, "fp": 0, "fn": 0}
    for kw in sorted(total):
        s = total[kw]
        rec, prec, fah = summarize(s, hours)
        print(f"{kw:22} {s['tp']:4} {s['fp']:4} {s['fn']:4} {rec:7.2f} {prec:6.2f} {fah:6.1f}")
        for k in agg:
            agg[k] += s[k]
    rec, prec, fah = summarize(agg, hours)
    print(f"{'ALL':22} {agg['tp']:4} {agg['fp']:4} {agg['fn']:4} {rec:7.2f} {prec:6.2f} {fah:6.1f}")

    if args.sweep:
        print(f"\n{'min_conf':>8} {'recall':>7} {'prec':>6} {'FA/h':>6}")
        for t in [0.0, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
            tot, _ = evaluate(pairs, args.tolerance, t)
            a = {k: sum(s[k] for s in tot.values()) for k in ("tp", "fp", "fn")}
            r, p, f = summarize(a, hours)
            print(f"{t:8.1f} {r:7.2f} {p:6.2f} {f:6.1f}")


if __name__ == "__main__":
    main()
