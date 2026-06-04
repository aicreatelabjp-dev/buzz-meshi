"""
YouTube Data API v3 クライアント。
viral food 系のショート動画・レシピ動画を検索して候補リストとして返す。
"""

from dataclasses import dataclass

from googleapiclient.discovery import build

from config.settings import (
    YOUTUBE_API_KEY,
    YOUTUBE_SEARCH_QUERIES,
    YOUTUBE_MAX_RESULTS,
)


@dataclass
class YouTubeVideo:
    video_id: str
    title: str
    description: str
    channel_title: str
    published_at: str
    thumbnail_url: str
    view_count: int
    like_count: int
    duration: str


def _get_youtube_service():
    return build("youtube", "v3", developerKey=YOUTUBE_API_KEY)


def search_food_videos(
    query: str,
    max_results: int = None,
    video_duration: str = "short",  # short=4分以内（Shorts向け）
) -> list[YouTubeVideo]:
    """クエリで食料系動画を検索し、視聴数でソートして返す。"""
    max_results = max_results or YOUTUBE_MAX_RESULTS
    service = _get_youtube_service()

    search_resp = service.search().list(
        part="snippet",
        q=query,
        type="video",
        videoDuration=video_duration,
        maxResults=max_results,
        relevanceLanguage="en",
        order="viewCount",
    ).execute()

    video_ids = [item["id"]["videoId"] for item in search_resp.get("items", [])]
    if not video_ids:
        return []

    stats_resp = service.videos().list(
        part="statistics,contentDetails,snippet",
        id=",".join(video_ids),
    ).execute()

    videos = []
    for item in stats_resp.get("items", []):
        snippet = item.get("snippet", {})
        stats = item.get("statistics", {})
        content = item.get("contentDetails", {})

        videos.append(YouTubeVideo(
            video_id=item["id"],
            title=snippet.get("title", ""),
            description=snippet.get("description", "")[:300],
            channel_title=snippet.get("channelTitle", ""),
            published_at=snippet.get("publishedAt", ""),
            thumbnail_url=snippet.get("thumbnails", {}).get("high", {}).get("url", ""),
            view_count=int(stats.get("viewCount", 0)),
            like_count=int(stats.get("likeCount", 0)),
            duration=content.get("duration", ""),
        ))

    videos.sort(key=lambda v: v.view_count, reverse=True)
    return videos


def fetch_all_queries(
    queries: list[str] = None,
    max_results: int = None,
) -> list[YouTubeVideo]:
    """設定済みクエリ全てを検索し、重複排除・視聴数降順で返す。"""
    queries = queries or YOUTUBE_SEARCH_QUERIES
    seen_ids: set[str] = set()
    all_videos: list[YouTubeVideo] = []

    for query in queries:
        try:
            videos = search_food_videos(query, max_results=max_results)
            for v in videos:
                if v.video_id not in seen_ids:
                    seen_ids.add(v.video_id)
                    all_videos.append(v)
        except Exception as e:
            print(f"[youtube] query='{query}' 取得失敗: {e}")

    all_videos.sort(key=lambda v: v.view_count, reverse=True)
    return all_videos


def video_to_candidate_dict(video: YouTubeVideo) -> dict:
    """YouTubeVideo を candidates テーブル用の dict に変換する。"""
    return {
        "source": "youtube",
        "title": video.title,
        "url": f"https://www.youtube.com/shorts/{video.video_id}",
        "raw_data": {
            "video_id": video.video_id,
            "channel": video.channel_title,
            "description": video.description,
            "view_count": video.view_count,
            "like_count": video.like_count,
            "published_at": video.published_at,
            "thumbnail_url": video.thumbnail_url,
            "duration": video.duration,
        },
    }
