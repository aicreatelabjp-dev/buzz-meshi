"""
Imager エージェント。
Cheff が生成したレシピの画像プロンプトを Claude Haiku で作成し、
fal.ai Nano Banana 2 で完成画像を1枚生成する。
"""

import json

from agents.base_agent import BaseAgent
from config.prompts import IMAGER_SYSTEM, IMAGER_USER
from db.client import get_recipe, update_article
from integrations.fal_client import generate_recipe_images
from utils.llm_client import make_client


class ImagerAgent(BaseAgent):
    name = "imager"

    def __init__(self):
        super().__init__()
        self.llm = make_client("imager")

    def run_single(self, recipe_id: str, extra_hint: str = "") -> list[str]:
        """指定レシピIDの画像を生成し、URLリストを返す。"""
        recipe = get_recipe(recipe_id)
        if not recipe:
            self.logger.error(f"recipe_id={recipe_id} が見つかりません")
            return []

        hint = recipe.get("image_prompt_hint", recipe.get("title_ja", ""))
        if extra_hint:
            hint = f"{hint}\nRevision request: {extra_hint}"

        # 現行の WordPress 反映ではアイキャッチ1枚しか使わないため、
        # 生成コストを抑えて完成画像のみ作る。
        completed_prompt = self._build_prompt(recipe, hint, "completed")

        # fal.ai で画像生成
        images = generate_recipe_images(completed_prompt=completed_prompt)

        urls = [img.url for img in images]
        self.logger.info(f"画像生成完了: {len(urls)} 枚 → recipe_id={recipe_id[:8]}")
        return urls

    def _build_prompt(self, recipe: dict, hint: str, shot_type: str) -> str:
        """LLM に画像プロンプトを生成させる。"""
        user_prompt = IMAGER_USER.format(
            title_ja=recipe.get("title_ja", ""),
            image_prompt_hint=hint,
            shot_type=shot_type,
        )
        result = self.llm.complete_json(
            system=IMAGER_SYSTEM,
            user=user_prompt,
            temperature=0.6,
            max_tokens=512,
        )
        return result.get("prompt", hint)
