"""Candidate relations for a person to check. Nothing here takes effect on its own."""
import re
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

from fundtrail.rules.domain.clause import Circular
from fundtrail.rules.domain.validity import Relation

MASTER_TITLE = "master circular for mutual funds"
MONTH_FIRST = r"[A-Z][a-z]+ \d{1,2}, ?\d{4}"
DAY_FIRST = r"\d{1,2}(?:st|nd|rd|th)? [A-Z][a-z]+,? \d{4}"
EFFECTIVE = re.compile(
    r"[^.]*(?:come into (?:force|effect)|applicable|effective)\s+(?:with effect\s+)?(?:from|on)\s+"
    rf"({MONTH_FIRST}|{DAY_FIRST})"
)
MAX_DELAY = timedelta(days=730)


def effective_date(text: str) -> tuple[date, str] | None:
    match = EFFECTIVE.search(" ".join(text.split()))
    if not match:
        return None
    words = re.sub(r"(?<=\d)(st|nd|rd|th)\b|,", " ", match.group(1)).split()
    for layout in ("%B %d %Y", "%d %B %Y"):
        try:
            return datetime.strptime(" ".join(words), layout).date(), match.group(0).strip()
        except ValueError:
            pass
    return None


def propose(circulars: list[tuple[Circular, str]], lineage: list[tuple[str, str, str]]) -> list[Relation]:
    held = {c.number: c for c, _ in circulars}
    found: dict[tuple[str, str, str], Relation] = {}

    def add(source, kind, target, evidence, on=None):
        found.setdefault((source, kind, target),
                         Relation(source, kind, target, (), on, evidence, False))

    masters = sorted((c for c in held.values() if c.title.strip().lower().startswith(MASTER_TITLE)),
                     key=lambda c: c.issued_on)
    for older, newer in zip(masters, masters[1:]):
        add(newer.number, "replaces", older.number, "master circular chain")

    for source, relation, target in lineage:
        if source not in held or target not in held or held[source].issued_on <= held[target].issued_on:
            continue
        note = "dataset lineage: supersedes"
        if relation == "amends":
            note = "dataset lineage: amends; fill in clauses before checking"
        add(source, "replaces", target, note)

    masters_numbers = {c.number for c in masters}
    for circular, text in circulars:
        # Master circulars quote hundreds of dates belonging to the rules inside them.
        if circular.number in masters_numbers:
            continue
        read = effective_date(text)
        if read and circular.issued_on < read[0] <= circular.issued_on + MAX_DELAY:
            add(circular.number, "starts", circular.number, read[1][:300], read[0])
    return list(found.values())


def write_proposals(relations: list[Relation], path: Path) -> None:
    entries = []
    for r in relations:
        entry = {"source": r.source, "kind": r.kind, "target": r.target, "clauses": list(r.clauses)}
        if r.on:
            entry["date"] = r.on
        entries.append({**entry, "evidence": r.evidence, "checked": r.checked})
    path.write_text(
        yaml.safe_dump({"reviewed": [], "relations": entries}, sort_keys=False, allow_unicode=True,
                       width=110),
        encoding="utf-8",
    )
