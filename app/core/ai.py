from typing import Any

from app.core.config import DEFAULT_OLLAMA_BASE_URL, DEFAULT_OLLAMA_MODEL, RESEARCH_DISCLAIMER


SYSTEM_PROMPT = f"""
You are HelixArchive, a local-only genome research assistant.
You must never provide medical diagnosis, treatment advice, risk prediction, or clinical interpretation.
Use only the structured variant JSON provided by the application.
Explain possible research context, uncertainty, and what evidence would be needed next.
Always include this safety statement: {RESEARCH_DISCLAIMER}
""".strip()


def build_variant_payload(variant: dict[str, Any]) -> dict[str, Any]:
    return {
        "gene": variant.get("gene"),
        "chromosome": variant.get("chrom"),
        "position": variant.get("pos"),
        "reference": variant.get("ref"),
        "alteration": variant.get("alt"),
        "quality": variant.get("qual"),
        "impact_tag": variant.get("impact"),
    }


def explain_variant(variant: dict[str, Any], model: str = DEFAULT_OLLAMA_MODEL) -> str:
    try:
        import litellm
    except ImportError as exc:
        raise RuntimeError("LiteLLM is not installed. Install requirements.txt first.") from exc

    selected_model = select_ollama_model(model)
    payload = build_variant_payload(variant)
    response = litellm.completion(
        model=f"ollama/{selected_model}",
        api_base=DEFAULT_OLLAMA_BASE_URL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    "Summarize this structured variant JSON for research/education only: "
                    f"{payload}"
                ),
            },
        ],
        temperature=0.2,
    )
    return response["choices"][0]["message"]["content"]


def select_ollama_model(preferred_model: str = DEFAULT_OLLAMA_MODEL) -> str:
    status = ollama_status()
    if not status["ok"]:
        return preferred_model

    models = [model for model in status.get("models", []) if model]
    if preferred_model in models:
        return preferred_model

    preferred_family = [
        model for model in models if model.startswith("llama3") or model.startswith("llama")
    ]
    if preferred_family:
        return preferred_family[0]
    if models:
        return models[0]
    return preferred_model


def ollama_status() -> dict[str, Any]:
    try:
        import httpx

        response = httpx.get(f"{DEFAULT_OLLAMA_BASE_URL}/api/tags", timeout=2.5)
        response.raise_for_status()
        data = response.json()
        models = [item.get("name") for item in data.get("models", [])]
        return {
            "ok": True,
            "base_url": DEFAULT_OLLAMA_BASE_URL,
            "default_model": DEFAULT_OLLAMA_MODEL,
            "selected_model": select_model_from_names(models),
            "models": models,
        }
    except Exception as exc:
        return {
            "ok": False,
            "base_url": DEFAULT_OLLAMA_BASE_URL,
            "default_model": DEFAULT_OLLAMA_MODEL,
            "error": str(exc),
        }


def select_model_from_names(models: list[str | None]) -> str:
    available = [model for model in models if model]
    if DEFAULT_OLLAMA_MODEL in available:
        return DEFAULT_OLLAMA_MODEL
    llama_family = [
        model for model in available if model.startswith("llama3") or model.startswith("llama")
    ]
    if llama_family:
        return llama_family[0]
    return available[0] if available else DEFAULT_OLLAMA_MODEL
