
import asyncio

import httpx


API_URL = "http://127.0.0.1:8000/api/v1/documents/ingest"

ORGANIZATION_ID = "02d1a9c3-a662-468f-b7f4-05cfb502dba3"

# Use a new URL that has not been ingested previously.
SOURCE_URL = "https://fastapi.tiangolo.com/tutorial/handling-errors/"


async def ingest_document(client: httpx.AsyncClient, request_number: int):
    payload = {
        "organization_id": ORGANIZATION_ID,
        "source_url": SOURCE_URL,
    }

    response = await client.post(API_URL, json=payload)

    print(f"\nRequest {request_number}")
    print(f"HTTP Status: {response.status_code}")
    print(f"Response: {response.json()}")

    return response.status_code


async def main():
    async with httpx.AsyncClient(timeout=120.0) as client:
        results = await asyncio.gather(
            ingest_document(client, 1),
            ingest_document(client, 2),
        )

    print("\n========== TEST SUMMARY ==========")
    print(f"HTTP statuses: {results}")

    if results.count(201) == 1 and results.count(422) == 1:
        print("SUCCESS: Only one document was ingested.")
    else:
        print("UNEXPECTED RESULT: Investigate the responses.")


if __name__ == "__main__":
    asyncio.run(main())
