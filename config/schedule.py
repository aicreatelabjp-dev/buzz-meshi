"""
BUZZ MESHI cron スケジュール定義。

推奨 crontab 設定（Linux/Mac）:
  # 毎日 06:00 — Researcher + Analyzer + Cheff + Writer パイプライン
  0 6 * * * cd /path/to/buzz-meshi && python main.py --mode pipeline >> logs/pipeline.log 2>&1

  # 毎日 08:00 — バッチ記事生成（パイプライン後に実行）
  0 8 * * * cd /path/to/buzz-meshi && python main.py --mode batch --count 2 >> logs/batch.log 2>&1

Windows タスクスケジューラーの場合:
  buzzmeshi_pipeline: 毎日 06:00
    python C:\\Users\\denty\\Project\\buzz-meshi\\main.py --mode pipeline

  buzzmeshi_batch: 毎日 08:00
    python C:\\Users\\denty\\Project\\buzz-meshi\\main.py --mode batch --count 2

Discord Bot は常駐プロセスとして別途起動:
  python -m bot.discord_bot
"""

# cron 文字列（参照用）
SCHEDULES = {
    "pipeline":    "0 6 * * *",    # 毎日 06:00 JST
    "batch":       "0 8 * * *",    # 毎日 08:00 JST
    "sns_post":    "0 */3 * * *",  # 3時間毎（SNS投稿キュー消化）
}

# パイプライン実行設定
PIPELINE_CONFIG = {
    "researcher_limit":   30,   # 1回あたり収集候補数
    "analyzer_batch":     50,   # 1回あたりスコアリング件数
    "producer_batch":      2,   # 1日あたり生成記事数（週7〜14記事ペース）
}
