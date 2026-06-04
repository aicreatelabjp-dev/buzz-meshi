"""
Writer 基底クラス。3ライター共通のレシピ→記事生成ロジックを実装する。
ペルソナ固有のシステムプロンプトは config/prompts.py の
WRITER_BAZURIN_SYSTEM / WRITER_TSURUMI_SYSTEM / WRITER_KOMACHI_SYSTEM を参照。
"""

import json

from agents.base_agent import BaseAgent
from config.prompts import (
    WRITER_BAZURIN_SYSTEM,
    WRITER_TSURUMI_SYSTEM,
    WRITER_KOMACHI_SYSTEM,
    WRITER_USER,
)
from db.client import get_recipe, insert_article
from utils.llm_client import make_client

_SYSTEM_PROMPTS = {
    "bazurin": WRITER_BAZURIN_SYSTEM,
    "tsurumi": WRITER_TSURUMI_SYSTEM,
    "komachi": WRITER_KOMACHI_SYSTEM,
}


class BaseWriter(BaseAgent):
    name = "writer"
    writer_id: str = ""
    writer_display: str = ""

    def __init__(self):
        super().__init__()
        self.llm = make_client("writer")
        self.system_prompt = _SYSTEM_PROMPTS[self.writer_id]

    def run_single(self, recipe_id: str) -> str | None:
        """指定レシピIDの記事を生成してarticle_idを返す。"""
        recipe = get_recipe(recipe_id)
        if not recipe:
            self.logger.error(f"recipe_id={recipe_id} が見つかりません")
            return None

        body = self._generate(recipe)

        article_data = {
            "title": recipe["title_ja"],
            "body": body,
            "meta_description": self._make_meta(recipe),
            "tags": self._make_tags(recipe),
            "image_urls": recipe.get("image_urls", []),
            "persona_qa_attempts": 1,
        }

        article_id = insert_article(
            recipe_id=recipe_id,
            writer=self.writer_id,
            data=article_data,
        )
        self.logger.info(f"記事生成: [{self.writer_display}] {recipe['title_ja'][:30]} → {article_id[:8]}")
        return article_id

    def _generate(self, recipe: dict) -> str:
        """LLM に記事本文を生成させる。"""
        ingredients = recipe.get("ingredients", [])
        if isinstance(ingredients, str):
            ingredients = json.loads(ingredients)

        steps = recipe.get("steps", [])
        if isinstance(steps, str):
            steps = json.loads(steps)

        buzz_score = recipe.get("buzz_score", {})
        if isinstance(buzz_score, str):
            buzz_score = json.loads(buzz_score)

        ingredients_text = "\n".join(
            f"- {i.get('name', '')} {i.get('amount', '')} {('（' + i['note'] + '）') if i.get('note') else ''}"
            for i in ingredients
        )
        steps_text = "\n".join(
            f"{s.get('step', i+1)}. {s.get('text', '')} {('💡' + s['tip']) if s.get('tip') else ''}"
            for i, s in enumerate(steps)
        )

        user_prompt = WRITER_USER.format(
            title_ja=recipe.get("title_ja", ""),
            subtitle=recipe.get("subtitle", ""),
            cooking_time=recipe.get("cooking_time", "?"),
            cost_estimate=recipe.get("cost_estimate", "?"),
            difficulty=recipe.get("difficulty", "普通"),
            calorie=buzz_score.get("calorie", "?"),
            taste=buzz_score.get("taste", "?"),
            easy=buzz_score.get("easy", "?"),
            photogenic=buzz_score.get("photogenic", "?"),
            addictive=buzz_score.get("addictive", "?"),
            value=buzz_score.get("value", "?"),
            buzz_rank=recipe.get("buzz_rank", "BUZZ MESHI"),
            ingredients_text=ingredients_text,
            steps_text=steps_text,
        )

        return self.llm.complete(
            system=self.system_prompt,
            user=user_prompt,
            temperature=0.8,
            max_tokens=3000,
        )

    @staticmethod
    def _make_meta(recipe: dict) -> str:
        return (
            f"{recipe.get('title_ja', '')}のレシピ。"
            f"調理時間{recipe.get('cooking_time', '?')}分・費用約{recipe.get('cost_estimate', '?')}円。"
            f"海外でバズった背徳飯を日本のコンビニ食材で再現！"
        )

    @staticmethod
    def _make_tags(recipe: dict) -> list[str]:
        tags = ["バズ飯", "海外レシピ", "簡単レシピ", "背徳飯"]
        difficulty = recipe.get("difficulty", "")
        if "初心者" in difficulty:
            tags.append("初心者OK")
        cooking_time = recipe.get("cooking_time", 999)
        if cooking_time and int(cooking_time) <= 15:
            tags.append("時短レシピ")
        return tags


def get_writer(writer_id: str) -> BaseWriter:
    """writer_id から対応するWriterインスタンスを返す。"""
    from agents.writer.bazurin import BazurinWriter
    from agents.writer.tsurumi import TsurumiWriter
    from agents.writer.komachi import KomachiWriter

    writers = {
        "bazurin": BazurinWriter,
        "tsurumi": TsurumiWriter,
        "komachi": KomachiWriter,
    }
    cls = writers.get(writer_id)
    if not cls:
        raise ValueError(f"Unknown writer_id: {writer_id}")
    return cls()
