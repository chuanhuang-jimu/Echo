"""
博主思想模型持久化

工作流：
  1. /xhs_fetch  → 系统推送当日数据文本 → 用户手动复制到 NotebookLM
  2. NotebookLM 积累博主思想模型摘要
  3. /xhs_context <摘要> → 调用 save_context() 存入本地文件
  4. /xhs_advice → load_context() 读取摘要 + 最新数据 → DeepSeek 生成建议
"""

import os

_CONTEXT_FILE = os.path.join(os.path.dirname(__file__), "xhs_context.txt")


def save_context(text: str) -> None:
    """覆盖保存博主思想模型摘要（来自 NotebookLM）。"""
    with open(_CONTEXT_FILE, "w", encoding="utf-8") as f:
        f.write(text.strip())


def load_context() -> str:
    """读取已保存的博主思想模型摘要，未保存则返回空字符串。"""
    if not os.path.exists(_CONTEXT_FILE):
        return ""
    with open(_CONTEXT_FILE, encoding="utf-8") as f:
        return f.read().strip()


def context_exists() -> bool:
    return bool(load_context())
