# Contributing

* Run `scripts/install-hooks.sh` before your first commit.
* Every test fixture and example must be **fictional**. Use the "Example" family and the `.invalid` domains. Never use a real person, kit or tree, even an anonymised one.
* `pip install -e '.[dev]' && pytest` must pass.
* New source adapters: first add the source to `config/sources.yaml` with its access method, terms and AI-use status, and link the terms page you checked. Implement automated access only where the terms allow it. Otherwise document a manual workflow.
* Keep the CLI output stable and offer `--json`, because agents depend on it.
* Grammar changes (`paths.py`) must keep every existing address valid and must update `docs/filename-grammar.md`.
