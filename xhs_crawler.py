"""
小红书数据抓取模块

依赖：pip install xhs>=4.0
Cookie 获取：浏览器登录 xiaohongshu.com → F12 → Application → Cookies
  复制 a1、web_session、gid 三个值，拼成字符串写入 .env：
  XHS_COOKIE=a1=xxx; web_session=yyy; gid=zzz

注意：XhsClient 的方法名和返回字段以实际安装的 xhs 库版本为准，
      如遇 AttributeError 请对照库文档调整下方字段名。
"""

import os
from datetime import datetime


def _make_client():
    from xhs import XhsClient

    cookie = os.environ.get("XHS_COOKIE", "").strip()
    if not cookie:
        raise RuntimeError(
            "请在 .env 中设置 XHS_COOKIE\n"
            "获取方法：浏览器登录小红书 → F12 → Application → Cookies\n"
            "复制 a1、web_session、gid，拼成：a1=xxx; web_session=yyy; gid=zzz"
        )
    return XhsClient(cookie=cookie)


def fetch_blogger_data(user_id: str,
                       note_limit: int = 10,
                       comment_limit: int = 10) -> dict:
    """
    抓取指定博主的最新笔记和评论。

    返回结构：
    {
      "date": "2026-03-21",
      "blogger": {"name": "...", "desc": "..."},
      "notes": [
        {"title": "...", "content": "...", "likes": 123,
         "comments": ["评论1", "评论2", ...]},
        ...
      ]
    }
    """
    client = _make_client()

    # 获取博主基础信息
    user_info = client.get_user_info(user_id)

    # 获取笔记列表（只要元数据：note_id）
    notes_meta = client.get_user_all_notes(user_id)
    notes_meta = notes_meta[:note_limit]

    notes = []
    for meta in notes_meta:
        # 不同版本库字段名可能是 "id" 或 "note_id"
        note_id = meta.get("id") or meta.get("note_id", "")
        if not note_id:
            continue
        try:
            note = client.get_note_by_id(note_id)
            comments_raw = client.get_note_comments(note_id, num=comment_limit)

            # 点赞数字段：新版 API 在 interact_info 下，旧版直接在顶层
            interact = note.get("interact_info", {})
            likes = interact.get("liked_count") or note.get("likes", 0)

            # 评论文本字段：通常是 "content"，子回复在 "sub_comments"
            comments = [
                c.get("content", "")
                for c in comments_raw
                if c.get("content")
            ]

            notes.append({
                "title":    note.get("title", "（无标题）"),
                "content":  note.get("desc", ""),
                "likes":    likes,
                "comments": comments,
            })
        except Exception:
            # 单篇笔记失败不中断整体流程
            continue

    return {
        "date":    datetime.now().strftime("%Y-%m-%d"),
        "blogger": {
            "name": user_info.get("nickname", user_id),
            "desc": user_info.get("desc", ""),
        },
        "notes": notes,
    }


def format_for_notebooklm(data: dict) -> str:
    """
    将抓取数据格式化为适合复制到 NotebookLM 的纯文本。
    """
    blogger = data["blogger"]
    lines = [
        f"=== {blogger['name']} · {data['date']} ===",
        f"简介：{blogger['desc']}",
        "",
    ]
    for i, note in enumerate(data["notes"], 1):
        lines.append(f"【笔记{i}】{note['title']}  （点赞 {note['likes']}）")
        lines.append(note["content"][:800])
        if note["comments"]:
            lines.append("读者评论：")
            for c in note["comments"][:10]:
                lines.append(f"  · {c}")
        lines.append("")

    return "\n".join(lines)
