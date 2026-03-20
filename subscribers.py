import json
import os
from pathlib import Path

SUBSCRIBERS_FILE = Path(__file__).parent / "subscribers.json"


def load_subscribers() -> set[int]:
    if not SUBSCRIBERS_FILE.exists():
        return set()
    with open(SUBSCRIBERS_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    return set(data.get("chat_ids", []))


def _save_subscribers(chat_ids: set[int]) -> None:
    with open(SUBSCRIBERS_FILE, "w", encoding="utf-8") as f:
        json.dump({"chat_ids": list(chat_ids)}, f, ensure_ascii=False, indent=2)


def add_subscriber(chat_id: int) -> bool:
    """添加订阅者，返回 True 表示新增，False 表示已存在"""
    chat_ids = load_subscribers()
    if chat_id in chat_ids:
        return False
    chat_ids.add(chat_id)
    _save_subscribers(chat_ids)
    return True


def remove_subscriber(chat_id: int) -> bool:
    """移除订阅者，返回 True 表示成功，False 表示不存在"""
    chat_ids = load_subscribers()
    if chat_id not in chat_ids:
        return False
    chat_ids.discard(chat_id)
    _save_subscribers(chat_ids)
    return True
