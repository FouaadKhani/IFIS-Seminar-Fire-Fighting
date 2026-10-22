"""Shared helpers: text normalization, keyword loading, Audacity label I/O."""
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})


def normalize(text: str) -> str:
    """Lowercase, fold umlauts, drop punctuation/hyphens, collapse spaces."""
    text = text.lower().translate(_UMLAUTS)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def squash(text: str) -> str:
    """Normalized form without spaces -- makes 'Atemschutz Notfall',
    'Atemschutz-Notfall' and 'Atemschutznotfall' identical."""
    return normalize(text).replace(" ", "")


@dataclass
class Keyword:
    id: str
    variants: list            # squashed variant strings
    min_score: float = None   # None -> use global default
    exact: bool = False


def load_keywords(path) -> list:
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    out = []
    for kw in data["keywords"]:
        variants = [squash(v) for v in kw["variants"]]
        out.append(Keyword(
            id=kw["id"].lower(),
            variants=[v for v in variants if v],
            min_score=kw.get("min_score"),
            exact=kw.get("exact", False),
        ))
    return out


def raw_variants(path) -> list:
    """Original spellings, used as Whisper hotwords."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return [v for kw in data["keywords"] for v in kw["variants"]]


def read_audacity_labels(path) -> list:
    """Audacity label track export: 'start<TAB>end<TAB>label' per line."""
    labels = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("\\"):  # skip spectral lines
            continue
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        labels.append((float(parts[0]), float(parts[1]), parts[2].strip().lower()))
    return labels


def write_audacity_labels(path, rows) -> None:
    """rows: iterable of (start, end, text)."""
    with open(path, "w", encoding="utf-8") as f:
        for start, end, text in rows:
            f.write(f"{start:.3f}\t{end:.3f}\t{text}\n")
