"""All Gemini calls live here so the rest of the code stays model-agnostic."""
import base64, json, os, re
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from PIL import Image

load_dotenv()
_client: genai.Client | None = None

_FORMAT_TO_MIME = {
    "JPEG": "image/jpeg",
    "JPG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "GIF": "image/gif",
    "BMP": "image/bmp",
    "TIFF": "image/tiff",
}


def _get_client() -> genai.Client:
    """Lazily initialize the Gemini client after verifying an API key is set."""
    global _client
    if _client is None:
        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or api_key == "your_key_here":
            raise RuntimeError(
                "GEMINI_API_KEY is not configured. Copy .env.example to .env and add your API key."
            )
        _client = genai.Client(api_key=api_key)
    return _client


def _model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.8-flash")


def _embed_model() -> str:
    return os.getenv("GEMINI_EMBED_MODEL", "gemini-embedding-001")


def status() -> dict:
    """Return non-secret configuration readiness flags for the UI."""
    load_dotenv()
    key = os.getenv("GEMINI_API_KEY", "").strip()
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pw = os.getenv("SMTP_APP_PASSWORD", "").strip()
    return {
        "api_key_ready": bool(key and key != "your_key_here"),
        "model": _model(),
        "embed_model": _embed_model(),
        "smtp_ready": bool(smtp_user and smtp_pw),
    }


def _extract_text(interaction) -> str:
    """Return text output from an Interactions API response."""
    if getattr(interaction, "output_text", None):
        return interaction.output_text.strip()
    for step in reversed(getattr(interaction, "steps", None) or []):
        if getattr(step, "type", None) == "model_output":
            parts = [
                part.text
                for part in (getattr(step, "content", None) or [])
                if getattr(part, "type", None) == "text" and getattr(part, "text", None)
            ]
            if parts:
                return "\n".join(parts).strip()
    raise RuntimeError(f"Gemini interaction returned no text (status={getattr(interaction, 'status', 'unknown')}).")


def describe_image(path: str) -> str:
    """Vision step: turn a photo into a rich, searchable description."""
    with Image.open(path) as img:
        mime_type = _FORMAT_TO_MIME.get((img.format or "").upper(), "image/jpeg")
    encoded = base64.b64encode(Path(path).read_bytes()).decode("ascii")
    interaction = _get_client().interactions.create(
        model=_model(),
        store=False,
        input=[
            {"type": "image", "data": encoded, "mime_type": mime_type},
            {
                "type": "text",
                "text": (
                    "Describe this lost/found item: type, brand, color, material, size, "
                    "condition, distinctive marks, text/logos. Be factual and concise."
                ),
            },
        ],
    )
    return _extract_text(interaction)


def embed(text: str) -> list[float]:
    r = _get_client().models.embed_content(model=_embed_model(), contents=text)
    return r.embeddings[0].values


def ask_json(prompt: str, schema: dict | None = None) -> dict | list:
    fmt: dict = {"type": "text", "mime_type": "application/json"}
    if schema is not None:
        fmt["schema"] = schema
    interaction = _get_client().interactions.create(
        model=_model(),
        input=prompt,
        store=False,
        response_format=[fmt],
    )
    raw = _extract_text(interaction)
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE).strip()
    return json.loads(raw)
