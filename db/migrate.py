"""
DB マイグレーション実行スクリプト。
  python -m db.migrate        # 通常実行
  python main.py --mode migrate
"""

from db.client import migrate

if __name__ == "__main__":
    migrate()
