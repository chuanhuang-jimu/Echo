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

logger = logging.getLogger(__name__)

CST = pytz.timezone("Asia/Shanghai")

CATEGORIES = ["🔬 技术突破", "🛠️ 编程工具", "🚀 现象级产品", "💰 商业变现", "🔥 热点事件"]


def _escape(text: str) -> str:
    """Escape special characters for MarkdownV2."""
    special = r"\_*[]()~`>#+-=|{}.!"
    return "".join(f"\\{c}" if c in special else c for c in text)


def _format_news_message(items: list[dict]) -> str:
    today = datetime.now(CST).strftime("%Y\\-%m\\-%d")
    lines = [f"⚡ *Echo · {today}*"]

    # 按分类分组
    grouped = {}
    for item in items:
        cat = item.get("category", "🔥 热点事件")
        grouped.setdefault(cat, []).append(item)

    for cat in CATEGORIES:
        cat_items = grouped.get(cat, [])
        if not cat_items:
            continue
        lines.append(f"\n*{_escape(cat)}*")
        for item in cat_items:
            title_cn = item.get("title_cn", item["title"])
            summary_cn = item.get("summary_cn", "")
            link = item["link"]
            source = item["source"]
            published = item["published_str"]

            lines.append(f"\n[{_escape(title_cn)}]({link})")
            if summary_cn:
                lines.append(_escape(summary_cn))
            lines.append(f"_{_escape(source)} · {_escape(published)}_")

    lines.append(f"\n_共 {len(items)} 条 · 每日 09:00 推送_")
    return "\n".join(lines)


def _split_message(text: str, limit: int = 4096) -> list[str]:
    """Split message into chunks under Telegram's character limit."""
    if len(text) <= limit:
        return [text]
    chunks, current = [], []
    current_len = 0
    for line in text.split("\n"):
        # +1 for the newline we'll rejoin with
        if current_len + len(line) + 1 > limit and current:
            chunks.append("\n".join(current))
            current, current_len = [], 0
        current.append(line)
        current_len += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks


async def _enrich_with_summaries(items: list[dict]) -> list[dict]:
    """并发调用 LLM 为每条新闻生成分类和摘要。"""
    loop = asyncio.get_event_loop()

    async def summarize_one(item: dict) -> dict:
        result = await loop.run_in_executor(
            None,
            summarize_article,
            item["title"],
            item["content_snippet"],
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
        "*Echo \\- AI 资讯助手*\n\n"
        "/start — 订阅每日 AI 新闻推送\n"
        "/stop  — 取消订阅\n"
        "/news  — 立即获取今日最新 AI 资讯\n"
        "/help  — 显示此帮助\n\n"
        "每天 09:00 北京时间自动推送 AI 头条，含分类标签和中文点评。",
        parse_mode=ParseMode.MARKDOWN_V2,
    )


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

    enriched = await _enrich_with_summaries(raw)
    message = _format_news_message(enriched)

    chunks = _split_message(message)
    for chat_id in chat_ids:
        try:
            for chunk in chunks:
                await bot.send_message(
                    chat_id=chat_id,
                    text=chunk,
                    parse_mode=ParseMode.MARKDOWN_V2,
                    disable_web_page_preview=True,
                )
        except Exception as e:
            logger.error(f"[bot] 发送给 {chat_id} 失败: {e}")


def build_application(token: str) -> Application:
    app = (
        Application.builder()
        .token(token)
        .read_timeout(30)
        .write_timeout(30)
        .connect_timeout(15)
        .build()
    )
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CommandHandler("news", cmd_news))
    app.add_handler(CommandHandler("help", cmd_help))
    return app
