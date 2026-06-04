"""
Researcher エージェント。
Reddit + YouTube + X + Instagram から海外バズ料理候補を収集し、
candidates テーブルに保存する。
1日1回実行（cron）で30〜50件を目標に収集する。
"""

import hashlib

import psycopg2.extras

from agents.base_agent import BaseAgent
from db.client import insert_candidate, get_db
from integrations.reddit_client import fetch_all_subreddits, post_to_candidate_dict
from integrations.youtube_client import fetch_all_queries, video_to_candidate_dict


class ResearcherAgent(BaseAgent):
    name = "researcher"

    def execute(self) -> bool:
        total = 0
        total += self._collect_reddit()
        total += self._collect_youtube()
        total += self._collect_x()
        total += self._collect_instagram()
        self.logger.info(f"収集完了: 新規 {total} 件")
        return total > 0

    # ── Reddit ────────────────────────────────────────────────────────────

    def _collect_reddit(self) -> int:
        self.logger.info("Reddit 収集開始...")
        try:
            posts = fetch_all_subreddits()
        except Exception as e:
            self.logger.warning(f"Reddit 収集失敗（スキップ）: {e}")
            return 0

        count = 0
        for post in posts:
            if self._is_food_related(post.title):
                candidate = post_to_candidate_dict(post)
                cid = self._stable_id("reddit", post.id)
                if not self._candidate_exists(cid):
                    insert_candidate(
                        source=candidate["source"],
                        title=candidate["title"],
                        url=candidate["url"],
                        raw_data=candidate["raw_data"],
                        candidate_id=cid,
                    )
                    count += 1

        self.logger.info(f"Reddit: {count} 件追加")
        return count

    # ── YouTube ───────────────────────────────────────────────────────────

    def _collect_youtube(self) -> int:
        self.logger.info("YouTube 収集開始...")
        try:
            videos = fetch_all_queries()
        except Exception as e:
            self.logger.warning(f"YouTube 収集失敗（スキップ）: {e}")
            return 0

        count = 0
        for video in videos:
            candidate = video_to_candidate_dict(video)
            cid = self._stable_id("youtube", video.video_id)
            if not self._candidate_exists(cid):
                insert_candidate(
                    source=candidate["source"],
                    title=candidate["title"],
                    url=candidate["url"],
                    raw_data=candidate["raw_data"],
                    candidate_id=cid,
                )
                count += 1

        self.logger.info(f"YouTube: {count} 件追加")
        return count

    # ── X (Twitter) ───────────────────────────────────────────────────────

    def _collect_x(self) -> int:
        self.logger.info("X 収集開始...")
        try:
            from integrations.x_client import fetch_food_tweets, tweet_to_candidate_dict
            tweets = fetch_food_tweets()
        except Exception as e:
            self.logger.warning(f"X 収集失敗（スキップ）: {e}")
            return 0

        count = 0
        for tweet in tweets:
            # いいね数フィルタ: 1000未満は低品質としてスキップ
            if tweet.get("like_count", 0) < 1000:
                continue
            if not self._is_food_related(tweet.get("text", "")):
                continue

            from integrations.x_client import tweet_to_candidate_dict
            candidate = tweet_to_candidate_dict(tweet)
            cid = self._stable_id("x", tweet["id"])
            if not self._candidate_exists(cid):
                insert_candidate(
                    source=candidate["source"],
                    title=candidate["title"],
                    url=candidate["url"],
                    raw_data=candidate["raw_data"],
                    candidate_id=cid,
                )
                count += 1

        self.logger.info(f"X: {count} 件追加")
        return count

    # ── Instagram ─────────────────────────────────────────────────────────

    def _collect_instagram(self) -> int:
        self.logger.info("Instagram 収集開始...")
        try:
            from integrations.instagram_client import fetch_hashtag_posts, ig_post_to_candidate_dict
            posts = fetch_hashtag_posts()
        except Exception as e:
            self.logger.warning(f"Instagram 収集失敗（スキップ）: {e}")
            return 0

        count = 0
        for post in posts:
            # いいね数フィルタ: 5000未満はスキップ
            if post.get("like_count", 0) < 5000:
                continue

            from integrations.instagram_client import ig_post_to_candidate_dict
            candidate = ig_post_to_candidate_dict(post)
            cid = self._stable_id("instagram", post["id"])
            if not self._candidate_exists(cid):
                insert_candidate(
                    source=candidate["source"],
                    title=candidate["title"],
                    url=candidate["url"],
                    raw_data=candidate["raw_data"],
                    candidate_id=cid,
                )
                count += 1

        self.logger.info(f"Instagram: {count} 件追加")
        return count

    # ── ユーティリティ ────────────────────────────────────────────────────

    @staticmethod
    def _stable_id(source: str, original_id: str) -> str:
        """ソース+元IDから一意なIDを生成（冪等挿入用）。"""
        return hashlib.md5(f"{source}:{original_id}".encode()).hexdigest()

    @staticmethod
    def _candidate_exists(cid: str) -> bool:
        """candidates テーブルに指定IDが存在するか確認する（psycopg2対応）。"""
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT id FROM candidates WHERE id = %s", (cid,))
                return cur.fetchone() is not None

    @staticmethod
    def _is_food_related(text: str) -> bool:
        """テキストが食べ物関連かざっくり判定する（非LLM・高速フィルタ）。"""
        keywords = [
            "food", "recipe", "eat", "cook", "meal", "snack", "burger", "pizza",
            "pasta", "ramen", "rice", "chicken", "beef", "pork", "cheese", "egg",
            "chocolate", "cake", "bread", "sauce", "noodle", "soup", "steak",
            "sandwich", "taco", "sushi", "fried", "baked", "roast", "grilled",
            "mukbang", "foodie", "yummy", "delicious", "tasty",
        ]
        text_lower = text.lower()
        return any(kw in text_lower for kw in keywords)
