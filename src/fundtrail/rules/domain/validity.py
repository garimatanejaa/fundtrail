"""Which days each clause is in force."""
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Relation:
    source: str
    kind: str  # "replaces": source ends the target. "starts": target begins on `on`.
    target: str
    clauses: tuple[str, ...] = ()  # empty means the whole circular
    on: date | None = None
    evidence: str = ""
    checked: bool = False


@dataclass(frozen=True)
class Validity:
    effective_from: date
    effective_to: date | None  # first day no longer in force


def covers(clauses: tuple[str, ...], clause_no: str) -> bool:
    if not clauses:
        return True
    key = clause_no.split("~")[0]
    return any(key == c or key.startswith(c + ".") for c in clauses)


def validity(circular_number: str, clause_no: str, issued: dict[str, date],
             relations: list[Relation]) -> Validity:
    checked = [r for r in relations if r.checked]

    def start(number: str, clause: str | None) -> date:
        starts = [r for r in checked
                  if r.kind == "starts" and r.target == number and r.on
                  and (not r.clauses or (clause is not None and covers(r.clauses, clause)))]
        # A clause-level date is more specific than a circular-level one.
        starts.sort(key=lambda r: bool(r.clauses))
        return starts[-1].on if starts else issued[number]

    ends = [r.on or start(r.source, None) for r in checked
            if r.kind == "replaces" and r.target == circular_number
            and covers(r.clauses, clause_no)]
    return Validity(start(circular_number, clause_no), min(ends, default=None))
