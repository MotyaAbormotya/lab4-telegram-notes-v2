import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from storage import NotesError, NotesStore


class StorageTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "notes.sqlite3"
        self.store = NotesStore(self.path)

    def test_crud_persists_after_reopen(self):
        first = self.store.create(1, " Список ", "Задачи")
        self.assertEqual(NotesStore(self.path).get(1, first.id).title, "Список")
        self.store.edit(1, first.id, "Готово", "Сделано")
        self.assertEqual(self.store.get(1, first.id).body, "Сделано")
        self.store.delete(1, first.id)
        self.assertEqual(self.store.list_page(1, 5, 0), [])

    def test_every_action_is_scoped_to_owner(self):
        note = self.store.create(1, "Личная", "Текст")
        self.assertEqual(self.store.list_page(2, 5, 0), [])
        for action in (self.store.get, self.store.delete):
            with self.assertRaises(NotesError):
                action(2, note.id)
        with self.assertRaises(NotesError):
            self.store.edit(2, note.id, "Чужая", "Текст")
        self.assertEqual(self.store.get(1, note.id), note)

    def test_order_and_pagination(self):
        older = self.store.create(1, "Раньше", "Текст")
        newer = self.store.create(1, "Позже", "Текст")
        self.assertEqual(self.store.list_page(1, 1, 0), [newer])
        self.store.set_sort(1, "old")
        reopened = NotesStore(self.path)
        self.assertEqual(reopened.list_page(1, 1, 0), [older])
        self.assertEqual(reopened.list_page(1, 1, 1), [newer])
        self.assertEqual(reopened.sort_for(2), "new")

    def test_invalid_note_and_setting(self):
        with self.assertRaises(NotesError):
            self.store.create(1, " ", "Текст")
        with self.assertRaises(NotesError):
            self.store.create(1, "Заметка", "X" * 1501)
        with self.assertRaises(NotesError):
            self.store.set_sort(1, "wrong")
