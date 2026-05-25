import os
import json
from groq import AsyncGroq
from dotenv import load_dotenv
import logging

# Находим путь к папке, где лежит этот файл, и поднимаемся на уровень выше
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(current_dir)
env_path = os.path.join(root_dir, '.env')

# Принудительно загружаем .env по абсолютному пути корня
load_dotenv(dotenv_path=env_path)

# Вытаскиваем ключ
raw_groq_key = os.getenv("GROQ_API_KEY")

if not raw_groq_key:
    raise ValueError(
        "❌ КРИТИЧЕСКАЯ ОШИБКА: Ключ GROQ_API_KEY не найден в файле .env!\n"
        "Проверь, что в файле .env написано именно: GROQ_API_KEY=твой_ключ"
    )

# Очищаем от случайных кавычек и пробелов, которые ломают запросы 
CLEAN_GROQ_KEY = raw_groq_key.replace('"', '').replace("'", "").strip()

# Инициализируем асинхронный клиент Groq с чистым ключом
groq_client = AsyncGroq(api_key=CLEAN_GROQ_KEY)


async def transcribe_audio(file_path: str) -> str:
    """Перевод аудио в текст через Whisper"""
    with open(file_path, "rb") as audio_file:
        transcription = await groq_client.audio.transcriptions.create(
            file=(file_path, audio_file),
            model="whisper-large-v3",
            language="ru"
        )
    return transcription.text


async def analyze_text(text: str) -> dict:
    """Анализ сути, структуры и эмоций текста. Возвращает строго JSON (словарь)"""
    prompt = (
        "Ты — строгий аналитик текста. Тебе передана сырая автоматическая расшифровка голосового сообщения.\n"
        "ТВОЕ ГЛАВНОЕ ПРАВИЛО: Запрещено выдумывать факты, события или имена. Опирайся ТОЛЬКО на исходный текст. Если текст обрывистый — работай с тем, что есть.\n\n"
        "Ответь СТРОГО в формате JSON. Структура объекта:\n"
        "{\n"
        '  "corrected_text": "Шаг 1. Перепиши исходный текст, логически связывая слова и исправляя ошибки распознавания речи.",\n'
        '  "category": "категория (работа, учеба, быт, личное, спам)",\n'
        '  "emotion": "основная эмоция (нейтрально, радость, злость, удивление, тревога, грусть, сарказм)",\n'
        '  "summary": "Шаг 2. Выжимка сути из corrected_text в 2-3 предложениях, без воды, сохраняя живой стиль.",\n'
        '  "key_points": ["Шаг 3. Ключевой факт 1", "Ключевой факт 2"]\n'
        "}"
    )

    try:
        completion = await groq_client.chat.completions.create(
            model="llama-3.3-70b-versatile",
            response_format={"type": "json_object"},  # Требуем от модели строгий JSON
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": text}
            ],
            temperature=0.3
        )
        
        raw_content = completion.choices[0].message.content

    except Exception as network_error:
        # Логируем конкретную сетевую ошибку API
        logging.error(f"❌ Ошибка вызова Groq API: {network_error}", exc_info=True)
        # Возвращаем заглушку, чтобы бот не упал, а выдал хоть что-то адекватное
        return {
            "corrected_text": text,
            "category": "Ошибка API",
            "emotion": "Не определен",
            "summary": "Не удалось связаться с нейросетью для анализа текста.",
            "key_points": ["Проверьте подключение к сети", "Проверьте баланс/лимиты ключа Groq"]
        }

    try:
        return json.loads(raw_content)
        
    except json.JSONDecodeError as json_error:
        logging.warning(f"⚠️ Groq вернул некорректный JSON: {json_error}. Текст ответа: {raw_content}")
        return {
            "corrected_text": text,
            "category": "Ошибка парсинга",
            "emotion": "Не определен",
            "summary": "Нейросеть прислала ответ в неверном формате.",
            "key_points": ["Повторите попытку позже"]
        }
    