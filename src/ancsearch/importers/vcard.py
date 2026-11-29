"""vCard (.vcf) -> genealogical facts for living relatives.

Only genealogically relevant fields are kept: names, nickname, birthday,
anniversary, related-name labels and the *city/region/country* of addresses.
Phone numbers, e-mail, street addresses, photos, URLs and social handles are
discarded and never written to the workspace.
"""
from __future__ import annotations

import re
from pathlib import Path

KEEP = {"FN", "N", "NICKNAME", "BDAY", "ANNIVERSARY", "X-ANNIVERSARY", "RELATED",
        "X-ABRELATEDNAMES", "X-ABLABEL", "ADR", "DEATHDATE", "X-MAIDENNAME", "GENDER",
        "NOTE"}


def _unfold(text: str) -> list[str]:
    out: list[str] = []
    for line in text.splitlines():
        if line[:1] in (" ", "\t") and out:
            out[-1] += line[1:]
        else:
            out.append(line)
    return out


def _unescape(v: str) -> str:
    return v.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")


def parse(text: str) -> list[dict]:
    cards: list[dict] = []
    cur: dict | None = None
    groups: dict[str, dict] = {}
    for line in _unfold(text):
        if line.upper().startswith("BEGIN:VCARD"):
            cur, groups = {"related": []}, {}
            continue
        if line.upper().startswith("END:VCARD"):
            if cur is not None:
                for g in groups.values():
                    if g.get("name"):
                        cur["related"].append({"name": g["name"], "label": g.get("label", "")})
                cards.append(cur)
            cur = None
            continue
        if cur is None or ":" not in line:
            continue
        key, val = line.split(":", 1)
        group = None
        if "." in key.split(";")[0]:
            group, key = key.split(".", 1)
        name = key.split(";")[0].upper()
        params = key.upper()
        if name not in KEEP:
            continue                      # TEL, EMAIL, PHOTO, URL, ... dropped
        val = _unescape(val.strip())
        if name == "FN":
            cur["full_name"] = val
        elif name == "N":
            parts = (val.split(";") + [""] * 5)[:5]
            cur["name"] = {"surname": parts[0], "given": " ".join(p for p in (parts[1], parts[2]) if p),
                           "prefix": parts[3], "suffix": parts[4]}
        elif name == "NICKNAME":
            cur["nickname"] = val
        elif name == "BDAY":
            cur["birth"] = _date(val)
        elif name in ("ANNIVERSARY", "X-ANNIVERSARY"):
            cur["anniversary"] = _date(val)
        elif name == "DEATHDATE":
            cur["death"] = _date(val)
        elif name == "X-MAIDENNAME":
            cur["maiden_name"] = val
        elif name == "GENDER":
            cur["sex"] = val[:1].upper() if val[:1].upper() in "MF" else "U"
        elif name == "ADR":
            parts = (val.split(";") + [""] * 7)[:7]
            locality = ", ".join(p for p in (parts[3], parts[4], parts[6]) if p)
            if locality:
                cur.setdefault("places", []).append(locality)   # street (parts[2]) dropped
        elif name == "NOTE":
            cur["note"] = val
        elif name in ("RELATED", "X-ABRELATEDNAMES"):
            if group:
                groups.setdefault(group, {})["name"] = val
            else:
                label = re.search(r"TYPE=([^;:]+)", params)
                cur["related"].append({"name": val, "label": label.group(1).lower() if label else ""})
        elif name == "X-ABLABEL" and group:
            groups.setdefault(group, {})["label"] = val.strip("_$!<>").lower()
    return cards


def _date(v: str) -> str:
    v = v.strip()
    m = re.match(r"^(\d{4}|-{2})-?(\d{2})-?(\d{2})", v)
    if m:
        # Apple Contacts stores "no year" birthdays as 1604
        y = None if m.group(1) in ("--", "1604") else m.group(1)
        return f"{y}-{m.group(2)}-{m.group(3)}" if y else f"--{m.group(2)}-{m.group(3)}"
    return v


def load(path: Path) -> list[dict]:
    return parse(Path(path).read_text(encoding="utf-8", errors="replace"))


_PHONE = re.compile(r"\+?\d[\d\s().-]{6,}\d")
_EMAIL = re.compile(r"\S+@\S+")


def redact(text: str) -> str:
    return _EMAIL.sub("[email removed]", _PHONE.sub("[phone removed]", text))


def apply(store, cards: list[dict], label: str) -> dict:
    """Merge card facts into matching profiles; queue unmatched cards."""
    from ..place import Person, is_match, merge_into

    matched, unmatched = [], []
    profiles = store.all()
    for c in cards:
        n = c.get("name") or {}
        given = n.get("given") or (c.get("full_name", "").split(" ")[0] if c.get("full_name") else "")
        surname = n.get("surname") or (c.get("full_name", "").split(" ")[-1] if c.get("full_name") else "")
        x = Person(id=c.get("full_name") or f"{given} {surname}", given=given, surname=surname,
                   sex=c.get("sex", "U"))
        if c.get("maiden_name"):
            x.alt_names.append({"given": given, "surname": c["maiden_name"], "type": "birth"})
        if c.get("nickname"):
            x.alt_names.append({"given": c["nickname"], "surname": surname, "type": "nickname"})
        if c.get("birth") and not str(c["birth"]).startswith("--"):
            x.vitals["birth"] = {"date": c["birth"]}
        if c.get("death"):
            x.vitals["death"] = {"date": c["death"]}
            x.living = False
        for pl in c.get("places", []):
            x.events.append({"type": "residence", "place": pl, "value": "current/last known (contact card)"})
        if c.get("anniversary"):
            x.events.append({"type": "marriage", "date": c["anniversary"], "value": "anniversary (contact card)"})
        note_bits = []
        if c.get("related"):
            note_bits.append("Contact card relations: " + "; ".join(
                f"{r.get('label') or 'related'}: {r['name']}" for r in c["related"]))
        if c.get("note"):
            note_bits.append(redact(c["note"]))
        # match: strict (name + birth year) first, then a unique loose match
        hits = [p for p in profiles if is_match(p, x, strict=True)]
        if not hits:
            hits = _loose(profiles, x, given, surname)
        if len(hits) != 1:
            unmatched.append({"name": x.display, "birth": c.get("birth"),
                              "relations": c.get("related"), "candidates": [str(h.address) for h in hits]})
            continue
        p = hits[0]
        merge_into(p.data, x, {"importer": "vcard", "file": label})
        if note_bits:
            bio = p.data.get("biography") or ""
            add = "\n".join(note_bits)
            if add not in bio:
                p.data["biography"] = (bio + "\n\n" + add).strip()
        if x.living == "unknown" and p.data["identity"].get("living") == "unknown":
            p.data["identity"]["living"] = True
        store.save(p.address, p.data)
        matched.append(str(p.address))
    if unmatched:
        import yaml
        q = store.ws.research / "queue" / "unplaced-contacts.yaml"
        q.write_text(yaml.safe_dump(unmatched, sort_keys=False, allow_unicode=True))
    store.ws.log("import.vcard", matched=len(matched), unmatched=len(unmatched))
    return {"matched": matched, "unmatched": unmatched}


def _lev1(a: str, b: str) -> bool:
    """Edit distance <= 1."""
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = j = diff = 0
    while i < len(a) and j < len(b):
        if a[i] != b[j]:
            diff += 1
            if diff > 1:
                return False
            if len(a) == len(b):
                i += 1
            j += 1
        else:
            i += 1
            j += 1
    return diff + (len(b) - j) <= 1


def _loose(profiles, x, given: str, surname: str) -> list:
    from ..place import _norm, given_eq, is_match
    full_given = _norm(given).split()
    out = []
    for p in profiles:
        n = (p.data.get("identity") or {}).get("name") or {}
        pg, ps = _norm(n.get("given", "")).split(), _norm(n.get("surname", ""))
        if not pg or not full_given or not given_eq(pg[0], full_given[0]):
            continue
        names = {_norm(surname)} | {_norm(a.get("surname", "")) for a in x.alt_names}
        same_surname = any(sn and (ps == sn or (len(sn) >= 5 and _lev1(ps, sn))) for sn in names)
        if not (same_surname or "F" in (p.sex, x.sex)):
            continue
        by, xy = p.birth_year, x.birth_year
        if by and xy and abs(by - xy) > 1:
            continue
        out.append((p, pg, same_surname))
    if len(out) > 1 and len(full_given) > 1:
        # tie-break on middle name / initial
        mid = full_given[1]
        narrowed = [o for o in out if len(o[1]) > 1 and (o[1][1] == mid or o[1][1][:1] == mid[:1] and len(o[1][1]) == 1)]
        out = narrowed or out
    if len(out) > 1:
        narrowed = [o for o in out if o[2]]
        out = narrowed or out
    return [out[0][0]] if len(out) == 1 else []


def _n(s: str) -> str:
    from ..place import _norm
    return _norm(s).split(" ")[0] if _norm(s) else ""


def _full(p) -> str:
    n = (p.data.get("identity") or {}).get("name") or {}
    return f"{_n(n.get('given', ''))} {_n(n.get('surname', ''))}"
