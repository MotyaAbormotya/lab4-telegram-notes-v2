"""Проверка маршрутов PTB через фиктивный транспорт Bot API."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from telegram import Update
from telegram.request import BaseRequest

from bot import build, command_menu
from storage import NotesStore
from templates_api import NoteTemplate, TemplateError, fetch_template


class TelegramStub(BaseRequest):
    def __init__(self):
        self.calls = []

    @property
    def read_timeout(self):
        return 5

    async def initialize(self):
        pass

    async def shutdown(self):
        pass

    async def do_request(self, url, method, request_data=None, **kwargs):
        action = url.rsplit("/", 1)[-1]
        params = request_data.parameters if request_data else {}
        self.calls.append((action, params))
        if action == "getMe":
            result = {"id": 999, "is_bot": True, "first_name": "Test", "username": "test_notes_bot"}
        elif action == "sendMessage":
            result = {"message_id": 10, "date": 1700000000, "chat": {"id": params["chat_id"], "type": "private"},
                      "text": params["text"]}
        else:
            result = True
        return 200, json.dumps({"ok": True, "result": result}).encode()


class BotFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "demo.sqlite3"
        self.store = NotesStore(self.path)
        self.transport = TelegramStub()
        self.app = build("999:offline-test-token", self.store, request=self.transport)
        await self.app.initialize()
        self.addAsyncCleanup(self.app.shutdown)
        self.update_id = 0

    async def deliver(self, text="", button=None, user=101, chat_type="private"):
        self.update_id += 1
        sender = {"id": user, "is_bot": False, "first_name": "Student"}
        msg = {"message_id": self.update_id, "date": 1700000000,
               "chat": {"id": user if chat_type == "private" else -90, "type": chat_type},
               "from": sender, "text": text}
        if text.startswith("/"):
            msg["entities"] = [{"type": "bot_command", "offset": 0, "length": len(text.split()[0])}]
        update = {"update_id": self.update_id, "message": msg}
        if button:
            update = {"update_id": self.update_id,
                      "callback_query": {"id": str(self.update_id), "from": sender,
                                         "chat_instance": "test", "message": msg, "data": button}}
        await self.app.process_update(Update.de_json(update, self.app.bot))

    def last_text(self):
        return next(p["text"] for action, p in reversed(self.transport.calls) if action == "sendMessage")

    async def test_commands_buttons_and_crud(self):
        await command_menu(self.app)
        await self.deliver("/start")
        self.assertIn("Заметки", self.last_text())
        await self.deliver(button="new")
        await self.deliver("Учёба")
        await self.deliver("Подготовить демонстрацию")
        first = self.store.list_page(101, 5, 0)[0]
        await self.deliver("/new Покупки | Молоко")
        self.assertEqual(len(self.store.list_page(101, 5, 0)), 2)
        await self.deliver(button=f"view:{first.id}")
        self.assertIn("Подготовить", self.last_text())
        await self.deliver(button=f"edit:{first.id}")
        await self.deliver("Готово")
        await self.deliver("Тест пройден")
        self.assertEqual(self.store.get(101, first.id).title, "Готово")
        await self.deliver(f"/delete {first.id}")
        self.assertIn("Удалить заметку", self.last_text())
        await self.deliver(button=f"confirm:{first.id}")
        self.assertEqual(len(self.store.list_page(101, 5, 0)), 1)
        await self.deliver(button="sort:old")
        self.assertEqual(NotesStore(self.path).sort_for(101), "old")

    async def test_foreign_note_groups_cancel_and_invalid_input(self):
        note = self.store.create(101, "Личная", "Текст")
        await self.deliver(f"/note {note.id}", user=102)
        self.assertIn("не найдена", self.last_text())
        calls = len(self.transport.calls)
        await self.deliver("/start", chat_type="group")
        self.assertEqual(len(self.transport.calls), calls)
        await self.deliver("/new")
        await self.deliver("x" * 81)
        self.assertIn("80 символов", self.last_text())
        await self.deliver("/cancel")
        await self.deliver("не записывать")
        self.assertEqual(len(self.store.list_page(101, 5, 0)), 1)

    async def test_import_creates_a_local_note(self):
        with patch("bot.fetch_template", new=AsyncMock(return_value=NoteTemplate("Шаблон", "Демо"))):
            await self.deliver("/import 1")
        self.assertEqual(self.store.list_page(101, 5, 0)[0].title, "Шаблон")


class TemplateTests(unittest.IsolatedAsyncioTestCase):
    async def test_json_and_network_error(self):
        def respond(request):
            self.assertEqual(request.url.path, "/posts/7")
            return httpx.Response(200, json={"id": 7, "title": " Example ", "body": " Text "})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            self.assertEqual(await fetch_template(7, client), NoteTemplate("Example", "Text"))
            with self.assertRaises(TemplateError):
                await fetch_template(101, client)
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(503))) as client:
            with self.assertRaises(TemplateError):
                await fetch_template(7, client)
