"""YAML person profiles.

One file per person position: ``profiles/<address>.yaml``.  Alias files
``profiles/<address>.alias.yaml`` contain only ``same_as: <address>`` and are
used when one person occupies several positions (pedigree collapse) or when two
independently researched branches converge.

Profiles never contain parent/child/partner fields: those are derived from
filenames (see paths.py).  See docs/profile-spec.md for every section.
"""
from __future__ import annotations

import os

import datetime as _dt
import re
import secrets
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

import yaml

from .paths import Address, AddressError
from .workspace import Workspace

SECTIONS = [
    "uid", "identity", "vitals", "events", "genetics", "biography",
    "sources", "research", "metadata",
]
VITAL_KEYS = ["birth", "baptism", "death", "burial"]

_SafeLoader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)   # the C loader is several times faster when built


def _load_yaml(text: str):
    return yaml.load(text, Loader=_SafeLoader)


EVENT_TYPES = [
    "residence", "occupation", "education", "military", "immigration",
    "naturalization", "property", "probate", "marriage", "divorce", "census",
    "religion", "other",
]
RESEARCH_STATUS = ["hypothesis", "provisional", "documented", "proven", "disputed"]
SOURCE_STATUS = ["unreviewed", "reviewed", "disputed"]
GENETIC_STATUS = ["observed", "inferred", "compatible", "contradicted", "unknown"]
EVIDENCE_CLASSES = [
    "documentary", "measured-genetic", "phased-genetic", "imputed-genetic",
    "interpreted-genetic", "imported-tree", "statistical", "ai-hypothesis",
    "personal-knowledge",
]


class ProfileError(ValueError):
    pass


def new_uid() -> str:
    return "P-" + secrets.token_hex(4)


def blank(given: str = "", surname: str = "", sex: str = "U") -> dict:
    today = _dt.date.today().isoformat()
    return {
        "uid": new_uid(),
        "identity": {
            "name": {"given": given, "surname": surname},
            "alt_names": [],
            "sex": sex,
            "living": "unknown",
        },
        "vitals": {},
        "events": [],
        "genetics": {},
        "biography": "",
        "sources": [],
        "research": {"status": "provisional", "questions": [], "conflicts": [], "hypotheses": []},
        "metadata": {"created": today, "updated": today, "imported_from": []},
    }


class _Dumper(yaml.SafeDumper):
    pass


def _str_repr(dumper, data):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_repr)


def dump(data: dict) -> str:
    ordered = {k: data[k] for k in SECTIONS if k in data}
    ordered.update({k: v for k, v in data.items() if k not in ordered})
    return yaml.dump(ordered, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=100)


def coords_error(c: Any) -> str:
    """'' if ``c`` is ``[lat, lon]`` in decimal degrees, else what is wrong with it."""
    if not isinstance(c, (list, tuple)) or len(c) != 2:
        return "must be [lat, lon]"
    try:
        lat, lon = float(c[0]), float(c[1])
    except (TypeError, ValueError):
        return "lat and lon must be numbers"
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return "lat must be -90..90 and lon -180..180"
    return ""


def validate_data(data: Any) -> list[str]:
    """Return a list of problems (empty == valid)."""
    errs: list[str] = []
    if not isinstance(data, dict):
        return ["profile must be a mapping"]
    ident = data.get("identity")
    if not isinstance(ident, dict):
        errs.append("identity: missing or not a mapping")
    else:
        if ident.get("sex", "U") not in ("M", "F", "U", "X"):
            errs.append("identity.sex must be M, F, U or X")
        if not isinstance(ident.get("name", {}), dict):
            errs.append("identity.name must be a mapping")
    vit = data.get("vitals", {}) or {}
    if not isinstance(vit, dict):
        errs.append("vitals must be a mapping")
    else:
        for k, v in vit.items():
            if v is not None and not isinstance(v, dict):
                errs.append(f"vitals.{k} must be a mapping")
            elif v and v.get("coords") is not None and coords_error(v["coords"]):
                errs.append(f"vitals.{k}.coords: {coords_error(v['coords'])}")
    for i, ev in enumerate(data.get("events", []) or []):
        if not isinstance(ev, dict) or "type" not in ev:
            errs.append(f"events[{i}] needs a type")
        elif ev["type"] not in EVENT_TYPES:
            errs.append(f"events[{i}].type '{ev['type']}' not in {EVENT_TYPES}")
    for i, s in enumerate(data.get("sources", []) or []):
        if not isinstance(s, dict) or not s.get("id"):
            errs.append(f"sources[{i}] needs an id")
        elif s.get("status", "unreviewed") not in SOURCE_STATUS:
            errs.append(f"sources[{i}].status must be one of {SOURCE_STATUS}")
    media = data.get("media") or {}
    if not isinstance(media, dict):
        errs.append("media must be a mapping (arms, portrait)")
    else:
        for k, m in media.items():
            f = (m or {}).get("file") if isinstance(m, dict) else m
            if k not in ("arms", "portrait"):
                errs.append(f"media.{k}: use arms or portrait")
            elif not f or str(f).startswith(("/", "\\")) or ".." in str(f).replace("\\", "/").split("/"):
                errs.append(f"media.{k}.file must be a path inside the workspace media/ folder")
    r = data.get("research", {}) or {}
    if r.get("status", "provisional") not in RESEARCH_STATUS:
        errs.append(f"research.status must be one of {RESEARCH_STATUS}")
    for i, link in enumerate(r.get("descends_from", []) or []):
        if not isinstance(link, dict) or not link.get("address"):
            errs.append(f"research.descends_from[{i}] needs an address")
        elif link.get("status", "hypothesis") not in RESEARCH_STATUS:
            errs.append(f"research.descends_from[{i}].status must be one of {RESEARCH_STATUS}")
        elif any(not isinstance(w, dict) or not w.get("label") for w in link.get("waypoints") or []):
            errs.append(f"research.descends_from[{i}].waypoints need a label each")
    for i, alt in enumerate(r.get("alternate_parents", []) or []):
        if not isinstance(alt, dict) or not alt.get("address") or alt.get("role") not in ("father", "mother"):
            errs.append(f"research.alternate_parents[{i}] needs an address and role: father | mother")
        elif alt.get("status", "hypothesis") not in RESEARCH_STATUS:
            errs.append(f"research.alternate_parents[{i}].status must be one of {RESEARCH_STATUS}")
    hg = (data.get("genetics") or {}).get("haplogroups") or {}
    for k, v in hg.items():
        if isinstance(v, dict) and v.get("status", "unknown") not in GENETIC_STATUS:
            errs.append(f"genetics.haplogroups.{k}.status must be one of {GENETIC_STATUS}")
    return errs


@dataclass
class Profile:
    address: Address
    path: Path
    data: dict = field(default_factory=dict)

    # convenience accessors ------------------------------------------
    @property
    def name(self) -> str:
        n = (self.data.get("identity") or {}).get("name") or {}
        parts = [n.get("given") or "", n.get("surname") or ""]
        s = " ".join(p for p in parts if p).strip()
        if n.get("suffix"):
            s += f" {n['suffix']}"
        return s or "(unnamed)"

    @property
    def sex(self) -> str:
        return (self.data.get("identity") or {}).get("sex") or "U"

    def vital(self, key: str) -> dict:
        return ((self.data.get("vitals") or {}).get(key)) or {}

    @property
    def birth_year(self) -> int | None:
        return year_of(self.vital("birth").get("date"))

    @property
    def death_year(self) -> int | None:
        return year_of(self.vital("death").get("date"))

    @property
    def living(self):
        return (self.data.get("identity") or {}).get("living", "unknown")

    @property
    def status(self) -> str:
        return (self.data.get("research") or {}).get("status", "provisional")

    def lifespan(self) -> str:
        b, d = self.birth_year, self.death_year
        if not b and not d:
            return ""
        return f"{b or '?'}–{d or ('' if self.living is True else '?')}"


_YEAR = re.compile(r"(\d{4})")


def year_of(date: Any) -> int | None:
    if date is None:
        return None
    if isinstance(date, (_dt.date, _dt.datetime)):
        return date.year
    m = _YEAR.search(str(date))
    return int(m.group(1)) if m else None


class Store:
    """All profiles + aliases of a workspace."""

    def __init__(self, ws: Workspace):
        self.ws = ws
        self.dir = ws.profiles

    # -- enumeration --------------------------------------------------
    def files(self) -> Iterator[Path]:
        yield from sorted(self.dir.glob("*.yaml"))

    def addresses(self) -> list[Address]:
        out = []
        for p in self.files():
            if p.name.endswith(".alias.yaml"):
                continue
            try:
                out.append(Address.parse(p.stem))
            except AddressError:
                continue
        return out

    def aliases(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for p in self.dir.glob("*.alias.yaml"):
            d = _load_yaml(p.read_text()) or {}
            if d.get("same_as"):
                out[p.name[: -len(".alias.yaml")]] = str(d["same_as"])
        return out

    def resolve(self, addr: str | Address) -> str:
        """Follow alias chains to the canonical address string."""
        a = str(addr)
        al = self.aliases()
        seen = set()
        while a in al and a not in seen:
            seen.add(a)
            a = al[a]
        return a

    def path_for(self, addr: str | Address) -> Path:
        return self.dir / f"{addr}.yaml"

    def exists(self, addr: str | Address) -> bool:
        return self.path_for(self.resolve(addr)).exists()

    # -- IO -----------------------------------------------------------
    def load(self, addr: str | Address) -> Profile:
        a = self.resolve(addr)
        p = self.path_for(a)
        if not p.exists():
            raise ProfileError(f"no profile {a}")
        data = _load_yaml(p.read_text(encoding="utf-8")) or {}
        return Profile(Address.parse(a), p, data)

    def all(self) -> list[Profile]:
        """Every profile.  The files are read directly: ``addresses()`` lists canonical files only, so the alias
        lookup in ``load`` (which rereads every alias file) is not needed per profile."""
        out = []
        for a in self.addresses():
            p = self.path_for(a)
            try:
                out.append(Profile(a, p, _load_yaml(p.read_text(encoding="utf-8")) or {}))
            except Exception:  # pragma: no cover - surfaced by validate
                continue
        return out

    def signature(self) -> tuple[int, int]:
        """(number of files, newest modification time) of the profile folder: changes whenever a profile or
        alias file is added, removed, renamed or edited, so callers can cache what they derive from it."""
        n, newest = 0, 0
        with os.scandir(self.dir) as it:
            for e in it:
                if e.name.endswith(".yaml"):
                    n += 1
                    newest = max(newest, e.stat().st_mtime_ns)
        return n, newest

    def save(self, addr: str | Address, data: dict, *, backup: bool = True) -> Path:
        a = Address.parse(str(addr))
        errs = validate_data(data)
        if errs:
            raise ProfileError("; ".join(errs))
        p = self.path_for(a)
        if backup and p.exists():
            bdir = self.ws.backups / "profiles"
            bdir.mkdir(parents=True, exist_ok=True)
            stamp = _dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")
            shutil.copy2(p, bdir / f"{a}.{stamp}.yaml")
        data.setdefault("metadata", {})["updated"] = _dt.date.today().isoformat()
        tmp = p.with_suffix(".yaml.tmp")
        tmp.write_text(dump(data), encoding="utf-8")
        tmp.replace(p)
        return p

    def write_alias(self, alias: str | Address, target: str | Address, note: str = "") -> Path:
        Address.parse(str(alias))
        Address.parse(str(target))
        p = self.dir / f"{alias}.alias.yaml"
        d = {"same_as": str(target)}
        if note:
            d["note"] = note
        p.write_text(yaml.safe_dump(d, sort_keys=False))
        return p
