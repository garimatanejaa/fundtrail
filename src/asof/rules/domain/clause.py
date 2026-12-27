import re
from collections import Counter
from dataclasses import dataclass
from datetime import date

CLAUSE_START = re.compile(
    r"""^\s{0,8}(?:
        (\d{1,2})\.\s+(?=[A-Z("\u201c])                 # 5. Title
      | (\d{1,2}(?:\.\d{1,3})+)(?:
            \.?\s+(?:\d{1,3}\s?)?(?=[A-Z("\u201c])        # 5.1 Title, with or without a footnote number
          | \.?(?=[A-Z][a-z])                             # 5.1Title
          | \.\s+(?=[a-z])                                 # 5.1. title
        )
    )""",
    re.VERBOSE,
)
# Contents-page entries: dot leaders and a page number.
CONTENTS_LINE = re.compile(r"(?:\.{4,}|\u2026{2,})\s*\d{1,4}\s*$")
PAGE_NOISE = re.compile(r"^\s*(?:\d+|Page\s+\d+\s+of\s+\d+)\s*$", re.IGNORECASE)
MAX_CHARS = 6000


@dataclass(frozen=True)
class Circular:
    number: str
    title: str
    issued_on: date
    url: str


@dataclass(frozen=True)
class Clause:
    clause_no: str
    heading_trail: tuple[str, ...]
    text: str


def split_clauses(text: str) -> list[Clause]:
    blocks: list[tuple[str, str, list[str]]] = []  # number, heading, lines
    for line in text.splitlines():
        if PAGE_NOISE.match(line) or CONTENTS_LINE.search(line):
            continue
        start = CLAUSE_START.match(line)
        if start:
            number = start.group(1) or start.group(2)
            blocks.append((number, line[start.end():].strip(), [line]))
        elif blocks:
            blocks[-1][2].append(line)

    headings: dict[str, str] = {}
    seen: Counter[str] = Counter()
    clauses = []
    for number, heading, lines in blocks:
        levels = number.split(".")
        ancestors = (".".join(levels[:i]) for i in range(1, len(levels)))
        trail = tuple(headings[a] for a in ancestors if a in headings)
        headings[number] = heading
        seen[number] += 1
        key = number if seen[number] == 1 else f"{number}#{seen[number]}"
        for part, piece in enumerate(_cut("\n".join(lines).strip()), start=1):
            clauses.append(Clause(key if part == 1 else f"{key}~{part}", trail, piece))
    return clauses


def _cut(text: str) -> list[str]:
    parts = []
    while len(text) > MAX_CHARS:
        at = max(text.rfind(" ", 0, MAX_CHARS), text.rfind("\n", 0, MAX_CHARS))
        at = at if at > 0 else MAX_CHARS
        parts.append(text[:at].rstrip())
        text = text[at:].lstrip()
    return [*parts, text]
