import datetime
import logging
import os

import pytz
from dotenv import load_dotenv

load_dotenv()

_log_file = os.path.join(os.path.dirname(__file__), "bot.log")
logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(_log_file, encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN 未设置，请检查 .env 文件")

    from llm import get_llm
    try:
        get_llm("news")
    except RuntimeError as e:
        raise RuntimeError(f"LLM 配置错误: {e}")

    from bot import build_application, send_daily_news

    app = build_application(token)

    send_hour = int(os.getenv("NEWS_SEND_HOUR", "9"))
    send_minute = int(os.getenv("NEWS_SEND_MINUTE", "0"))
    cst = pytz.timezone("Asia/Shanghai")

    app.job_queue.run_daily(
        send_daily_news,
        time=datetime.time(send_hour, send_minute, tzinfo=cst),
        name="daily_news",
    )

    logger.info(
        f"Echo Bot 已启动，每日 {send_hour:02d}:{send_minute:02d} CST 自动推送 AI 新闻"
    )
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
