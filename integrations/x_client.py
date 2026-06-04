"""
X (Twitter) 検索クライアント。
twikit（非公式内部API）でキーワード・ハッシュタグ検索する。
公式APIキー不要 — 通常の無料Xアカウントで認証。

セッションは data/x_session.json にキャッシュし、再ログイン不要。
"""

import asyncio
import os
from pathlib import Path

from config.settings import BASE_DIR, X_USERNAME, X_PASSWORD, X_SEARCH_QUERIES, X_RESULTS_PER_QUERY

SESSION_FILE = BASE_DIR / "data" / "x_session.json"


async def _get_client():
    """twikit クライアントを取得する（セッションキャッシュ対応）。"""
    import twikit
    client = twikit.Client(language="en-US")

    if SESSION_FILE.exists():
        client.load_cookies(str(SESSION_FILE))
    else:
        if not X_USERNAME or not X_PASSWORD:
            raise ValueError(
                "X_USERNAME / X_PASSWORD が未設定です。.env を確認してください。"
            )
        await client.login(auth_info_1=X_USERNAME, password=X_PASSWORD)
        SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        client.save_cookies(str(SESSION_FILE))
        print(f"[x] ログイン完了 → セッション保存: {SESSION_FILE}")

    return client


async def _search_tweets(queries: list[str], count_per_query: int) -> list[dict]:
    """非同期: 複数クエリでツイート検索して結果リストを返す。"""
    client = await _get_client()
    results = []

    for query in queries:
        try:
            tweets = await client.search_tweet(
                query, product="Top", count=count_per_query
            )
            for tweet in tweets:
                media_urls = []
                for m in tweet.media or []:
                    url = getattr(m, "url", None) or getattr(m, "media_url_https", None)
                    if url:
                        media_urls.append(str(url))

                results.append({
                    "id":            tweet.id,
                    "text":          tweet.text or "",
                    "author":        tweet.user.name if tweet.user else "",
                    "author_handle": tweet.user.screen_name if tweet.user else "",
                    "like_count":    tweet.favorite_count or 0,
                    "retweet_count": tweet.retweet_count or 0,
                    "url":           f"https://twitter.com/i/web/status/{tweet.id}",
                    "media_urls":    media_urls,
                    "query":         query,
                })
        except Exception as e:
            print(f"[x] 検索失敗 ({query!r}): {e}")

    return results


def fetch_food_tweets(
    queries: list[str] = None,
    count_per_query: int = None,
) -> list[dict]:
    """
    同期ラッパー。フード関連ツイートを収集して返す。

    Returns:
        list[dict]: {id, text, author, like_count, retweet_count, url, media_urls, query}
    """
    queries = queries or X_SEARCH_QUERIES
    count   = count_per_query or X_RESULTS_PER_QUERY
    return asyncio.run(_search_tweets(queries, count))


def tweet_to_candidate_dict(tweet: dict) -> dict:
    """twikit ツイート dict → candidates テーブル用 dict に変換する。"""
    return {
        "source":   "x",
        "title":    tweet["text"][:200],
        "url":      tweet["url"],
        "raw_data": {
            "id":            tweet["id"],
            "text":          tweet["text"],
            "author":        tweet["author"],
            "author_handle": tweet["author_handle"],
            "like_count":    tweet["like_count"],
            "retweet_count": tweet["retweet_count"],
            "media_urls":    tweet["media_urls"],
            "query":         tweet["query"],
        },
    }
