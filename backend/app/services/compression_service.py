
import re

from app.services.reranking_service import get_reranker


MAX_SENTENCES_PER_CHUNK = 12
MIN_SENTENCE_LENGTH = 10

_STRUCTURAL_LINE_RE = re.compile(
    r"^(?:[•\-\*]|\d+(?:\.\d+)*[.)]?)\s+"
)


def _split_sentences(text: str) -> list[str]:
    """Split chunk text into sentences while rejoining soft PDF line wraps."""

    blocks: list[str] = []
    current_lines: list[str] = []

    for raw_line in text.strip().splitlines():
        line = raw_line.strip()
        if not line:
            if current_lines:
                blocks.append(" ".join(current_lines))
                current_lines = []
            continue

        starts_new_block = bool(_STRUCTURAL_LINE_RE.match(line))
        prev_ended = bool(
            current_lines and current_lines[-1].endswith((".", "!", "?", ":"))
        )

        if current_lines and (starts_new_block or prev_ended):
            blocks.append(" ".join(current_lines))
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines:
        blocks.append(" ".join(current_lines))

    sentences: list[str] = []
    for block in blocks:
        for part in re.split(r"(?<=[.!?])\s+", block):
            cleaned = part.strip()
            if len(cleaned) >= MIN_SENTENCE_LENGTH:
                sentences.append(cleaned)

    return sentences


def compress_chunks(
    query: str,
    chunks: list[dict],
    max_sentences_per_chunk: int = MAX_SENTENCES_PER_CHUNK,
    min_relevance_score: float | None = -4.0,
) -> list[dict]:
    """
    Compress retrieved chunks by retaining query-relevant sentences.

    When min_relevance_score is None, all sentences are kept in original order
    while still deduplicating repeated sentences across chunks.
    Original chunk metadata is preserved for source attribution.
    """

    if not chunks:
        return []

    if not query or not query.strip():
        raise ValueError("Compression query cannot be empty.")

    if max_sentences_per_chunk < 1:
        raise ValueError(
            "max_sentences_per_chunk must be at least 1."
        )

    reranker = None if min_relevance_score is None else get_reranker()

    compressed_chunks = []
    seen_sentences = set()

    for chunk in chunks:
        sentences = _split_sentences(chunk["content"])

        if not sentences:
            if min_relevance_score is None and chunk["content"].strip():
                preserved_chunk = chunk.copy()
                preserved_chunk["original_content"] = chunk["content"]
                preserved_chunk["compression_ratio"] = 1.0
                compressed_chunks.append(preserved_chunk)
            continue

        if min_relevance_score is None:
            selected_set = set(sentences)
        else:
            pairs = [
                (query, sentence)
                for sentence in sentences
            ]

            scores = reranker.predict(pairs)

            ranked_sentences = sorted(
                zip(sentences, scores),
                key=lambda item: float(item[1]),
                reverse=True,
            )

            selected_sentences = [
                sentence
                for sentence, score in ranked_sentences
                if float(score) >= min_relevance_score
            ][:max_sentences_per_chunk]

            selected_set = set(selected_sentences)

        # Restore original order and remove duplicates across chunks.
        unique_sentences = []

        for sentence in sentences:
            if sentence not in selected_set:
                continue

            normalized_sentence = re.sub(
                r"\s+",
                " ",
                sentence,
            ).strip().casefold()

            if normalized_sentence in seen_sentences:
                continue

            seen_sentences.add(normalized_sentence)
            unique_sentences.append(sentence)

        selected_sentences = unique_sentences

        compressed_chunk = chunk.copy()
        compressed_chunk["content"] = " ".join(
            selected_sentences
        )
        compressed_chunk["original_content"] = chunk["content"]
        compressed_chunk["compression_ratio"] = round(
            len(compressed_chunk["content"])
            / max(len(chunk["content"]), 1),
            4,
        )

        if compressed_chunk["content"]:
            compressed_chunks.append(compressed_chunk)

    return compressed_chunks
