"""
全エージェントの基底クラス。共通のロギング・状態管理・エラー処理を提供する。
threads_agent/agents/base_agent.py のパターンを BUZZ MESHI 向けに拡張。
"""

import json
import logging
import traceback
from datetime import datetime
from pathlib import Path

from config.settings import DATA_DIR

logging.basicConfig(
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    level=logging.INFO,
)


class BaseAgent:
    name: str = "base"

    def __init__(self):
        self.logger = logging.getLogger(self.name)

    # ── JSON I/O ──────────────────────────────────────────────────────────

    def load_json(self, path: Path) -> dict | list:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def save_json(self, path: Path, data: dict | list) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    # ── 共通データパス ────────────────────────────────────────────────────

    @property
    def pipeline_state_path(self) -> Path:
        return DATA_DIR / "pipeline_state.json"

    @property
    def approval_queue_path(self) -> Path:
        return DATA_DIR / "approval_queue.json"

    @property
    def publish_history_path(self) -> Path:
        return DATA_DIR / "publish_history.json"

    # ── パイプライン状態 ──────────────────────────────────────────────────

    def get_pipeline_state(self) -> dict:
        if not self.pipeline_state_path.exists():
            return {"kill_switch": False, "consecutive_errors": 0, "alerts": []}
        return self.load_json(self.pipeline_state_path)

    def save_pipeline_state(self, state: dict) -> None:
        self.save_json(self.pipeline_state_path, state)

    def record_error(self, message: str) -> None:
        try:
            state = self.get_pipeline_state()
            state["consecutive_errors"] = state.get("consecutive_errors", 0) + 1
            state.setdefault("alerts", []).append({
                "agent": self.name,
                "message": message[:500],
                "time": datetime.now().isoformat(),
            })
            state["alerts"] = state["alerts"][-50:]
            self.save_pipeline_state(state)
        except Exception:
            pass
        self.logger.error(message)

    def reset_error_count(self) -> None:
        state = self.get_pipeline_state()
        state["consecutive_errors"] = 0
        self.save_pipeline_state(state)

    def is_kill_switch_active(self) -> bool:
        return self.get_pipeline_state().get("kill_switch", False)

    # ── エントリーポイント ────────────────────────────────────────────────

    def run(self) -> bool:
        """実行。成功なら True、失敗なら False を返す。"""
        if self.is_kill_switch_active():
            self.logger.warning("KILL_SWITCH が有効のため実行をスキップ")
            return False
        try:
            self.logger.info(f"=== {self.name} 開始 ===")
            result = self.execute()
            self.reset_error_count()
            self.logger.info(f"=== {self.name} 完了 ===")
            return result
        except Exception as e:
            self.record_error(f"{self.name} 失敗: {e}\n{traceback.format_exc()}")
            return False

    def execute(self) -> bool:
        """サブクラスで実装。"""
        raise NotImplementedError
