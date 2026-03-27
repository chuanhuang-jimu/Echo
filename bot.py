import asyncio
import logging
import os
from datetime import datetime

import pytz
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes
from telegram.constants import ParseMode

from subscribers import add_subscriber, remove_subscriber, load_subscribers
from crawler import fetch_raw_news
from summarizer import summarize_article
from xhs_crawler import fetch_blogger_data, format_for_notebooklm
from xhs_advisor import generate_advice
from xhs_context import save_context, load_context, context_exists

logger = logging.getLogger(__name__)

CST = pytz.timezone("Asia/Shanghai")


def _format_news_message(
    intl_items: list[dict],
    cn_items: list[dict],
    devtools_items: list[dict] | None = None,
) -> str:
    today = datetime.now(CST).strftime("%Y-%m-%d")
    lines = [f"📰 *AI 日报 · {today}*\n"]

    if intl_items:
        lines.append("🌍 *国际动态*")
        lines.append("━━━━━━━━━━━━━━")
        for i, item in enumerate(intl_items, 1):
            title_cn = item.get("title_cn", item["title"])
            summary_cn = item.get("summary_cn", "")
            link = item["link"]
            source = item["source"]
            published = item["published_str"]

            lines.append(f"\n*{i}\\. {_escape(title_cn)}*")
            if summary_cn:
                lines.append(f"   {_escape(summary_cn)}")
            lines.append(f"   [{_escape(source)} · {published}]({link})")

    if cn_items:
        lines.append(f"\n🇨🇳 *国内动态*")
        lines.append("━━━━━━━━━━━━━━")
        for i, item in enumerate(cn_items, len(intl_items) + 1):
            title_cn = item.get("title_cn", item["title"])
            summary_cn = item.get("summary_cn", "")
            link = item["link"]
            source = item["source"]
            published = item["published_str"]

            lines.append(f"\n*{i}\\. {_escape(title_cn)}*")
            if summary_cn:
                lines.append(f"   {_escape(summary_cn)}")
            lines.append(f"   [{_escape(source)} · {published}]({link})")

    if devtools_items:
        offset = len(intl_items) + len(cn_items)
        lines.append(f"\n💻 *开发工具动态*")
        lines.append("━━━━━━━━━━━━━━")
        for i, item in enumerate(devtools_items, offset + 1):
            title_cn = item.get("title_cn", item["title"])
            summary_cn = item.get("summary_cn", "")
            link = item["link"]
            source = item["source"]
            published = item["published_str"]

            lines.append(f"\n*{i}\\. {_escape(title_cn)}*")
            if summary_cn:
                lines.append(f"   {_escape(summary_cn)}")
            lines.append(f"   [{_escape(source)} · {published}]({link})")

    total = len(intl_items) + len(cn_items) + len(devtools_items or [])
    lines.append(f"\n共 {total} 条 · 每日 09:00 CST 更新")
    return "\n".join(lines)


def _escape(text: str) -> str:
    """Escape special characters for MarkdownV2."""
    special = r"\_*[]()~`>#+-=|{}.!"
    return "".join(f"\\{c}" if c in special else c for c in text)


async def _enrich_with_summaries(items: list[dict]) -> list[dict]:
    """并发调用 Claude API 为每条新闻生成摘要。"""
    loop = asyncio.get_event_loop()

    async def summarize_one(item: dict) -> dict:
        result = await loop.run_in_executor(
            None,
            summarize_article,
            item["title"],
            item["content_snippet"],
            item["lang"],
        )
        return {**item, **result}

    return await asyncio.gather(*[summarize_one(item) for item in items])


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    is_new = add_subscriber(chat_id)
    if is_new:
        await update.message.reply_text(
            "✅ 订阅成功！\n\n"
            "您将在每天 *09:00 北京时间* 收到 AI 头条推送。\n\n"
            "发送 /news 可立即获取今日最新资讯。",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        await update.message.reply_text("您已订阅，无需重复操作。发送 /news 可立即获取最新资讯。")


async def cmd_stop(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    removed = remove_subscriber(chat_id)
    if removed:
        await update.message.reply_text("✅ 已取消订阅。发送 /start 可重新订阅。")
    else:
        await update.message.reply_text("您尚未订阅。发送 /start 开始订阅。")


async def cmd_news(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("正在抓取最新 AI 资讯，请稍候……")
    await _fetch_and_send(context.bot, [update.effective_chat.id])


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "*Echo - AI 资讯助手*\n\n"
        "/start — 订阅每日 AI 新闻推送\n"
        "/stop  — 取消订阅\n"
        "/news  — 立即获取今日最新 AI 资讯\n"
        "/help  — 显示此帮助\n\n"
        "*小红书博主追踪*\n"
        "/xhs\\_fetch   — 抓取博主最新笔记+评论（可复制到 NotebookLM）\n"
        "/xhs\\_context — 查看或更新博主思想模型摘要\n"
        "/xhs\\_advice  — 生成今日投资参考建议\n\n"
        "每天 09:00 北京时间自动推送国内外 AI 头条 \\+ 开发工具动态，含中文摘要。",
        parse_mode=ParseMode.MARKDOWN,
    )


# ── 小红书命令 ────────────────────────────────────────────────────────────────

def _xhs_user_id() -> str:
    uid = os.environ.get("XHS_BLOGGER_ID", "").strip()
    if not uid:
        raise RuntimeError("请在 .env 中设置 XHS_BLOGGER_ID（博主主页 URL 中的用户 ID）")
    return uid


async def cmd_xhs_fetch(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """抓取最新 XHS 数据并发送格式化文本（用于手动复制到 NotebookLM）。"""
    try:
        user_id = _xhs_user_id()
    except RuntimeError as e:
        await update.message.reply_text(f"⚠️ {e}")
        return

    await update.message.reply_text("📥 正在抓取最新笔记和评论，请稍候……")

    loop = asyncio.get_event_loop()
    note_limit = int(os.getenv("XHS_NOTE_LIMIT", "10"))
    comment_limit = int(os.getenv("XHS_COMMENT_LIMIT", "10"))

    try:
        data = await loop.run_in_executor(
            None, fetch_blogger_data, user_id, note_limit, comment_limit
        )
    except Exception as e:
        logger.error(f"[xhs] 抓取失败: {e}")
        await update.message.reply_text(f"⚠️ 抓取失败：{e}")
        return

    text = format_for_notebooklm(data)
    note_count = len(data["notes"])
    await update.message.reply_text(
        f"✅ 已抓取 {note_count} 篇笔记\n"
        f"请复制以下内容到 NotebookLM，再用 /xhs\\_context 存入分析摘要。\n\n"
        f"获取建议请发送 /xhs\\_advice",
        parse_mode=ParseMode.MARKDOWN,
    )

    # 超长时分段发送（Telegram 单条限 4096 字符）
    for chunk in [text[i:i + 4000] for i in range(0, len(text), 4000)]:
        await update.message.reply_text(chunk)


async def cmd_xhs_context(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """存储或查看博主思想模型摘要（来自 NotebookLM）。"""
    args = " ".join(context.args or []).strip()
    if args:
        save_context(args)
        await update.message.reply_text(
            "✅ 博主思想模型已更新。\n"
            "下次执行 /xhs\\_advice 时将自动使用此模型。",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        saved = load_context()
        if saved:
            preview = saved[:1000] + ("……（已截断）" if len(saved) > 1000 else "")
            await update.message.reply_text(f"当前博主思想模型：\n\n{preview}")
        else:
            await update.message.reply_text(
                "尚未保存博主思想模型。\n\n"
                "操作步骤：\n"
                "1. 发送 /xhs\\_fetch 获取最新数据\n"
                "2. 将数据复制到 NotebookLM\n"
                "3. 让 NotebookLM 生成博主思想模型摘要\n"
                "4. 发送 /xhs\\_context <摘要文本> 存入系统",
                parse_mode=ParseMode.MARKDOWN,
            )


async def cmd_xhs_advice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """抓取最新内容 + 博主思想模型 → DeepSeek → 投资参考建议。"""
    try:
        user_id = _xhs_user_id()
    except RuntimeError as e:
        await update.message.reply_text(f"⚠️ {e}")
        return

    if not context_exists():
        await update.message.reply_text(
            "⚠️ 尚未保存博主思想模型，建议先完成以下步骤以获得更准确的分析：\n\n"
            "1. /xhs\\_fetch → 复制数据到 NotebookLM\n"
            "2. /xhs\\_context <摘要> → 存入模型\n\n"
            "仍将基于今日数据生成分析，正在处理……",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        await update.message.reply_text("🤖 正在生成投资参考建议，约需 20–40 秒……")

    loop = asyncio.get_event_loop()
    note_limit = int(os.getenv("XHS_NOTE_LIMIT", "10"))
    comment_limit = int(os.getenv("XHS_COMMENT_LIMIT", "10"))

    try:
        data = await loop.run_in_executor(
            None, fetch_blogger_data, user_id, note_limit, comment_limit
        )
        advice = await loop.run_in_executor(None, generate_advice, data)
    except Exception as e:
        logger.error(f"[xhs] 建议生成失败: {e}")
        await update.message.reply_text(f"⚠️ 分析失败：{e}")
        return

    blogger_name = data["blogger"].get("name", "博主")
    date = data.get("date", "")
    header = f"📊 {blogger_name} · {date} 分析报告\n\n"
    await update.message.reply_text(header + advice)


async def send_daily_news(context: ContextTypes.DEFAULT_TYPE) -> None:
    """JobQueue 回调：推送给所有订阅者。"""
    subscribers = load_subscribers()
    if not subscribers:
        logger.info("[bot] 暂无订阅者，跳过推送")
        return
    await _fetch_and_send(context.bot, list(subscribers))


async def _fetch_and_send(bot, chat_ids: list[int]) -> None:
    loop = asyncio.get_event_loop()
    try:
        raw = await loop.run_in_executor(None, fetch_raw_news)
    except Exception as e:
        logger.error(f"[bot] 抓取新闻失败: {e}")
        for chat_id in chat_ids:
            try:
                await bot.send_message(chat_id=chat_id, text="⚠️ 抓取新闻时出错，请稍后重试。")
            except Exception:
                pass
        return

    # 并发生成摘要
    intl_enriched, cn_enriched, devtools_enriched = await asyncio.gather(
        _enrich_with_summaries(raw["intl"]),
        _enrich_with_summaries(raw["cn"]),
        _enrich_with_summaries(raw.get("devtools", [])),
    )

    message = _format_news_message(intl_enriched, cn_enriched, devtools_enriched)

    for chat_id in chat_ids:
        try:
            await bot.send_message(
                chat_id=chat_id,
                text=message,
                parse_mode=ParseMode.MARKDOWN_V2,
                disable_web_page_preview=True,
            )
        except Exception as e:
            logger.error(f"[bot] 发送给 {chat_id} 失败: {e}")


async def send_daily_xhs_fetch(context: ContextTypes.DEFAULT_TYPE) -> None:
    """JobQueue 回调：每日自动推送博主最新数据给所有订阅者。"""
    subscribers = load_subscribers()
    if not subscribers:
        return

    try:
        user_id = _xhs_user_id()
    except RuntimeError:
        logger.warning("[xhs] XHS_BLOGGER_ID 未设置，跳过每日推送")
        return

    loop = asyncio.get_event_loop()
    note_limit = int(os.getenv("XHS_NOTE_LIMIT", "10"))
    comment_limit = int(os.getenv("XHS_COMMENT_LIMIT", "10"))

    try:
        data = await loop.run_in_executor(
            None, fetch_blogger_data, user_id, note_limit, comment_limit
        )
    except Exception as e:
        logger.error(f"[xhs] 每日抓取失败: {e}")
        return

    text = format_for_notebooklm(data)
    note_count = len(data["notes"])
    header = (
        f"📥 博主每日数据更新（{data['date']}）\n"
        f"共 {note_count} 篇笔记，请复制到 NotebookLM 更新模型。\n"
        f"获取建议请发送 /xhs_advice\n\n"
    )
    for chat_id in subscribers:
        try:
            await context.bot.send_message(chat_id=chat_id, text=header)
            for chunk in [text[i:i + 4000] for i in range(0, len(text), 4000)]:
                await context.bot.send_message(chat_id=chat_id, text=chunk)
        except Exception as e:
            logger.error(f"[xhs] 推送给 {chat_id} 失败: {e}")


def build_application(token: str) -> Application:
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CommandHandler("news", cmd_news))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("xhs_fetch",   cmd_xhs_fetch))
    app.add_handler(CommandHandler("xhs_context", cmd_xhs_context))
    app.add_handler(CommandHandler("xhs_advice",  cmd_xhs_advice))
    return app
