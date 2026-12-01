"""Telegram-бот для личных заметок."""

import logging
import os
import re
import sqlite3
from pathlib import Path

from telegram import InlineKeyboardButton as Button
from telegram import InlineKeyboardMarkup as Keyboard
from telegram import BotCommand, Update
from telegram.error import InvalidToken, TelegramError
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, MessageHandler, filters

from storage import Note, NotesError, NotesStore
from templates_api import TemplateError, fetch_template

PAGE = 5
PRIVATE = filters.ChatType.PRIVATE
HELP = (
    "Заметки\n"
    "/new — создать по шагам\n"
    "/new Название | Текст — создать одной командой\n"
    "/list — список\n"
    "/note ID — открыть\n"
    "/edit ID — изменить\n"
    "/delete ID — удалить с подтверждением\n"
    "/import ID — создать заметку из демошаблона JSONPlaceholder (ID 1–100)\n"
    "/settings — порядок сортировки\n"
    "/cancel — отменить ввод"
)


def main_keys():
    return Keyboard([
        [Button("Новая заметка", callback_data="new"), Button("Мои заметки", callback_data="list:0")],
        [Button("Настройки", callback_data="settings")],
    ])


def note_keys(note_id: int):
    return Keyboard([
        [Button("Изменить", callback_data=f"edit:{note_id}"),
         Button("Удалить…", callback_data=f"delete:{note_id}")],
        [Button("К списку", callback_data="list:0")],
    ])


def owner(update):
    return update.effective_user.id


def store(context):
    return context.bot_data["store"]


def note_id(text: str) -> int:
    try:
        value = int(text)
        if not 1 <= value <= 2**63 - 1:
            raise ValueError
    except ValueError as error:
        raise NotesError("Введите положительный ID заметки.") from error
    return value


def argument(update) -> str:
    parts = update.effective_message.text.split(maxsplit=1)
    return parts[1] if len(parts) == 2 else ""


async def show(update, text, keyboard=None):
    await update.effective_message.reply_text(text, reply_markup=keyboard, disable_web_page_preview=True)


async def show_note(update, note: Note, prefix: str = ""):
    await show(update, f"{prefix}#{note.id} {note.title}\n\n{note.body}", note_keys(note.id))


async def start(update, context):
    context.user_data.pop("draft", None)
    await show(update, HELP, main_keys())


async def start_new(update, context):
    supplied = argument(update)
    if not supplied:
        await begin(update, context)
        return
    title, delimiter, body = supplied.partition("|")
    if not delimiter:
        raise NotesError("Формат команды — /new Название | Текст. Для ввода по шагам отправьте /new.")
    note = store(context).create(owner(update), title, body)
    context.user_data.pop("draft", None)
    await show_note(update, note, "Создана заметка\n")


async def begin(update, context, identifier=None):
    if identifier is not None:
        current = store(context).get(owner(update), identifier)
        text = f"Текущий заголовок — {current.title}. Введите новый заголовок или /cancel."
    else:
        text = "Введите заголовок заметки. Для отмены — /cancel."
    context.user_data["draft"] = {"id": identifier, "title": None}
    await show(update, text)


async def enter_text(update, context):
    draft = context.user_data.get("draft")
    if draft is None:
        await show(update, "Выберите действие из меню.", main_keys())
        return
    value = update.effective_message.text.strip()
    if draft["title"] is None:
        if not 1 <= len(value) <= 80:
            raise NotesError("Заголовок должен содержать от 1 до 80 символов.")
        draft["title"] = value
        await show(update, "Введите текст заметки (до 1500 символов) или /cancel.")
        return
    if draft["id"] is None:
        note = store(context).create(owner(update), draft["title"], value)
    else:
        note = store(context).edit(owner(update), draft["id"], draft["title"], value)
    context.user_data.pop("draft", None)
    await show_note(update, note, "Заметка сохранена\n")


async def cancel(update, context):
    context.user_data.pop("draft", None)
    await show(update, "Ввод отменён.", main_keys())


async def browse(update, context, offset=0):
    if offset < 0:
        return
    rows = store(context).list_page(owner(update), PAGE + 1, offset)
    if not rows and offset:
        await browse(update, context)
        return
    keys = [[Button(f"#{note.id} {note.title}", callback_data=f"view:{note.id}")]
            for note in rows[:PAGE]]
    navigation = []
    if offset:
        navigation.append(Button("Назад", callback_data=f"list:{offset - PAGE}"))
    if len(rows) > PAGE:
        navigation.append(Button("Дальше", callback_data=f"list:{offset + PAGE}"))
    if navigation:
        keys.append(navigation)
    keys.append([Button("В меню", callback_data="menu")])
    await show(update, "Ваши заметки" if rows else "У вас пока нет заметок.", Keyboard(keys))


async def show_by_id(update, context):
    await show_note(update, store(context).get(owner(update), note_id(argument(update))))


async def edit_by_id(update, context):
    await begin(update, context, note_id(argument(update)))


async def ask_delete(update, context, identifier):
    note = store(context).get(owner(update), identifier)
    keys = Keyboard([[Button("Удалить", callback_data=f"confirm:{note.id}"),
                      Button("Отмена", callback_data=f"view:{note.id}")]])
    await show(update, f"Удалить заметку #{note.id} «{note.title}»?", keys)


async def delete_by_id(update, context):
    await ask_delete(update, context, note_id(argument(update)))

async def preferences(update, context):
    label = "сначала старые" if store(context).sort_for(owner(update)) == "old" else "сначала новые"
    keys = Keyboard([[Button("Сначала новые", callback_data="sort:new"),
                      Button("Сначала старые", callback_data="sort:old")],
                     [Button("В меню", callback_data="menu")]])
    await show(update, f"Порядок списка — {label}.", keys)


async def import_note(update, context):
    template = await fetch_template(note_id(argument(update)))
    note = store(context).create(owner(update), template.title, template.body)
    context.user_data.pop("draft", None)
    await show_note(update, note, "Демошаблон сохранён как заметка\n")


async def button(update, context):
    query = update.callback_query
    if update.effective_chat is None or update.effective_chat.type != "private":
        await query.answer("Эта команда доступна в личном чате.")
        return
    await query.answer()
    action, _, key = (query.data or "").partition(":")
    if action == "new":
        await begin(update, context)
    elif action == "menu":
        await start(update, context)
    elif action == "settings":
        await preferences(update, context)
    elif action == "sort":
        store(context).set_sort(owner(update), key)
        await preferences(update, context)
    elif action == "list":
        await browse(update, context, int(key))
    elif action == "view":
        await show_note(update, store(context).get(owner(update), note_id(key)))
    elif action == "edit":
        await begin(update, context, note_id(key))
    elif action == "delete":
        await ask_delete(update, context, note_id(key))
    elif action == "confirm":
        identifier = note_id(key)
        store(context).delete(owner(update), identifier)
        if context.user_data.get("draft", {}).get("id") == identifier:
            context.user_data.pop("draft", None)
        await show(update, "Заметка удалена.", main_keys())


async def unknown(update, context):
    await show(update, "Команда не найдена. Список действий — /help.", main_keys())


async def on_error(update, context):
    error = context.error
    if isinstance(error, (NotesError, TemplateError)):
        text = str(error)
    elif isinstance(error, sqlite3.Error):
        text = "Хранилище временно недоступно. Повторите действие."
    else:
        text = "Не удалось обработать действие. Повторите его позднее."
        logging.error("Ошибка обработки обновления (%s)", type(error).__name__)
    chat = update.effective_chat if isinstance(update, Update) else None
    if chat is not None and chat.type == "private" and update.effective_message:
        try:
            await show(update, text)
        except TelegramError:
            logging.warning("Не удалось отправить сообщение об ошибке.")


async def command_menu(application):
    await application.bot.set_my_commands([
        BotCommand("start", "Открыть меню"),
        BotCommand("new", "Создать заметку"),
        BotCommand("list", "Открыть список"),
        BotCommand("note", "Просмотреть заметку"),
        BotCommand("edit", "Изменить заметку"),
        BotCommand("delete", "Удалить заметку"),
        BotCommand("import", "Импортировать демошаблон по ID"),
        BotCommand("settings", "Настроить сортировку"),
        BotCommand("cancel", "Отменить ввод"),
        BotCommand("help", "Показать команды"),
    ])


def build(token: str, repository: NotesStore, request=None):
    builder = Application.builder().token(token).concurrent_updates(False).post_init(command_menu)
    if request is not None:
        builder.request(request)
    app = builder.build()
    app.bot_data["store"] = repository
    for commands, handler in [
        (("start", "help"), start), ("new", start_new), ("list", browse),
        ("note", show_by_id), ("edit", edit_by_id), ("delete", delete_by_id),
        ("settings", preferences), ("import", import_note), ("cancel", cancel),
    ]:
        app.add_handler(CommandHandler(commands, handler, filters=PRIVATE))
    app.add_handler(CallbackQueryHandler(
        button, pattern=re.compile(r"^(?:new|menu|settings|sort:(?:new|old)|list:[0-9]{1,12}|(?:view|edit|delete|confirm):[0-9]{1,19})$")
    ))
    app.add_handler(MessageHandler(PRIVATE & filters.COMMAND, unknown))
    app.add_handler(MessageHandler(PRIVATE & filters.TEXT & ~filters.COMMAND, enter_text))
    app.add_error_handler(on_error)
    return app


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        raise SystemExit("Установите переменную TELEGRAM_BOT_TOKEN. Инструкция в README.")
    path = Path(os.environ.get("NOTES_DB", "notes.sqlite3"))
    try:
        app = build(token, NotesStore(path))
        app.run_polling(allowed_updates=["message", "callback_query"], bootstrap_retries=2)
    except (sqlite3.Error, InvalidToken, TelegramError) as error:
        raise SystemExit(f"Не удалось запустить бота ({type(error).__name__}). Проверьте настройки.") from None


if __name__ == "__main__":
    main()
