"""Support for the research loop: what is still unknown, where it was looked for, what was found.

* **Frontier**: every direct ancestor with a missing parent, vital or record-level evidence,
  ranked so the next search can be chosen without rereading the whole tree.
* **Ledger** (``research/ledger.yaml``): one entry per search, including the ones that found
  nothing or were blocked, and ``todo`` entries for places still to look.  A later round reads it
  to avoid repeating a search and to pick up the open leads.
* **Findings files**: what a search established, written as plain YAML (people, facts, citations,
  sources) and applied to the profiles by :func:`apply_findings`.  Nothing is overwritten:
  conflicting dates and places are kept as alternatives.

See docs/operations/07-research-loop.md.
"""
from __future__ import annotations

import datetime as _dt
import fcntl
import re
from pathlib import Path
from typing import Any

import yaml

from .paths import Address, AddressError
from .profiles import (EVENT_TYPES, EVIDENCE_CLASSES, GENETIC_STATUS, RESEARCH_STATUS, VITAL_KEYS, Store, blank,
                       coords_error, year_of)
from .sources import SOURCE_TYPES, Catalog, add_citation, citation
from .tree import Graph
from .workspace import Workspace

OUTCOMES = ("hit", "partial", "nothing", "blocked", "todo")
STATUS_RANK = {s: i for i, s in enumerate(("hypothesis", "provisional", "documented", "proven"))}
# the four lines the Lineage view follows: (key, steps from the root)
LINES = {"ff": ("M", "M", "M"), "fm": ("M", "F", "F"), "mf": ("F", "M", "M"), "mm": ("F", "F", "F")}


class ResearchError(ValueError):
    pass


# ------------------------------------------------------------------ ledger
class Ledger:
    """Append-only log of searches.  Safe for several writers (file lock around each append)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    @classmethod
    def of(cls, ws: Workspace) -> "Ledger":
        return cls(ws.research / "ledger.yaml")

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        return [e for e in (yaml.safe_load(self.path.read_text(encoding="utf-8")) or []) if isinstance(e, dict)]

    def add(self, *, source: str, outcome: str, who: list[str] | None = None, topic: str = "", query: str = "",
            note: str = "", next: str = "", url: str = "", by: str = "", closes: list[str] | None = None) -> dict:
        if outcome not in OUTCOMES:
            raise ResearchError(f"outcome must be one of {', '.join(OUTCOMES)}")
        if not source.strip():
            raise ResearchError("source is required: say where the search was made")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a+", encoding="utf-8") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            f.seek(0)
            n = len(re.findall(r"^- id: L-", f.read(), flags=re.M))
            entry: dict[str, Any] = {"id": f"L-{n + 1:06d}", "at": _dt.datetime.now().replace(microsecond=0).isoformat(),
                                     "who": [str(w) for w in (who or [])], "topic": topic, "source": source,
                                     "query": query, "url": url, "outcome": outcome, "note": note, "next": next,
                                     "by": by, "closes": list(closes or [])}
            entry = {k: v for k, v in entry.items() if v not in ("", [], None) or k in ("id", "outcome")}
            f.seek(0, 2)
            yaml.safe_dump([entry], f, sort_keys=False, allow_unicode=True, width=1000)
        return entry

    def for_address(self, address: str) -> list[dict]:
        return [e for e in self.entries() if address in (e.get("who") or [])]

    def open_leads(self) -> list[dict]:
        """``todo`` entries that no later entry has closed."""
        es = self.entries()
        closed = {c for e in es for c in (e.get("closes") or [])}
        return [e for e in es if e.get("outcome") == "todo" and e.get("id") not in closed]


# ------------------------------------------------------------------ frontier
def _parents(g: Graph, a: str) -> tuple[str | None, str | None]:
    from .web.views import parents_of
    return parents_of(g, a)


def _is_placeholder(data: dict) -> bool:
    n = (data.get("identity") or {}).get("name") or {}
    return str(n.get("given") or "").strip().lower() in ("unknown", "") and not (data.get("vitals") or {})


def frontier(g: Graph, root: str = "0", ledger: Ledger | None = None, catalog: dict | None = None) -> list[dict]:
    """Direct ancestors of ``root`` that still need work, most pressing first.

    ``needs`` lists what is missing: ``father``/``mother`` (no profile above), vitals, and
    ``record`` when the person rests only on other people's trees or on a hypothesis.
    """
    tried: dict[str, list[dict]] = {}
    entries = ledger.entries() if ledger else []
    closed = {c for e in entries for c in (e.get("closes") or [])}
    for e in entries:
        for w in e.get("who") or []:
            tried.setdefault(w, []).append(e)
    weak = {k for k, v in (catalog or {}).items() if v.get("evidence_class") in ("imported-tree", "ai-hypothesis")}
    line_of: dict[str, str] = {}
    for key, steps in LINES.items():
        a = root
        for i, step in enumerate(steps):
            nxt = _parents(g, a)[0 if step == "M" else 1] if a in g.nodes else None
            if not nxt:
                break
            a = nxt
            if i >= 1:
                line_of.setdefault(a, key)
        while a in g.nodes:                      # the rest of the line keeps following the last step
            line_of.setdefault(a, key)
            nxt = _parents(g, a)[0 if steps[-1] == "M" else 1]
            if not nxt or nxt in line_of:
                break
            a = nxt
    out, seen = [], set()

    def walk(a: str, gen: int) -> None:
        if a in seen or a not in g.nodes:
            return
        seen.add(a)
        p = g.nodes[a]
        d = p.data
        f, m = _parents(g, a)
        if gen and not _is_placeholder(d) and p.living is not True:
            v = d.get("vitals") or {}
            needs = [k for k, x in (("father", f), ("mother", m)) if not x]
            for key in ("birth", "death"):
                ev = v.get(key) or {}
                needs += [f"{key} {part}" for part in ("date", "place") if not ev.get(part)]
            cites = [c.get("id") for c in d.get("sources") or []]
            if p.status == "hypothesis" or not [c for c in cites if c not in weak]:
                needs.append("record")
            if needs:
                es = tried.get(a, [])
                out.append({"address": a, "name": p.name, "years": p.lifespan(), "generation": gen,
                            "line": line_of.get(a, ""), "status": p.status, "needs": needs,
                            "birth_place": str((v.get("birth") or {}).get("place") or ""),
                            "searches": len([e for e in es if e.get("outcome") != "todo"]),
                            "open_leads": len([e for e in es if e.get("outcome") == "todo" and e.get("id") not in closed]),
                            "last": (es[-1].get("at") or "")[:10] if es else ""})
        for x in (f, m):
            if x:
                walk(x, gen + 1)
        for alt in (d.get("research") or {}).get("alternate_parents") or []:     # a disputed parent's line is worked too
            b = g.aliases.get(str(alt.get("address")), str(alt.get("address")))
            if b in g.nodes and b not in seen:
                first = len(out)
                walk(b, gen + 1)
                for row in out[first:]:
                    row.setdefault("via", f"alternate {alt.get('role')} of {a}")

    walk(root, 0)

    def score(r: dict) -> float:
        missing_parent = any(n in ("father", "mother") for n in r["needs"])
        return r["generation"] - (3 if r["line"] else 0) - (2 if missing_parent else 0) + 0.5 * r["searches"]

    return sorted(out, key=lambda r: (score(r), r["address"]))


# ------------------------------------------------------------------ findings
def _norm(s: Any) -> str:
    return re.sub(r"[^a-z]", "", str(s or "").lower())


def _same_person(d: dict, given: str, surname: str, birth: Any) -> bool:
    n = (d.get("identity") or {}).get("name") or {}
    alts = [n] + list((d.get("identity") or {}).get("alt_names") or [])
    g1 = _norm(given.split()[0]) if given.split() else ""
    hit = False
    for a in alts:
        g2 = _norm(str(a.get("given") or "").split()[0]) if str(a.get("given") or "").split() else ""
        if g1 and g2 and (g1 == g2 or (min(len(g1), len(g2)) >= 3 and (g1.startswith(g2) or g2.startswith(g1)))):
            s1, s2 = _norm(surname), _norm(a.get("surname"))
            if not s1 or not s2 or s1 == s2:
                hit = True
    y1, y2 = year_of(birth), year_of(((d.get("vitals") or {}).get("birth") or {}).get("date"))
    return hit and (not y1 or not y2 or abs(y1 - y2) <= 3)


def _target(store: Store, pending: dict[str, dict], p: dict, refs: dict[str, str]) -> tuple[str, bool]:
    """Address for a findings entry and whether it is new.  ``pending`` holds what this run has
    already written (or, in a dry run, would write), so one person named twice is found again."""
    def exists(a: str) -> bool:
        return a in pending or store.exists(a)

    if p.get("address"):
        a = store.resolve(str(p["address"]))
        Address.parse(a)
        return a, not exists(a)
    rel, of = p.get("relation"), p.get("of")
    if rel not in ("sibling", "spouse", "child") or not of:
        raise ResearchError("give `address`, or `relation` (sibling | spouse | child) with `of`")
    base = Address.parse(store.resolve(refs.get(str(of), str(of))))      # `of` may name an earlier entry's `ref`
    if rel == "sibling":
        make = lambda n: base.sibling(n)                                     # noqa: E731
    elif rel == "spouse":
        make = lambda n: base.partner(n)                                     # noqa: E731
    else:
        make = lambda n: base.child(n, union=p.get("union"))                 # noqa: E731
    for n in range(1, 80):
        cand = store.resolve(str(make(n)))
        if not exists(cand):
            return str(make(n)), True
        data = pending[cand] if cand in pending else store.load(cand).data
        if _same_person(data, str(p.get("given") or ""), str(p.get("surname") or ""), (p.get("birth") or {}).get("date")):
            return cand, False
    raise ResearchError(f"no free {rel} slot under {of}")


def _vital(cur: dict, val: Any, tag: str, ids: list[str], new: bool) -> dict:
    val = {"date": val} if not isinstance(val, dict) else val
    for part in ("date", "place"):
        x = val.get(part)
        if x in (None, ""):
            continue
        x = str(x)
        if new or not cur.get(part):
            cur[part] = x
        elif str(cur[part]) != x and not any(str(alt.get(part)) == x for alt in cur.get("alternatives") or []):
            cur.setdefault("alternatives", []).append({part: x, "from": tag})
    for part in ("note", "inferred"):
        if val.get(part) not in (None, "") and part not in cur:
            cur[part] = val[part]
    c = val.get("coords")
    if c is not None and not coords_error(c):
        c = [float(c[0]), float(c[1])]
        if not cur.get("coords"):
            cur["coords"] = c
            if val.get("coords_note"):
                cur["coords_note"] = str(val["coords_note"])
        elif [float(x) for x in cur["coords"]] != c and not any(alt.get("coords") == c for alt in cur.get("alternatives") or []):
            cur.setdefault("alternatives", []).append({"coords": c, "from": tag})
    if ids:
        cur["sources"] = sorted(set((cur.get("sources") or []) + ids))
    return cur


def apply_findings(ws: Workspace, path: str | Path, *, dry_run: bool = False) -> dict:
    """Apply one findings file.  Returns ``{created, updated, sources, errors}``."""
    path = Path(path)
    try:
        doc = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        return {"created": [], "updated": [], "sources": [], "errors": [f"not valid YAML: {str(e).splitlines()[0]} "
                                                                         f"({getattr(e, 'problem_mark', '')})"]}
    if not isinstance(doc, dict):
        return {"created": [], "updated": [], "sources": [], "errors": ["a findings file is a mapping with meta, sources, people"]}
    meta = doc.get("meta") or {}
    tag = str(meta.get("tag") or path.stem)
    today = str(meta.get("date") or _dt.date.today().isoformat())
    store, cat = Store(ws), Catalog(ws)
    rep: dict[str, list] = {"created": [], "updated": [], "sources": [], "errors": []}
    keymap: dict[str, str] = {}
    for key, s in (doc.get("sources") or {}).items():
        s = s or {}
        sid = cat.find(key=key)
        if not sid:
            if s.get("type", "other") not in SOURCE_TYPES or s.get("evidence_class", "documentary") not in EVIDENCE_CLASSES:
                rep["errors"].append(f"source {key}: unknown type or evidence_class")
                continue
            if not s.get("title"):
                rep["errors"].append(f"source {key}: title is required")
                continue
            f = s.get("file")
            f = (path.parent / f) if f and not Path(f).is_absolute() else (Path(f) if f else None)
            if f is not None and not f.exists():
                rep["errors"].append(f"source {key}: file {f} not found (source added without it)")
                f = None
            sid = f"(new:{key})" if dry_run else cat.add(
                title=s["title"], type=s.get("type", "other"), url=s.get("url"), repository=s.get("repository"),
                evidence_class=s.get("evidence_class", "documentary"), file=f,
                extra={"key": key, "accessed": str(s.get("accessed") or today), "notes": s.get("notes")})
            rep["sources"].append(f"{sid} {key}")
        keymap[key] = sid
    pending: dict[str, dict] = {}
    refs: dict[str, str] = {}
    for i, p in enumerate(doc.get("people") or []):
        label = p.get("address") or f"{p.get('relation')} of {p.get('of')}: {p.get('given')} {p.get('surname')}"
        try:
            addr, new = _target(store, pending, p, refs)
            if p.get("ref"):
                refs[str(p["ref"])] = addr
            sex = p.get("sex") or ("M" if addr.endswith("M") else "F" if addr.endswith("F") else "U")
            if new and not (p.get("given") or p.get("surname")):
                raise ResearchError("a new person needs a name")
            d = (blank(str(p.get("given") or ""), str(p.get("surname") or ""), sex) if new
                 else pending[addr] if addr in pending else store.load(addr).data)
            ident = d["identity"]
            old = ident.get("name") or {}
            given, surname = str(p.get("given") or old.get("given") or ""), str(p.get("surname") or old.get("surname") or "")
            if (old.get("given") or "", old.get("surname") or "") != (given, surname):
                # a placeholder (no given name, no vitals) takes the name the research found
                if p.get("rename") or _is_placeholder(d) or not (old.get("given") or old.get("surname")):
                    if old.get("given") or old.get("surname"):
                        ident.setdefault("alt_names", []).append({"given": old.get("given") or "", "surname": old.get("surname") or ""})
                    ident["name"] = {**old, "given": given, "surname": surname}
                elif {"given": given, "surname": surname} not in ident.setdefault("alt_names", []):
                    ident["alt_names"].append({"given": given, "surname": surname})
            if p.get("sex") and ident.get("sex") in (None, "", "U"):
                ident["sex"] = p["sex"]
            if new or ident.get("living") in (None, "unknown"):
                ident["living"] = bool(p.get("living", False))
            for alt in p.get("alt_names") or []:
                alt = {"given": str(alt.get("given") or ""), "surname": str(alt.get("surname") or "")}
                if alt not in ident.setdefault("alt_names", []) and alt != {"given": ident["name"].get("given"), "surname": ident["name"].get("surname")}:
                    ident["alt_names"].append(alt)
            cites = p.get("cites") or []
            missing = [c.get("source") for c in cites if c.get("source") not in keymap]
            if missing:
                raise ResearchError(f"unknown source key(s): {missing}")
            ids = [keymap[c["source"]] for c in cites]
            d.setdefault("vitals", {})
            for key in VITAL_KEYS:
                if p.get(key):
                    vids = [keymap[c["source"]] for c in cites if not c.get("supports") or key in c["supports"]]
                    d["vitals"][key] = _vital(d["vitals"].get(key) or {}, p[key], tag, vids, new)
            for ev in p.get("events") or []:
                ev = dict(ev)
                if ev.get("type") not in EVENT_TYPES:
                    ev["value"] = f"{ev.get('type')}: {ev.get('value') or ''}".strip(": ")
                    ev["type"] = "other"
                ev["sources"] = [keymap[k] for k in ev.get("sources") or [] if k in keymap] or ids
                ev = {k: (str(v) if k == "date" else v) for k, v in ev.items() if v not in (None, "", [])}
                same = lambda e: all(str(e.get(k) or "") == str(ev.get(k) or "") for k in ("type", "date", "place", "value"))  # noqa: E731
                if not any(same(e) for e in d.setdefault("events", [])):
                    d["events"].append(ev)
            for c in cites:
                add_citation(d, citation(keymap[c["source"]], page=c.get("page"), entry=c.get("entry"), url=c.get("url"),
                                         transcription=c.get("quote"), evidence=c.get("evidence"), notes=c.get("notes"),
                                         record_date=c.get("record_date"), accessed=today))
            r = d.setdefault("research", {})
            want = p.get("status")
            if want and want not in RESEARCH_STATUS:
                raise ResearchError(f"status {want!r} is not one of {RESEARCH_STATUS}")
            if want and (new or want == "disputed" or p.get("set_status")
                         or STATUS_RANK.get(want, -1) > STATUS_RANK.get(r.get("status") or "hypothesis", 0)):
                r["status"] = want
            elif new:
                r["status"] = "hypothesis"
            for key in ("hypotheses", "questions", "conflicts", "searched"):
                for v in p.get(key) or []:
                    if v not in r.setdefault(key, []):
                        r[key].append(v)
            for key in p.get("resolved") or []:          # questions an earlier round asked that are now answered
                r["questions"] = [q for q in r.get("questions") or [] if q != key]
            for kind, m in (p.get("media") or {}).items():     # coat of arms / portrait: never replaces one already set
                if kind in ("arms", "portrait") and isinstance(m, dict) and m.get("file") and not (d.get("media") or {}).get(kind):
                    d.setdefault("media", {})[kind] = {k: str(v) for k, v in m.items() if v not in (None, "")}
            if p.get("notable") not in (None, "") and "notable" not in d:
                d["notable"] = p["notable"]
            for kind, h in (p.get("haplogroups") or {}).items():     # a reported Y / mt result: never replaces one
                if kind not in ("y", "mt") or not isinstance(h, dict) or not h.get("value"):
                    raise ResearchError(f"haplogroups.{kind} needs kind y or mt and a value")
                if h.get("status", "unknown") not in GENETIC_STATUS:
                    raise ResearchError(f"haplogroups.{kind}.status must be one of {GENETIC_STATUS}")
                hg = d.setdefault("genetics", {}).setdefault("haplogroups", {})
                if not (hg.get(kind) or {}).get("value"):
                    hg[kind] = {k: str(v) for k, v in h.items() if v not in (None, "")} | ({"sources": ids} if ids else {})
            bio = str(p.get("biography") or "").strip()
            if bio and bio not in (d.get("biography") or ""):
                d["biography"] = ((d.get("biography") or "").rstrip() + "\n\n" + bio).strip() + "\n"
            imp = d.setdefault("metadata", {}).setdefault("imported_from", [])
            if tag not in imp:
                imp.append(tag)
            if not dry_run:
                store.save(addr, d, backup=False)
            pending[addr] = d
            rep["created" if new else "updated"].append(f"{addr} {given} {surname}".strip())
        except (ResearchError, AddressError, KeyError, TypeError, ValueError) as e:
            rep["errors"].append(f"people[{i}] {label}: {e}")
    if not dry_run:
        ws.log("research.apply", file=path.name, created=len(rep["created"]), updated=len(rep["updated"]),
               errors=rep["errors"])
    return rep
