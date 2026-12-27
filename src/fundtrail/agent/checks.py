"""Checks an answer against what was actually retrieved. No model involved."""
import re

CITATION = re.compile(r"\[([^\[\]|]+?)\s*\|\s*clause\s+([^\]]+?)\s*\]")
PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|per\s?cent)", re.I)


def unsupported(answer: str, hits: list) -> list[str]:
    """What the answer claims that the retrieved clauses do not back up."""
    if not hits:
        return []
    retrieved = {(h.circular_number, h.clause_no) for h in hits}
    cited = CITATION.findall(answer)
    if not cited:
        return ["has no citation"]
    warnings = [f"cites {number} clause {clause}, which was not retrieved"
                for number, clause in dict.fromkeys(cited) if (number, clause) not in retrieved]
    known = {float(p) for h in hits for p in PERCENT.findall(h.text)}
    warnings += [f"states {p}%, which no retrieved clause contains"
                 for p in dict.fromkeys(PERCENT.findall(answer)) if float(p) not in known]
    return warnings
