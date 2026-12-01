from app.core.config import settings

print("Groq API key configured:", bool(settings.GROQ_API_KEY))
print("Primary model:", settings.GROQ_PRIMARY_MODEL)
print("Fallback model:", settings.GROQ_FALLBACK_MODEL)
