import sqlite3

def init_db():
    """Создает базу данных и таблицы при запуске"""
    conn = sqlite3.connect('bot_data.db')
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
    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO usage_stats (user_id, duration, category, emotion) VALUES (?, ?, ?, ?)",
        (user_id, duration, category, emotion)
    )
    conn.commit()
    conn.close()

def get_bot_stats():
    """Возвращает статистику для админа: (всего юзеров, всего сообщений, средняя длина)"""
    conn = sqlite3.connect('bot_data.db')
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(DISTINCT user_id), COUNT(id), AVG(duration) FROM usage_stats")
    stats = cursor.fetchone()
    conn.close()
    return stats