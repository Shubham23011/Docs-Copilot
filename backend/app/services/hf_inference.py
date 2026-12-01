"""Shared HTTP client helper for Hugging Face Serverless Inference API."""

import time

import httpx

from app.core.config import settings


HF_ROUTER_BASE_URL = "https://router.huggingface.co/hf-inference/models"


def post_hf_inference(
    model_id: str,
    payload: dict,
    *,
    task: str | None = None,
    timeout: float = 30.0,
    max_retries: int = 2,
) -> object:
    """Post a JSON payload to the Hugging Face Inference router with brief retry on warmup."""

    token = settings.HF_API_TOKEN.strip()
    if not token:
        raise RuntimeError(
            "HF_API_TOKEN is required when remote Hugging Face inference is enabled."
        )

    url = f"{HF_ROUTER_BASE_URL}/{model_id}"
    if task:
        url = f"{url}/pipeline/{task}"

    headers = {"Authorization": f"Bearer {token}"}

    for attempt in range(max_retries + 1):
        response = httpx.post(
            url,
            json=payload,
            headers=headers,
            timeout=timeout,
        )

        if response.status_code in (429, 503) and attempt < max_retries:
            delay = 2.0
            if response.status_code == 503:
                try:
                    estimated = float(response.json().get("estimated_time", 2.0))
                    delay = min(max(estimated, 1.0), 10.0)
                except Exception:
                    delay = 3.0
            time.sleep(delay)
            continue

        try:
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            if status_code == 402:
                raise ValueError(
                    "Hugging Face Inference API returned HTTP 402 (monthly free Inference Providers credits exhausted). Use GEMINI_API_KEY for free embeddings instead."
                ) from exc
            if status_code in (401, 403):
                raise ValueError(
                    f"Hugging Face Inference API rejected HF_API_TOKEN (HTTP {status_code})."
                ) from exc
            raise RuntimeError(
                f"Hugging Face Inference API returned HTTP {status_code}."
            ) from exc

        return response.json()

    raise RuntimeError("Hugging Face inference request failed after retries.")
