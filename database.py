# Работа с базой данных игроков
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

# База лежит рядом с этим файлом, из какой бы папки ни запустили бота
DB_NAME = Path(__file__).with_name("strix_bot.db")


@contextmanager
def connect():
    """Открывает базу, сохраняет изменения и закрывает соединение."""
    with closing(sqlite3.connect(DB_NAME)) as db, db:
        yield db


def init_db():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT NOT NULL,
                points INTEGER NOT NULL DEFAULT 0,
                wins INTEGER NOT NULL DEFAULT 0,
                games INTEGER NOT NULL DEFAULT 0
            )
        """)
        # Добавляем новый столбец в старую базу, данные сохраняются
        columns = [row[1] for row in db.execute("PRAGMA table_info(users)")]
        if "doom_kills" not in columns:
            db.execute("ALTER TABLE users ADD COLUMN doom_kills INTEGER NOT NULL DEFAULT 0")


def register_user(user_id: int, username: str):
    with connect() as db:
        db.execute(
            """
            INSERT INTO users (user_id, username)
            VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET username = excluded.username
            """,
            (user_id, username)
        )


def add_game_result(user_id: int, username: str, points: int, won: bool):
    register_user(user_id, username)
    with connect() as db:
        db.execute(
            """
            UPDATE users
            SET points = points + ?, wins = wins + ?, games = games + 1
            WHERE user_id = ?
            """,
            (points, int(won), user_id)
        )


def add_played_game(user_id: int, username: str):
    register_user(user_id, username)
    with connect() as db:
        db.execute("UPDATE users SET games = games + 1 WHERE user_id = ?", (user_id,))


def add_doom_kill(user_id: int, username: str):
    register_user(user_id, username)
    with connect() as db:
        db.execute("UPDATE users SET doom_kills = doom_kills + 1 WHERE user_id = ?", (user_id,))


def get_profile(user_id: int):
    with connect() as db:
        return db.execute(
            "SELECT username, points, wins, games, doom_kills FROM users WHERE user_id = ?",
            (user_id,)
        ).fetchone()


def get_top(limit: int = 10):
    with connect() as db:
        return db.execute(
            """
            SELECT username, points, wins
            FROM users
            ORDER BY points DESC, wins DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()
