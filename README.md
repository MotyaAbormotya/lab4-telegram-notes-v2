# Лабораторная работа № 4 — Telegram-бот заметок

Вариант 17. Пчеленок Матвей, ИДБ-25-14.

## Запуск

Требуется Python 3.10+ и подключение к сети. Получите токен собственного бота через [@BotFather](https://t.me/BotFather). Передайте его процессу через переменную окружения `TELEGRAM_BOT_TOKEN` или добавьте её в настройках запуска IDE. Токен храните локально.

PowerShell:

```powershell
python -m pip install -r requirements.txt
$env:TELEGRAM_BOT_TOKEN = Read-Host "Токен бота" -MaskInput
python bot.py
```

Откройте личный чат с ботом и отправьте `/start`. Для смены пути к SQLite используйте переменную `NOTES_DB`. По умолчанию база `notes.sqlite3` создаётся в папке запуска.

| Команда | Действие |
| --- | --- |
| `/new` | Ввести название и затем текст |
| `/new Название \| Текст` | Создать за одно сообщение |
| `/list`, `/note ID` | Просмотреть список по пять позиций или одну заметку |
| `/edit ID` | Ввести новый заголовок и текст |
| `/delete ID` | Удалить после подтверждения |
| `/settings` | Сохранить порядок списка, новые или старые сначала |
| `/import ID` | Сохранить демошаблон из JSONPlaceholder, ID от 1 до 100 |
| `/cancel` | Отменить незавершённый ввод |

Для просмотра, редактирования, удаления, навигации и настроек есть кнопки в чате. Операции SQLite ограничены ID владельца из Telegram-обновления. Заголовок должен содержать 1–80 символов, текст — 1–1500. Данные в файле SQLite хранятся в открытом виде, поэтому доступ к файлу базы ограничивайте на уровне ОС.

- `bot.py` — обработчики Telegram, клавиатуры и этапы диалога.
- `storage.py` — модели и операции SQLite.
- `templates_api.py` — запрос демонстрационных данных из [JSONPlaceholder](https://jsonplaceholder.typicode.com/).
- `python -m unittest -v` — тесты с временной SQLite и имитацией ответов API.

## Дополнительное задание

Анализ Iris находится в папке [analysis](analysis). Потребуются зависимости из `analysis/requirements.txt`:

```sh
python -m pip install -r analysis/requirements.txt
python analysis/analyze_iris.py
cd analysis
python -m jupyter lab
```

В Jupyter откройте `iris_analysis.ipynb` и выполните все ячейки. В `results` находятся метрики и график. Для 150 растений общий Pearson r = 0,9629, оценка p перестановочного теста равна 0,0001. Учитывайте, что при разбиении по видам связь слабее.

Источник данных — [R. A. Fisher, Iris, UCI Machine Learning Repository](https://doi.org/10.24432/C56C76), лицензия [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
