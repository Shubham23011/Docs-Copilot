
import re

from app.services.reranking_service import get_reranker


MAX_SENTENCES_PER_CHUNK = 5
MIN_SENTENCE_LENGTH = 20


def _split_sentences(text: str) -> list[str]:
    """Split chunk text into individual sentences."""

    sentences = re.split(
        r"(?<=[.!?])\s+|\n+",
        text.strip(),
    )

    return [
        sentence.strip()
        for sentence in sentences
        if len(sentence.strip()) >= MIN_SENTENCE_LENGTH
    ]


def compress_chunks(
    query: str,
    chunks: list[dict],
    max_sentences_per_chunk: int = MAX_SENTENCES_PER_CHUNK,
    min_relevance_score: float = -4.0,
) -> list[dict]:
    """
    Compress retrieved chunks by retaining query-relevant sentences.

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

    reranker = get_reranker()

    compressed_chunks = []
    seen_sentences = set()

    for chunk in chunks:
        sentences = _split_sentences(chunk["content"])

        if not sentences:
            continue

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
