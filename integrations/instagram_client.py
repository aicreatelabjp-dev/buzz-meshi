"""
Instagram 非公式スクレイピングクライアント。
instagrapi でハッシュタグ検索 → バズレシピ候補を取得する。
公式APIキー不要 — 通常の無料Instagramアカウントで認証。

セッション設定は data/ig_session.json にキャッシュし、再ログイン不要。
"""

import os
from pathlib import Path

from config.settings import BASE_DIR, IG_USERNAME, IG_PASSWORD, IG_HASHTAGS, IG_POSTS_PER_TAG

SESSION_FILE = BASE_DIR / "data" / "ig_session.json"


def _get_client():
    """instagrapi クライアントを取得する（セッションキャッシュ対応）。"""
    from instagrapi import Client
    from instagrapi.exceptions import LoginRequired, BadPassword

    cl = Client()
    cl.delay_range = [2, 5]  # レート制限対策: リクエスト間に2〜5秒の遅延

    if SESSION_FILE.exists():
        cl.load_settings(str(SESSION_FILE))
        try:
            cl.get_timeline_feed()  # セッション有効性チェック
        except LoginRequired:
            print("[instagram] セッション期限切れ → 再ログイン")
            SESSION_FILE.unlink(missing_ok=True)
            return _get_client()
    else:
        if not IG_USERNAME or not IG_PASSWORD:
            raise ValueError(
                "IG_USERNAME / IG_PASSWORD が未設定です。.env を確認してください。"
            )
        cl.login(IG_USERNAME, IG_PASSWORD)
        SESSION_FILE.parent.mkdir(parents=True, exist_ok=True)
        cl.dump_settings(str(SESSION_FILE))
        print(f"[instagram] ログイン完了 → セッション保存: {SESSION_FILE}")

    return cl


def fetch_hashtag_posts(
    hashtags: list[str] = None,
    count_per_tag: int = None,
) -> list[dict]:
    """
    ハッシュタグ別にトップ投稿を取得して候補リストを返す。

    Returns:
        list[dict]: {id, caption, like_count, comment_count, url, image_url, video_url, hashtag}
    """
    hashtags = hashtags or IG_HASHTAGS
    count    = count_per_tag or IG_POSTS_PER_TAG

    cl = _get_client()
    results = []

    for tag in hashtags:
        try:
            medias = cl.hashtag_medias_top(tag, amount=count)
            for m in medias:
                results.append({
                    "id":            str(m.pk),
                    "caption":       m.caption_text or "",
                    "like_count":    m.like_count or 0,
                    "comment_count": m.comment_count or 0,
                    "url":           f"https://www.instagram.com/p/{m.code}/",
                    "image_url":     str(m.thumbnail_url or ""),
                    "video_url":     str(m.video_url) if m.video_url else "",
                    "hashtag":       tag,
                })
        except Exception as e:
            print(f"[instagram] 取得失敗 (#{tag}): {e}")

    return results


def ig_post_to_candidate_dict(post: dict) -> dict:
    """Instagram 投稿 dict → candidates テーブル用 dict に変換する。"""
    # キャプションをタイトルに（最初の改行まで or 200字）
    caption = post["caption"]
    title   = caption.split("\n")[0][:200] if caption else f"Instagram #{post['hashtag']}"

    return {
        "source":   "instagram",
        "title":    title,
        "url":      post["url"],
        "raw_data": {
            "id":            post["id"],
            "caption":       post["caption"],
            "like_count":    post["like_count"],
            "comment_count": post["comment_count"],
            "image_url":     post["image_url"],
            "video_url":     post["video_url"],
            "hashtag":       post["hashtag"],
        },
    }
