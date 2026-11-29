"""Rebuildable SQLite FTS5 index over profiles and source citations.

The index is a cache: delete ``indexes/ancsearch.sqlite`` at any time and
rebuild.  It lets an AI agent answer "who is X / where was Y" without reading
every YAML file into its context.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .profiles import Store
from .sources import Catalog


def db_path(store: Store) -> Path:
    return store.ws.indexes / "ancsearch.sqlite"


def rebuild(store: Store) -> int:
    p = db_path(store)
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    con = sqlite3.connect(p)
    con.executescript("""
        CREATE TABLE profiles(address TEXT PRIMARY KEY, uid TEXT, name TEXT, sex TEXT,
                              birth_year INT, death_year INT, status TEXT, generation INT);
        CREATE VIRTUAL TABLE fts USING fts5(address UNINDEXED, name, alt_names, places,
                                             events, citations, text, tokenize='unicode61 remove_diacritics 2');
        CREATE TABLE aliases(alias TEXT PRIMARY KEY, target TEXT);
    """)
    cat = Catalog(store.ws).data
    n = 0
    for prof in store.all():
        d = prof.data
        ident = d.get("identity") or {}
        alts = " ".join(f"{a.get('given','')} {a.get('surname','')}" for a in ident.get("alt_names") or []
                        if isinstance(a, dict))
        places, events = [], []
        for k, v in (d.get("vitals") or {}).items():
            if isinstance(v, dict):
                places.append(str(v.get("place") or ""))
                events.append(f"{k} {v.get('date') or ''} {v.get('place') or ''}")
        for e in d.get("events") or []:
            places.append(str(e.get("place") or ""))
            events.append(" ".join(str(e.get(k) or "") for k in ("type", "date", "place", "value")))
        cites = []
        for c in d.get("sources") or []:
            title = (cat.get(c.get("id")) or {}).get("title", "")
            cites.append(" ".join(str(x) for x in (c.get("id"), title, c.get("page") or "",
                                                     c.get("transcription") or "", c.get("evidence") or "")))
        text = " ".join([d.get("biography") or ""] + [str(q) for q in (d.get("research") or {}).get("questions") or []])
        con.execute("INSERT INTO profiles VALUES (?,?,?,?,?,?,?,?)",
                    (str(prof.address), d.get("uid"), prof.name, prof.sex, prof.birth_year,
                     prof.death_year, prof.status, prof.address.generation()))
        con.execute("INSERT INTO fts VALUES (?,?,?,?,?,?,?)",
                    (str(prof.address), prof.name, alts, " ".join(places), " | ".join(events),
                     " | ".join(cites), text))
        n += 1
    for a, t in store.aliases().items():
        con.execute("INSERT INTO aliases VALUES (?,?)", (a, t))
    con.commit()
    con.close()
    store.ws.log("index.rebuild", profiles=n)
    return n


def search(store: Store, query: str, limit: int = 25) -> list[dict]:
    p = db_path(store)
    if not p.exists():
        rebuild(store)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    q = " ".join(f'"{t}"*' for t in query.replace('"', " ").split() if t)
    if not q:
        return []
    rows = con.execute(
        """SELECT p.address, p.name, p.birth_year, p.death_year, p.status,
                  snippet(fts, -1, '[', ']', '…', 10) AS hit
           FROM fts JOIN profiles p ON p.address = fts.address
           WHERE fts MATCH ? ORDER BY rank LIMIT ?""", (q, limit)).fetchall()
    con.close()
    return [dict(r) for r in rows]
