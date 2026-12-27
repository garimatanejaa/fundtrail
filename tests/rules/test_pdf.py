import pytest
from pypdf import PdfWriter

from fundtrail.rules.infrastructure.pdf import NoTextError, extract_text


def test_pdf_without_text_is_rejected(tmp_path):
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    path = tmp_path / "scanned.pdf"
    writer.write(path)
    with pytest.raises(NoTextError, match="scanned.pdf"):
        extract_text(path)
