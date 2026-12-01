
import re


def _split_oversized_paragraph(
    paragraph: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    """Split an oversized paragraph at whitespace boundaries."""

    chunks = []
    start = 0

    while start < len(paragraph):
        end = min(start + chunk_size, len(paragraph))

        if end < len(paragraph):
            minimum_boundary = start + int(chunk_size * 0.7)

            # Prefer line boundaries first so PDF lines, bullets, and tables stay intact.
            boundary = next(
                (
                    i for i in range(end - 1, minimum_boundary - 1, -1)
                    if paragraph[i] == "\n"
                ),
                None,
            )

            if boundary is None:
                boundary = next(
                    (
                        i for i in range(end - 1, minimum_boundary - 1, -1)
                        if paragraph[i].isspace()
                    ),
                    None,
                )

            if boundary is None:
                boundary = end

            end = boundary

        chunk = paragraph[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(paragraph):
            break

        next_start = max(start + 1, end - chunk_overlap)

        while next_start < end and not paragraph[next_start].isspace():
            next_start += 1

        while next_start < len(paragraph) and paragraph[next_start].isspace():
            next_start += 1

        start = next_start

    return chunks


def chunk_text(
    text: str,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> list[str]:

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if chunk_overlap < 0 or chunk_overlap >= chunk_size:
        raise ValueError(
            "chunk_overlap must be non-negative and smaller than chunk_size"
        )

    text = text.strip()

    if not text:
        return []

    # Separate fenced code blocks from ordinary document text.
    segments = re.split(
        r"(```[^\n]*\n.*?\n```)",
        text,
        flags=re.DOTALL,
    )

    units = []

    for segment in segments:
        segment = segment.strip()

        if not segment:
            continue

        # Keep each fenced code block as one indivisible unit.
        if segment.startswith("```") and segment.endswith("```"):
            units.append(segment)
        else:
            # Split ordinary text into paragraphs.
            units.extend(
                paragraph.strip()
                for paragraph in segment.split("\n\n")
                if paragraph.strip()
            )

    chunks = []
    current_chunk = ""

    for unit in units:

        # Oversized code blocks remain intact rather than being
        # split in the middle of their code.
        if unit.startswith("```") and unit.endswith("```"):
            candidate = (
                f"{current_chunk}\n\n{unit}"
                if current_chunk
                else unit
            )

            if len(candidate) <= chunk_size:
                current_chunk = candidate
            else:
                if current_chunk:
                    chunks.append(current_chunk)

                current_chunk = unit

            continue

        # Split oversized ordinary paragraphs.
        if len(unit) > chunk_size:
            if current_chunk:
                chunks.append(current_chunk)
                current_chunk = ""

            chunks.extend(
                _split_oversized_paragraph(
                    unit,
                    chunk_size,
                    chunk_overlap,
                )
            )
            continue

        candidate = (
            f"{current_chunk}\n\n{unit}"
            if current_chunk
            else unit
        )

        if len(candidate) <= chunk_size:
            current_chunk = candidate
        else:
            if current_chunk:
                chunks.append(current_chunk)

            current_chunk = unit

    if current_chunk:
        chunks.append(current_chunk)

    return chunks
