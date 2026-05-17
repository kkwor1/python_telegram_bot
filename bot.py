import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode

from config import settings
from database.db import create_pool, close_pool
from scheduler.reminders import scheduler, restore_reminders

from handlers.start import router as start_router
from handlers.booking import router as booking_router
from handlers.my_booking import router as my_booking_router
from handlers.admin.main import router as admin_main_router
from handlers.admin.services import router as admin_services_router
from handlers.admin.barbers import router as admin_barbers_router
from handlers.admin.schedule import router as admin_schedule_router
from handlers.admin.bookings import router as admin_bookings_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    # Порядок важен: общие роутеры первыми, потом специфичные
    dp.include_router(start_router)
    dp.include_router(admin_main_router)
    dp.include_router(admin_services_router)
    dp.include_router(admin_barbers_router)
    dp.include_router(admin_schedule_router)
    dp.include_router(admin_bookings_router)
    dp.include_router(booking_router)
    dp.include_router(my_booking_router)

    await create_pool()
    logger.info("Database pool created")

    scheduler.start()
    await restore_reminders()
    logger.info("Scheduler started, reminders restored")

    try:
        logger.info("Bot is starting...")
        await dp.start_polling(bot)
    finally:
        scheduler.shutdown()
        await close_pool()
        await bot.session.close()
        logger.info("Bot stopped")


if __name__ == "__main__":
    asyncio.run(main())
