import csv
import io
import re
from collections.abc import Iterable, Sequence
from pathlib import Path

from docx import Document as DocxDocument
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph as DocxParagraph
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader
from pypdf.errors import PdfReadError


MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_PDF_PAGES = 500
MAX_EXTRACTED_CHARACTERS = 5_000_000

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".docx", ".csv", ".xlsx", ".pptx"}
UNSUPPORTED_FILE_MESSAGE = (
    "Only PDF, TXT, MD, DOCX, CSV, XLSX, and PPTX files are supported."
)


def sanitize_upload_filename(filename: str | None) -> str:
    """Return a safe basename limited to supported document upload extensions."""

    if not filename or not filename.strip():
        raise ValueError("A file name is required.")

    name = Path(filename.replace("\\", "/")).name.strip()
    name = re.sub(r"[^A-Za-z0-9._() -]", "", name)
    name = re.sub(r"\s+", " ", name).strip(" .")

    if not name:
        raise ValueError("Invalid file name.")

    suffix = Path(name).suffix.lower()

    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(UNSUPPORTED_FILE_MESSAGE)

    if len(name) > 200:
        raise ValueError("File name is too long.")

    return name


def upload_source_url(filename: str) -> str:
    """Stable per-organization identity for an uploaded file name."""

    return f"file://{filename}"


def finalize_extracted_text(
    text: str,
    *,
    empty_message: str = "No readable text could be extracted from the file.",
) -> str:
    """Normalize line endings and enforce non-empty and character-limit bounds."""

    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    if not cleaned:
        raise ValueError(empty_message)

    if len(cleaned) > MAX_EXTRACTED_CHARACTERS:
        raise ValueError("The extracted text exceeds the size limit.")

    return cleaned


def extract_upload_text(filename: str, data: bytes) -> str:
    """Extract readable text from an uploaded PDF, TXT, MD, DOCX, CSV, XLSX, or PPTX file."""

    if not data:
        raise ValueError("The uploaded file is empty.")

    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("File exceeds the 50 MB size limit.")

    suffix = Path(filename).suffix.lower()

    extractors = {
        ".pdf": _extract_pdf_text,
        ".txt": lambda raw: _decode_utf8_text(raw, "TXT"),
        ".md": lambda raw: _decode_utf8_text(raw, "Markdown"),
        ".docx": _extract_docx_text,
        ".csv": _extract_csv_text,
        ".xlsx": _extract_xlsx_text,
        ".pptx": _extract_pptx_text,
    }

    extractor = extractors.get(suffix)
    if extractor is None:
        raise ValueError(UNSUPPORTED_FILE_MESSAGE)

    return extractor(data)


def _decode_utf8_bytes(data: bytes, file_label: str) -> str:
    if b"\x00" in data:
        raise ValueError(f"{file_label} files must be plain UTF-8 text.")

    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{file_label} files must be plain UTF-8 text.") from exc


def _decode_utf8_text(data: bytes, file_label: str) -> str:
    text = _decode_utf8_bytes(data, file_label)
    return finalize_extracted_text(text)


def _clean_cell_value(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _format_tabular_rows(
    rows: Iterable[Sequence[object]],
    *,
    sheet_name: str | None = None,
    accumulated_chars: int = 0,
) -> tuple[list[str], int]:
    """Format rows into self-contained header:value lines for row-level RAG retrieval."""

    headers: list[str] | None = None
    blocks: list[str] = []
    data_row_index = 0
    prefix = f"Sheet: {sheet_name} | " if sheet_name else ""

    for raw_row in rows:
        cleaned_cells = [_clean_cell_value(cell) for cell in raw_row]

        while cleaned_cells and not cleaned_cells[-1]:
            cleaned_cells.pop()

        if not any(cleaned_cells):
            continue

        if headers is None:
            headers = [
                cell if cell else f"Column {index + 1}"
                for index, cell in enumerate(cleaned_cells)
            ]
            continue

        data_row_index += 1
        pairs = []

        for index, value in enumerate(cleaned_cells):
            if not value:
                continue
            header = headers[index] if index < len(headers) else f"Column {index + 1}"
            pairs.append(f"{header}: {value}")

        if not pairs:
            continue

        block = f"{prefix}Row {data_row_index}: " + " | ".join(pairs)
        blocks.append(block)
        accumulated_chars += len(block) + 2

        if accumulated_chars > MAX_EXTRACTED_CHARACTERS:
            raise ValueError("The extracted text exceeds the size limit.")

    if headers is not None and not blocks:
        single_row = f"{prefix}" + " | ".join(headers)
        blocks.append(single_row)
        accumulated_chars += len(single_row) + 2
        if accumulated_chars > MAX_EXTRACTED_CHARACTERS:
            raise ValueError("The extracted text exceeds the size limit.")

    return blocks, accumulated_chars


def _extract_csv_text(data: bytes) -> str:
    decoded = _decode_utf8_bytes(data, "CSV")
    reader = csv.reader(io.StringIO(decoded))
    blocks, _ = _format_tabular_rows(reader)
    return finalize_extracted_text("\n\n".join(blocks))


def _extract_xlsx_text(data: bytes) -> str:
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ValueError("The file is not a valid XLSX spreadsheet.") from exc

    all_blocks: list[str] = []
    accumulated_chars = 0

    try:
        for sheet in workbook.worksheets:
            sheet_blocks, accumulated_chars = _format_tabular_rows(
                sheet.iter_rows(values_only=True),
                sheet_name=sheet.title,
                accumulated_chars=accumulated_chars,
            )
            all_blocks.extend(sheet_blocks)
    finally:
        workbook.close()

    return finalize_extracted_text("\n\n".join(all_blocks))


def _format_docx_heading(paragraph: DocxParagraph, text: str) -> str:
    style_name = (paragraph.style.name if paragraph.style else "") or ""
    match = re.match(r"Heading\s+([1-6])$", style_name, flags=re.IGNORECASE)
    if match and not text.startswith("#"):
        return f"{'#' * int(match.group(1))} {text}"
    return text


def _extract_docx_table_lines(table: DocxTable) -> list[str]:
    lines: list[str] = []
    for row in table.rows:
        seen_cells: set[int] = set()
        cells: list[str] = []
        for cell in row.cells:
            cell_id = id(cell._tc)
            if cell_id in seen_cells:
                continue
            seen_cells.add(cell_id)
            cleaned = _clean_cell_value(cell.text)
            if cleaned:
                cells.append(cleaned)
        if cells:
            lines.append(" | ".join(cells))
    return lines


def _extract_docx_text(data: bytes) -> str:
    try:
        document = DocxDocument(io.BytesIO(data))
    except Exception as exc:
        raise ValueError("The file is not a valid DOCX document.") from exc

    blocks: list[str] = []
    accumulated_chars = 0

    for block in document.iter_inner_content():
        if isinstance(block, DocxParagraph):
            text = block.text.strip()
            if not text:
                continue
            formatted = _format_docx_heading(block, text)
        elif isinstance(block, DocxTable):
            table_lines = _extract_docx_table_lines(block)
            if not table_lines:
                continue
            formatted = "\n".join(table_lines)
        else:
            continue

        blocks.append(formatted)
        accumulated_chars += len(formatted) + 2
        if accumulated_chars > MAX_EXTRACTED_CHARACTERS:
            raise ValueError("The extracted text exceeds the size limit.")

    return finalize_extracted_text("\n\n".join(blocks))


def _extract_pptx_shape_lines(shape, title_shape_id: int | None) -> list[str]:
    if title_shape_id is not None and shape.shape_id == title_shape_id:
        return []

    lines: list[str] = []

    if getattr(shape, "has_text_frame", False):
        for paragraph in shape.text_frame.paragraphs:
            cleaned = paragraph.text.strip()
            if cleaned:
                lines.append(cleaned)

    if getattr(shape, "has_table", False):
        for row in shape.table.rows:
            cells = [_clean_cell_value(cell.text) for cell in row.cells]
            cells = [cell for cell in cells if cell]
            if cells:
                lines.append(" | ".join(cells))

    if hasattr(shape, "shapes"):
        for child_shape in shape.shapes:
            lines.extend(_extract_pptx_shape_lines(child_shape, title_shape_id))

    return lines


def _extract_pptx_text(data: bytes) -> str:
    try:
        presentation = Presentation(io.BytesIO(data))
    except Exception as exc:
        raise ValueError("The file is not a valid PPTX presentation.") from exc

    slide_blocks: list[str] = []
    accumulated_chars = 0

    for slide_index, slide in enumerate(presentation.slides, start=1):
        title_shape = getattr(slide.shapes, "title", None)
        title_shape_id = title_shape.shape_id if title_shape is not None else None
        title_text = _clean_cell_value(title_shape.text) if title_shape is not None else ""

        body_lines: list[str] = []
        for shape in slide.shapes:
            body_lines.extend(_extract_pptx_shape_lines(shape, title_shape_id))

        notes_text = ""
        if getattr(slide, "has_notes_slide", False) and slide.notes_slide.notes_text_frame:
            notes_text = slide.notes_slide.notes_text_frame.text.strip()

        if not title_text and not body_lines and not notes_text:
            continue

        header = f"Slide {slide_index}: {title_text}" if title_text else f"Slide {slide_index}"
        parts = [header, *body_lines]
        if notes_text:
            parts.append(f"Speaker Notes: {notes_text}")

        slide_block = "\n".join(parts)
        slide_blocks.append(slide_block)
        accumulated_chars += len(slide_block) + 2

        if accumulated_chars > MAX_EXTRACTED_CHARACTERS:
            raise ValueError("The extracted text exceeds the size limit.")

    return finalize_extracted_text("\n\n".join(slide_blocks))


def _normalize_header_footer_line(line: str) -> str:
    """Normalize page numbers so repeating PDF headers/footers match across pages."""
    normalized = re.sub(r"\bpage\s*\d+\b", "page", line, flags=re.IGNORECASE)
    normalized = re.sub(r"\d+", "#", normalized)
    return re.sub(r"\s+", " ", normalized).strip().casefold()


def _strip_repeated_headers_footers(pages: list[str]) -> list[str]:
    """Remove running headers/footers repeated across pages of a multi-page PDF."""
    if len(pages) < 3:
        return pages

    threshold = max(2, (len(pages) + 1) // 2)
    first_counts: dict[str, int] = {}
    last_counts: dict[str, int] = {}

    split_pages = [page.splitlines() for page in pages]

    for lines in split_pages:
        if lines:
            first_key = _normalize_header_footer_line(lines[0])
            if first_key:
                first_counts[first_key] = first_counts.get(first_key, 0) + 1
            last_key = _normalize_header_footer_line(lines[-1])
            if last_key:
                last_counts[last_key] = last_counts.get(last_key, 0) + 1

    cleaned_pages: list[str] = []
    for lines in split_pages:
        if lines and first_counts.get(_normalize_header_footer_line(lines[0]), 0) >= threshold:
            lines = lines[1:]
        if lines and last_counts.get(_normalize_header_footer_line(lines[-1]), 0) >= threshold:
            lines = lines[:-1]

        cleaned = "\n".join(line.rstrip() for line in lines).strip()
        if cleaned:
            cleaned_pages.append(cleaned)

    return cleaned_pages


def _extract_pdf_text(data: bytes) -> str:
    if not data.lstrip().startswith(b"%PDF"):
        raise ValueError("The file is not a valid PDF.")

    try:
        reader = PdfReader(stream=io.BytesIO(data), strict=False)
    except PdfReadError as exc:
        raise ValueError("The file is not a valid PDF.") from exc

    if reader.is_encrypted and reader.decrypt("") == 0:
        raise ValueError("Encrypted PDFs are not supported.")

    page_count = len(reader.pages)

    if page_count > MAX_PDF_PAGES:
        raise ValueError(
            f"PDF exceeds the {MAX_PDF_PAGES} page limit."
        )

    pages: list[str] = []

    for page in reader.pages:
        try:
            extracted = page.extract_text() or ""
        except Exception as exc:
            raise ValueError(
                "No readable text could be extracted from the PDF."
            ) from exc

        extracted = extracted.replace("\r\n", "\n").replace("\r", "\n").strip()

        if extracted:
            pages.append(extracted)

    pages = _strip_repeated_headers_footers(pages)
    text = "\n\n".join(pages).strip()

    if not text:
        raise ValueError(
            "No readable text could be extracted from the PDF. "
            "Scanned documents are not supported."
        )

    if len(text) > MAX_EXTRACTED_CHARACTERS:
        raise ValueError("The extracted text exceeds the size limit.")

    return text
