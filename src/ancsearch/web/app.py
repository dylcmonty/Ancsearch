"""Local family-tree viewer/editor (Flask).  Binds to 127.0.0.1 by default."""
from __future__ import annotations

import datetime as _dt

import yaml
from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, url_for

from .. import index as index_mod
from ..paths import Address, AddressError
from ..profiles import ProfileError, Store, blank, coords_error, dump
from ..sources import Catalog
from ..research import Ledger
from ..tree import build, generation_layout
from . import familytree, views


# Satellite imagery for the burial editor.  Tiles are fetched by the browser only after the user opts in on that page;
# no profile data is sent, only tile coordinates.  ``ancsearch serve --tiles off`` disables the online map entirely.
DEFAULT_TILES = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
DEFAULT_ATTRIBUTION = "Imagery © Esri, Maxar, Earthstar Geographics, and the GIS User Community"


def create_app(store: Store, tiles: str | None = DEFAULT_TILES) -> Flask:
    app = Flask(__name__)
    app.config["store"] = store
    app.config["tiles"] = "" if (tiles or "").lower() in ("", "off", "none") else tiles
    app.jinja_env.globals["initials"] = views.initials   # visible inside imported macros

    cache: dict = {}

    def graph():
        """The family graph, rebuilt only when a profile or alias file changes."""
        sig = store.signature()
        if cache.get("sig") != sig:
            cache.clear()
            cache.update(sig=sig, g=build(store))
        return cache["g"]

    @app.context_processor
    def _ctx():
        return {"ws_name": store.ws.root.name, "view": None}

    def _focus(address: str, g) -> str:
        a = store.resolve(address)
        if a not in g.nodes:
            abort(404)
        return a

    @app.route("/")
    def home():
        focus = request.args.get("focus")
        if focus:
            return redirect(url_for("pedigree", address=focus))
        return pedigree("0")

    @app.route("/tree/<address>")
    def pedigree(address):
        """The Tree tab: one pedigree of person cards rooted at ``address``, ancestors above.  Each person's
        parents open and close with a chevron, and branches load a few generations at a time from
        ``/api/ancestors``.  ``?view=lines`` gives the coloured-lines drawing."""
        g = graph()
        if address == "0" and "0" not in g.nodes:
            return render_template("empty.html")
        a = _focus(address, g)
        if request.args.get("view") == "lines":
            return render_template("lines.html", focus=a, root=a, view="tree", ranks=familytree.RANK_LABEL)
        return render_template("tree.html", focus=a, root=a, view="tree")

    @app.route("/api/ancestors")
    def api_ancestors():
        """People for the card tree: ``ids`` (comma separated) and their ancestors ``gens`` generations up."""
        g = graph()
        ids = [store.resolve(x.strip()) for x in (request.args.get("ids") or "0").split(",") if x.strip()][:300]
        return jsonify(familytree.card_people(g, ids, _use(), gens=max(1, min(8, request.args.get("gens", 4, type=int)))))

    @app.route("/api/tree")
    def api_tree():
        """The tree laid out.  ``open=<addr>:<gens>,...`` loads every ancestor of those people that many
        generations up; ``closed=<addr>,...`` takes off everything above them."""
        g = graph()
        root = store.resolve(request.args.get("root", "0"))
        if root not in g.nodes:
            abort(404)
        opened: dict[str, int] = {}
        for part in (request.args.get("open") or "").split(","):
            addr, _, n = part.partition(":")
            if addr.strip():
                opened[addr.strip()] = int(n) if n.strip().isdigit() else 3
        closed = {x.strip() for x in (request.args.get("closed") or "").split(",") if x.strip()}
        return jsonify(familytree.family_tree(g, root, _use(), gens=max(1, min(5, request.args.get("gens", 4, type=int))),
                                              rank=max(0, min(4, request.args.get("rank", 2, type=int))),
                                              opened=opened, closed=closed))

    MEDIA_TYPES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"}

    @app.route("/media/<path:name>")
    def media(name):
        """Pictures (coats of arms, portraits) stored in the workspace's ``media/`` folder.  Served with a policy
        that stops an SVG from running scripts if it is opened on its own."""
        base = (store.ws.root / "media").resolve()
        path = (base / name).resolve()
        if base not in path.parents or path.suffix.lower() not in MEDIA_TYPES or not path.is_file():
            abort(404)
        resp = send_file(path)
        resp.headers["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp

    @app.route("/p/<address>/media", methods=["GET", "POST"])
    def media_edit(address):
        """Attach a coat of arms or portrait to a profile: the file goes to ``media/<kind>/`` and the profile gets
        ``media.<kind>: {file, family, blazon, source, license, credit}``."""
        try:
            p = store.load(address)
        except ProfileError:
            abort(404)
        error = None
        if request.method == "POST":
            kind = request.form.get("kind", "arms")
            if kind not in ("arms", "portrait"):
                abort(400)
            m = dict((p.data.get("media") or {}).get(kind) or {})
            if request.form.get("remove"):
                p.data.setdefault("media", {}).pop(kind, None)
                if not p.data["media"]:
                    p.data.pop("media")
                store.save(address, p.data)
                return redirect(url_for("profile", address=address))
            up = request.files.get("file")
            if up and up.filename:
                import pathlib
                import re as _re
                ext = pathlib.Path(up.filename).suffix.lower()
                if ext not in MEDIA_TYPES:
                    error = f"use one of {', '.join(sorted(MEDIA_TYPES))}"
                else:
                    stem = _re.sub(r"[^A-Za-z0-9_.-]+", "-", pathlib.Path(up.filename).stem).strip("-.")[:60] or kind
                    rel = f"{kind}/{p.data.get('uid') or address}-{stem}{ext}"
                    dest = store.ws.root / "media" / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    up.save(dest)
                    m["file"] = rel
            if not error and not m.get("file"):
                error = "choose a picture file"
            if not error:
                for k in ("family", "blazon", "source", "license", "credit"):
                    val = request.form.get(k, "").strip()
                    if val:
                        m[k] = val
                    else:
                        m.pop(k, None)
                p.data.setdefault("media", {})[kind] = m
                store.save(address, p.data)
                store.ws.log("web.media", address=address, kind=kind)
                return redirect(url_for("profile", address=address))
        g = graph()
        return render_template("media.html", p=p, error=error, img=familytree.Images(g).image(store.resolve(address)),
                               media=p.data.get("media") or {})

    @app.route("/family/<address>")
    def family(address):                       # the family view was retired; a person's relatives are on their page
        return redirect(url_for("profile", address=address))

    @app.route("/network")
    @app.route("/lineage")
    def network():
        return render_template("network.html", focus=request.args.get("focus", "0"), view="network",
                               root=request.args.get("root", "0"))

    @app.route("/map")
    def map_view():
        return render_template("map.html", focus=request.args.get("focus", "0"), view="map",
                               root=request.args.get("root", "0"))

    def _use() -> dict[str, str]:
        """``?use=child:parent,child:parent``: follow these alternate parents instead of the recorded ones."""
        out = {}
        for pair in request.args.get("use", "").split(","):
            child, _, parent = pair.partition(":")
            if child and parent:
                out[store.resolve(child.strip())] = store.resolve(parent.strip())
        return out

    @app.route("/api/map")
    def api_map():
        g = graph()
        root = store.resolve(request.args.get("root", "0"))
        if root not in g.nodes:
            abort(404)
        gaz = views.load_gazetteer(store.ws.research / "places.yaml")
        return jsonify(views.line_places(g, gaz, root, _use(), gens=max(1, min(5, request.args.get("gens", 4, type=int)))))

    @app.route("/api/lineage")
    def api_lineage():
        g = graph()
        root = store.resolve(request.args.get("root", "0"))
        if root not in g.nodes:
            abort(404)
        return jsonify(views.lineage(g, root, _use(), gens=max(1, min(5, request.args.get("gens", 4, type=int)))))

    @app.route("/network/all")
    def network_all():
        return render_template("network_all.html", focus=request.args.get("focus", "0"), view="network")

    @app.route("/api/lines")
    def api_lines():
        g = graph()
        root = store.resolve(request.args.get("root", "0"))
        if root not in g.nodes:
            abort(404)
        maternal = "surname" if request.args.get("maternal") == "surname" else "mt"
        return jsonify(views.ancestor_lines(g, root, maternal, branches=request.args.get("branches") == "1"))

    @app.route("/api/local/<address>")
    def api_local(address):
        g = graph()
        a = _focus(address, g)
        return jsonify(views.local_tree(g, a, up=max(1, min(4, request.args.get("up", 3, type=int)))))

    @app.route("/people")
    def people():
        g = graph()
        rows = []
        for a, p in g.nodes.items():
            v = p.data.get("vitals") or {}
            b = v.get("birth") or {}
            dd = v.get("death") or {}
            n = (p.data.get("identity") or {}).get("name") or {}
            rows.append({"a": a, "name": p.name, "surname": n.get("surname") or "", "given": n.get("given") or "",
                         "sex": p.sex, "birth": b.get("date") or "", "bplace": b.get("place") or "",
                         "death": dd.get("date") or "", "dplace": dd.get("place") or "",
                         "status": p.status, "dna": bool((p.data.get("genetics") or {}).get("samples"))})
        rows.sort(key=lambda r: (r["surname"].lower() or "~", r["given"].lower(), r["a"]))
        return render_template("people.html", rows=rows)

    @app.route("/api/graph")
    def api_graph():
        g = graph()
        pos = generation_layout(g)
        nodes, edges = [], []
        for a, p in g.nodes.items():
            hg = (p.data.get("genetics") or {}).get("haplogroups") or {}
            nodes.append({"data": {
                "id": a, "label": f"{p.name}\n{p.lifespan()}\n{a}", "sex": p.sex,
                "status": p.status, "dna": bool((p.data.get("genetics") or {}).get("samples")),
                "y": (hg.get("y") or {}).get("value"), "mt": (hg.get("mt") or {}).get("value"),
            }, "position": {"x": pos[a][0], "y": pos[a][1]}})
        for c, ps in g.parents.items():
            for par in ps:
                edges.append({"data": {"id": f"{par}>{c}", "source": par, "target": c, "kind": "parent"}})
        seen = set()
        for a, ps in g.partners.items():
            for b in ps:
                k = tuple(sorted((a, b)))
                if k not in seen:
                    seen.add(k)
                    edges.append({"data": {"id": f"{k[0]}={k[1]}", "source": k[0], "target": k[1],
                                           "kind": "partner"}})
        for a, t in g.aliases.items():
            edges.append({"data": {"id": f"alias:{a}", "source": t, "target": t, "kind": "alias",
                                   "label": a}})
        return jsonify({"elements": {"nodes": nodes, "edges": [e for e in edges if e["data"]["kind"] != "alias"]},
                        "aliases": g.aliases})

    @app.route("/p/<address>")
    def profile(address):
        canonical = store.resolve(address)
        if canonical != address:
            return redirect(url_for("profile", address=canonical))
        try:
            p = store.load(address)
        except ProfileError:
            abort(404)
        g = graph()
        cat = Catalog(store.ws).data
        rel = {
            "father": g.father.get(address), "mother": g.mother.get(address),
            "parents": sorted(g.parents.get(address, ())),
            "partners": sorted(g.partners.get(address, ())),
            "children": sorted(g.children.get(address, ())),
            "siblings": sorted(g.siblings(address)),
        }
        names = {a: g.nodes[a].name for a in g.nodes}
        f, m = views.parents_of(g, address)
        ledger = Ledger.of(store.ws)
        closed = {c for e in ledger.entries() for c in (e.get("closes") or [])}
        searches = [{**e, "open": e.get("outcome") == "todo" and e.get("id") not in closed}
                    for e in ledger.for_address(address)]
        return render_template("profile.html", p=p, rel=rel, names=names, cat=cat, nodes=g.nodes, searches=searches,
                               alts=views.alternate_parents(g, address),
                               father=f, mother=m, unions=views.unions(g, address),
                               sibs=views.siblings(g, address), facts=views.timeline(g, address),
                               describe=p.address.describe(), yaml_text=dump(p.data),
                               img=familytree.Images(g).image(store.resolve(address)),
                               tab=request.args.get("tab", "facts"))

    @app.route("/p/<address>/edit", methods=["GET", "POST"])
    def edit(address):
        try:
            p = store.load(address)
        except ProfileError:
            abort(404)
        error = None
        text = dump(p.data)
        if request.method == "POST":
            text = request.form.get("yaml", "")
            try:
                data = yaml.safe_load(text)
                store.save(address, data)
                store.ws.log("web.edit", address=address)
                return redirect(url_for("profile", address=address))
            except (yaml.YAMLError, ProfileError) as e:
                error = str(e)
        return render_template("edit.html", p=p, text=text, error=error)

    @app.route("/p/<address>/burial", methods=["GET", "POST"])
    def burial(address):
        """Place a burial on a satellite map (opt-in online tiles) or by typed coordinates, then confirm."""
        canonical = store.resolve(address)
        try:
            p = store.load(canonical)
        except ProfileError:
            abort(404)
        error = None
        b = ((p.data.get("vitals") or {}).get("burial") or {})
        if request.method == "POST":
            place = request.form.get("place", "").strip()
            try:
                coords = [round(float(request.form["lat"]), 6), round(float(request.form["lon"]), 6)]
            except (KeyError, ValueError):
                coords = None
            if request.form.get("clear"):
                coords = None
            elif coords is None or coords_error(coords):
                error = "Pick a point on the map or type a latitude and longitude."
            if not error:
                data = p.data
                b = data.setdefault("vitals", {}).setdefault("burial", {})
                if place:
                    b["place"] = place
                if coords:
                    b["coords"] = coords
                    b["coords_note"] = f"placed on map {_dt.date.today().isoformat()}"
                else:
                    b.pop("coords", None); b.pop("coords_note", None)
                store.save(canonical, data)
                store.ws.log("web.burial", address=canonical, coords=coords, place=place)
                return redirect(url_for("profile", address=canonical))
        gaz = views.load_gazetteer(store.ws.research / "places.yaml")
        start = None
        if b.get("coords") and not coords_error(b["coords"]):
            start = {"lat": float(b["coords"][0]), "lon": float(b["coords"][1]), "zoom": 17, "set": True}
        else:
            for k in ("burial", "death", "birth"):
                place = ((p.data.get("vitals") or {}).get(k) or {}).get("place")
                hit = views.locate_place(gaz, place) if place else None
                if hit:
                    start = {"lat": hit[0], "lon": hit[1], "zoom": 13 if hit[2] else 8, "set": False, "from": place}
                    break
        return render_template("burial.html", p=p, b=b, start=start, error=error,
                               tiles=app.config.get("tiles", DEFAULT_TILES), attribution=app.config.get("tiles_attribution", DEFAULT_ATTRIBUTION))

    @app.route("/p/<address>/add/<relation>", methods=["POST"])
    def add_relative(address, relation):
        a = Address.parse(store.resolve(address))
        g = graph()
        used = set(g.nodes) | set(g.aliases)

        def free(make):
            n = 1
            while str(make(n)) in used:
                n += 1
            return make(n)

        if relation in ("father", "mother"):
            pair = a.parents()
            if a.parent_roles_known():
                new = pair[0] if relation == "father" else pair[1]
            else:  # child of a collateral person: the missing parent is the partner slot
                new = next((x for x in pair if str(x) not in used), pair[1])
        elif relation == "partner":
            new = free(lambda k: a.partner(k))
        elif relation == "child":
            new = free(lambda n: a.child(n))
        elif relation == "sibling":
            new = free(lambda n: a.sibling(n))
        else:
            abort(400)
        new_s = str(new)
        if new_s in used:
            return redirect(url_for("profile", address=new_s))
        sex = {"father": "M", "mother": "F"}.get(relation, "U")
        store.save(new_s, blank(sex=sex), backup=False)
        store.ws.log("web.add", relation=relation, of=str(a), address=new_s)
        return redirect(url_for("edit", address=new_s))

    @app.route("/search")
    def search():
        q = request.args.get("q", "").strip()
        rows = index_mod.search(store, q) if q else []
        nodes = graph().nodes if rows else {}
        return render_template("search.html", q=q, rows=rows, nodes=nodes)

    @app.route("/api/reindex", methods=["POST"])
    def reindex():
        return jsonify({"profiles": index_mod.rebuild(store)})

    @app.route("/source/<src_id>")
    def source(src_id):
        cat = Catalog(store.ws).data
        entry = cat.get(src_id)
        if not entry:
            abort(404)
        bbox = request.args.get("bbox")
        who = request.args.get("who")
        cites = []
        for p in store.all():
            for c in p.data.get("sources") or []:
                if c.get("id") == src_id:
                    cites.append((str(p.address), p.name, c))
        return render_template("source.html", sid=src_id, e=entry, bbox=bbox, who=who, cites=cites)

    @app.route("/source/<src_id>/file")
    def source_file(src_id):
        entry = Catalog(store.ws).data.get(src_id)
        if not entry or not entry.get("file"):
            abort(404)
        path = (store.ws.root / entry["file"]).resolve()
        if store.ws.sources.resolve() not in path.parents:
            abort(403)
        return send_file(path)

    @app.errorhandler(AddressError)
    def bad_address(e):
        return (f"invalid address: {e}", 400)

    return app
