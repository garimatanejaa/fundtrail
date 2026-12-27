from datetime import date

import pytest

from fundtrail.rules.application.ingest import read_manifest, write_manifest
from fundtrail.rules.domain.clause import Circular
from fundtrail.rules.infrastructure.sebi import fetch, parse_circular_page

HTML = """<h1>Common Advertisement Code
 </h1><div class='date_value'><h5>Dec 18, 2026</h5></div>
<div class='id_area'><span>Circular No.:  </span>
<span>HO/38/14/(8)2026/I/28230/2026</span></div>
<iframe src='../x?file=https://www.sebi.gov.in/sebi_data/attachdocs/dec-2026/1.pdf' width='100%'>"""
URL = "https://www.sebi.gov.in/a.html"


def test_parses_page():
    page = parse_circular_page(HTML, URL)
    assert page.title == "Common Advertisement Code"
    assert page.issued_on == date(2026, 12, 18)
    assert page.circular_number == "HO/38/14/(8)2026/I/28230/2026"
    assert page.pdf_url == "https://www.sebi.gov.in/sebi_data/attachdocs/dec-2026/1.pdf"


def test_missing_pdf_is_an_error():
    with pytest.raises(ValueError, match="a.html"):
        parse_circular_page("<h1>T</h1>", URL)


def test_second_run_downloads_nothing(tmp_path):
    get = lambda u: b"%PDF-1.5" if u.endswith(".pdf") else HTML.encode()
    args = ([URL], tmp_path / "m.csv", tmp_path)
    assert fetch(*args, get=get, delay=0) == 1
    assert fetch(*args, get=get, delay=0) == 0


def test_non_pdf_download_is_an_error(tmp_path):
    get = lambda u: b"<html>blocked" if u.endswith(".pdf") else HTML.encode()
    with pytest.raises(ValueError, match="1.pdf"):
        fetch([URL], tmp_path / "m.csv", tmp_path, get=get, delay=0)


def test_other_hosts_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="example.test"):
        fetch(["https://example.test/a.html"], tmp_path / "m.csv", tmp_path, delay=0)


def test_number_already_in_manifest_is_not_overwritten(tmp_path):
    manifest = tmp_path / "m.csv"
    write_manifest(manifest, [(Circular("HO/38/14/(8)2026/I/28230/2026", "mine", date(2026, 1, 1), ""), "x.pdf")])
    get = lambda u: b"%PDF-1.5" if u.endswith(".pdf") else HTML.encode()
    with pytest.raises(ValueError, match="already"):
        fetch([URL], manifest, tmp_path, get=get, delay=0)
    assert read_manifest(manifest)[0][0].title == "mine"


def test_listed_url_with_missing_pdf_is_downloaded_again(tmp_path):
    get = lambda u: b"%PDF-1.5" if u.endswith(".pdf") else HTML.encode()
    args = ([URL], tmp_path / "m.csv", tmp_path / "pdfs")
    fetch(*args, get=get, delay=0)
    for pdf in (tmp_path / "pdfs").iterdir():
        pdf.unlink()
    assert fetch(*args, get=get, delay=0) == 1


def test_relative_pdf_link_is_made_absolute():
    page = parse_circular_page(HTML.replace("https://www.sebi.gov.in/sebi_data", "/sebi_data"), URL)
    assert page.pdf_url == "https://www.sebi.gov.in/sebi_data/attachdocs/dec-2026/1.pdf"


def test_pdf_link_on_another_host_is_ignored():
    with pytest.raises(ValueError):
        parse_circular_page(HTML.replace("www.sebi.gov.in/sebi_data", "example.test/sebi_data"), URL)
