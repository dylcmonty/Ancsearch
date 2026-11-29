"""Private workspace location and layout.

The workspace is *never* inside the git repository.  It is located by, in
order: an explicit ``--workspace`` option, the ``ANCSEARCH_WORKSPACE``
environment variable, or the nearest parent directory containing
``ancsearch.yaml``.
"""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass
from pathlib import Path

import yaml

MARKER = "ancsearch.yaml"

LAYOUT = [
    "profiles",
    "sources",
    "imports/gedcom",
    "imports/23andme",
    "imports/vcard",
    "imports/documents",
    "genetics/samples",
    "genetics/processed",
    "genetics/haplogroups",
    "genetics/references",
    "research/queue",
    "research/hypotheses",
    "research/conflicts",
    "research/history",
    "indexes",
    "exports",
    "backups",
]


class WorkspaceError(RuntimeError):
    pass


@dataclass
class Workspace:
    root: Path

    # -- well-known directories ---------------------------------------
    @property
    def profiles(self) -> Path:
        return self.root / "profiles"

    @property
    def sources(self) -> Path:
        return self.root / "sources"

    @property
    def imports(self) -> Path:
        return self.root / "imports"

    @property
    def samples(self) -> Path:
        return self.root / "genetics" / "samples"

    @property
    def genetics(self) -> Path:
        return self.root / "genetics"

    @property
    def research(self) -> Path:
        return self.root / "research"

    @property
    def indexes(self) -> Path:
        return self.root / "indexes"

    @property
    def exports(self) -> Path:
        return self.root / "exports"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def config(self) -> dict:
        p = self.root / MARKER
        return yaml.safe_load(p.read_text()) or {} if p.exists() else {}

    def log(self, action: str, **details) -> None:
        """Append an entry to research/history/<date>.log.yaml."""
        now = _dt.datetime.now().replace(microsecond=0)
        d = self.research / "history"
        d.mkdir(parents=True, exist_ok=True)
        entry = {"at": now.isoformat(), "action": action, **details}
        with open(d / f"{now.date().isoformat()}.log.yaml", "a", encoding="utf-8") as f:
            yaml.safe_dump([entry], f, sort_keys=False, allow_unicode=True)


def init(path: str | Path) -> Workspace:
    root = Path(path).expanduser().resolve()
    _refuse_inside_git(root)
    root.mkdir(parents=True, exist_ok=True)
    for d in LAYOUT:
        (root / d).mkdir(parents=True, exist_ok=True)
    marker = root / MARKER
    if not marker.exists():
        marker.write_text(yaml.safe_dump({
            "ancsearch_workspace": 1,
            "created": _dt.date.today().isoformat(),
            "root_person": "0",
            "privacy": {
                "expose_raw_genomes_to_ai": False,
                "living_people_in_exports": False,
            },
        }, sort_keys=False))
    gi = root / ".gitignore"
    if not gi.exists():
        gi.write_text("# This directory holds private genealogical data. Never commit it.\n*\n")
    return Workspace(root)


def _refuse_inside_git(root: Path) -> None:
    p = root
    while True:
        if (p / ".git").exists():
            raise WorkspaceError(
                f"refusing to create a workspace inside a git repository ({p}); "
                "keep private data outside the repo")
        if p.parent == p:
            return
        p = p.parent


def locate(explicit: str | Path | None = None) -> Workspace:
    if explicit:
        root = Path(explicit).expanduser().resolve()
        if not (root / MARKER).exists():
            raise WorkspaceError(f"{root} is not an ancsearch workspace (run `ancsearch init`)")
        return Workspace(root)
    env = os.environ.get("ANCSEARCH_WORKSPACE")
    if env:
        return locate(env)
    p = Path.cwd().resolve()
    while True:
        if (p / MARKER).exists():
            return Workspace(p)
        if p.parent == p:
            break
        p = p.parent
    raise WorkspaceError("no workspace found: pass --workspace or set ANCSEARCH_WORKSPACE")
