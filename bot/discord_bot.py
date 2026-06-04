"""
BUZZ MESHI Discord Bot。
記事の承認ワークフロー（承認/棄却/修正指示）と
24時間自動承認タイマーを実装する。

起動方法:
  python -m bot.discord_bot
"""

import asyncio
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

import discord
import psycopg2.extras
from discord import app_commands
from discord.ext import commands, tasks

# パスを通す
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import (
    DISCORD_BOT_TOKEN,
    DISCORD_CHANNEL_ID,
    DISCORD_AUTO_APPROVE_H,
    PUBLISH_MIN_INTERVAL_MIN,
    WP_SITE_URL,
    ENABLE_X_POSTING,
)
from db.client import update_article, get_articles, get_db, get_latest_published_article
from integrations.wordpress_client import WordPressClient
from integrations.xmcp_client import build_x_post_text, create_x_post

REVISION_IMAGE_KEYWORDS = (
    "画像",
    "写真",
    "イメージ",
    "見た目",
    "サムネ",
    "ビジュアル",
    "image",
    "photo",
    "thumbnail",
)


# ── Bot セットアップ ───────────────────────────────────────────────────────

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)
tree = bot.tree


# ── 承認ボタン View ────────────────────────────────────────────────────────

class ApprovalView(discord.ui.View):
    def __init__(self, article_id: str):
        super().__init__(timeout=None)  # ボットが再起動しても動作するよう永続化
        self.article_id = article_id
        self.approve.custom_id = f"approve:{article_id}"
        self.reject.custom_id = f"reject:{article_id}"
        self.revise.custom_id = f"revise:{article_id}"

    @discord.ui.button(label="✅ 承認", style=discord.ButtonStyle.success, custom_id="approve")
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        await _do_publish(interaction, self.article_id, auto=False)

    @discord.ui.button(label="❌ 棄却", style=discord.ButtonStyle.danger, custom_id="reject")
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = RejectionModal(self.article_id)
        await interaction.response.send_modal(modal)

    @discord.ui.button(label="✏️ 修正指示", style=discord.ButtonStyle.secondary, custom_id="revise")
    async def revise(self, interaction: discord.Interaction, button: discord.ui.Button):
        modal = RevisionModal(self.article_id)
        await interaction.response.send_modal(modal)


class RejectionModal(discord.ui.Modal, title="棄却理由"):
    reason = discord.ui.TextInput(
        label="棄却理由",
        placeholder="棄却の理由を入力してください...",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=500,
    )

    def __init__(self, article_id: str):
        super().__init__()
        self.article_id = article_id

    async def on_submit(self, interaction: discord.Interaction):
        update_article(self.article_id, status="rejected", rejection_reason=self.reason.value)
        await interaction.response.send_message(
            f"❌ 棄却しました。理由: {self.reason.value}", ephemeral=True
        )
        await interaction.message.edit(
            content=f"~~{interaction.message.content}~~ ❌ **棄却済み**",
            view=None,
        )


class RevisionModal(discord.ui.Modal, title="修正指示"):
    instruction = discord.ui.TextInput(
        label="修正指示内容",
        placeholder="具体的な修正内容を入力してください...",
        style=discord.TextStyle.paragraph,
        required=True,
        max_length=1000,
    )

    def __init__(self, article_id: str):
        super().__init__()
        self.article_id = article_id

    async def on_submit(self, interaction: discord.Interaction):
        update_article(
            self.article_id,
            status="revision_requested",
            rejection_reason=self.instruction.value,
        )
        await interaction.response.send_message(
            f"✏️ 修正指示を受け付けました: {self.instruction.value[:100]}",
            ephemeral=True,
        )
        await interaction.message.edit(
            content=f"Accepted revision request | article_id: {self.article_id[:8]}",
            view=None,
        )


# ── 公開ヘルパー ──────────────────────────────────────────────────────────

def _fetch_article_with_recipe(article_id: str) -> dict | None:
    """articles + recipes を JOIN して1件取得する（psycopg2）。"""
    with get_db() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT a.*, r.title_ja, r.buzz_rank, r.buzz_score,
                       r.cooking_time, r.cost_estimate
                FROM articles a
                LEFT JOIN recipes r ON a.recipe_id = r.id
                WHERE a.id = %s
                """,
                (article_id,),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def _create_wp_draft(article: dict, article_id: str) -> int:
    """同期: WordPress に下書きを作成して post_id を返す。画像アップロードも行う。"""
    wpc = WordPressClient()

    # BUZZスコアブロック生成
    buzz_score_block = ""
    buzz_score_raw = article.get("buzz_score")
    buzz_rank      = article.get("buzz_rank") or "BUZZ MESHI"
    if buzz_score_raw:
        buzz_score = (
            buzz_score_raw
            if isinstance(buzz_score_raw, dict)
            else json.loads(buzz_score_raw)
        )
        buzz_score_block = wpc.build_buzz_score_block(buzz_score, buzz_rank)

    # image_urls / tags を取得
    image_urls_raw = article.get("image_urls")
    tags_raw       = article.get("tags")
    image_urls = image_urls_raw if isinstance(image_urls_raw, list) else json.loads(image_urls_raw or "[]")
    tags       = tags_raw       if isinstance(tags_raw,       list) else json.loads(tags_raw       or "[]")

    # アイキャッチ画像アップロード
    featured_media_id = None
    if image_urls:
        try:
            featured_media_id = wpc.upload_image_from_url(
                image_urls[0],
                filename=f"buzz-meshi-{article_id[:8]}.jpg",
            )
        except Exception as e:
            print(f"[bot] アイキャッチ画像アップロード失敗（続行）: {e}")

    title = article.get("title_ja") or article.get("title", "")
    return wpc.create_draft(
        title=title,
        slug_seed=article.get("recipe_id") or article_id,
        body=article.get("body", ""),
        meta_description=article.get("meta_description", ""),
        tags=tags,
        featured_media_id=featured_media_id,
        buzz_score_block=buzz_score_block,
    )


async def _do_publish(interaction_or_channel, article_id: str, auto: bool = False):
    """WordPress に公開して Discord に通知する。"""
    try:
        loop = asyncio.get_event_loop()
        article = _fetch_article_with_recipe(article_id)
        if not article:
            return

        title = article.get("title_ja") or article.get("title", "")
        if article.get("published_at") or article.get("status") in {"approved", "auto_approved", "published"}:
            already_msg = f"ℹ️ この記事はすでに公開済みです: **{title}**"
            print(f"[bot] publish skipped (already published): {article_id[:8]}")
            if hasattr(interaction_or_channel, "followup"):
                await interaction_or_channel.followup.send(already_msg)
            else:
                await interaction_or_channel.send(already_msg)
            await _mark_approval_message_resolved(article, title, "✅")
            return

        latest_published = get_latest_published_article()
        if latest_published and latest_published.get("published_at"):
            published_at_raw = latest_published["published_at"]
            if isinstance(published_at_raw, datetime):
                latest_published_at = published_at_raw.replace(tzinfo=None)
            else:
                latest_published_at = datetime.fromisoformat(str(published_at_raw))

            earliest_next = latest_published_at + timedelta(minutes=PUBLISH_MIN_INTERVAL_MIN)
            if datetime.now() < earliest_next:
                hold_msg = (
                    "同一プラットフォームの連続投稿を避けるため、"
                    f"{earliest_next.strftime('%H:%M')} 以降に再実行してください。"
                )
                print(f"[bot] publish cooldown active: article={article_id[:8]} until={earliest_next.isoformat()}")
                if hasattr(interaction_or_channel, "followup"):
                    await interaction_or_channel.followup.send(hold_msg)
                else:
                    await interaction_or_channel.send(hold_msg)
                return

        wpc = WordPressClient()

        # 承認依頼時に下書き作成済みであればそれを使う（二重作成防止）
        wp_post_id = article.get("wp_post_id")
        if not wp_post_id:
            wp_post_id = await loop.run_in_executor(None, _create_wp_draft, article, article_id)

        await loop.run_in_executor(None, wpc.publish_post, wp_post_id)

        post_data = await loop.run_in_executor(None, wpc.get_post, wp_post_id)
        public_url = post_data.get("link", "")
        x_result = None
        x_error = None
        if public_url and ENABLE_X_POSTING:
            x_text = build_x_post_text(article, public_url)
            try:
                x_result = await loop.run_in_executor(None, create_x_post, x_text)
            except Exception as e:
                x_error = str(e)
                print(f"[bot] X投稿失敗（続行）: {e}")
        elif public_url:
            print(f"[bot] X投稿スキップ（ENABLE_X_POSTING=0）: article={article_id[:8]}")

        status = "auto_approved" if auto else "approved"
        update_article(
            article_id,
            status=status,
            wp_post_id=wp_post_id,
            published_at=datetime.now().isoformat(),
        )

        label = "⏰ 自動承認" if auto else "✅ 承認"
        msg_lines = [
            f"{label}・公開完了！",
            f"**{title}**",
            f"WP post_id: {wp_post_id}",
        ]
        if public_url:
            msg_lines.append(f"公開URL: {public_url}")
        if x_result:
            parsed = x_result.get('parsed_result', {})
            x_id = parsed.get("data", {}).get("id") or parsed.get("id")
            msg_lines.append(f"X投稿: 成功{f' (id: {x_id})' if x_id else ''}")
        elif x_error:
            msg_lines.append(f"X投稿: 失敗 ({x_error})")
        msg = "\n".join(msg_lines)

        if hasattr(interaction_or_channel, "followup"):
            await interaction_or_channel.followup.send(msg)
            await _mark_approval_message_resolved(article, title, "✅")
        else:
            await interaction_or_channel.send(msg)
            await _mark_approval_message_resolved(article, title, "⏰")

    except Exception as e:
        err_msg = f"公開失敗: {e}"
        print(f"[bot] {err_msg}")
        if hasattr(interaction_or_channel, "followup"):
            await interaction_or_channel.followup.send(f"❌ {err_msg}")
        else:
            await interaction_or_channel.send(f"❌ {err_msg}")


# ── 記事 Embed 送信 ───────────────────────────────────────────────────────

async def _get_channel():
    """get_channel キャッシュミス時は fetch_channel で取得する。"""
    ch = bot.get_channel(DISCORD_CHANNEL_ID)
    if ch:
        return ch
    try:
        return await bot.fetch_channel(DISCORD_CHANNEL_ID)
    except Exception as e:
        print(f"[bot] チャンネル取得失敗 ({DISCORD_CHANNEL_ID}): {e}")
        return None


async def _mark_approval_message_resolved(article: dict, title: str, label: str) -> None:
    """承認依頼メッセージを公開済み表示へ更新して、ボタンを無効化する。"""
    message_id = article.get("discord_message_id")
    if not message_id:
        return

    channel = await _get_channel()
    if not channel:
        return

    try:
        message = await channel.fetch_message(int(message_id))
        await message.edit(content=f"{label} **公開済み** | {title}", view=None)
    except Exception as e:
        print(f"[bot] 承認メッセージ更新失敗 ({article.get('id', '')[:8]}): {e}")


async def send_approval_request(article_id: str):
    """記事の承認依頼を Discord チャンネルに送信する。"""
    channel = await _get_channel()
    if not channel:
        return

    article = _fetch_article_with_recipe(article_id)
    if not article:
        return

    buzz_rank    = article.get("buzz_rank", "BUZZ MESHI")
    writer_map   = {"bazurin": "バズりん🔥", "tsurumi": "鶴見まこと📚", "komachi": "こまちママ💕"}
    writer_label = writer_map.get(article.get("writer", ""), article.get("writer", ""))

    embed = discord.Embed(
        title=f"📋 承認依頼: {article.get('title_ja') or article.get('title', '')}",
        color=0xFF6B35,
    )
    embed.add_field(name="🏆 BUZZランク",  value=buzz_rank,                                    inline=True)
    embed.add_field(name="✍️ ライター",    value=writer_label,                                 inline=True)
    embed.add_field(name="⏱ 調理時間",    value=f"{article.get('cooking_time', '?')}分",      inline=True)
    embed.add_field(name="💰 費用目安",    value=f"約{article.get('cost_estimate', '?')}円",   inline=True)
    embed.add_field(name="🆔 article_id", value=article_id[:8],                               inline=True)
    embed.add_field(name="⏰ 自動承認",    value=f"{DISCORD_AUTO_APPROVE_H}時間後",            inline=True)

    body_preview = (article.get("body") or "")[:300]
    embed.add_field(name="📝 本文プレビュー", value=body_preview + "...", inline=False)

    # WP下書きを作成してプレビューURLを追加（承認前にレビューできるように）
    try:
        loop = asyncio.get_event_loop()
        wp_post_id = article.get("wp_post_id")
        if not wp_post_id:
            wp_post_id = await loop.run_in_executor(None, _create_wp_draft, article, article_id)
            update_article(article_id, wp_post_id=wp_post_id)
        site_url = WP_SITE_URL.rstrip("/")
        preview_url = f"{site_url}/?p={wp_post_id}&preview=true"
        edit_url = f"{site_url}/wp-admin/post.php?post={wp_post_id}&action=edit"
        embed.add_field(
            name="🔗 WP下書き",
            value=f"[編集画面で開く]({edit_url}) / [プレビューを試す]({preview_url})",
            inline=False,
        )
    except Exception as e:
        print(f"[bot] WP下書き作成失敗（送信は続行）: {e}")

    embed.set_footer(text=f"記事ID: {article_id} | {datetime.now().strftime('%Y-%m-%d %H:%M')}")

    image_urls_raw = article.get("image_urls")
    image_urls = image_urls_raw if isinstance(image_urls_raw, list) else json.loads(image_urls_raw or "[]")
    if image_urls:
        embed.set_image(url=image_urls[0])

    view = ApprovalView(article_id=article_id)
    msg = await channel.send(embed=embed, view=view)
    # message_id を保存しておくことで、二重送信防止と公開後の編集に使う
    update_article(article_id, discord_message_id=str(msg.id))


async def _approval_message_exists(message_id: str) -> bool:
    channel = await _get_channel()
    if not channel:
        return False

    try:
        await channel.fetch_message(int(message_id))
        return True
    except discord.NotFound:
        return False
    except Exception as e:
        print(f"[bot] 承認メッセージ確認失敗 ({message_id}): {e}")
        return True


# ── 新規承認依頼通知タスク ────────────────────────────────────────────────

def _is_image_revision_request(reason: str | None) -> bool:
    if not reason:
        return False
    lowered = reason.lower()
    return any(keyword in lowered for keyword in REVISION_IMAGE_KEYWORDS)


def _is_link_revision_request(reason: str | None) -> bool:
    if not reason:
        return False
    lowered = reason.lower()
    keywords = ("link", "url", "preview", "open", "下書き", "プレビュー", "リンク", "開け", "開か", "url")
    return any(keyword in lowered for keyword in keywords)


def _regenerate_images_for_revision(article: dict) -> list[str]:
    from agents.imager import ImagerAgent

    recipe_id = article.get("recipe_id")
    if not recipe_id:
        raise ValueError("recipe_id is missing")

    reason = article.get("rejection_reason") or ""
    return ImagerAgent().run_single(recipe_id, extra_hint=reason)


async def _process_revision_request(article: dict):
    article_id = article["id"]
    reason = article.get("rejection_reason") or ""

    if _is_image_revision_request(reason):
        loop = asyncio.get_event_loop()
        new_image_urls = await loop.run_in_executor(None, _regenerate_images_for_revision, article)
        update_article(
            article_id,
            image_urls=new_image_urls,
            status="pending_approval",
            queued_at=datetime.now().isoformat(),
            discord_message_id=None,
            rejection_reason=None,
            wp_post_id=None,
        )
        print(f"[bot] revision requeued: {article_id[:8]} images={len(new_image_urls)}")
    elif _is_link_revision_request(reason):
        update_article(
            article_id,
            status="pending_approval",
            queued_at=datetime.now().isoformat(),
            discord_message_id=None,
            rejection_reason=None,
        )
        print(f"[bot] revision requeued: {article_id[:8]} wp-link")
    else:
        print(f"[bot] revision_requested skipped (unsupported): {article_id[:8]}")
        return

    await send_approval_request(article_id)


def _register_pending_views():
    articles = get_articles("pending_approval", limit=100)
    registered = 0
    for article in articles:
        article_id = article["id"]
        message_id = article.get("discord_message_id")
        if not message_id:
            continue
        try:
            bot.add_view(ApprovalView(article_id), message_id=int(message_id))
            registered += 1
        except Exception as e:
            print(f"[bot] failed to register persistent view ({article_id[:8]}): {e}")
    print(f"[bot] registered persistent approval views: {registered}")


@tasks.loop(minutes=2)
async def send_pending_notifications():
    """2分毎: discord_message_id 未設定の pending_approval 記事を Discord に通知する。"""
    articles = get_articles("pending_approval", limit=20)
    print(f"[bot] send_pending_notifications: {len(articles)} pending")
    for article in articles:
        article_id = article["id"]
        message_id = article.get("discord_message_id")

        if message_id:
            exists = await _approval_message_exists(str(message_id))
            if exists:
                continue  # 既送信済みはスキップ

            print(f"[bot] 承認メッセージ消失を検知: {article_id[:8]} / {message_id} -> 再送")
            update_article(article_id, discord_message_id=None)

        try:
            await send_approval_request(article_id)
        except Exception as e:
            print(f"[bot] 承認依頼送信失敗 ({article_id[:8]}): {e}")


# ── 24時間自動承認タスク ──────────────────────────────────────────────────

async def process_revision_backlog_once():
    articles = get_articles("revision_requested", limit=10)
    for article in articles:
        article_id = article["id"]
        try:
            await _process_revision_request(article)
        except Exception as e:
            print(f"[bot] revision processing failed ({article_id[:8]}): {e}")


@tasks.loop(minutes=5)
async def process_revision_requests():
    """修正指示された記事を再生成して再承認待ちへ戻す。"""
    await process_revision_backlog_once()


@tasks.loop(hours=1)
async def check_auto_approval():
    """毎時: 24時間レビューされていない記事を自動承認する。"""
    threshold = datetime.now() - timedelta(hours=DISCORD_AUTO_APPROVE_H)
    articles  = get_articles("pending_approval", limit=100)
    print(f"[bot] check_auto_approval: {len(articles)} pending")
    channel   = await _get_channel()

    for article in articles:
        queued_at_raw = article.get("queued_at")
        if not queued_at_raw:
            continue
        # psycopg2 は TIMESTAMPTZ を datetime オブジェクトとして返す場合がある
        if isinstance(queued_at_raw, datetime):
            queued_at = queued_at_raw.replace(tzinfo=None)
        else:
            try:
                queued_at = datetime.fromisoformat(str(queued_at_raw))
            except ValueError:
                continue

        if queued_at < threshold:
            article_id = article["id"]
            print(f"[bot] 24h自動承認: {article_id[:8]}")
            await _do_publish(channel, article_id, auto=True)


# ── スラッシュコマンド ────────────────────────────────────────────────────

@tree.command(name="status", description="パイプラインの現在状態を表示")
async def cmd_status(interaction: discord.Interaction):
    from agents.base_agent import BaseAgent
    state  = BaseAgent().get_pipeline_state()
    errors = state.get("consecutive_errors", 0)
    kill   = state.get("kill_switch", False)

    embed = discord.Embed(title="📊 BUZZ MESHI ステータス", color=0x7ED957)
    embed.add_field(name="KILLスイッチ", value="🔴 ON" if kill else "🟢 OFF", inline=True)
    embed.add_field(name="連続エラー数", value=str(errors), inline=True)

    pending = get_articles("pending_approval", limit=100)
    embed.add_field(name="承認待ち記事", value=f"{len(pending)} 件", inline=True)
    await interaction.response.send_message(embed=embed)


@tree.command(name="queue", description="承認待ちキューの一覧を表示")
async def cmd_queue(interaction: discord.Interaction):
    articles = get_articles("pending_approval", limit=10)
    if not articles:
        await interaction.response.send_message("承認待ち記事はありません。")
        return

    lines = []
    for a in articles:
        queued_at = str(a.get("queued_at", ""))[:16]
        lines.append(
            f"• `{a['id'][:8]}` {a.get('title', '')[:30]} [{a.get('writer', '')}] {queued_at}"
        )
    await interaction.response.send_message("**📋 承認待ちキュー**\n" + "\n".join(lines))


@tree.command(name="stats", description="今月の記事数・公開数を表示")
async def cmd_stats(interaction: discord.Interaction):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM articles")
            total = cur.fetchone()[0]

            cur.execute(
                "SELECT COUNT(*) FROM articles WHERE status IN ('approved','auto_approved','published')"
            )
            published = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM articles WHERE status = 'pending_approval'")
            pending = cur.fetchone()[0]

    embed = discord.Embed(title="📈 BUZZ MESHI 統計", color=0xFFD23F)
    embed.add_field(name="総記事数", value=str(total),     inline=True)
    embed.add_field(name="公開済み", value=str(published), inline=True)
    embed.add_field(name="承認待ち", value=str(pending),   inline=True)
    await interaction.response.send_message(embed=embed)


# ── Bot イベント ──────────────────────────────────────────────────────────

@bot.event
async def on_ready():
    _register_pending_views()

    started_loops = []
    if not check_auto_approval.is_running():
        check_auto_approval.start()
        started_loops.append("check_auto_approval")

    if not send_pending_notifications.is_running():
        send_pending_notifications.start()
        started_loops.append("send_pending_notifications")

    if not process_revision_requests.is_running():
        process_revision_requests.start()
        started_loops.append("process_revision_requests")

    bot.loop.create_task(process_revision_backlog_once())

    try:
        await tree.sync()
    except Exception as e:
        print(f"[bot] on_ready: tree.sync() failed: {e}")

    started_text = ", ".join(started_loops) if started_loops else "none"
    print(f"[bot] on_ready complete: user={bot.user} started_loops={started_text}")


if __name__ == "__main__":
    bot.run(DISCORD_BOT_TOKEN)

