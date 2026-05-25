import os
import sqlite3

# Динамически определяем абсолютный путь к базе данных в корне проекта
current_dir = os.path.dirname(os.path.abspath(__file__))  # папка services
root_dir = os.path.dirname(current_dir)  # корень проекта
DB_PATH = os.path.join(root_dir, 'bot_data.db')


def init_db():
    """Создает базу данных и таблицы при запуске"""
    # Подключаемся по строгому абсолютному пути
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    # Таблица для статистики: кто, когда, сколько обработал
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS usage_stats (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            duration REAL,
            category TEXT,
            emotion TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()


def log_request(user_id, duration, category, emotion):
    """Записывает данные о каждом голосовом в БД"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO usage_stats (user_id, duration, category, emotion) VALUES (?, ?, ?, ?)",
        (user_id, duration, category, emotion)
    )
    conn.commit()
    conn.close()


def get_bot_stats():
    """Возвращает статистику для админа: (всего юзеров, всего сообщений, средняя длина)"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(DISTINCT user_id), COUNT(id), AVG(duration) FROM usage_stats")
    stats = cursor.fetchone()
    conn.close()
    return stats