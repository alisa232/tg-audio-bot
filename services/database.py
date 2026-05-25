import os
import aiosqlite

# Абсолютный путь к базе данных в корне проекта
current_dir = os.path.dirname(os.path.abspath(__file__))
root_dir = os.path.dirname(current_dir)
DB_PATH = os.path.join(root_dir, 'bot_data.db')


async def init_db():
    """Асинхронно создает базу данных и таблицы при запуске"""
    # Используем async с async with
    async with aiosqlite.connect(DB_PATH) as conn:
        async with conn.cursor() as cursor:
            await cursor.execute('''
                CREATE TABLE IF NOT EXISTS usage_stats (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    duration REAL,
                    category TEXT,
                    emotion TEXT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            await conn.commit()


async def log_request(user_id, duration, category, emotion):
    """Асинхронно записывает данные о каждом голосовом в БД"""
    async with aiosqlite.connect(DB_PATH) as conn:
        async with conn.cursor() as cursor:
            await cursor.execute(
                "INSERT INTO usage_stats (user_id, duration, category, emotion) VALUES (?, ?, ?, ?)",
                (user_id, duration, category, emotion)
            )
            await conn.commit()


async def get_bot_stats():
    """Асинхронно возвращает статистику для админа"""
    async with aiosqlite.connect(DB_PATH) as conn:
        async with conn.cursor() as cursor:
            await cursor.execute("SELECT COUNT(DISTINCT user_id), COUNT(id), AVG(duration) FROM usage_stats")
            stats = await cursor.fetchone()
            return stats