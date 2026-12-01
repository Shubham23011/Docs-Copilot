from app.services.llm_service import generate_response


if __name__ == "__main__":
    prompt = """
    Explain what FastAPI is in three concise bullet points.
    """

    response = generate_response(prompt)

    print("\n--- Groq Response ---\n")
    print(response)
