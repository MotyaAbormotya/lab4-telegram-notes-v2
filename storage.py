"""Хранилище заметок и настроек с привязкой к ID пользователя Telegram."""

import sqlite3
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path


class NotesError(Exception):
    """Ошибка ввода или работы с заметками."""


@dataclass(frozen=True)
class Note:
    id: int
    title: str
    body: str


class NotesStore:
    def __init__(self, path: Path):
        self.path = path
        with self._db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    owner_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS notes_owner ON notes(owner_id, id);
                CREATE TABLE IF NOT EXISTS settings (
                    owner_id INTEGER PRIMARY KEY,
                    sort TEXT NOT NULL CHECK(sort IN ('new', 'old'))
                );
            """)

    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.path, timeout=3)) as db, db:
            yield db

    @staticmethod
    def _validate(title: str, body: str) -> tuple[str, str]:
        title, body = title.strip(), body.strip()
        if not 1 <= len(title) <= 80:
            raise NotesError("Заголовок должен содержать от 1 до 80 символов.")
        if not 1 <= len(body) <= 1500:
            raise NotesError("Текст должен содержать от 1 до 1500 символов.")
        return title, body

    def create(self, owner: int, title: str, body: str) -> Note:
        title, body = self._validate(title, body)
        with self._db() as db:
            result = db.execute(
                "INSERT INTO notes (owner_id, title, body) VALUES (?, ?, ?)",
                (owner, title, body),
            )
            return Note(result.lastrowid, title, body)

    def get(self, owner: int, note_id: int) -> Note:
        with self._db() as db:
            row = db.execute(
                "SELECT id, title, body FROM notes WHERE owner_id = ? AND id = ?",
                (owner, note_id),
            ).fetchone()
            if row is None:
                raise NotesError("Заметка не найдена.")
            return Note(*row)

    def list_page(self, owner: int, limit: int, offset: int) -> list[Note]:
        order = "ASC" if self.sort_for(owner) == "old" else "DESC"
        with self._db() as db:
            rows = db.execute(
                f"SELECT id, title, body FROM notes WHERE owner_id = ? ORDER BY id {order} LIMIT ? OFFSET ?",
                (owner, limit, offset),
            ).fetchall()
            return [Note(*row) for row in rows]

    def edit(self, owner: int, note_id: int, title: str, body: str) -> Note:
        title, body = self._validate(title, body)
        with self._db() as db:
            result = db.execute(
                "UPDATE notes SET title = ?, body = ? WHERE owner_id = ? AND id = ?",
                (title, body, owner, note_id),
            )
            if result.rowcount == 0:
                raise NotesError("Заметка не найдена.")
            return Note(note_id, title, body)

    def delete(self, owner: int, note_id: int) -> None:
        with self._db() as db:
            result = db.execute(
                "DELETE FROM notes WHERE owner_id = ? AND id = ?", (owner, note_id),
            )
            if result.rowcount == 0:
                raise NotesError("Заметка не найдена.")

    def sort_for(self, owner: int) -> str:
        with self._db() as db:
            row = db.execute("SELECT sort FROM settings WHERE owner_id = ?", (owner,)).fetchone()
            return row[0] if row else "new"

    def set_sort(self, owner: int, order: str) -> None:
        if order not in ("new", "old"):
            raise NotesError("Выберите new или old.")
        with self._db() as db:
            db.execute(
                "INSERT INTO settings (owner_id, sort) VALUES (?, ?) "
                "ON CONFLICT(owner_id) DO UPDATE SET sort = excluded.sort",
                (owner, order),
            )
