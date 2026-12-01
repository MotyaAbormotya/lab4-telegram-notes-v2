"""Импорт демонстрационной заметки из JSONPlaceholder."""

from dataclasses import dataclass

import httpx


class TemplateError(Exception):
    """Источник шаблонов недоступен или прислал неожиданные данные."""


@dataclass(frozen=True)
class NoteTemplate:
    title: str
    body: str


async def fetch_template(template_id: int, client: httpx.AsyncClient | None = None) -> NoteTemplate:
    if not 1 <= template_id <= 100:
        raise TemplateError("Введите ID шаблона от 1 до 100.")
    if client is None:
        async with httpx.AsyncClient(timeout=6) as network:
            return await fetch_template(template_id, network)
    try:
        response = await client.get(f"https://jsonplaceholder.typicode.com/posts/{template_id}")
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict) or data.get("id") != template_id:
            raise ValueError
        title, body = data.get("title"), data.get("body")
        if not isinstance(title, str) or not isinstance(body, str):
            raise ValueError
        if not 1 <= len(title.strip()) <= 80 or not 1 <= len(body.strip()) <= 1500:
            raise ValueError
    except (httpx.HTTPError, ValueError) as error:
        raise TemplateError("Не удалось получить шаблон. Повторите попытку позднее.") from error
    return NoteTemplate(title.strip(), body.strip())
