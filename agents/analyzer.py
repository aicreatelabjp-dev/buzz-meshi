"""
Analyzer エージェント。
Researcher が収集した候補を Claude Sonnet 4.6 で8軸スコアリングし、
75点以上を "scored/approved"、未満を "rejected" としてDBを更新する。
"""

import json

from agents.base_agent import BaseAgent
from config.prompts import ANALYZER_SYSTEM, ANALYZER_USER
from config.settings import ANALYZER_PASS_SCORE
from db.client import get_candidates, update_candidate_score
from utils.llm_client import make_client


class AnalyzerAgent(BaseAgent):
    name = "analyzer"

    WEIGHTS = {
        "easiness":      1.5,
        "speed":         1.2,
        "availability":  1.5,
        "visual":        1.3,
        "taste":         1.2,
        "addictive":     1.0,
        "sns_potential": 1.3,
        "value":         1.0,
    }
    MAX_SCORE = sum(10 * w for w in WEIGHTS.values())  # = 100.0

    def __init__(self):
        super().__init__()
        self.llm = make_client("analyzer")

    def execute(self) -> bool:
        candidates = get_candidates(status="pending", limit=50)
        if not candidates:
            self.logger.info("スコアリング対象候補なし")
            return True

        passed = 0
        failed = 0
        for cand in candidates:
            try:
                result = self._score(cand)
                status = "approved" if result["pass"] else "rejected"
                update_candidate_score(
                    cid=cand["id"],
                    score=result["weighted_total"],
                    breakdown=result["scores"],
                    status=status,
                )
                if result["pass"]:
                    passed += 1
                else:
                    failed += 1
                self.logger.info(
                    f"[{cand['id'][:8]}] {cand['title'][:40]} → "
                    f"{result['weighted_total']:.1f}点 {'✓' if result['pass'] else '✗'}"
                )
            except Exception as e:
                self.logger.warning(f"スコアリング失敗 [{cand['id'][:8]}]: {e}")
                update_candidate_score(cand["id"], score=0.0, breakdown={}, status="rejected")
                failed += 1

        self.logger.info(f"Analyzer 完了: 合格 {passed} / 不合格 {failed}")
        return True

    def run_single(self, candidate_id: str) -> bool:
        """テスト用: 指定IDの候補1件をスコアリングする。"""
        import psycopg2.extras
        from db.client import get_db
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT * FROM candidates WHERE id = %s", (candidate_id,))
                row = cur.fetchone()
        if not row:
            self.logger.error(f"candidate_id={candidate_id} が見つかりません")
            return False

        cand = dict(row)
        result = self._score(cand)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        status = "approved" if result["pass"] else "rejected"
        update_candidate_score(candidate_id, score=result["weighted_total"], breakdown=result["scores"], status=status)
        return result["pass"]

    def _score(self, cand: dict) -> dict:
        """LLM を呼び出して8軸スコアを取得し、重み付き合計を計算する。"""
        raw_data = cand.get("raw_data", {})
        if isinstance(raw_data, str):
            raw_data = json.loads(raw_data)

        description = (
            raw_data.get("selftext") or
            raw_data.get("description") or
            ""
        )

        user_prompt = ANALYZER_USER.format(
            title=cand["title"],
            source=cand["source"],
            description=description[:300],
        )

        result = self.llm.complete_json(
            system=ANALYZER_SYSTEM,
            user=user_prompt,
            temperature=0.2,
            max_tokens=1024,
        )

        # 重み付き合計を再計算（LLMの出力を信頼しつつ検証）
        scores = result.get("scores", {})
        weighted_total = self._calc_weighted_total(scores)
        result["weighted_total"] = round(weighted_total, 1)
        result["pass"] = weighted_total >= ANALYZER_PASS_SCORE

        return result

    def _calc_weighted_total(self, scores: dict) -> float:
        total = 0.0
        for axis, weight in self.WEIGHTS.items():
            s = scores.get(axis, 0)
            total += s * weight
        # 100点満点に正規化
        return (total / self.MAX_SCORE) * 100
