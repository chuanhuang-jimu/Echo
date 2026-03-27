import feedparser
import httpx
import os
from bs4 import BeautifulSoup
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

MAX_ITEMS = int(os.getenv("MAX_NEWS_ITEMS", "15"))

FEEDS = [
    # 综合 AI 新闻
    {"name": "TechCrunch AI", "url": "https://techcrunch.com/tag/artificial-intelligence/feed/", "lang": "en"},
    {"name": "The Verge AI", "url": "https://www.theverge.com/ai-artificial-intelligence/rss/index.xml", "lang": "en"},
    {"name": "VentureBeat AI", "url": "https://venturebeat.com/category/ai/feed/", "lang": "en"},
    {"name": "Wired AI", "url": "https://www.wired.com/feed/tag/artificial-intelligence/latest/rss", "lang": "en"},
    {"name": "MIT Tech Review", "url": "https://www.technologyreview.com/feed/", "lang": "en"},
    # 官方博客（Claude / Gemini 动态）
    {"name": "Anthropic", "url": "https://www.anthropic.com/feed", "lang": "en"},
    {"name": "Google AI Blog", "url": "https://blog.google/technology/ai/rss/", "lang": "en"},
    # AI 编程工具动态（GitHub Releases + 官方渠道）
    {"name": "Aider", "url": "https://github.com/Aider-AI/aider/releases.atom", "lang": "en"},
    {"name": "Continue", "url": "https://github.com/continuedev/continue/releases.atom", "lang": "en"},
    {"name": "Cline", "url": "https://github.com/cline/cline/releases.atom", "lang": "en"},
    {"name": "GitHub Blog AI", "url": "https://github.blog/category/ai/feed/", "lang": "en"},
]


def _parse_published(entry) -> datetime:
    """解析 RSS 条目发布时间，返回 UTC datetime。失败时返回当前时间。"""
    for attr in ("published", "updated"):
        val = getattr(entry, attr, None)
        if val:
            try:
                return parsedate_to_datetime(val).astimezone(timezone.utc)
            except Exception:
                pass
    return datetime.now(timezone.utc)


def _format_time_ago(dt: datetime) -> str:
    delta = datetime.now(timezone.utc) - dt
    hours = int(delta.total_seconds() // 3600)
    if hours < 1:
        minutes = int(delta.total_seconds() // 60)
        return f"{minutes}分钟前"
    if hours < 24:
        return f"{hours}小时前"
    days = hours // 24
    return f"{days}天前"


def _extract_content_snippet(entry, max_len: int = 800) -> str:
    """从 RSS 条目提取文章摘要片段，优先用 summary 字段。"""
    for attr in ("summary", "description", "content"):
        raw = getattr(entry, attr, None)
        if raw:
            if isinstance(raw, list):
                raw = raw[0].get("value", "") if raw else ""
            text = BeautifulSoup(raw, "html.parser").get_text(separator=" ", strip=True)
            if len(text) > 50:
                return text[:max_len]
    return ""


def _fetch_article_snippet(url: str, max_len: int = 800) -> str:
    """当 RSS 摘要不足时，抓取文章正文前 max_len 字符。"""
    try:
        resp = httpx.get(url, timeout=10, follow_redirects=True,
                         headers={"User-Agent": "Mozilla/5.0 Echo-NewsBot/1.0"})
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        paragraphs = soup.find_all("p")
        text = " ".join(p.get_text(strip=True) for p in paragraphs if len(p.get_text(strip=True)) > 30)
        return text[:max_len]
    except Exception:
        return ""


def _parse_feed(feed_config: dict, max_items: int) -> list[dict]:
    """解析单个 RSS feed，返回最新 max_items 条新闻。"""
    results = []
    try:
        feed = feedparser.parse(feed_config["url"])
        entries = feed.entries[:max_items * 2]  # 多取一些备用
        for entry in entries:
            title = getattr(entry, "title", "").strip()
            link = getattr(entry, "link", "").strip()
            if not title or not link:
                continue
            published = _parse_published(entry)
            snippet = _extract_content_snippet(entry)
            if not snippet:
                snippet = _fetch_article_snippet(link)
            results.append({
                "title": title,
                "link": link,
                "source": feed_config["name"],
                "lang": feed_config["lang"],
                "published": published,
                "published_str": _format_time_ago(published),
                "content_snippet": snippet,
            })
    except Exception as e:
        print(f"[crawler] 抓取 {feed_config['name']} 失败: {e}")
    return results


def fetch_raw_news() -> list[dict]:
    """抓取所有 RSS 源，返回最多 MAX_ITEMS 条新闻，按时间降序。"""
    items = []
    for feed in FEEDS:
        items.extend(_parse_feed(feed, max_items=3))
    items.sort(key=lambda x: x["published"], reverse=True)
    return items[:MAX_ITEMS]
