"""knowledge/ ディレクトリの JSON を読み込むユーティリティ。"""
import json
from config.settings import KNOWLEDGE_DIR


def load_writer_persona(writer_id: str) -> dict:
    data = json.loads((KNOWLEDGE_DIR / "writer_personas.json").read_text(encoding="utf-8"))
    return data.get(writer_id, {})


def load_buzz_score_rubric() -> dict:
    return json.loads((KNOWLEDGE_DIR / "buzz_score_rubric.json").read_text(encoding="utf-8"))


def load_scoring_rubric() -> dict:
    return json.loads((KNOWLEDGE_DIR / "scoring_rubric.json").read_text(encoding="utf-8"))
