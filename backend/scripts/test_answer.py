
from app.db.base import get_db
from app.services.answer_service import generate_rag_answer


ORGANIZATION_ID = "02d1a9c3-a662-468f-b7f4-05cfb502dba3"


def main():
    db_generator = get_db()
    db = next(db_generator)

    try:
        result = generate_rag_answer(
            query="How do I create a POST endpoint in FastAPI?",
            organization_id=ORGANIZATION_ID,
            db=db,
            top_k=5,
        )

        print("\n========== GENERATED ANSWER ==========\n")
        print(result["answer"])

        print("\n========== RETRIEVED SOURCES ==========\n")

        for source in result["sources"]:
            print(f"Document: {source['document_name']}")
            print(f"Chunk ID: {source['chunk_id']}")
            print(f"Chunk Index: {source['chunk_index']}")
            print(f"Similarity: {source['similarity_score']}")
            print("-" * 50)

    finally:
        db_generator.close()


if __name__ == "__main__":
    main()
