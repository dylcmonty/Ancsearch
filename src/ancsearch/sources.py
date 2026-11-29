"""Source documents and citations.

* Binary originals live once in ``sources/SRC-000001.<ext>`` and are never
  modified (highlighting is done by the viewer from bounding boxes).
* ``sources/catalog.yaml`` holds the shared description of each source
  (title, repository, URL, file, type, evidence class).
* Each profile's ``sources:`` list holds the person-specific citation detail:
  page, entry/row, bounding box, transcription, what it evidences, status.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import re
import shutil
from pathlib import Path

import yaml

from .workspace import Workspace

SRC_RE = re.compile(r"^SRC-(\d{6})$")

SOURCE_TYPES = [
    "census", "vital-record", "church-record", "newspaper", "obituary",
    "cemetery", "military", "immigration", "naturalization", "land", "probate",
    "court", "directory", "book", "photograph", "letter", "family-tree",
    "dna-report", "web-page", "interview", "other",
]


class Catalog:
    def __init__(self, ws: Workspace):
        self.ws = ws
        self.path = ws.sources / "catalog.yaml"
        self._data: dict | None = None

    @property
    def data(self) -> dict:
        if self._data is None:
            self._data = (yaml.safe_load(self.path.read_text()) or {}) if self.path.exists() else {}
        return self._data

    def save(self) -> None:
        self.ws.sources.mkdir(parents=True, exist_ok=True)
        self.path.write_text(yaml.safe_dump(self.data, sort_keys=True, allow_unicode=True, width=100))

    def next_id(self) -> str:
        nums = [int(m.group(1)) for k in self.data if (m := SRC_RE.match(k))]
        for p in self.ws.sources.glob("SRC-*"):
            m = SRC_RE.match(p.stem)
            if m:
                nums.append(int(m.group(1)))
        return f"SRC-{(max(nums) if nums else 0) + 1:06d}"

    def get(self, src_id: str) -> dict | None:
        return self.data.get(src_id)

    def find(self, **match) -> str | None:
        """Return the id of an entry whose fields equal all of ``match``."""
        for k, v in self.data.items():
            if all(v.get(f) == val for f, val in match.items()):
                return k
        return None

    def add(self, *, title: str, type: str = "other", url: str | None = None,
            repository: str | None = None, evidence_class: str = "documentary",
            file: str | Path | None = None, extra: dict | None = None) -> str:
        src_id = self.next_id()
        entry: dict = {
            "title": title,
            "type": type,
            "evidence_class": evidence_class,
            "added": _dt.date.today().isoformat(),
        }
        if url:
            entry["url"] = url
        if repository:
            entry["repository"] = repository
        if file:
            entry.update(self._store_file(src_id, Path(file)))
        if extra:
            entry.update({k: v for k, v in extra.items() if v not in (None, "", [])})
        self.data[src_id] = entry
        self.save()
        return src_id

    def attach_file(self, src_id: str, file: str | Path) -> None:
        self.data[src_id].update(self._store_file(src_id, Path(file)))
        self.save()

    def _store_file(self, src_id: str, file: Path) -> dict:
        dest = self.ws.sources / f"{src_id}{file.suffix.lower()}"
        shutil.copy2(file, dest)
        h = hashlib.sha256(dest.read_bytes()).hexdigest()
        return {"file": f"sources/{dest.name}", "sha256": h, "original_name": file.name}


def citation(src_id: str, **fields) -> dict:
    """Build a profile-level citation entry."""
    c = {"id": src_id}
    for k in ("title", "url", "page", "entry", "bbox", "record_date", "accessed",
              "transcription", "evidence", "notes"):
        v = fields.get(k)
        if v not in (None, "", []):
            c[k] = v
    c["status"] = fields.get("status", "unreviewed")
    return c


def add_citation(profile_data: dict, cite: dict) -> bool:
    """Append ``cite`` unless an identical (id, page, entry) citation exists."""
    lst = profile_data.setdefault("sources", [])
    key = (cite.get("id"), cite.get("page"), cite.get("entry"))
    for c in lst:
        if (c.get("id"), c.get("page"), c.get("entry")) == key:
            return False
    lst.append(cite)
    return True
