
import asyncio

from app.services.document_loader import load_document
from app.services.text_chunker import chunk_text


async def main():
    document = await load_document(
        "https://fastapi.tiangolo.com/"
    )

    chunks = chunk_text(
        document.content,
        chunk_size=1000,
        chunk_overlap=150,
    )

    print("Document:", document.title)
    print("Original characters:", len(document.content))
    print("Total chunks:", len(chunks))

    print("\n--- First 3 chunks ---")

    for index, chunk in enumerate(chunks[:3]):
        print(f"\nChunk {index}")
        print("Characters:", len(chunk))
        print("Beginning:", repr(chunk[:100]))
        print("Ending:", repr(chunk[-100:]))

    print("\n--- Chunk size statistics ---")
    print("Smallest chunk:", min(map(len, chunks)))
    print("Largest chunk:", max(map(len, chunks)))

    print("\n--- Oversized chunk diagnostics ---")

    for index, chunk in enumerate(chunks):
        if len(chunk) > 1000:
            print(f"\nChunk {index}")
            print("Characters:", len(chunk))
            print("Contains code fence:", "```" in chunk)
            print("Code fence count:", chunk.count("```"))
            print("Beginning:", repr(chunk[:200]))
            print("Ending:", repr(chunk[-200:]))


if __name__ == "__main__":
    asyncio.run(main())
