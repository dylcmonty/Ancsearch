"""Haplogroup classification wrappers (all processing is local).

* Y-DNA: 23andMe ``yhaplo`` (installed from github.com/23andMe/yhaplo).  Input is written in yhaplo's
  sample-major ``.genos.txt`` format from the Y calls of a raw file.
* mtDNA: HaploGrep 3 (Java).  Input is written as an HSD file listing the
  differences from the rCRS reference at every called MT position.

Only the classification result (haplogroup, tool, version, marker counts) is
stored in profiles.  Intermediate files stay in ``genetics/processed/``.
"""
from __future__ import annotations

import datetime as _dt
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from ..importers.genome import iter_genotypes
from ..workspace import Workspace

RCRS_URL = ("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
            "?db=nuccore&id=NC_012920.1&rettype=fasta&retmode=text")


class ToolMissing(RuntimeError):
    pass


# ---------------------------------------------------------------- references
def rcrs_path(ws: Workspace) -> Path:
    return ws.genetics / "references" / "rCRS_NC_012920.1.fasta"


def fetch_rcrs(ws: Workspace) -> Path:
    p = rcrs_path(ws)
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(RCRS_URL, headers={"User-Agent": "ancsearch"})
        with urllib.request.urlopen(req, timeout=60) as r:
            p.write_bytes(r.read())
    return p


def load_fasta(p: Path) -> str:
    return "".join(l.strip() for l in p.read_text().splitlines() if not l.startswith(">")).upper()


# ---------------------------------------------------------------- Y (yhaplo)
def write_yhaplo_input(raw: Path, out: Path, sample: str) -> int:
    calls = []
    for _rs, chrom, pos, gt in iter_genotypes(raw):
        if chrom != "Y":
            continue
        g = gt[:1] if gt and gt[0] in "ACGT" else "."
        if len(gt) == 2 and gt[0] != gt[1]:
            g = "."            # heterozygous Y call is noise
        calls.append((pos, g))
    calls.sort()
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w") as f:
        f.write("ID\t" + "\t".join(str(p) for p, _ in calls) + "\n")
        f.write(sample + "\t" + "\t".join(g for _, g in calls) + "\n")
    return sum(1 for _, g in calls if g != ".")


def yhaplo_cmd() -> list[str]:
    exe = shutil.which("yhaplo")
    if exe:
        return [exe]
    sibling = Path(sys.executable).with_name("yhaplo")
    if sibling.exists():
        return [str(sibling)]
    raise ToolMissing("yhaplo not found: pip install 'git+https://github.com/23andMe/yhaplo.git'")


def run_yhaplo(ws: Workspace, sid: str, raw: Path) -> dict:
    work = ws.genetics / "processed" / sid / "yhaplo"
    if work.exists():
        shutil.rmtree(work)
    inp = work / f"{sid}.genos.txt"
    n = write_yhaplo_input(raw, inp, sid)
    outdir = work / "out"
    cmd = yhaplo_cmd() + ["-i", str(inp), "-o", str(outdir)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    (work / "yhaplo.log").write_text(proc.stdout + "\n" + proc.stderr)
    if proc.returncode != 0:
        raise RuntimeError(f"yhaplo failed (see {work/'yhaplo.log'})")
    result = None
    for f in sorted(outdir.glob("haplogroups*.txt")):
        for line in f.read_text().splitlines():
            parts = line.split()
            if parts and parts[0] == sid:
                result = parts
    if not result:
        raise RuntimeError("yhaplo produced no haplogroup line")
    # columns: ID, hg_snp_obs, hg_snp, ycc_haplogroup
    return {
        "value": result[2] if len(result) > 2 else result[-1],
        "snp_observed": result[1] if len(result) > 1 else None,
        "ycc": result[3] if len(result) > 3 else None,
        "y_markers_called": n,
        "tool": "yhaplo",
        "tool_version": _version("yhaplo"),
        "computed": _dt.date.today().isoformat(),
    }


# ---------------------------------------------------------------- mt (HaploGrep 3)
def write_hsd(raw: Path, ref: str, out: Path, sample: str) -> tuple[int, int]:
    rng, poly = [], []
    for _rs, chrom, pos, gt in iter_genotypes(raw):
        if chrom != "MT" or pos < 1 or pos > len(ref):
            continue
        g = gt[:1]
        if g not in "ACGT" or (len(gt) == 2 and gt[0] != gt[1]):
            continue
        rng.append(pos)
        if g != ref[pos - 1]:
            poly.append(f"{pos}{g}")
    rng = sorted(set(rng))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(f"{sample}\t" + ";".join(str(p) for p in rng) + "\t?\t" + "\t".join(poly) + "\n")
    return len(rng), len(poly)


def haplogrep_cmd(ws: Workspace) -> list[str]:
    jar = os.environ.get("HAPLOGREP3_JAR")
    candidates = [Path(jar)] if jar else []
    candidates += sorted((ws.genetics / "tools").glob("**/haplogrep3*.jar"))
    for c in candidates:
        if c.exists():
            return ["java", "-jar", str(c)]
    exe = shutil.which("haplogrep3") or next(
        (str(p) for p in (ws.genetics / "tools").glob("**/haplogrep3") if p.is_file()), None)
    if exe:
        return [exe]
    raise ToolMissing("HaploGrep 3 not found: download it from github.com/genepi/haplogrep3 "
                      "into <workspace>/genetics/tools/ or set HAPLOGREP3_JAR")


def run_haplogrep(ws: Workspace, sid: str, raw: Path, tree: str = "phylotree-rcrs@17.3") -> dict:
    ref = load_fasta(fetch_rcrs(ws))
    work = ws.genetics / "processed" / sid / "haplogrep"
    work.mkdir(parents=True, exist_ok=True)
    hsd = work / f"{sid}.hsd"
    n_called, n_poly = write_hsd(raw, ref, hsd, sid)
    out = work / f"{sid}.haplogrep.txt"
    cmd = haplogrep_cmd(ws) + ["classify", "--input", str(hsd), "--output", str(out),
                               "--tree", tree, "--extend-report"]
    tool_dir = Path(cmd[-1]).parent if cmd[0] != "java" else Path(cmd[2]).parent
    # absolute paths so HaploGrep can run from its own folder (where it caches trees)
    cmd = [c if not c.startswith(str(work)) else str(Path(c).resolve()) for c in cmd]
    proc = subprocess.run(cmd, capture_output=True, text=True, cwd=tool_dir)
    (work / "haplogrep.log").write_text(proc.stdout + "\n" + proc.stderr)
    if proc.returncode != 0 or not out.exists():
        raise RuntimeError(f"HaploGrep failed (see {work/'haplogrep.log'})")
    lines = [l for l in out.read_text().splitlines() if l.strip()]
    head = [h.strip('"') for h in lines[0].split("\t")]
    row = [v.strip('"') for v in lines[1].split("\t")]
    rec = dict(zip(head, row))
    return {
        "value": rec.get("Haplogroup"),
        "quality": _float(rec.get("Quality")),
        "rank": rec.get("Rank"),
        "mt_positions_called": n_called,
        "differences_from_rcrs": n_poly,
        "tool": "haplogrep3",
        "tree": tree,
        "computed": _dt.date.today().isoformat(),
    }


def _float(v):
    try:
        return round(float(v), 4)
    except (TypeError, ValueError):
        return None


def _version(pkg: str) -> str | None:
    try:
        from importlib.metadata import version
        return version(pkg)
    except Exception:
        return None
