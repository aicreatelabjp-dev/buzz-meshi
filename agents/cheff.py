"""
Cheff エージェント。
Analyzer 合格候補のレシピを Claude Haiku 4.5 で生成し、
6軸 BUZZスコアも同時に算出して recipes テーブルに保存する。
"""

import json

from agents.base_agent import BaseAgent
from config.prompts import CHEFF_SYSTEM, CHEFF_USER
from config.settings import BUZZ_RANK_THRESHOLDS
from db.client import get_candidates, insert_recipe, update_candidate_score
from utils.llm_client import make_client


class CheffAgent(BaseAgent):
    name = "cheff"

    def __init__(self):
        super().__init__()
        self.llm = make_client("cheff")

    def execute(self) -> bool:
        candidates = get_candidates(status="approved", limit=20)
        if not candidates:
            self.logger.info("レシピ生成対象なし")
            return True

        count = 0
        for cand in candidates:
            try:
                recipe_id = self.run_single(cand["id"], cand=cand)
                if recipe_id:
                    count += 1
                    # candidates ステータスを recipe_created に更新
                    update_candidate_score(
                        cand["id"],
                        score=cand.get("score", 0),
                        breakdown=cand.get("score_breakdown") if isinstance(cand.get("score_breakdown"), dict) else json.loads(cand.get("score_breakdown") or "{}"),
                        status="recipe_created",
                    )
            except Exception as e:
                self.logger.warning(f"レシピ生成失敗 [{cand['id'][:8]}]: {e}")

        self.logger.info(f"Cheff 完了: {count} 件生成")
        return count > 0

    def run_single(self, candidate_id: str, cand: dict = None) -> str | None:
        """指定候補IDのレシピを生成してrecipe_idを返す。"""
        if cand is None:
            import psycopg2.extras
            from db.client import get_db
            with get_db() as conn:
                with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                    cur.execute("SELECT * FROM candidates WHERE id = %s", (candidate_id,))
                    row = cur.fetchone()
            if not row:
                self.logger.error(f"candidate_id={candidate_id} が見つかりません")
                return None
            cand = dict(row)

        raw_data = cand.get("raw_data", {})
        if isinstance(raw_data, str):
            raw_data = json.loads(raw_data)

        description = (
            raw_data.get("selftext") or
            raw_data.get("description") or
            ""
        )

        user_prompt = CHEFF_USER.format(
            title=cand["title"],
            source=cand["source"],
            score=cand.get("score", 0),
            description=description[:300],
        )

        recipe_data = self.llm.complete_json(
            system=CHEFF_SYSTEM,
            user=user_prompt,
            temperature=0.5,
            max_tokens=2048,
        )

        # BUZZランクを算出
        buzz_score = recipe_data.get("buzz_score", {})
        recipe_data["buzz_rank"] = self._calc_buzz_rank(buzz_score)

        recipe_id = insert_recipe(candidate_id=candidate_id, data=recipe_data)
        self.logger.info(
            f"レシピ生成: {recipe_data.get('title_ja', '')} "
            f"[{recipe_data['buzz_rank']}] → {recipe_id[:8]}"
        )
        return recipe_id

    @staticmethod
    def _calc_buzz_rank(buzz_score: dict) -> str:
        """6軸の平均スコアから総合バッジを決定する。"""
        if not buzz_score:
            return "BUZZ MESHI"
        axes = ["calorie", "taste", "easy", "photogenic", "addictive", "value"]
        values = [buzz_score.get(a, 0) for a in axes]
        avg = sum(values) / len(values) if values else 0

        for rank, threshold in BUZZ_RANK_THRESHOLDS.items():
            if avg >= threshold:
                return rank
        return "BUZZ MESHI"
