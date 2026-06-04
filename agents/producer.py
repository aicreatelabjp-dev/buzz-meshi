"""
Producer エージェント。
パイプライン全体の指揮者。
approved candidates → Cheff → Imager → Writer（ローテーション） → WriterQA → Discord承認キューへ送信。
"""

import itertools
import json

from agents.base_agent import BaseAgent
from agents.cheff import CheffAgent
from agents.imager import ImagerAgent
from agents.writer.base_writer import get_writer
from agents.writer_qa import WriterQAAgent
from db.client import (
    get_candidates,
    get_articles,
    insert_article,
    update_article,
    update_candidate_score,
    get_recipe,
)
from datetime import datetime


_WRITER_ROTATION = itertools.cycle(["bazurin", "tsurumi", "komachi"])


class ProducerAgent(BaseAgent):
    name = "producer"

    def __init__(self):
        super().__init__()
        self.cheff = CheffAgent()
        self.imager = ImagerAgent()
        self.qa = WriterQAAgent()

    def execute(self) -> bool:
        return self.run(dry_run=False)

    def run(self, dry_run: bool = False) -> bool:
        candidates = get_candidates(status="approved", limit=10)
        if not candidates:
            self.logger.info("処理対象の approved candidates なし")
            return True

        count = 0
        for cand in candidates:
            try:
                ok = self._process_candidate(cand, dry_run=dry_run)
                if ok:
                    count += 1
            except Exception as e:
                self.logger.warning(f"パイプライン失敗 [{cand['id'][:8]}]: {e}")

        self.logger.info(f"Producer 完了: {count} 記事をキューに送信")
        return True

    def run_batch(self, count: int = 5) -> int:
        """バッチ実行: 最大 count 件の記事を生成してDiscord承認キューへ送る。"""
        candidates = get_candidates(status="approved", limit=count)
        generated = 0
        for cand in candidates:
            try:
                ok = self._process_candidate(cand, dry_run=False)
                if ok:
                    generated += 1
            except Exception as e:
                self.logger.warning(f"バッチ失敗 [{cand['id'][:8]}]: {e}")
        self.logger.info(f"バッチ完了: {generated} / {len(candidates)} 件生成")
        return generated

    def _process_candidate(self, cand: dict, dry_run: bool = False) -> bool:
        cid = cand["id"]
        self.logger.info(f"処理開始: [{cid[:8]}] {cand['title'][:40]}")

        # Step 1: Cheff → レシピ生成
        recipe_id = self.cheff.run_single(cid, cand=cand)
        if not recipe_id:
            self.logger.warning(f"レシピ生成失敗: {cid[:8]}")
            return False

        # Step 2: Imager → 画像生成
        image_urls: list[str] = []
        if not dry_run:
            try:
                image_urls = self.imager.run_single(recipe_id)
            except Exception as e:
                self.logger.warning(f"画像生成失敗（続行）: {e}")

        # Step 3: Writer（ローテーション）→ 記事生成
        writer_id = next(_WRITER_ROTATION)
        writer = get_writer(writer_id)
        article_id = writer.run_single(recipe_id)
        if not article_id:
            self.logger.warning(f"記事生成失敗: {recipe_id[:8]}")
            return False

        # 画像URLを記事に保存
        if image_urls:
            update_article(article_id, image_urls=json.dumps(image_urls))

        # Step 4: Writer QA → ペルソナチェック
        qa_passed = self.qa.run_with_retry(article_id)
        if not qa_passed:
            self.logger.warning(f"QA 不合格（producer通知済み）: {article_id[:8]}")
            return False

        # Step 5: Discord 承認キューへ
        if not dry_run:
            self._enqueue_for_approval(article_id)
        else:
            self.logger.info(f"[dry-run] Discord送信スキップ: {article_id[:8]}")
            update_article(article_id, status="approved")

        # candidates を recipe_created に更新
        update_candidate_score(
            cid,
            score=cand.get("score", 0),
            breakdown=cand.get("score_breakdown") if isinstance(cand.get("score_breakdown"), dict) else json.loads(cand.get("score_breakdown") or "{}"),
            status="recipe_created",
        )

        return True

    def _enqueue_for_approval(self, article_id: str) -> None:
        """記事を Discord 承認キューに追加し、ステータスを pending_approval に変更。"""
        now = datetime.now().isoformat()
        update_article(
            article_id,
            status="pending_approval",
            queued_at=now,
        )

        # Discord Bot が拾えるように approval_queue.json にも追記
        queue_path = self.approval_queue_path
        if queue_path.exists():
            queue = self.load_json(queue_path)
        else:
            queue = []

        article = self._get_article_summary(article_id)
        queue.append({
            "article_id": article_id,
            "queued_at": now,
            "title": article.get("title", ""),
            "writer": article.get("writer", ""),
            "buzz_rank": article.get("buzz_rank", ""),
        })
        self.save_json(queue_path, queue)
        self.logger.info(f"Discord承認キュー追加: {article_id[:8]}")

    @staticmethod
    def _get_article_summary(article_id: str) -> dict:
        import psycopg2.extras
        from db.client import get_db
        with get_db() as conn:
            with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
                cur.execute(
                    "SELECT a.*, r.buzz_rank FROM articles a "
                    "LEFT JOIN recipes r ON a.recipe_id = r.id "
                    "WHERE a.id = %s",
                    (article_id,),
                )
                row = cur.fetchone()
        return dict(row) if row else {}
