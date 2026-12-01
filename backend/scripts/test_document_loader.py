
import asyncio

from app.services.document_loader import load_document


async def main():
    url = "https://fastapi.tiangolo.com/"

    document = await load_document(url)

    print("\n--- Document Details ---")
    print("Title:", document.title)
    print("Source URL:", document.source_url)
    print("Extracted characters:", len(document.content))

    print("\n--- Extracted Content (First 500 Characters) ---")
    print(document.content[:500])


if __name__ == "__main__":
    asyncio.run(main())
