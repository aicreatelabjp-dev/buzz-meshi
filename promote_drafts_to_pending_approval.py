from datetime import datetime
import sys

from db.client import get_articles, update_article


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")

    drafts = get_articles(status="draft", limit=10)
    queued_at = datetime.now()

    if not drafts:
        print("対象の draft 記事はありませんでした。")
        return

    for article in drafts:
        update_article(
            article["id"],
            status="pending_approval",
            queued_at=queued_at,
        )

    print(
        f"{len(drafts)}件の記事を pending_approval に更新しました。"
        f" queued_at={queued_at.isoformat(sep=' ', timespec='seconds')}"
    )
    for article in drafts:
        print(f"- {article['id']} | {article.get('title', '')}")


if __name__ == "__main__":
    main()
