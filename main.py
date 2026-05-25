import asyncio
import os
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.fsm.context import FSMContext
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from dotenv import load_dotenv

# Все импорты строго по одному разу, без дублей
from services.ai_client import transcribe_audio, analyze_text
from services.database import init_db, log_request, get_bot_stats

# Настраиваем логирование
logging.basicConfig(level=logging.INFO)

# Загружаем переменные окружения
load_dotenv()
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID_RAW = os.getenv("ADMIN_ID")

if not TOKEN:
    raise ValueError("❌ КРИТИЧЕСКАЯ ОШИБКА: BOT_TOKEN не найден в файле .env!")

TOKEN = TOKEN.replace('"', '').replace("'", "").strip()

# Безопасная обработка ADMIN_ID (защита от падения при запуске)
ADMIN_ID = None
if ADMIN_ID_RAW:
    try:
        ADMIN_ID = int(ADMIN_ID_RAW.strip())
    except ValueError:
        logging.error("⚠️ Неверный формат ADMIN_ID в .env. Панель администратора недоступна.")

# Инициализируем бота и диспетчер
bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())


# Функция создания клавиатуры
def get_main_keyboard():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📜 Итог (Суть)", callback_data="show_summary")],
        [InlineKeyboardButton(text="🔑 Главные мысли", callback_data="show_keypoints")],
        [InlineKeyboardButton(text="🎭 Эмоциональный тон", callback_data="show_emotion")]
    ])
    return keyboard


# БЛОК КОМАНД!!!!

@dp.message(Command("start"))
async def start_command(message: types.Message):
    await message.answer("Привет! Кидай голосовое, аудио или видеокружок до 3 минут, а я распишу суть. Набери /help для инструкций.")


@dp.message(Command("help"))
async def help_command(message: types.Message):
    text = (
        "📌 **Как работает бот:**\n"
        "Отправь или перешли аудио/видео (до 3 минут), или сделай на него реплай командой /sum, и я распишу его суть.\n\n"
        "⚙️ **Ограничения:**\n"
        "• Длина записи: строго до 3 минут.\n"
        "• Форматы: голосовые, аудиофайлы (.mp3/.ogg), видеокружки.\n\n"
        "⚠️ **ЕСЛИ БОТ НЕ РАБОТАЕТ В ГРУППЕ:**\n"
        "Телеграм строго защищает приватность пользователей. В некоторых группах бот физически «не видит» чужие сообщения или реплаи.\n\n"
        "**Как это починить:**\n"
        "1. **Идеально:** Выдайте боту права Администратора в группе (достаточно права на удаление сообщений). Это снимет с него «слепоту».\n"
        "2. **Альтернатива:** Если админку дать нельзя, просто перешлите нужное голосовое мне в личные сообщения — здесь я работаю без ограничений."
    )
    await message.answer(text, parse_mode="Markdown")


@dp.message(Command("stats"))
async def stats_command(message: types.Message):
    if not ADMIN_ID or message.from_user.id != ADMIN_ID:
        return
        
    stats = await get_bot_stats()
    text = (
        "👑 **Панель администратора системы**\n\n"
        f"👥 Уникальных пользователей: {stats[0]}\n"
        f"🎙 Обработано аудиозаписей: {stats[1]}\n"  # Исправлена опечатка преподавателя
        f"⏱ Средняя длина аудио: {round(stats[2] or 0, 1)} сек."
    )
    await message.answer(text, parse_mode="Markdown")


# ОБРАБОТКА ПО ЗАПРОСУ В ГРУППЕ !!!!

@dp.message(Command("sum"))
async def make_summary_on_demand(message: types.Message, state: FSMContext):
    if not message.reply_to_message:
        await message.reply("Эй, этой командой нужно отвечать на голосовое или кружочек!")
        return

    original_msg = message.reply_to_message

    if original_msg.voice:
        file_id = original_msg.voice.file_id
        duration = original_msg.voice.duration
        ext = "ogg"
    elif original_msg.audio:
        file_id = original_msg.audio.file_id
        duration = original_msg.audio.duration
        ext = "mp3"
    elif original_msg.video_note:
        file_id = original_msg.video_note.file_id
        duration = original_msg.video_note.duration
        ext = "mp4"
    else:
        await message.reply("Ты ответил на обычный текст или картинку. Я работаю только с аудио и видеокружками!")
        return

    status_msg = await message.reply("📥 Принимаю файл из группы...")
    local_filename = f"group_media_{file_id[:10]}.{ext}"

    try:
        if duration is None:
            logging.warning(f"⚠️ Не удалось определить длительность файла {file_id}. Пропускаем проверку.")
            duration = 0

        if duration > 180:
            await status_msg.edit_text("❌ Слишком длинно. Система принимает записи до 3 минут.")
            return

        # Скачивание файла на диск
        file_info = await bot.get_file(file_id)
        await bot.download_file(file_info.file_path, local_filename)
        
        await status_msg.edit_text("👂 Слушаю и расшифровываю...")
        text_result = await transcribe_audio(local_filename)

        if not text_result or len(text_result.strip()) < 5 or "субтитр" in text_result.lower():
            await status_msg.edit_text("😶 В сообщении не обнаружено разборчивой речи.")
            return

        await status_msg.edit_text("🧠 Анализирую суть...")
        analysis = await analyze_text(text_result)

        await log_request(
            user_id=message.from_user.id,
            duration=duration,
            category=analysis.get('category', 'Не определена'),
            emotion=analysis.get('emotion', 'Не определен')
        )

        # Сохраняем результат в состояние для кнопок
        await state.update_data(analysis_data=analysis)

        response_text = (
            f"✅ **Анализ завершен!**\n\n"
            f"📊 **Категория:** {analysis.get('category', 'Не определена')}\n"
            f"🎭 **Первичный тон:** {analysis.get('emotion', 'Не определен')}\n\n"
            f"Используй кнопки ниже для детального просмотра 👇"
        )
        await status_msg.edit_text(response_text, reply_markup=get_main_keyboard(), parse_mode="Markdown")

    except Exception as e:
        logging.error(f"Ошибка при обработке по команде /sum: {e}", exc_info=True)
        await status_msg.edit_text("💥 Произошла техническая ошибка. Попробуйте позже.")
        
    finally:
        # Очистка диска
        if os.path.exists(local_filename):
            os.remove(local_filename)


# ЛОГИКА ОБРАБОТКИ МЕДИА !!!!

@dp.message(F.voice | F.audio | F.video_note)
async def handle_media(message: types.Message, state: FSMContext):
    status_msg = await message.answer("📥 Принимаю файл...")
    
    # Динамически определяем тип контента и берем правильный file_id
    if message.voice:
        file_id = message.voice.file_id
        duration = message.voice.duration
        ext = "ogg"
    elif message.audio:
        file_id = message.audio.file_id
        duration = message.audio.duration
        ext = "mp3"
    elif message.video_note:
        file_id = message.video_note.file_id
        duration = message.video_note.duration
        ext = "mp4"
    else:
        return

    local_filename = f"media_{file_id[:10]}.{ext}"
    
    try:
        if duration is None:
            logging.warning(f"⚠️ Не удалось определить длительность файла {file_id}. Пропускаем проверку.")
            duration = 0
            
        if duration > 180:
            await status_msg.edit_text("❌ Слишком длинно. Система принимает записи до 3 минут.")
            return

        file_info = await bot.get_file(file_id)
        await bot.download_file(file_info.file_path, local_filename)
        
        await status_msg.edit_text("👂 Слушаю и расшифровываю...")
        text_result = await transcribe_audio(local_filename)

        if not text_result or len(text_result.strip()) < 5 or "субтитр" in text_result.lower():
            await status_msg.edit_text("😶 В сообщении не обнаружено разборчивой речи (возможно, это тишина или фоновый шум).")
            return

        await status_msg.edit_text("🧠 Анализирую суть...")
        analysis = await analyze_text(text_result)

        # Запись статистики в БД 
        await log_request(
            user_id=message.from_user.id,
            duration=duration,
            category=analysis.get('category', 'Не определена'),
            emotion=analysis.get('emotion', 'Не определен')
        )

        # Сохраняем результат в состояние для кнопок
        await state.update_data(analysis_data=analysis)

        response_text = (
            f"✅ **Анализ завершен!**\n\n"
            f"📊 **Категория:** {analysis.get('category', 'Не определена')}\n"
            f"🎭 **Первичный тон:** {analysis.get('emotion', 'Не определен')}\n\n"
            f"Используй кнопки ниже для детального просмотра 👇"
        )
        await status_msg.edit_text(response_text, reply_markup=get_main_keyboard(), parse_mode="Markdown")

    except Exception as e:
        logging.error(f"Ошибка при обработке медиа: {e}", exc_info=True)
        await status_msg.edit_text("💥 Произошла техническая ошибка. Попробуйте позже.")
        
    finally:
        # удаляем временный файл
        if os.path.exists(local_filename):
            os.remove(local_filename)


# ОБРАБОТКА ИНЛАЙН-КНОПОК !!!!!!

@dp.callback_query(F.data.startswith("show_"))
async def callback_handler(callback: types.CallbackQuery, state: FSMContext):
    await callback.answer()
    
    user_data = await state.get_data()
    analysis = user_data.get("analysis_data")
    
    if not analysis:
        await callback.message.edit_text("❌ Данные устарели. Отправь новое голосовое.")
        return

    action = callback.data.split("_")[1]
    
    if action == "summary":
        text = f"📝 **Краткая суть сообщения:**\n{analysis.get('summary', 'Нет выжимки')}"
    elif action == "keypoints":
        key_points = analysis.get('key_points', [])
        if key_points:
            text = "🔑 **Главные мысли и тезисы:**\n" + "\n".join([f"— {kp}" for kp in key_points])
        else:
            text = "🔑 **Главные мысли:**\nНе удалось выделить четкие тезисы."
    elif action == "emotion":
        text = f"🎭 **Анализ эмоционального состояния спикера:**\nВ сообщении преобладает тон: *{analysis.get('emotion', 'не определен')}*."
    else:
        text = "Произошла ошибка."

    try:
        await callback.message.edit_text(text, reply_markup=get_main_keyboard(), parse_mode="Markdown")
    except Exception as e:
        logging.warning(f"Ошибка Markdown: {e}. Отправляем чистый текст.")
        try:
            await callback.message.edit_text(text, reply_markup=get_main_keyboard(), parse_mode=None)
        except Exception as critical_e:
            logging.error(f"Критическая ошибка обновления сообщения: {critical_e}")

async def main():
    await init_db()
    print("🚀 Бот успешно запущен! Все системы активны.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())