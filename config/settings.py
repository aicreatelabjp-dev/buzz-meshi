import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env", override=True)

# ── ディレクトリ ───────────────────────────────────────────────────────────
BASE_DIR      = Path(__file__).parent.parent
DATA_DIR      = BASE_DIR / "data"
KNOWLEDGE_DIR = BASE_DIR / "knowledge"

# ── API キー ──────────────────────────────────────────────────────────────
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")

# Reddit は公開 JSON API を使用（API キー不要）
# User-Agent のみ設定（Reddit 利用規約: ボット名とバージョンを含めること）
REDDIT_USER_AGENT = os.getenv("REDDIT_USER_AGENT", "buzz-meshi/1.0 (automated food curation)")

YOUTUBE_API_KEY = os.getenv("YOUTUBE_API_KEY", "")
FAL_KEY         = os.getenv("FAL_AI_API_KEY", "") or os.getenv("FAL_KEY", "")

# ── X (Twitter) 非公式スクレイピング（twikit） ───────────────────────────
X_USERNAME = os.getenv("X_USERNAME", "")
X_PASSWORD = os.getenv("X_PASSWORD", "")
XMCP_URL   = os.getenv("XMCP_URL", "http://127.0.0.1:8002/mcp")
ENABLE_X_POSTING = os.getenv("ENABLE_X_POSTING", "0").strip().lower() in {"1", "true", "yes", "on"}

# ── Instagram 非公式スクレイピング（instagrapi） ─────────────────────────
IG_USERNAME = os.getenv("IG_USERNAME", "")
IG_PASSWORD = os.getenv("IG_PASSWORD", "")

WP_SITE_URL     = os.getenv("WP_SITE_URL", "")
WP_USERNAME     = os.getenv("WP_USERNAME", "")
WP_APP_PASSWORD = os.getenv("WP_APP_PASSWORD", "")

DISCORD_BOT_TOKEN  = os.getenv("DISCORD_BOT_TOKEN", "")
_discord_channel_raw = os.getenv("DISCORD_CHANNEL_ID", "0")
DISCORD_CHANNEL_ID = int(_discord_channel_raw) if _discord_channel_raw.isdigit() else 0

# ── DB (PostgreSQL) ───────────────────────────────────────────────────────
DATABASE_URL = os.getenv("DATABASE_URL", "")

# ── モデル設定（エージェント別） ──────────────────────────────────────────
MODELS = {
    # 高精度（Sonnet 4.6）
    "analyzer":   {"provider": "anthropic", "model": "claude-sonnet-4-6"},
    "producer":   {"provider": "anthropic", "model": "claude-sonnet-4-6"},
    "writer":     {"provider": "anthropic", "model": "claude-sonnet-4-6"},
    "writer_qa":  {"provider": "anthropic", "model": "claude-sonnet-4-6"},
    # 高速軽量（Haiku 4.5）
    "researcher": {"provider": "anthropic", "model": "claude-haiku-4-5-20251001"},
    "cheff":      {"provider": "anthropic", "model": "claude-haiku-4-5-20251001"},
    "imager":     {"provider": "anthropic", "model": "claude-haiku-4-5-20251001"},
}

# ── BUZZスコア設定 ────────────────────────────────────────────────────────
BUZZ_SCORE_AXES = ["calorie", "taste", "easy", "photogenic", "addictive", "value"]

BUZZ_TIER_THRESHOLDS = {
    "テラ": 9,
    "ギガ": 7,
    "メガ": 4,
    "ノーマル": 0,
}

BUZZ_RANK_THRESHOLDS = {
    "テラ BUZZ MESHI!!!!": 9.0,
    "ギガ BUZZ MESHI!!!":  7.0,
    "メガ BUZZ MESHI!!":   4.0,
    "BUZZ MESHI":          0.0,
}

# ── パイプライン設定 ──────────────────────────────────────────────────────
ANALYZER_PASS_SCORE      = 75.0    # Analyzer合格スコア（100点満点）
WRITER_QA_PASS_SCORE     = 7.0     # Writer QA合格スコア（10点満点）
WRITER_QA_MAX_RETRIES    = 3       # QA再生成最大回数
DISCORD_AUTO_APPROVE_H   = 24      # Discord未レビュー自動承認時間（時）
MAX_CONSECUTIVE_ERRORS   = 3       # 連続エラー上限

# ── Reddit収集設定 ────────────────────────────────────────────────────────
PUBLISH_MIN_INTERVAL_MIN = int(os.getenv("PUBLISH_MIN_INTERVAL_MIN", "20"))

REDDIT_SUBREDDITS = ["food", "FoodPorn", "GifRecipes", "StupidFood"]
REDDIT_POST_LIMIT = 25             # サブレディットあたり取得件数
REDDIT_TIME_FILTER = "week"        # hot / week / month

# ── YouTube収集設定 ───────────────────────────────────────────────────────
YOUTUBE_SEARCH_QUERIES = [
    "viral food recipe shorts",
    "midnight snack recipe",
    "guilty pleasure food",
    "food tiktok recipe",
]
YOUTUBE_MAX_RESULTS = 10

# ── X (Twitter) 収集設定 ─────────────────────────────────────────────────
X_SEARCH_QUERIES = [
    "viral food recipe",
    "midnight snack guilty pleasure",
    "#foodtiktok recipe",
    "#viralrecipe",
    "oversized food mukbang",
    "cursed food combination",
]
X_RESULTS_PER_QUERY = 20

# ── Instagram 収集設定 ────────────────────────────────────────────────────
IG_HASHTAGS = [
    "viralrecipe",
    "midnightsnack",
    "foodtiktok",
    "guiltyfood",
    "mukbang",
    "easyrecipe",
    "foodie",
]
IG_POSTS_PER_TAG = 10
