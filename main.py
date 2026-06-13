import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN
from database import init_db
from handlers import audio, compress, download, gdrive, menu, photo, transcribe, video
from handlers import admin
from middleware import UserTrackingMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger(__name__)


async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN is not set. Check your .env file.")

    await init_db()

    bot = Bot(token=BOT_TOKEN)
    dp  = Dispatcher(storage=MemoryStorage())

    # Track every user who interacts with the bot
    dp.update.middleware(UserTrackingMiddleware())

    # Router order matters: admin and menu first
    dp.include_router(admin.router)
    dp.include_router(menu.router)
    dp.include_router(photo.router)
    dp.include_router(video.router)
    dp.include_router(audio.router)
    dp.include_router(compress.router)
    dp.include_router(transcribe.router)
    dp.include_router(download.router)
    dp.include_router(gdrive.router)

    log.info("Bot starting...")
    await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())


if __name__ == "__main__":
    asyncio.run(main())
