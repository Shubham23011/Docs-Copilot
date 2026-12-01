
from app.services.embedding_service import generate_embeddings


def main():
    texts = [
        "FastAPI is a modern Python web framework.",
        "FastAPI supports asynchronous API development.",
        "PostgreSQL is a relational database.",
    ]

    embeddings = generate_embeddings(texts)

    print("Total embeddings:", len(embeddings))

    for index, embedding in enumerate(embeddings):
        print(f"\nEmbedding {index}")
        print("Dimensions:", len(embedding))
        print("First 5 values:", embedding[:5])


if __name__ == "__main__":
    main()
