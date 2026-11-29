# Filename grammar

A profile's filename is its **address**: its position in the family graph relative to a numeric research root. No relationship data is stored anywhere else. Parents, partners, siblings and children are all derived from addresses (`src/ancsearch/paths.py`).

> A filename identifies a *position*, not necessarily a unique *person*. When one person occupies two positions (pedigree collapse, or two research lines that join), the second position becomes an alias file pointing at the first.

## Operators

| Token | Meaning | Example |
|---|---|---|
| `0`, `1`, `2` … | Research root (`0` = primary, others = independent historical roots) | `1.yaml` |
| `M` | father of the current person | `0-M` |
| `F` | mother of the current person | `0-MF` |
| `<n>` directly after `M`/`F` | full sibling *n* of that parent | `0-M2` = father's 2nd sibling |
| `S<n>` (bare `S` = `S1`) | partner *n* of the current person | `0-M1S1` |
| `K<n>` | selects union *n* for the child group that follows | `0-MK1-1` |
| `-<n>` | child *n* of the current person (default union) | `0-M1-1` |

`M` and `F` are **parental roles**, not just sex. The sex of siblings, partners and children is a profile field (`identity.sex`).

## Unions

* `K0` exists only for an address ending in `M`/`F`: it is the union with the *other* parent of the child below. `0-MK0-1` is a child of `0-M` and `0-F`, which makes them the root's full sibling.
* `K<n>` with n ≥ 1 is the union with partner `S<n>`. `0-MS1` is the father's other partner, so `0-MK1-1` is their child: a paternal half-sibling.
* Default union when `K` is omitted: `K0` for addresses ending in `M`/`F`, otherwise `K1` (with `S1`). So `0-M1-1` is the child of `0-M1` and `0-M1S1`.
* Short form: a `K0` child of an ancestor whose own child is also an ancestor is written as a sibling. `0-MMK0-2` is written `0-M2`.

## Grammar (EBNF)

```ebnf
address   = root , [ "-" , group , { "-" , group } ] ;
root      = digit , { digit } ;
group     = [ index ] , { step } , [ "K" , index ] ;   (* only the first group may omit the index *)
step      = ( "M" | "F" ) , [ index ]                    (* parent, optional sibling *)
          | "S" , [ index ] ;                            (* partner *)
index     = nonzero , { digit } ;
```

`K<n>` must end its group, and another child group must follow it.

## Reference table

| File | Person |
|---|---|
| `0.yaml` | research root (you) |
| `0-M.yaml` / `0-F.yaml` | father / mother |
| `0-MM` `0-MF` `0-FM` `0-FF` | grandparents |
| `0-MMM.yaml` | paternal grandfather's father |
| `0-M1.yaml`, `0-M2.yaml` | father's siblings (in allocation order) |
| `0-M1S1.yaml` | father's sibling's partner |
| `0-M1-1.yaml` | first cousin (child of `0-M1` and `0-M1S1`) |
| `0-M1K2-1.yaml` | first cousin through `0-M1`'s second partner |
| `0-M1-1-1.yaml` | first cousin once removed |
| `0-MK0-1.yaml` | your full sibling |
| `0-MS1.yaml` / `0-MK1-1.yaml` | father's other partner / paternal half-sibling |
| `0-FK1-1.yaml` | maternal half-sibling |
| `0-MS1K2-1.yaml` | father's partner's child with someone else (a step-sibling) |
| `0-M1S1MM.yaml` | aunt-by-marriage's paternal grandfather |
| `0-M1S1MK0-1.yaml` | sibling of `0-M1S1` (a partner has no short sibling form) |
| `0-1.yaml`, `0-S1.yaml` | your child / your partner |
| `1.yaml`, `1-1.yaml`, `1-1-2.yaml` | independent root, child, grandchild |

## Rules that keep addresses stable

1. **Index numbers record the order a branch was allocated, not birth order.** Discovering an older sibling later does not renumber anyone. Birth order comes from the profiles' dates.
2. **Never rename by hand.** `ancsearch rename OLD NEW` moves a branch and everything beneath it, updates aliases, refuses to overwrite, and logs the change.
3. **Unknown connection? Use a new root.** A person from 1600 whose link to you is unproven becomes `1.yaml`. Research their descendants (`1-1`, `1-2` …) independently of your own ancestry. When the two lines meet, record `ancsearch alias 1-2-1-3 0-MMMMM` (or rename the branch onto the proven address).
4. **Pedigree collapse.** The person who is both `0-MMM` and `0-FMM` gets one full profile. The other address is a `.alias.yaml` with `same_as:`.
5. `validate` flags non-canonical spellings (e.g. `0-M1S` → `0-M1S1`, `0-MMK0-1` → `0-M1`).
