import datetime
import logging
import os

import pytz
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN 未设置，请检查 .env 文件")

    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise RuntimeError("ANTHROPIC_API_KEY 未设置，请检查 .env 文件")

    from bot import build_application, send_daily_news, send_daily_xhs_fetch

    app = build_application(token)
    cst = pytz.timezone("Asia/Shanghai")

    # 每日新闻推送
    send_hour = int(os.getenv("NEWS_SEND_HOUR", "9"))
    send_minute = int(os.getenv("NEWS_SEND_MINUTE", "0"))
    app.job_queue.run_daily(
        send_daily_news,
        time=datetime.time(send_hour, send_minute, tzinfo=cst),
        name="daily_news",
    )

    # 每日小红书数据推送（仅在配置了 XHS_BLOGGER_ID 时生效）
    if os.environ.get("XHS_BLOGGER_ID"):
        xhs_hour = int(os.getenv("XHS_SEND_HOUR", "20"))
        xhs_minute = int(os.getenv("XHS_SEND_MINUTE", "0"))
        app.job_queue.run_daily(
            send_daily_xhs_fetch,
            time=datetime.time(xhs_hour, xhs_minute, tzinfo=cst),
            name="daily_xhs",
        )
        logger.info(
            f"小红书每日推送已开启，{xhs_hour:02d}:{xhs_minute:02d} CST 自动推送"
        )

    logger.info(
        f"Echo Bot 已启动，每日 {send_hour:02d}:{send_minute:02d} CST 自动推送 AI 新闻"
    )
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
