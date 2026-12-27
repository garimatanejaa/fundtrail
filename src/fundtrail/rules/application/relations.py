from datetime import date
from pathlib import Path

import yaml

from fundtrail.rules.domain.validity import Relation, covers, validity

KINDS = ("replaces", "starts")


def load_relations(path: Path) -> tuple[list[Relation], set[str]]:
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    relations = []
    for entry in data.get("relations") or []:
        clauses = entry.get("clauses") or []
        on = entry.get("date")  # "on" would be read by YAML as true
        checked = entry.get("checked", False)
        if entry.get("kind") not in KINDS:
            raise ValueError(f"{entry}: kind must be one of {KINDS}")
        if entry["kind"] == "starts" and on is None:
            raise ValueError(f"{entry}: 'starts' needs a date")
        if not all(isinstance(c, str) for c in clauses):
            raise ValueError(f"{entry}: clause numbers must be quoted, such as '1.10'")
        if not isinstance(checked, bool):
            raise ValueError(f"{entry}: checked must be true or false")
        relations.append(Relation(
            entry["source"], entry["kind"], entry["target"], tuple(clauses),
            None if on is None else date.fromisoformat(str(on)),
            entry.get("evidence", ""), checked,
        ))
    return relations, set(data.get("reviewed") or [])


def apply_relations(store, relations: list[Relation], reviewed: set[str]) -> int:
    """Recompute every clause's dates. Returns how many differ from the issue date."""
    keys = store.clause_keys()
    issued = {number: day for number, _, day in keys}
    _check(relations, reviewed, keys, issued)

    rows, changed = [], 0
    for number, clause_no, day in keys:
        v = validity(number, clause_no, issued, relations)
        changed += v.effective_from != day or v.effective_to is not None
        rows.append((number, clause_no, v.effective_from, v.effective_to, number in reviewed))
    store.set_validity(rows)
    return changed


def _check(relations, reviewed, keys, issued) -> None:
    for number in reviewed - issued.keys():
        raise ValueError(f"reviewed circular {number} is not in the database")
    for r in relations:
        for number in (r.source, r.target):
            if number not in issued:
                raise ValueError(f"relation names {number}, which is not in the database")
        for clause in r.clauses:
            if not any(n == r.target and covers((clause,), k) for n, k, _ in keys):
                raise ValueError(f"{r.target} has no clause {clause}")


def replaced_by(relations, circular_number: str) -> list[str]:
    """Circulars this one replaced, counting only relations a person checked."""
    return [r.target for r in relations
            if r.checked and r.kind == "replaces" and r.source == circular_number]
