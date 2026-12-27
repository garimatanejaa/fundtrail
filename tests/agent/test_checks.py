from fundtrail.agent.checks import unsupported
from fundtrail.rules.infrastructure.postgres import SearchHit

HITS = [SearchHit("SEBI/IMD/MC No.3/1/2012", "7.1", "not more than 25 % of the corpus", 1.0),
        SearchHit("C-2", "4", "a charge of 0.05 per cent", 1.0)]


def test_supported_answer_has_no_warnings():
    answer = ("Cap is 25% [SEBI/IMD/MC No.3/1/2012 | clause 7.1]. "
              "Charge is 0.05% [C-2 | clause 4].")
    assert unsupported(answer, HITS) == []


def test_flags_a_citation_that_was_not_retrieved():
    warnings = unsupported("Yes [C-2 | clause 9].", HITS)
    assert warnings == ["cites C-2 clause 9, which was not retrieved"]


def test_flags_a_percentage_no_clause_contains():
    warnings = unsupported("Cap is 5% [C-2 | clause 4].", HITS)
    assert warnings == ["states 5%, which no retrieved clause contains"]


def test_flags_an_answer_with_rules_but_no_citation():
    assert unsupported("The cap is 25%.", HITS) == ["has no citation"]
