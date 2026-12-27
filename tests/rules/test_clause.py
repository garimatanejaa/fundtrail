from asof.rules.domain.clause import split_clauses

TEXT = """CHAPTER 1
1. Expense Ratio
1.1. The limit applies.
10.5 lakh crore is the size.
2023. The year of issue.
12
Page 3 of 90
1.2 Disclosure shall be daily.
"""


def test_splits_numbered_clauses_and_ignores_noise():
    clauses = split_clauses(TEXT)
    assert [c.clause_no for c in clauses] == ["1", "1.1", "1.2"]
    assert "10.5 lakh crore" in clauses[1].text
    assert "2023. The year" in clauses[1].text
    assert "Page 3" not in clauses[1].text
    assert clauses[1].heading_trail == ("Expense Ratio",)


def test_repeated_numbers_get_distinct_keys():
    clauses = split_clauses("1. Main\n1. Annexure\n")
    assert [c.clause_no for c in clauses] == ["1", "1#2"]


def test_no_numbered_clauses_gives_empty_list():
    assert split_clauses("Dear Sir,\nRegards") == []


def test_long_clause_is_cut_into_parts():
    clauses = split_clauses("1. Long\n" + "word " * 2000)
    assert [c.clause_no for c in clauses] == ["1", "1~2"]
    assert all(len(c.text) <= 6000 for c in clauses)
