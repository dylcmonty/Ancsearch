# The research loop: frontier, ledger, findings

Phases 2 to 5 are not done once. Each record that names a parent opens a new person to research, and each dead end is only dead until a new source or spelling turns up. This page describes the loop that keeps that work going without repeating itself, and the three tools behind it:

| Tool | Answers | Kept in |
|---|---|---|
| `ancsearch research frontier` | Who still needs work, and what is missing for each? | computed from the profiles |
| `ancsearch research log` / `ledger` | Where has this been looked for already, and what is still to try? | `research/ledger.yaml` |
| `ancsearch research apply` | What did a search establish? | findings files, applied to the profiles |

## One round

1. **Pick targets.** `ancsearch research frontier` lists every direct ancestor with a missing parent, a missing vital, or no record-level evidence (`needs: record` means the person rests on other people's trees or a hypothesis). People on the four lines of the Lineage view come first, then by generation; people already searched many times sink.
2. **Read the ledger for each target** (`ancsearch research ledger 0-MMF`). Do not repeat a logged search unless you bring a new spelling, a new date range or a new source.
3. **Search, most direct evidence first.** A death record of the person and of each sibling; the marriage record; census households; obituary and gravestone; probate, deeds and tax lists; county histories and published genealogies; newspapers, military and church records; and compiled trees last, as leads to the record behind each claim.
4. **Log every search as you go**, including the ones that found nothing or were refused:

   ```text
   ancsearch research log --who 0-MMF --source "county death register" --query "Ruth Example 1890-1900" \
       --outcome hit --note "d. 3 May 1894; parents Amos and Ruth" --url https://…
   ancsearch research log --who 0-MMF --source "state archive: marriages" --outcome blocked --note "login required" \
       --next "marriage about 1850-1855, Example County"
   ancsearch research log --who 0-MMFM --source "county will book C" --outcome todo --topic "will of Amos Example, about 1870"
   ```

   Outcomes are `hit`, `partial`, `nothing`, `blocked` and `todo`. A `todo` is a place still to look; `--closes L-000123` on a later entry settles it. `ancsearch research ledger --todo` lists the open ones, which is where the next round starts.
5. **Write what was established into a findings file** ([template](templates/findings.yaml)) and check it with `ancsearch research apply --dry-run`. Then apply it.
6. **Recurse.** Every parent just added is a new target. Run `frontier` again.
7. **Stop a line only with a written brick wall**: the frontier row still shows the missing parent, the ledger shows what was tried, and the open `todo` entries say which records need a person with an account, a visit or a paid copy.

## Findings files

A findings file is plain YAML: the sources consulted, then the people they speak about. Applying it creates the missing profiles, adds citations, and fills blanks. It never overwrites: a different date or place becomes an `alternatives` entry, a different name becomes an alternative name, and `status` only moves up (`hypothesis` → `provisional` → `documented` → `proven`) unless the entry says `set_status: true`.

People are addressed in two ways. A direct ancestor takes an address: an existing one, or the child's address plus `M` (father) or `F` (mother). Anyone else is described by relationship (`relation: sibling | spouse | child` with `of: <address>`), and the tool finds or allocates the address; give an entry a `ref: <name>` and later entries in the same file can use that name in `of:` (a sibling's spouse, a sibling's children). The same person named in two files is matched on given name, surname and birth year, so a second round adds to the first instead of duplicating it.

Keep findings files outside the workspace if you rebuild the workspace from imports: applying them again in name order reproduces the same tree.

## What makes a round efficient

* **Record how each source is reached.** When a search works, note the URL pattern in the ledger entry (`--url`) and add the source to your copy of `config/sources.yaml`; when it is refused, log it once as `blocked` so nobody retries it.
* **Search by household, not only by name.** Spouse, child and place find people whose own name was misspelled.
* **Collaterals break walls.** A sibling's death record or obituary often names the parents when the ancestor's own record does not. Add siblings as `relation:` entries when the same record shows them.
* **One family cluster per session.** Families in one county share registers, histories and cemeteries; a session that stays in one place reuses what it has just read.
* **Blocks are information.** Sources that refuse automated access (`access: manual` in the registry) are not to be worked around. Log the exact record wanted as a `todo`; a person with an account can pull a precise list in minutes.
