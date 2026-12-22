"""LEDGER.md is the record. This module locks registrations, refuses to run unregistered or edited tests, writes
results once, and prints Benjamini-Hochberg status over every test that has a p-value.

    python -m research.program.ledger stamp     # lock newly written rows
    python -m research.program.ledger           # show BH status
"""

import hashlib
import sys
from pathlib import Path

PATH = Path(__file__).with_name("LEDGER.md")
COLS = ["id", "hypothesis", "reasoning", "source", "data", "rule", "pass criteria", "registered", "lock", "p",
        "criteria met", "result", "verdict"]  # fmt: skip
Q = 0.10


def read():
    """Return (lines, {id: (line number, row dict)})."""
    lines, rows = PATH.read_text(encoding="utf-8").splitlines(), {}
    for i, ln in enumerate(lines):
        if ln.startswith(("| T", "| H")):
            cells = [c.strip() for c in ln.strip()[1:-1].split("|")]
            if len(cells) != len(COLS):
                raise ValueError(f"ledger line {i + 1} has {len(cells)} cells, expected {len(COLS)}")
            row = dict(zip(COLS, cells, strict=True))
            if row["id"] in rows:
                raise ValueError(f"duplicate id {row['id']}")
            rows[row["id"]] = (i, row)
    return lines, rows


def _write(lines, rows):
    for i, r in rows.values():
        lines[i] = "| " + " | ".join(r[c] for c in COLS) + " |"
    PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _hash(r):
    return hashlib.sha256("|".join(r[c] for c in COLS[:8]).encode()).hexdigest()[:8]


def stamp():
    lines, rows = read()
    for _, r in rows.values():
        if not r["lock"]:
            r["lock"] = _hash(r)
            print("locked", r["id"])
    _write(lines, rows)


def require(ids):
    """Call before computing anything: every id must be registered, unedited since locking, and not yet run."""
    _, rows = read()
    for t in ids:
        if t not in rows:
            raise RuntimeError(f"{t} is not registered")
        r = rows[t][1]
        if r["lock"] != _hash(r):
            raise RuntimeError(f"{t} is not locked, or was edited after registration")
        if r["result"]:
            raise RuntimeError(f"{t} already has a result; a changed idea needs a new id")


def bh(ps: dict) -> dict:
    """{id: survives} at false discovery rate Q."""
    order = sorted(ps, key=ps.get)
    k = max((i + 1 for i, t in enumerate(order) if ps[t] <= Q * (i + 1) / len(order)), default=0)
    return {t: i < k for i, t in enumerate(order)}


def record(results: dict):
    """results: {id: (p, criteria_met, text)}. Writes them, refreshes every verdict, prints BH."""
    require(results)
    lines, rows = read()
    for t, (p, ok, text) in results.items():
        rows[t][1].update({"p": f"{p:.4g}", "criteria met": "yes" if ok else "no", "result": text.replace("|", "/")})
    _refresh(rows)
    _write(lines, rows)
    status()


def survivors(ps: dict) -> dict:
    """A test must survive BH over the whole ledger and again within its own family (TV = volatility forecasts, the rest
    trade), so easy forecast wins cannot loosen the bar for trades."""
    out = bh(ps)
    for forecast in (True, False):
        for t, s in bh({t: p for t, p in ps.items() if t.startswith("TV") == forecast}).items():
            out[t] = out[t] and s
    return out


def _refresh(rows):
    """H rows are one-shot holdout checks of a frozen rule: judged on their own bar, kept out of the BH count."""
    keep = survivors({t: float(r["p"]) for t, (_, r) in rows.items() if r["p"] and not t.startswith("H")})
    for t, s in keep.items():
        r = rows[t][1]
        r["verdict"] = "PASS" if s and r["criteria met"] == "yes" else "FAIL"
    for t, (_, r) in rows.items():
        if t.startswith("H") and r["p"]:
            r["verdict"] = "PASS" if r["criteria met"] == "yes" else "FAIL"
    return keep


def status():
    _, rows = read()
    keep = _refresh(rows)
    print(f"\nBH at {Q:.0%} over {len(keep)} tests: {sum(keep.values())} survive")
    for t in sorted(keep, key=lambda t: float(rows[t][1]["p"])):
        r = rows[t][1]
        print(f"  {t:10s} p={r['p']:>9s}  BH {'yes' if keep[t] else 'no':3s}  "
              f"own criteria {r['criteria met']:3s}  {r['verdict']}")  # fmt: skip


if __name__ == "__main__":
    stamp() if sys.argv[1:] == ["stamp"] else status()
