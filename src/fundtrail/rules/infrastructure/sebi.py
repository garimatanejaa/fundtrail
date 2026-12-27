import html as html_text
import re
import time
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from fundtrail.rules.application.ingest import read_manifest, write_manifest
from fundtrail.rules.domain.clause import Circular

HOST = "https://www.sebi.gov.in/"
TITLE = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S)
ISSUED = re.compile(r"class=['\"]date_value['\"]>\s*<h5>\s*([A-Z][a-z]{2} \d{1,2}, \d{4})")
NUMBER = re.compile(r"Circular No\.:\s*</span>\s*<span>\s*([^<]+?)\s*</span>")
# Older pages link the PDF without the host.
PDF = re.compile(r"(?:https://www\.sebi\.gov\.in|(?<=['\"=]))(/sebi_data/attachdocs/[^'\"\s<>]+?\.pdf)", re.I)


@dataclass(frozen=True)
class CircularPage:
    circular_number: str
    title: str
    issued_on: date
    url: str
    pdf_url: str


def parse_circular_page(html: str, url: str) -> CircularPage:
    title, issued, number, pdf = (p.search(html) for p in (TITLE, ISSUED, NUMBER, PDF))
    if not (title and issued and number and pdf):
        raise ValueError(f"{url}: not a circular page with a PDF")
    return CircularPage(
        circular_number=html_text.unescape(number.group(1)),
        title=" ".join(html_text.unescape(title.group(1)).split()),
        issued_on=datetime.strptime(issued.group(1), "%b %d, %Y").date(),
        url=url,
        pdf_url=HOST + pdf.group(1).lstrip("/"),
    )


def http_get(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "fundtrail-research"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def fetch(urls: list[str], manifest: Path, pdf_dir: Path, get=http_get, delay: float = 2.0) -> int:
    entries = read_manifest(manifest)
    known = {c.url for c, name in entries if (pdf_dir / name).exists()}
    downloaded = 0

    def polite_get(url: str) -> bytes:
        time.sleep(delay)
        return get(url)

    for url in urls:
        if not url.startswith(HOST):
            raise ValueError(f"{url}: only {HOST} pages are fetched")
        if url in known:
            continue
        page = parse_circular_page(polite_get(url).decode("utf-8", "replace"), url)
        if any(c.number == page.circular_number and c.url != url for c, _ in entries):
            raise ValueError(f"{page.circular_number} is already in {manifest}; remove that line to replace it")
        content = polite_get(page.pdf_url)
        if not content.startswith(b"%PDF"):
            raise ValueError(f"{page.pdf_url}: download is not a PDF")
        name = re.sub(r"[^A-Za-z0-9]", "_", page.circular_number) + ".pdf"
        pdf_dir.mkdir(parents=True, exist_ok=True)
        (pdf_dir / name).write_bytes(content)
        circular = Circular(page.circular_number, page.title, page.issued_on, url)
        entries = [e for e in entries if e[0].number != circular.number] + [(circular, name)]
        write_manifest(manifest, entries)  # after each file, so a later failure keeps progress
        known.add(url)
        downloaded += 1
    return downloaded
