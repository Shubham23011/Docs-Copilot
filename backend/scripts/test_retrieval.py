
from uuid import UUID

from app.db.session import SessionLocal
from app.services.retrieval_service import search_similar_chunks


ORGANIZATION_ID = UUID(
    "02d1a9c3-a662-468f-b7f4-05cfb502dba3"
)


def main():
    query = "How do I create a POST endpoint in FastAPI?"

    db = SessionLocal()

    try:
        results = search_similar_chunks(
            query=query,
            organization_id=ORGANIZATION_ID,
            db=db,
            top_k=5,
        )

        print("\n========== SEMANTIC SEARCH RESULTS ==========")
        print("Query:", query)
        print("Retrieved chunks:", len(results))

        for index, result in enumerate(results, start=1):
            print(f"\n--- Result {index} ---")
            print("Document:", result["document_name"])
            print("Chunk index:", result["chunk_index"])
            print("Similarity:", result["similarity_score"])
            print("Content:")
            print(result["content"][:500])

    finally:
        db.close()


if __name__ == "__main__":
    main()
