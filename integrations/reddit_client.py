"""
Reddit 公開 JSON クライアント（認証不要）。
PRAW / API キー不要。Reddit の公開 JSON エンドポイントを直接叩く。

URL 形式: https://www.reddit.com/r/{subreddit}/top.json?t=week&limit=25
User-Agent のみ必要（Reddit の利用規約に準拠）。

コスト: 完全無料。レート制限: ~60 req/分（requests ライブラリのみ使用）。
"""

import time
from dataclasses import dataclass

import requests

from config.settings import (
    REDDIT_USER_AGENT,
    REDDIT_SUBREDDITS,
    REDDIT_POST_LIMIT,
    REDDIT_TIME_FILTER,
)

_BASE = "https://www.reddit.com"
_SESSION = requests.Session()
_SESSION.headers.update({
    "User-Agent": REDDIT_USER_AGENT,
    "Accept": "application/json",
})


@dataclass
class RedditPost:
    id: str
    title: str
    url: str
    permalink: str
    subreddit: str
    score: int
    num_comments: int
    selftext: str
    is_video: bool
    thumbnail: str


def fetch_top_posts(
    subreddit_name: str,
    limit: int = None,
    time_filter: str = None,
) -> list[RedditPost]:
    """指定サブレディットの Top 投稿を公開 JSON API で取得する。"""
    limit      = limit       or REDDIT_POST_LIMIT
    time_filter = time_filter or REDDIT_TIME_FILTER

    url = f"{_BASE}/r/{subreddit_name}/top.json"
    params = {"t": time_filter, "limit": limit, "raw_json": 1}

    resp = _SESSION.get(url, params=params, timeout=15)
    resp.raise_for_status()
    data = resp.json()

    posts: list[RedditPost] = []
    for child in data.get("data", {}).get("children", []):
        d = child.get("data", {})
        thumbnail = d.get("thumbnail", "")
        if thumbnail in ("self", "default", "nsfw", "spoiler", ""):
            thumbnail = ""
        posts.append(RedditPost(
            id=d.get("id", ""),
            title=d.get("title", ""),
            url=d.get("url", ""),
            permalink=f"https://reddit.com{d.get('permalink', '')}",
            subreddit=subreddit_name,
            score=int(d.get("score", 0)),
            num_comments=int(d.get("num_comments", 0)),
            selftext=(d.get("selftext") or "")[:500],
            is_video=bool(d.get("is_video", False)),
            thumbnail=thumbnail,
        ))

    return posts


def fetch_all_subreddits(
    subreddits: list[str] = None,
    limit: int = None,
    time_filter: str = None,
) -> list[RedditPost]:
    """設定済みサブレディットから全投稿を収集し、重複排除・スコア降順で返す。"""
    subreddits = subreddits or REDDIT_SUBREDDITS
    seen_ids: set[str] = set()
    all_posts: list[RedditPost] = []

    for sr in subreddits:
        try:
            posts = fetch_top_posts(sr, limit=limit, time_filter=time_filter)
            for post in posts:
                if post.id not in seen_ids:
                    seen_ids.add(post.id)
                    all_posts.append(post)
            # 連続リクエストのレート制限対策（1秒待機）
            time.sleep(1.0)
        except Exception as e:
            print(f"[reddit] r/{sr} 取得失敗: {e}")

    all_posts.sort(key=lambda p: p.score, reverse=True)
    return all_posts


def post_to_candidate_dict(post: RedditPost) -> dict:
    """RedditPost を candidates テーブル用の dict に変換する。"""
    return {
        "source": "reddit",
        "title": post.title,
        "url": post.permalink,
        "raw_data": {
            "reddit_id": post.id,
            "subreddit": post.subreddit,
            "score": post.score,
            "num_comments": post.num_comments,
            "selftext": post.selftext,
            "is_video": post.is_video,
            "thumbnail": post.thumbnail,
            "image_url": post.url if post.url.endswith((".jpg", ".jpeg", ".png", ".gif")) else "",
        },
    }
