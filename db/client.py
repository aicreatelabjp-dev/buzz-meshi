"""
DB クライアント — PostgreSQL 専用（Docker nong-postgres コンテナ）。
psycopg2 を同期接続で使用。接続プールは簡易シングルトン方式。
"""

import json
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import psycopg2
import psycopg2.extras
from psycopg2.extensions import connection as PgConnection

from config.settings import DATABASE_URL

MIGRATIONS_DIR = Path(__file__).parent / "migrations"


# ── 接続 ──────────────────────────────────────────────────────────────────

def _connect() -> PgConnection:
    conn = psycopg2.connect(DATABASE_URL)
    conn.autocommit = False
    return conn


@contextmanager
def get_db():
    """同期DBコンテキストマネージャー。自動コミット/ロールバック付き。"""
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ── マイグレーション ───────────────────────────────────────────────────────

def migrate():
    with get_db() as conn:
        with conn.cursor() as cur:
            for migration_path in sorted(MIGRATIONS_DIR.glob("*.sql")):
                sql = migration_path.read_text(encoding="utf-8")
                cur.execute(sql)
    print(f"[db] migration complete → {DATABASE_URL.split('@')[-1]}")


# ── CRUD ヘルパー ─────────────────────────────────────────────────────────

def insert_candidate(source: str, title: str, url: str, raw_data: dict, candidate_id: str = None) -> str:
    cid = candidate_id or str(uuid.uuid4())
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO candidates (id, source, title, url, raw_data)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (id) DO NOTHING""",
                (cid, source, title, url, json.dumps(raw_data, ensure_ascii=False)),
            )
    return cid


def update_candidate_score(cid: str, score: float, breakdown: dict, status: str = "scored") -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """UPDATE candidates
                   SET score=%s, score_breakdown=%s, status=%s
                   WHERE id=%s""",
                (score, json.dumps(breakdown, ensure_ascii=False), status, cid),
            )


def get_candidates(status: str = "scored", limit: int = 20) -> list[dict]:
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT * FROM candidates WHERE status=%s ORDER BY score DESC LIMIT %s",
                (status, limit),
            )
            return [dict(r) for r in cur.fetchall()]


def insert_recipe(candidate_id: str, data: dict) -> str:
    rid = str(uuid.uuid4())
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO recipes
                   (id, candidate_id, title_ja, ingredients, steps,
                    cooking_time, cost_estimate, difficulty, buzz_score, buzz_rank)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    rid,
                    candidate_id,
                    data["title_ja"],
                    json.dumps(data.get("ingredients", []), ensure_ascii=False),
                    json.dumps(data.get("steps", []), ensure_ascii=False),
                    data.get("cooking_time"),
                    data.get("cost_estimate"),
                    data.get("difficulty"),
                    json.dumps(data.get("buzz_score", {}), ensure_ascii=False),
                    data.get("buzz_rank"),
                ),
            )
    return rid


def get_recipe(recipe_id: str) -> dict | None:
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM recipes WHERE id=%s", (recipe_id,))
            row = cur.fetchone()
    if not row:
        return None
    r = dict(row)
    # JSONB は psycopg2 が自動でパース済みだが念のため確認
    for field in ("ingredients", "steps", "buzz_score"):
        if isinstance(r.get(field), str):
            r[field] = json.loads(r[field])
    return r


def insert_article(recipe_id: str, writer: str, data: dict) -> str:
    aid = str(uuid.uuid4())
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO articles
                   (id, recipe_id, writer, title, body, meta_description,
                    tags, image_urls, persona_qa_score, persona_qa_attempts)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    aid,
                    recipe_id,
                    writer,
                    data["title"],
                    data["body"],
                    data.get("meta_description"),
                    json.dumps(data.get("tags", []), ensure_ascii=False),
                    json.dumps(data.get("image_urls", []), ensure_ascii=False),
                    data.get("persona_qa_score"),
                    data.get("persona_qa_attempts", 1),
                ),
            )
    return aid


def update_article(aid: str, **fields) -> None:
    if not fields:
        return
    # JSONB フィールドはシリアライズ
    json_fields = {"tags", "image_urls"}
    sanitized = {}
    for k, v in fields.items():
        if k in json_fields and isinstance(v, (list, dict)):
            sanitized[k] = json.dumps(v, ensure_ascii=False)
        else:
            sanitized[k] = v

    set_clause = ", ".join(f"{k}=%s" for k in sanitized)
    values = list(sanitized.values()) + [aid]
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(f"UPDATE articles SET {set_clause} WHERE id=%s", values)


def get_articles(status: str, limit: int = 50) -> list[dict]:
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                "SELECT * FROM articles WHERE status=%s ORDER BY created_at DESC LIMIT %s",
                (status, limit),
            )
            rows = cur.fetchall()
    result = []
    for r in rows:
        d = dict(r)
        for field in ("tags", "image_urls"):
            if isinstance(d.get(field), str):
                d[field] = json.loads(d[field])
        result.append(d)
    return result


def get_approval_queue() -> list[dict]:
    return get_articles("pending_approval")


def get_latest_published_article() -> dict | None:
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, title, published_at
                FROM articles
                WHERE published_at IS NOT NULL
                ORDER BY published_at DESC
                LIMIT 1
                """
            )
            row = cur.fetchone()
    return dict(row) if row else None


def get_articles_pending_x_post(limit: int = 20) -> list[dict]:
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT *
                FROM articles
                WHERE published_at IS NOT NULL
                  AND x_posted_at IS NULL
                  AND wp_post_id IS NOT NULL
                ORDER BY published_at ASC
                LIMIT %s
                """,
                (limit,),
            )
            rows = cur.fetchall()

    result = []
    for row in rows:
        article = dict(row)
        for field in ("tags", "image_urls"):
            if isinstance(article.get(field), str):
                article[field] = json.loads(article[field])
        result.append(article)
    return result


def mark_article_x_posted(article_id: str) -> None:
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE articles
                SET x_posted_at = %s
                WHERE id = %s
                """,
                (datetime.now().isoformat(), article_id),
            )
