import io
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from docx import Document as DocxDocument
from openpyxl import Workbook
from pptx import Presentation
from pptx.util import Inches

from app.services.file_loader import (
    MAX_PDF_PAGES,
    MAX_UPLOAD_BYTES,
    UNSUPPORTED_FILE_MESSAGE,
    _strip_repeated_headers_footers,
    extract_upload_text,
    sanitize_upload_filename,
    upload_source_url,
)


def _build_minimal_pdf(text: str) -> bytes:
    """Create a minimal valid single-page PDF containing the given ASCII text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT\n/F1 12 Tf\n72 720 Td\n({escaped}) Tj\nET\n".encode("ascii")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R "
            b"/MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> "
            b"/Contents 5 0 R >>\nendobj\n"
        ),
        (
            b"4 0 obj\n<< /Type /Font /Subtype /Type1 "
            b"/BaseFont /Helvetica >>\nendobj\n"
        ),
        (
            f"5 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"endstream\nendobj\n"
        ),
    ]

    buffer = io.BytesIO()
    buffer.write(b"%PDF-1.4\n")
    offsets = [0]

    for obj in objects:
        offsets.append(buffer.tell())
        buffer.write(obj)

    xref_pos = buffer.tell()
    buffer.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    buffer.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        buffer.write(f"{offset:010d} 00000 n \n".encode("ascii"))

    buffer.write(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return buffer.getvalue()


def test_sanitize_upload_filename_strips_paths_and_accepts_supported_types():
    assert sanitize_upload_filename("../../docs/guide.pdf") == "guide.pdf"
    assert sanitize_upload_filename(r"C:\temp\notes (v1).TXT") == "notes (v1).TXT"
    assert sanitize_upload_filename("docs/README.md") == "README.md"
    assert sanitize_upload_filename("specs/policy.docx") == "policy.docx"
    assert sanitize_upload_filename("data/metrics.csv") == "metrics.csv"
    assert sanitize_upload_filename("finance/q4.xlsx") == "q4.xlsx"
    assert sanitize_upload_filename("decks/review.pptx") == "review.pptx"
    assert upload_source_url("guide.pdf") == "file://guide.pdf"


@pytest.mark.parametrize(
    "filename,message",
    [
        (None, "file name is required"),
        ("   ", "file name is required"),
        ("...", "Invalid file name"),
        ("archive.zip", UNSUPPORTED_FILE_MESSAGE),
        ("payload.exe", UNSUPPORTED_FILE_MESSAGE),
        ("a" * 201 + ".txt", "File name is too long"),
    ],
)
def test_sanitize_upload_filename_rejects_invalid_names(filename, message):
    with pytest.raises(ValueError, match=message):
        sanitize_upload_filename(filename)


def test_extract_upload_text_from_utf8_txt():
    raw = "\ufeffFirst line\r\nSecond line\rThird line  ".encode("utf-8")
    extracted = extract_upload_text("notes.txt", raw)
    assert extracted == "First line\nSecond line\nThird line"


@pytest.mark.parametrize(
    "data,message",
    [
        (b"", "uploaded file is empty"),
        (b"x" * (MAX_UPLOAD_BYTES + 1), "50 MB size limit"),
        (b"hello\x00world", "plain UTF-8 text"),
        (b"\xff\xfe\x00\x00", "plain UTF-8 text"),
        (b"   \r\n  ", "No readable text"),
    ],
)
def test_extract_upload_text_rejects_invalid_txt(data, message):
    with pytest.raises(ValueError, match=message):
        extract_upload_text("notes.txt", data)


def test_extract_upload_text_from_valid_pdf():
    pdf_bytes = _build_minimal_pdf("FastAPI dependency injection guide")
    extracted = extract_upload_text("guide.pdf", pdf_bytes)
    assert "FastAPI dependency injection guide" in extracted


def test_extract_upload_text_rejects_non_pdf_bytes():
    with pytest.raises(ValueError, match="not a valid PDF"):
        extract_upload_text("fake.pdf", b"not a real pdf file")


def test_extract_upload_text_rejects_encrypted_pdf():
    fake_reader = SimpleNamespace(
        is_encrypted=True,
        decrypt=lambda password: 0,
        pages=[],
    )
    with patch("app.services.file_loader.PdfReader", return_value=fake_reader):
        with pytest.raises(ValueError, match="Encrypted PDFs are not supported"):
            extract_upload_text("secret.pdf", b"%PDF-1.4\n...")


def test_extract_upload_text_rejects_pdf_over_page_limit():
    fake_reader = SimpleNamespace(
        is_encrypted=False,
        pages=[SimpleNamespace(extract_text=lambda: "text")] * (MAX_PDF_PAGES + 1),
    )
    with patch("app.services.file_loader.PdfReader", return_value=fake_reader):
        with pytest.raises(ValueError, match=f"{MAX_PDF_PAGES} page limit"):
            extract_upload_text("huge.pdf", b"%PDF-1.4\n...")


def test_extract_upload_text_rejects_scanned_empty_pdf():
    fake_reader = SimpleNamespace(
        is_encrypted=False,
        pages=[SimpleNamespace(extract_text=lambda: "")],
    )
    with patch("app.services.file_loader.PdfReader", return_value=fake_reader):
        with pytest.raises(ValueError, match="Scanned documents are not supported"):
            extract_upload_text("scan.pdf", b"%PDF-1.4\n...")


def test_strip_repeated_headers_footers_removes_running_page_headers():
    pages = [
        "Course Notes • LangGraph Page 1\nTitle Page\nFooter v1",
        "Course Notes • LangGraph Page 2\n1. Overview\nFooter v1",
        "Course Notes • LangGraph Page 3\n2. Short-Term Memory\nFooter v1",
    ]
    cleaned = _strip_repeated_headers_footers(pages)
    assert cleaned == [
        "Title Page",
        "1. Overview",
        "2. Short-Term Memory",
    ]


def test_extract_upload_text_from_markdown():
    raw = "# Architecture\r\n\r\n## Services\r\n- API\r\n- Worker\r\n".encode("utf-8")
    extracted = extract_upload_text("README.md", raw)
    assert extracted == "# Architecture\n\n## Services\n- API\n- Worker"


def test_extract_upload_text_from_docx_preserves_headings_paragraphs_and_tables():
    doc = DocxDocument()
    doc.add_heading("Deployment Policy", level=1)
    doc.add_paragraph("All releases require peer review.")
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = "Environment"
    table.rows[0].cells[1].text = "Owner"
    table.rows[1].cells[0].text = "Production"
    table.rows[1].cells[1].text = "Platform Team"

    buffer = io.BytesIO()
    doc.save(buffer)

    extracted = extract_upload_text("policy.docx", buffer.getvalue())
    assert extracted == (
        "# Deployment Policy\n\n"
        "All releases require peer review.\n\n"
        "Environment | Owner\n"
        "Production | Platform Team"
    )


def test_extract_upload_text_rejects_invalid_docx_bytes():
    with pytest.raises(ValueError, match="not a valid DOCX document"):
        extract_upload_text("broken.docx", b"not a zip docx")


def test_extract_upload_text_from_csv_formats_rows_with_headers():
    csv_bytes = (
        "Segment,Net Revenue,ROE\n"
        "CCB,$76029M,32%\n"
        "AWM,$24073M,40%\n"
    ).encode("utf-8")

    extracted = extract_upload_text("segments.csv", csv_bytes)
    assert extracted == (
        "Row 1: Segment: CCB | Net Revenue: $76029M | ROE: 32%\n\n"
        "Row 2: Segment: AWM | Net Revenue: $24073M | ROE: 40%"
    )


def test_extract_upload_text_from_xlsx_formats_sheets_and_rows():
    wb = Workbook()
    ws = wb.active
    ws.title = "Outlook"
    ws.append(["Metric", "Target"])
    ws.append(["NII", "$103B"])
    ws2 = wb.create_sheet("Notes")
    ws2.append(["Topic", "Status"])
    ws2.append(["Migration", "Complete"])

    buffer = io.BytesIO()
    wb.save(buffer)

    extracted = extract_upload_text("financials.xlsx", buffer.getvalue())
    assert extracted == (
        "Sheet: Outlook | Row 1: Metric: NII | Target: $103B\n\n"
        "Sheet: Notes | Row 1: Topic: Migration | Status: Complete"
    )


def test_extract_upload_text_rejects_invalid_xlsx_bytes():
    with pytest.raises(ValueError, match="not a valid XLSX spreadsheet"):
        extract_upload_text("broken.xlsx", b"not an xlsx workbook")


def test_extract_upload_text_from_pptx_extracts_title_body_table_and_notes():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Q4 Roadmap"
    slide.placeholders[1].text = "Launch Docs Copilot v2"

    table_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(3), Inches(4), Inches(1.5))
    table_shape.table.cell(0, 0).text = "Milestone"
    table_shape.table.cell(0, 1).text = "ETA"
    table_shape.table.cell(1, 0).text = "DOCX Support"
    table_shape.table.cell(1, 1).text = "Dec"

    slide.notes_slide.notes_text_frame.text = "Highlight enterprise file support."

    buffer = io.BytesIO()
    prs.save(buffer)

    extracted = extract_upload_text("roadmap.pptx", buffer.getvalue())
    assert extracted == (
        "Slide 1: Q4 Roadmap\n"
        "Launch Docs Copilot v2\n"
        "Milestone | ETA\n"
        "DOCX Support | Dec\n"
        "Speaker Notes: Highlight enterprise file support."
    )


def test_extract_upload_text_rejects_invalid_pptx_bytes():
    with pytest.raises(ValueError, match="not a valid PPTX presentation"):
        extract_upload_text("broken.pptx", b"not a pptx deck")
