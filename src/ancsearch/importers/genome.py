"""Register consumer DNA files as genetic samples (DNA-000001 ...).

Original files are copied, unmodified, into ``genetics/samples/<DNA-ID>/``.
Raw genotypes are never converted to YAML/JSON; ``sample.yaml`` carries only
metadata, checksums and derived summaries.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import io
import re
import shutil
import zipfile
from collections import Counter
from pathlib import Path
from typing import Iterator

import yaml

from ..workspace import Workspace

DNA_RE = re.compile(r"^DNA-(\d{6})$")

KIND_PATTERNS = [
    (r"phased_genome_statistical", "phased-statistical"),
    (r"phased", "phased"),
    (r"imputed", "imputed"),
    (r"ancestry_composition", "ancestry-composition"),
    (r"genome_.*v\d+_full|^genome_|raw", "raw-genotype"),
]


def classify_file(name: str) -> str:
    n = name.lower()
    for pat, kind in KIND_PATTERNS:
        if re.search(pat, n):
            return kind
    return "other"


def next_id(ws: Workspace) -> str:
    nums = [int(m.group(1)) for p in ws.samples.glob("DNA-*") if (m := DNA_RE.match(p.name))]
    return f"DNA-{(max(nums) if nums else 0) + 1:06d}"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inner_members(path: Path) -> list[str]:
    if path.suffix.lower() != ".zip":
        return [path.name]
    with zipfile.ZipFile(path) as z:
        return [i.filename for i in z.infolist() if not i.is_dir() and not i.filename.startswith("__MACOSX")]


def is_empty_export(path: Path) -> bool:
    members = inner_members(path)
    return len(members) == 1 and "no-data" in members[0].lower()


def register(ws: Workspace, files: list[Path], *, label: str, profile: str | None,
             provider: str = "23andMe", chip: str | None = "v5",
             sample_id: str | None = None) -> str:
    sid = sample_id or next_id(ws)
    d = ws.samples / sid
    d.mkdir(parents=True, exist_ok=True)
    meta_path = d / "sample.yaml"
    meta = yaml.safe_load(meta_path.read_text()) if meta_path.exists() else {
        "sample_id": sid,
        "label": label,
        "provider": provider,
        "chip": chip,
        "build": "GRCh37",
        "profile": profile,
        "registered": _dt.date.today().isoformat(),
        "consent": {"tested_person_authorized": None, "notes": ""},
        "files": [],
    }
    have = {f["sha256"] for f in meta.get("files", [])}
    for f in files:
        f = Path(f)
        h = sha256(f)
        if h in have:
            continue
        dest = d / f.name
        shutil.copy2(f, dest)
        kind = classify_file(" ".join(inner_members(f)) + " " + f.name)
        entry = {"file": f.name, "kind": kind, "sha256": h, "bytes": f.stat().st_size,
                 "members": inner_members(f)}
        if is_empty_export(f):
            entry["empty"] = True
        meta["files"].append(entry)
        have.add(h)
    if profile:
        meta["profile"] = profile
    meta_path.write_text(yaml.safe_dump(meta, sort_keys=False))
    ws.log("genome.register", sample=sid, label=label, profile=profile,
           files=[f["file"] for f in meta["files"]])
    return sid


def load_meta(ws: Workspace, sid: str) -> dict:
    return yaml.safe_load((ws.samples / sid / "sample.yaml").read_text())


def save_meta(ws: Workspace, sid: str, meta: dict) -> None:
    (ws.samples / sid / "sample.yaml").write_text(yaml.safe_dump(meta, sort_keys=False))


def raw_file(ws: Workspace, sid: str) -> Path | None:
    meta = load_meta(ws, sid)
    for f in meta.get("files", []):
        if f["kind"] == "raw-genotype" and not f.get("empty"):
            return ws.samples / sid / f["file"]
    return None


def iter_genotypes(path: Path) -> Iterator[tuple[str, str, int, str]]:
    """Yield (rsid, chrom, pos, genotype) from a 23andMe-style raw file or zip."""
    def lines() -> Iterator[str]:
        if path.suffix.lower() == ".zip":
            with zipfile.ZipFile(path) as z:
                name = next(n for n in z.namelist() if n.endswith(".txt") and not n.startswith("__MACOSX"))
                with z.open(name) as fh:
                    yield from io.TextIOWrapper(fh, encoding="utf-8", errors="replace")
        else:
            with open(path, encoding="utf-8", errors="replace") as fh:
                yield from fh
    for line in lines():
        if not line or line[0] == "#":
            continue
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 4 or parts[0] == "rsid":
            continue
        try:
            yield parts[0], parts[1], int(parts[2]), parts[3]
        except ValueError:
            continue


def header(path: Path) -> list[str]:
    out = []
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as z:
            name = next(n for n in z.namelist() if n.endswith(".txt") and not n.startswith("__MACOSX"))
            with z.open(name) as fh:
                for raw in io.TextIOWrapper(fh, encoding="utf-8", errors="replace"):
                    if not raw.startswith("#"):
                        break
                    out.append(raw.rstrip())
    return out


def summarize(path: Path) -> dict:
    total = nocall = 0
    per_chr: Counter = Counter()
    nocall_chr: Counter = Counter()
    het_x = called_x = 0
    for _rs, chrom, _pos, gt in iter_genotypes(path):
        total += 1
        per_chr[chrom] += 1
        if gt in ("--", "-", "00", "") or "-" in gt:
            nocall += 1
            nocall_chr[chrom] += 1
            continue
        if chrom == "X":
            called_x += 1
            if len(gt) == 2 and gt[0] != gt[1]:
                het_x += 1
    y_total, y_nc = per_chr.get("Y", 0), nocall_chr.get("Y", 0)
    y_rate = (y_total - y_nc) / y_total if y_total else 0.0
    x_het = het_x / called_x if called_x else 0.0
    sex = "M" if y_rate > 0.5 and x_het < 0.05 else ("F" if y_rate < 0.2 else "U")
    build = None
    for h in header(path):
        m = re.search(r"build (\d+)|GRCh(\d+)", h, re.I)
        if m:
            build = m.group(1) or m.group(2)
            break
    return {
        "markers": total,
        "call_rate": round((total - nocall) / total, 5) if total else 0,
        "markers_by_chromosome": {k: per_chr[k] for k in sorted(per_chr, key=_chr_key)},
        "y_call_rate": round(y_rate, 4),
        "x_heterozygosity": round(x_het, 4),
        "mt_markers_called": per_chr.get("MT", 0) - nocall_chr.get("MT", 0),
        "inferred_sex": sex,
        "reference_build": f"GRCh{build}" if build and build in ("37", "38") else (build or "unknown"),
        "computed": _dt.date.today().isoformat(),
    }


def _chr_key(c: str):
    return (0, int(c)) if c.isdigit() else (1, c)
