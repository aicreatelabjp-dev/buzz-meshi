"""
WordPress REST API クライアント。
記事の作成・更新・画像アップロード・公開ステータス管理を担う。
"""

import base64
import json
import mimetypes
from pathlib import Path

import markdown as md_lib
import requests

from config.settings import WP_SITE_URL, WP_USERNAME, WP_APP_PASSWORD
from utils.slugger import generate_english_slug


class WordPressClient:
    def __init__(self):
        creds = f"{WP_USERNAME}:{WP_APP_PASSWORD}"
        token = base64.b64encode(creds.encode()).decode()
        self.headers = {
            "Authorization": f"Basic {token}",
            "Content-Type": "application/json",
        }
        self.base_url = WP_SITE_URL.rstrip("/") + "/wp-json/wp/v2"
        self.session = requests.Session()
        self.session.trust_env = False

    def _get(self, path: str, params: dict = None) -> dict | list:
        resp = self.session.get(
            f"{self.base_url}{path}",
            headers=self.headers,
            params=params,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def _post(self, path: str, data: dict) -> dict:
        resp = self.session.post(
            f"{self.base_url}{path}",
            headers=self.headers,
            data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    def _patch(self, path: str, data: dict) -> dict:
        resp = self.session.patch(
            f"{self.base_url}{path}",
            headers=self.headers,
            data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()

    # ── 疎通確認 ──────────────────────────────────────────────────────────

    def ping(self) -> bool:
        try:
            self._get("/posts", {"per_page": 1})
            return True
        except Exception:
            return False

    # ── メディアアップロード ───────────────────────────────────────────────

    def upload_image(self, image_path: Path | str, filename: str = None) -> int:
        """ローカル画像ファイルをアップロードしてメディアIDを返す。"""
        image_path = Path(image_path)
        filename = filename or image_path.name
        mime_type = mimetypes.guess_type(filename)[0] or "image/jpeg"

        upload_headers = {
            "Authorization": self.headers["Authorization"],
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-Type": mime_type,
        }
        with open(image_path, "rb") as f:
            resp = self.session.post(
                f"{self.base_url}/media",
                headers=upload_headers,
                data=f.read(),
                timeout=60,
            )
        resp.raise_for_status()
        return resp.json()["id"]

    def upload_image_from_url(self, image_url: str, filename: str = "buzz-meshi.jpg") -> int:
        """URLから画像を取得してWordPressにアップロードし、メディアIDを返す。"""
        import urllib.request
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            urllib.request.urlretrieve(image_url, tmp.name)
            return self.upload_image(tmp.name, filename)

    # ── 投稿 CRUD ─────────────────────────────────────────────────────────

    @staticmethod
    def _markdown_to_html(text: str) -> str:
        """Markdown テキストを WordPress 向け HTML に変換する。"""
        return md_lib.markdown(
            text,
            extensions=["tables", "fenced_code", "nl2br", "sane_lists"],
        )

    def create_draft(
        self,
        title: str,
        slug_seed: str,
        body: str,
        meta_description: str = "",
        tags: list[str] = None,
        featured_media_id: int = None,
        buzz_score_block: str = "",
    ) -> int:
        """下書き記事を作成し、WordPress の post_id を返す。"""
        body_html = self._markdown_to_html(body)
        content = buzz_score_block + "\n\n" + body_html if buzz_score_block else body_html

        data: dict = {
            "title": title,
            "slug": generate_english_slug(title, slug_seed),
            "content": content,
            "status": "draft",
            "excerpt": meta_description,
        }
        if featured_media_id:
            data["featured_media"] = featured_media_id
        if tags:
            tag_ids = self._ensure_tags(tags)
            data["tags"] = tag_ids

        result = self._post("/posts", data)
        return result["id"]

    def publish_post(self, wp_post_id: int) -> bool:
        """下書きを公開状態に変更する。"""
        self._patch(f"/posts/{wp_post_id}", {"status": "publish"})
        return True

    def update_post(self, wp_post_id: int, **fields) -> bool:
        self._patch(f"/posts/{wp_post_id}", fields)
        return True

    def get_post(self, wp_post_id: int) -> dict:
        return self._get(f"/posts/{wp_post_id}")

    # ── タグ管理 ──────────────────────────────────────────────────────────

    def _ensure_tags(self, tag_names: list[str]) -> list[int]:
        """タグ名のリストをIDリストに変換。存在しない場合は作成。エラー時は空リストを返す。"""
        ids = []
        for name in tag_names:
            try:
                existing = self._get("/tags", {"search": name, "per_page": 1})
                if existing:
                    ids.append(existing[0]["id"])
                else:
                    created = self._post("/tags", {"name": name})
                    ids.append(created["id"])
            except Exception as e:
                print(f"[wp] タグ処理スキップ ({name}): {e}")
        return ids

    # ── BUZZスコアブロック生成 ────────────────────────────────────────────

    @staticmethod
    def build_buzz_score_block(buzz_score: dict, buzz_rank: str) -> str:
        """BUZZスコアを Gutenberg カスタムブロック（buzz-meshi/buzz-score）形式に変換する。

        カスタムブロックプラグイン（wordpress/buzz_score_block）がインストール済みであれば
        Gutenberg ブロックコメント形式で挿入される。未インストール時は wp:html にフォールバック。
        """
        import json as _json

        attrs = {
            "calorie":    int(buzz_score.get("calorie",    5)),
            "taste":      int(buzz_score.get("taste",      5)),
            "easy":       int(buzz_score.get("easy",       5)),
            "photogenic": int(buzz_score.get("photogenic", 5)),
            "addictive":  int(buzz_score.get("addictive",  5)),
            "value":      int(buzz_score.get("value",      5)),
            "buzzRank":   buzz_rank,
        }
        attrs_json = _json.dumps(attrs, ensure_ascii=False)

        # Gutenberg カスタムブロック形式
        # save.js が生成する HTML をインナーコンテンツとして埋め込む
        inner_html = WordPressClient._buzz_score_inner_html(attrs)

        return (
            f'<!-- wp:buzz-meshi/buzz-score {attrs_json} -->\n'
            f'{inner_html}\n'
            f'<!-- /wp:buzz-meshi/buzz-score -->'
        )

    @staticmethod
    def _buzz_score_inner_html(attrs: dict) -> str:
        """save.js と同等の静的 HTML を Python 側で生成する（SSR互換）。"""
        axes = [
            ("calorie",    "💥", "カロリー爆弾度"),
            ("taste",      "😋", "美味さ"),
            ("easy",       "⚡", "手軽さ"),
            ("photogenic", "📸", "インスタ映え"),
            ("addictive",  "🔥", "やみつき度"),
            ("value",      "💰", "コスパ"),
        ]

        def tier(score: int) -> tuple[str, str]:
            if score >= 9: return "テラ",     "#FF2D7B"
            if score >= 7: return "ギガ",     "#FFD23F"
            if score >= 4: return "メガ",     "#FF6B35"
            return           "ノーマル", "#9B9B9B"

        buzz_rank = attrs["buzzRank"]
        rank_cls = (
            "buzz-rank--tera"   if "テラ" in buzz_rank else
            "buzz-rank--giga"   if "ギガ" in buzz_rank else
            "buzz-rank--mega"   if "メガ" in buzz_rank else
            "buzz-rank--normal"
        )

        import json as _json
        scores_json = _json.dumps({k: v for k, v in attrs.items() if k != "buzzRank"})

        rows = ""
        for axis_id, emoji, label in axes:
            s = attrs.get(axis_id, 5)
            t_label, t_color = tier(s)
            rows += (
                f'<div class="buzz-bar-row">'
                f'<span class="buzz-bar-label">{emoji} {label}</span>'
                f'<span class="buzz-bar-tier" style="color:{t_color}">[{t_label}]</span>'
                f'<div class="buzz-bar-track">'
                f'<div class="buzz-bar-fill" style="width:{s*10}%;background:{t_color}"></div>'
                f'</div>'
                f'<span class="buzz-bar-score">{s}</span>'
                f'</div>'
            )

        return (
            f'<div class="wp-block-buzz-meshi-buzz-score">'
            f'<div class="buzz-score-widget">'
            f'<div class="buzz-score-header"><span class="buzz-score-title">🔥 BUZZ SCORE</span></div>'
            f'<canvas class="buzz-radar-chart" data-scores=\'{scores_json}\' width="280" height="200"></canvas>'
            f'<div class="buzz-bars">{rows}</div>'
            f'<div class="buzz-rank-badge {rank_cls}">{buzz_rank}</div>'
            f'</div>'
            f'</div>'
        )
