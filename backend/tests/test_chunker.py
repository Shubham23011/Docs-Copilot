from app.services.text_chunker import chunk_text


def test_chunk_text_returns_empty_list_for_empty_input():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_chunk_text_preserves_paragraph_boundaries():
    text = (
        "First paragraph explains request bodies.\n\n"
        "Second paragraph explains Pydantic validation.\n\n"
        "Third paragraph explains response models."
    )

    chunks = chunk_text(
        text,
        chunk_size=100,
        chunk_overlap=0,
    )

    combined = "\n".join(chunks)

    assert "First paragraph explains request bodies." in combined
    assert "Second paragraph explains Pydantic validation." in combined
    assert "Third paragraph explains response models." in combined


def test_chunk_text_does_not_split_short_code_blocks():
    text = (
        "Example:\n"
        "class Item(BaseModel):\n"
        "    name: str\n"
        "    price: float\n"
        "\n"
        "This model defines the request body."
    )

    chunks = chunk_text(
        text,
        chunk_size=200,
        chunk_overlap=0,
    )

    assert any(
        "class Item(BaseModel):\n"
        "    name: str\n"
        "    price: float" in chunk
        for chunk in chunks
    )


def test_chunk_text_does_not_split_code_blocks_with_blank_lines():
    code_block = (
        "class Item(BaseModel):\n"
        "    name: str\n"
        "    price: float\n"
        "\n"
        "    def display(self):\n"
        "        return self.name\n"
    )

    text = (
        "This example defines a request model.\n\n"
        "```text\n"
        + code_block
        + "```\n\n"
        + "This explains the model."
    )

    chunks = chunk_text(
        text,
        chunk_size=150,
        chunk_overlap=0,
    )

    assert any(code_block.strip() in chunk for chunk in chunks)


def test_chunk_text_prefers_newline_boundaries_for_oversized_pdf_pages():
    text = (
        "1. Overview: Memory in Generative AI\n"
        "Memory retains and reuses information across interactions.\n"
        "Short-term memory tracks the active thread or workflow.\n"
        "Long-term memory stores durable knowledge across sessions."
    )

    chunks = chunk_text(text, chunk_size=120, chunk_overlap=0)

    assert len(chunks) >= 2
    assert chunks[0].endswith("interactions.")
