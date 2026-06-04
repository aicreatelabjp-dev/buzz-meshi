# BUZZ MESHI 🔥

AI-powered viral food content pipeline. Collects trending food posts from social media, scores them, generates recipes, writes articles, and publishes to WordPress — with human approval via Discord.

## Architecture

```
[Researcher] → Reddit / YouTube / X / Instagram から話題飯を収集
    ↓
[Analyzer]   → BUZZスコア算出（カロリー/旨さ/手軽さ/映え/やみつき/コスパ）
    ↓
[Cheff]      → 高スコア候補からレシピ生成
    ↓
[Writer]     → 3ライターペルソナが記事執筆
    ↓
[Writer QA]  → 品質チェック（再生成ループ最大3回）
    ↓
[Discord Bot] → 人間レビュー（24h未レビューで自動承認）
    ↓
[WordPress]  → 下書き作成 → 公開（カスタムBUZZスコアブロック付き）
    ↓
[X Post]     → 公開記事をX（Twitter）に投稿
```

## BUZZ Score

各記事に6軸スコア（1〜10）とランクを付与：

| ランク | 閾値 |
|--------|------|
| テラ BUZZ MESHI!!!! | 9.0以上 |
| ギガ BUZZ MESHI!!! | 7.0以上 |
| メガ BUZZ MESHI!! | 4.0以上 |
| BUZZ MESHI | 0.0以上 |

6軸：カロリー爆弾度 / 美味さ / 手軽さ / インスタ映え / やみつき度 / コスパ

## Writer Personas

- **Bazurin (馬ずりん)** — 深夜の背徳感・中毒性重視
- **Tsurumi (鶴見)** — SNS映え・トレンド感重視
- **Komachi (小町)** — コスパ・手軽さ・日常使い重視

## Requirements

- Python 3.11+
- PostgreSQL
- WordPressサイト（REST API有効）
- Discordボット
- 各種APIキー（下記参照）

## Setup

### 1. 依存パッケージインストール

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

### 2. 環境変数設定

```bash
cp .env.example .env
# .env を編集して各APIキーを設定
```

必要なAPIキー：

| 変数 | 取得元 |
|------|--------|
| `ANTHROPIC_API_KEY` | [Anthropic Console](https://console.anthropic.com/) |
| `YOUTUBE_API_KEY` | [Google Cloud Console](https://console.cloud.google.com/) |
| `FAL_AI_API_KEY` | [fal.ai](https://fal.ai/) |
| `WP_SITE_URL` / `WP_USERNAME` / `WP_APP_PASSWORD` | WordPress管理画面 → アプリケーションパスワード |
| `DISCORD_BOT_TOKEN` / `DISCORD_CHANNEL_ID` | [Discord Developer Portal](https://discord.com/developers/) |
| `X_USERNAME` / `X_PASSWORD` | X（Twitter）アカウント（非公式API） |
| `IG_USERNAME` / `IG_PASSWORD` | Instagramアカウント（非公式スクレイピング） |
| `DATABASE_URL` | PostgreSQL接続文字列 |

### 3. DBマイグレーション

```bash
python main.py --mode migrate
```

### 4. WordPress プラグイン設定

`wordpress/buzz_score_block/` をWordPressのプラグインディレクトリにコピーして有効化。

## Usage

```bash
# 全パイプライン実行
python main.py --mode pipeline

# 個別エージェントテスト
python main.py --mode test-researcher
python main.py --mode test-analyzer --candidate-id <id>
python main.py --mode test-cheff    --candidate-id <id>
python main.py --mode test-writer   --writer bazurin --recipe-id <id>
python main.py --mode test-writer-qa --article-id <id>
python main.py --mode test-wp

# 一括記事生成（30件）
python main.py --mode batch --count 30

# 公開済み記事をXへ投稿
python main.py --mode sns-post

# Discordボット起動
python -m bot.discord_bot

# パイプライン状態確認
python main.py --mode status

# 緊急停止 / 再開
python main.py --mode kill
python main.py --mode revive

# E2Eテスト（WordPress公開スキップ）
python main.py --mode dry-run
```

## Data Flow

```
candidates テーブル    → Researcher が収集した候補（pending → scored → approved/rejected）
recipes    テーブル    → Cheff が生成したレシピ
articles   テーブル    → Writer が執筆した記事（draft → pending_approval → published）
```

## Project Structure

```
buzz-meshi/
├── agents/          # AI エージェント（researcher/analyzer/cheff/writer/writer_qa）
├── bot/             # Discord 承認ボット
├── config/          # 設定・プロンプト・スケジュール
├── db/              # PostgreSQL クライアント・マイグレーション
├── integrations/    # 外部API クライアント（WordPress/X/Instagram/YouTube/Reddit/fal）
├── knowledge/       # BUZZスコアルーブリック・ライターペルソナ定義
├── utils/           # 画像処理・LLMクライアント・ナレッジローダー
├── wordpress/       # WordPressテーマ・カスタムGutenbergブロック
└── main.py          # CLIオーケストレーター
```

## License

MIT
