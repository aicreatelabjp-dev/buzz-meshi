"""
BUZZ MESHI — CLIオーケストレーター
threads_agent/main.py の --mode パターンを踏襲。

使い方:
  python main.py --mode pipeline          # 全パイプライン実行
  python main.py --mode test-researcher   # Researcher単体テスト
  python main.py --mode test-analyzer --candidate-id <id>
  python main.py --mode test-cheff --candidate-id <id>
  python main.py --mode test-writer --writer bazurin --recipe-id <id>
  python main.py --mode test-writer-qa --article-id <id>
  python main.py --mode test-wp           # WordPress接続確認
  python main.py --mode dry-run           # E2E（WP公開スキップ）
  python main.py --mode batch --count 30  # 一括N記事生成
  python main.py --mode sns-post          # 公開済み記事をXへ投稿
  python main.py --mode status            # パイプライン状態表示
  python main.py --mode kill              # キルスイッチ有効化
  python main.py --mode revive            # キルスイッチ解除
  python main.py --mode migrate           # DBマイグレーション
"""

import argparse
import json
import sys
from pathlib import Path


def cmd_migrate(_args):
    from db.client import migrate
    migrate()


def cmd_status(_args):
    from db.client import get_db
    from agents.base_agent import BaseAgent

    agent = BaseAgent()
    state = agent.get_pipeline_state()
    print(json.dumps(state, ensure_ascii=False, indent=2))

    with get_db() as conn:
        counts = {}
        with conn.cursor() as cur:
            for status in ("pending", "scored", "approved", "rejected"):
                cur.execute("SELECT COUNT(*) FROM candidates WHERE status = %s", (status,))
                counts[f"candidates.{status}"] = cur.fetchone()[0]
            for status in ("draft", "pending_approval", "approved", "published", "rejected"):
                cur.execute("SELECT COUNT(*) FROM articles WHERE status = %s", (status,))
                counts[f"articles.{status}"] = cur.fetchone()[0]

    print("\n--- DB Stats ---")
    for k, v in counts.items():
        print(f"  {k}: {v}")


def cmd_kill(_args):
    from agents.base_agent import BaseAgent
    agent = BaseAgent()
    state = agent.get_pipeline_state()
    state["kill_switch"] = True
    agent.save_pipeline_state(state)
    print("KILL_SWITCH を有効化しました。")


def cmd_revive(_args):
    from agents.base_agent import BaseAgent
    agent = BaseAgent()
    state = agent.get_pipeline_state()
    state["kill_switch"] = False
    state["consecutive_errors"] = 0
    agent.save_pipeline_state(state)
    print("KILL_SWITCH を解除しました。")


def cmd_test_researcher(_args):
    print("[test-researcher] Researcher エージェントを起動します...")
    from agents.researcher import ResearcherAgent
    agent = ResearcherAgent()
    ok = agent.run()
    print(f"結果: {'成功' if ok else '失敗'}")


def cmd_test_analyzer(args):
    if not args.candidate_id:
        print("--candidate-id が必要です")
        sys.exit(1)
    print(f"[test-analyzer] candidate_id={args.candidate_id}")
    from agents.analyzer import AnalyzerAgent
    agent = AnalyzerAgent()
    ok = agent.run_single(args.candidate_id)
    print(f"結果: {'成功' if ok else '失敗'}")


def cmd_test_cheff(args):
    if not args.candidate_id:
        print("--candidate-id が必要です")
        sys.exit(1)
    print(f"[test-cheff] candidate_id={args.candidate_id}")
    from agents.cheff import CheffAgent
    agent = CheffAgent()
    recipe_id = agent.run_single(args.candidate_id)
    print(f"生成レシピID: {recipe_id}")


def cmd_test_writer(args):
    if not args.recipe_id:
        print("--recipe-id が必要です")
        sys.exit(1)
    writer = args.writer or "bazurin"
    print(f"[test-writer] writer={writer} recipe_id={args.recipe_id}")
    from agents.writer.base_writer import get_writer
    agent = get_writer(writer)
    article_id = agent.run_single(args.recipe_id)
    print(f"生成記事ID: {article_id}")


def cmd_test_writer_qa(args):
    if not args.article_id:
        print("--article-id が必要です")
        sys.exit(1)
    print(f"[test-writer-qa] article_id={args.article_id}")
    from agents.writer_qa import WriterQAAgent
    agent = WriterQAAgent()
    result = agent.check(args.article_id)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def cmd_test_wp(_args):
    print("[test-wp] WordPress REST API 接続確認...")
    from integrations.wordpress_client import WordPressClient
    client = WordPressClient()
    ok = client.ping()
    print(f"接続: {'成功' if ok else '失敗 — .env の WP_* 設定を確認してください'}")


def cmd_pipeline(_args, dry_run: bool = False):
    print(f"[pipeline] パイプライン開始{'（dry-run）' if dry_run else ''}...")
    from agents.researcher import ResearcherAgent
    from agents.analyzer import AnalyzerAgent
    from agents.producer import ProducerAgent

    ResearcherAgent().run()
    AnalyzerAgent().run()
    ProducerAgent().run(dry_run=dry_run)
    print("[pipeline] 完了")


def cmd_batch(args):
    count = args.count or 5
    print(f"[batch] {count}件の記事を一括生成します...")
    from agents.producer import ProducerAgent
    agent = ProducerAgent()
    agent.run_batch(count=count)


def cmd_sns_post(args):
    limit = args.count or 5
    print(f"[sns-post] 未投稿の公開済み記事を最大{limit}件処理します...")

    from db.client import get_articles_pending_x_post, mark_article_x_posted
    from config.settings import ENABLE_X_POSTING
    from integrations.wordpress_client import WordPressClient
    from integrations.xmcp_client import build_x_post_text, create_x_post

    if not ENABLE_X_POSTING:
        print("[sns-post] ENABLE_X_POSTING=0 のため X 投稿をスキップします")
        return

    articles = get_articles_pending_x_post(limit=limit)
    if not articles:
        print("[sns-post] 対象記事はありません")
        return

    wpc = WordPressClient()
    posted = 0

    for article in articles:
        article_id = article["id"]
        wp_post_id = article.get("wp_post_id")
        if not wp_post_id:
            print(f"[sns-post] スキップ: wp_post_id なし ({article_id[:8]})")
            continue

        try:
            post_data = wpc.get_post(wp_post_id)
            public_url = post_data.get("link", "")
            if not public_url:
                raise ValueError("公開URLを取得できませんでした。")

            x_text = build_x_post_text(article, public_url)
            result = create_x_post(x_text)
            mark_article_x_posted(article_id)

            parsed = result.get("parsed_result", {})
            x_id = parsed.get("data", {}).get("id") or parsed.get("id") or "unknown"
            print(f"[sns-post] 投稿成功: article={article_id[:8]} x_id={x_id}")
            posted += 1
        except Exception as e:
            print(f"[sns-post] 投稿失敗: article={article_id[:8]} error={e}")

    print(f"[sns-post] 完了: {posted}/{len(articles)} 件")


def main():
    parser = argparse.ArgumentParser(description="BUZZ MESHI CLI")
    parser.add_argument("--mode", required=True, choices=[
        "migrate",
        "status",
        "kill",
        "revive",
        "test-researcher",
        "test-analyzer",
        "test-cheff",
        "test-writer",
        "test-writer-qa",
        "test-wp",
        "pipeline",
        "dry-run",
        "batch",
        "sns-post",
    ])
    parser.add_argument("--candidate-id", default=None)
    parser.add_argument("--recipe-id", default=None)
    parser.add_argument("--article-id", default=None)
    parser.add_argument("--writer", default="bazurin", choices=["bazurin", "tsurumi", "komachi"])
    parser.add_argument("--count", type=int, default=5)

    args = parser.parse_args()

    dispatch = {
        "migrate":          cmd_migrate,
        "status":           cmd_status,
        "kill":             cmd_kill,
        "revive":           cmd_revive,
        "test-researcher":  cmd_test_researcher,
        "test-analyzer":    cmd_test_analyzer,
        "test-cheff":       cmd_test_cheff,
        "test-writer":      cmd_test_writer,
        "test-writer-qa":   cmd_test_writer_qa,
        "test-wp":          cmd_test_wp,
        "pipeline":         cmd_pipeline,
        "dry-run":          lambda a: cmd_pipeline(a, dry_run=True),
        "batch":            cmd_batch,
        "sns-post":         cmd_sns_post,
    }

    dispatch[args.mode](args)


if __name__ == "__main__":
    main()
