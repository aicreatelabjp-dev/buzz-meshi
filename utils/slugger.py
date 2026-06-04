import hashlib
import re

from utils.llm_client import LLMClient, make_client


SLUG_SYSTEM_PROMPT = """You generate short English URL slugs.
Return JSON only: {"slug":"english-kebab-case"}.
Rules:
- Use natural English words that reflect the Japanese title.
- Lowercase letters, numbers, and hyphens only.
- No Japanese characters.
- No stopword-heavy filler.
- Maximum 8 words.
"""


def _sanitize_slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return slug[:80].strip("-")


def _fallback_slug(title: str, seed: str) -> str:
    digest = hashlib.md5(f"{title}|{seed}".encode("utf-8")).hexdigest()[:8]
    return f"recipe-{digest}"


def generate_english_slug(title: str, seed: str, llm: LLMClient | None = None) -> str:
    direct = _sanitize_slug(title)
    if direct and re.search(r"[a-z]", direct):
        return direct

    client = llm or make_client("cheff")
    try:
        result = client.complete_json(
            SLUG_SYSTEM_PROMPT,
            f'Japanese title: "{title}"\nSeed: "{seed}"',
            temperature=0.1,
            max_tokens=120,
        )
        candidate = _sanitize_slug(str(result.get("slug", "")))
        if candidate and re.search(r"[a-z]", candidate):
            return candidate
    except Exception:
        pass

    return _fallback_slug(title, seed)
