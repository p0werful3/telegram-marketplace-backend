# Telegram Marketplace backend

FastAPI + SQLAlchemy + PostgreSQL; восстановление начато 27.11.2026, изменения пока локальные.

Python 3.12.14 проверен и закреплён в `.python-version`; 35 runtime-зависимостей закреплены в requirements.txt. Установить `pip install -r requirements.txt`, скопировать `.env.example` в `.env`, заполнить DATABASE_URL и случайный SESSION_SECRET длиной минимум 32 символа. Не коммитить секреты.

Для пустой локальной БД: `python manage_db.py init-empty`. Запуск: `uvicorn main:app --host 127.0.0.1 --port 8000`. Render: `uvicorn main:app --host 0.0.0.0 --port $PORT`.

Обычный запуск больше не выполняет миграции. Для legacy upgrade есть `python manage_db.py upgrade --backup PATH`, но сначала необходимо проверить SQL migrations.py и резервную копию на отдельной БД. Команда проверяет наличие backup, его пригодность проверяет оператор. `/health` проверяет процесс, `/ready` — соединение с БД.

Telegram: TELEGRAM_BOT_TOKEN (BOT_TOKEN поддерживается как alias, конфликт запрещён), TELEGRAM_WEBHOOK_SECRET, WEBAPP_URL. `bot.py` — legacy HTTP-заглушка, polling отключён. Обработчик `/telegram/webhook` находится в main.py, требует secret header. Cloudinary: CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET. CORS_ORIGINS — список точных origins через запятую.

Авторизация возвращает прежние поля и access_token; запросы используют `Authorization: Bearer ...`. Токен действует 7 дней и отзывается сменой пароля. Серверного logout/revocation пока нет. Telegram initData проверяется HMAC и сроком действия один час. Username не даёт права администратора и не объединяет учётные записи. Роли берутся из БД.

Тесты: `pip install -r requirements-dev.txt`, затем `python -m pytest tests -q`: 11 passed, 2 skipped. SQLite проверяет функционал и права, но не блокировки.

Для PostgreSQL integration suite установить `TEST_POSTGRESQL=1` и повторить команду: 13 passed. Fixture намеренно использует только `marketplace_local@127.0.0.1:55439/marketplace`, создаёт отдельную случайную test_ schema на каждый тест и удаляет только её. Production URL не принимается. Требуется заранее запущенная локальная БД. Внешние Telegram/Cloudinary вызовы заменены заглушками.

Конкурентные запросы на покупку и смены статусов блокируют строку товара, затем заказа; отзывы дополнительно блокируют продавца для целостности рейтинга. Это не требует изменения схемы. Импорт main.py не выполняет миграции.

Файлы: main.py — бизнес API; models.py — 12 таблиц; schemas.py — контракты; database.py — соединение; security.py — сессии/политики; migrations.py — legacy SQL; manage_db.py — явная инициализация; tests/ — проверки.

В публичной истории найдены пароль PostgreSQL и действующий токен Telegram-бота. Их необходимо отозвать/заменить и обновить конфигурацию обоих Render до деплоя. Cloudinary и webhook secrets также заменить после диагностического раскрытия. История Git не переписывалась. Полная процедура сохранена в SECURITY_ROTATION.md родительской рабочей папки; этот файл не является частью backend-репозитория.
