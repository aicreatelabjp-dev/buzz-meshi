"""
Writer QA エージェント。
生成された記事のペルソナ一貫性を Claude Sonnet 4.6 で採点し、
スコア < 7.0 の場合は Writer に再生成を依頼する（最大3回）。
"""

import json

from agents.base_agent import BaseAgent
from config.prompts import WRITER_QA_SYSTEM, WRITER_QA_USER
from config.settings import WRITER_QA_PASS_SCORE, WRITER_QA_MAX_RETRIES
from db.client import get_db, update_article
from utils.llm_client import make_client


_WRITER_PERSONA_DESCRIPTIONS = {
    "bazurin": (
        "バズりん（BAZURIN）: 22歳・元バリスタのTikToker。"
        "テンション高め・Z世代語（ガチで/ヤバい/え待って）・絵文字多め。"
        "SNS映え・意外性重視の切り口。"
    ),
    "tsurumi": (
        "鶴見まこと（TSURUMI MAKOTO）: 38歳・料理研究家。"
        "丁寧語（です/ます調）・科学的根拠の解説あり。"
        "「ポイントは」「ここが美味しさの秘訣」等のプロ言葉。"
    ),
    "komachi": (
        "こまちママ（KOMACHI MAMA）: 34歳・ワーキングマザー。"
        "共感ベース・「疲れた日でも〜」「子どもがおかわり」等の実体験フレーズ。"
        "時短・コスパ・子どもウケを前面に出す。"
    ),
}


class WriterQAAgent(BaseAgent):
    name = "writer_qa"

    def __init__(self):
        super().__init__()
        self.llm = make_client("writer_qa")

    def check(self, article_id: str) -> dict:
        """記事1件のQAスコアを返す（DB更新なし）。テスト用。"""
        article = self._get_article(article_id)
        if not article:
            return {"error": f"article_id={article_id} not found"}
        return self._score(article)

    def run_with_retry(self, article_id: str) -> bool:
        """
        QAチェックを実施し、不合格なら Writer に再生成を依頼する。
        最大 WRITER_QA_MAX_RETRIES 回まで。合格なら True を返す。
        """
        article = self._get_article(article_id)
        if not article:
            return False

        for attempt in range(1, WRITER_QA_MAX_RETRIES + 1):
            result = self._score(article)
            total = result.get("total", 0)
            passed = result.get("pass", False)

            update_article(
                article_id,
                persona_qa_score=total,
                persona_qa_attempts=attempt,
            )

            self.logger.info(
                f"QA [{article['writer']}] attempt={attempt} score={total} "
                f"{'✓' if passed else '✗'}"
            )

            if passed:
                return True

            if attempt < WRITER_QA_MAX_RETRIES:
                feedback = result.get("feedback", "")
                self.logger.info(f"再生成要求: {feedback[:80]}")
                new_article_id = self._regenerate(article, feedback)
                if new_article_id:
                    article_id = new_article_id
                    article = self._get_article(article_id)
                    if not article:
                        break

        # 最大リトライ到達 → Producerへ通知（ステータスを qa_failed に）
        update_article(article_id, status="qa_failed")
        self.logger.warning(f"QA 最大リトライ到達: article_id={article_id[:8]}")
        return False

    def _score(self, article: dict) -> dict:
        writer_id = article.get("writer", "")
        persona_desc = _WRITER_PERSONA_DESCRIPTIONS.get(writer_id, "")

        from utils.knowledge_loader import load_writer_persona
        try:
            persona_data = load_writer_persona(writer_id)
            persona_name = persona_data.get("name", writer_id)
        except Exception:
            persona_name = writer_id

        user_prompt = WRITER_QA_USER.format(
            writer_name=persona_name,
            writer_persona=writer_id,
            persona_description=persona_desc,
            article_body=article.get("body", "")[:3000],
        )

        result = self.llm.complete_json(
            system=WRITER_QA_SYSTEM,
            user=user_prompt,
            temperature=0.2,
            max_tokens=512,
        )

        scores = result.get("scores", {})
        values = list(scores.values())
        avg = round(sum(values) / len(values), 1) if values else 0.0
        result["total"] = avg
        result["pass"] = avg >= WRITER_QA_PASS_SCORE
        return result

    def _regenerate(self, article: dict, feedback: str) -> str | None:
        """Writerに再生成を依頼し、新しいarticle_idを返す。"""
        from agents.writer.base_writer import get_writer
        writer = get_writer(article["writer"])

        # フィードバックをシステムプロンプトに追加
        original_system = writer.system_prompt
        writer.system_prompt = (
            original_system +
            f"\n\n## 前回の品質チェックフィードバック\n{feedback}\n"
            "上記フィードバックを踏まえて、より強くペルソナを出した記事を書いてください。"
        )

        new_article_id = writer.run_single(article["recipe_id"])
        writer.system_prompt = original_system  # 元に戻す
        return new_article_id

    @staticmethod
    def _get_article(article_id: str) -> dict | None:
        import psycopg2.extras
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute("SELECT * FROM articles WHERE id = %s", (article_id,))
                row = cur.fetchone()
        return dict(row) if row else None
