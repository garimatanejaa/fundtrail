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
# The sentence is about the whole circular containing it.
ABOUT_ITSELF = re.compile(
    r"^(?:\d[\d.]*\s*)?(?:This (?:Master )?Circular|The provisions of this (?:Master )?Circular)"
    r"\s+(?:shall\s+)?(?:come into|be applicable|be effective|is effective|is applicable)", re.I
)
PARTIAL = re.compile(r"except|extend|defer|however|unless", re.I)
# Rejected by `relations apply` until a person writes the real clause numbers.
FILL_IN = ("FILL IN",)


def _dated_sentences(text: str):
    for match in EFFECTIVE.finditer(" ".join(text.split())):
        words = re.sub(r"(?<=\d)(st|nd|rd|th)\b|,", " ", match.group(1)).split()
        for layout in ("%B %d %Y", "%d %B %Y"):
            try:
                yield datetime.strptime(" ".join(words), layout).date(), match.group(0).strip()
                break
            except ValueError:
                pass


def _is_about_itself(sentence: str) -> bool:
    return bool(ABOUT_ITSELF.match(sentence)) and not PARTIAL.search(sentence)


def effective_date(text: str) -> tuple[date, str] | None:
    """The date a circular says it starts; a sentence about itself is preferred."""
    found = list(_dated_sentences(text))
    own = [f for f in found if _is_about_itself(f[1])]
    return (own or found or [None])[0]


def _masters(circulars) -> list[Circular]:
    return sorted((c for c in circulars if c.title.strip().lower().startswith(MASTER_TITLE)),
                  key=lambda c: c.issued_on)


def propose(circulars: list[tuple[Circular, str]], lineage: list[tuple[str, str, str]]) -> list[Relation]:
    held = {c.number: c for c, _ in circulars}
    found: dict[tuple[str, str, str], Relation] = {}

    def add(source, kind, target, evidence, on=None, clauses=()):
        found.setdefault((source, kind, target),
                         Relation(source, kind, target, clauses, on, evidence, False))

    masters = _masters(held.values())
    for older, newer in zip(masters, masters[1:]):
        add(newer.number, "replaces", older.number, "master circular chain")

    for source, relation, target in lineage:
        if source not in held or target not in held or held[source].issued_on <= held[target].issued_on:
            continue
        if relation == "amends":
            add(source, "replaces", target, "CHECK: dataset lineage says amends; name the clauses",
                clauses=FILL_IN)
        else:
            add(source, "replaces", target, "dataset lineage: supersedes")

    master_numbers = {c.number for c in masters}
    for circular, text in circulars:
        read = effective_date(text)
        if not read or not circular.issued_on < read[0] <= circular.issued_on + MAX_DELAY:
            continue
        sentence = read[1][:300]
        own = _is_about_itself(read[1])
        # Master circulars quote hundreds of dates belonging to the rules inside them.
        if circular.number in master_numbers and not (own and "master circular" in sentence.lower()):
            continue
        add(circular.number, "starts", circular.number,
            sentence if own else f"CHECK: may cover part of this or another circular: {sentence}",
            read[0], () if own else FILL_IN)
    return list(found.values())


def unreplaced(circulars: list[Circular], relations: list[Relation]) -> list[Circular]:
    """Circulars older than the latest master circular that nothing ends."""
    masters = _masters(circulars)
    if not masters:
        return []
    ended = {r.target for r in relations if r.kind == "replaces"}
    return sorted((c for c in circulars
                   if c.issued_on < masters[-1].issued_on and c.number not in ended),
                  key=lambda c: c.issued_on)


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
