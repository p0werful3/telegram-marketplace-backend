# Telegram Marketplace backend

FastAPI + SQLAlchemy + PostgreSQL. Исправления восстановления опубликованы 28.11.2026; оба существующих Render-сервиса работают на проверенном коде.

Python 3.12.14 проверен и закреплён в `.python-version`; 35 runtime-зависимостей закреплены в requirements.txt. Установить `pip install -r requirements.txt`, скопировать `.env.example` в `.env`, заполнить DATABASE_URL и случайный SESSION_SECRET длиной минимум 32 символа. Не коммитить секреты.

Для пустой локальной БД: `python manage_db.py init-empty`. Запуск: `uvicorn main:app --host 127.0.0.1 --port 8000`. Render: `uvicorn main:app --host 0.0.0.0 --port $PORT`.

Обычный запуск больше не выполняет миграции. Для legacy upgrade есть `python manage_db.py upgrade --backup PATH`, но сначала необходимо проверить SQL migrations.py и резервную копию на отдельной БД. Команда проверяет наличие backup, его пригодность проверяет оператор. `/health` проверяет процесс, `/ready` — соединение с БД.

Telegram: TELEGRAM_BOT_TOKEN (BOT_TOKEN поддерживается как alias, конфликт запрещён), TELEGRAM_WEBHOOK_SECRET, WEBAPP_URL. `bot.py` — legacy HTTP-заглушка, polling отключён. Обработчик `/telegram/webhook` находится в main.py, требует secret header. Cloudinary: CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, CLOUDINARY_API_SECRET. CORS_ORIGINS — список точных origins через запятую.

Авторизация возвращает прежние поля и access_token; запросы используют `Authorization: Bearer ...`. Токен действует 7 дней и отзывается сменой пароля. Серверного logout/revocation пока нет. Telegram initData проверяется HMAC и сроком действия один час. Username не даёт права администратора и не объединяет учётные записи. Роли берутся из БД.

Тесты: `pip install -r requirements-dev.txt`, затем `python -m pytest tests -q`: 11 passed, 2 skipped. SQLite проверяет функционал и права, но не блокировки.

Для PostgreSQL integration suite установить `TEST_POSTGRESQL=1` и повторить команду: 13 passed. Fixture намеренно использует только `marketplace_local@127.0.0.1:55439/marketplace`, создаёт отдельную случайную test_ schema на каждый тест и удаляет только её. Production URL не принимается. Требуется заранее запущенная локальная БД. Внешние Telegram/Cloudinary вызовы заменены заглушками.

Конкурентные запросы на покупку и смены статусов блокируют строку товара, затем заказа; отзывы дополнительно блокируют продавца для целостности рейтинга. Это не требует изменения схемы. Импорт main.py не выполняет миграции.

Файлы: main.py — бизнес API; models.py — 12 таблиц; schemas.py — контракты; database.py — соединение; security.py — сессии/политики; migrations.py — legacy SQL; manage_db.py — явная инициализация; tests/ — проверки.

История Git содержит отозванные пароль PostgreSQL и токен Telegram. 28.11.2026 пароль, bot token и Cloudinary key заменены, старые значения проверены и отклоняются. Новые SESSION_SECRET и webhook secret активированы. История не переписывалась; никогда не возвращать старые credentials. Полная процедура сохранена в SECURITY_ROTATION.md родительской рабочей папки.

Публичный API: https://telegram-marketplace-api.onrender.com . /ready проверяет подключение к PostgreSQL и используется основным Render как health check. Webhook и меню web_app настроены; polling запускать не нужно. Второй Render запускает тот же main.py, отдельным ботом не является.

Публичная проверка прошла на временных тестовых данных: регистрация/вход, реальная Cloudinary загрузка, создание/редактирование, поиск/фильтры, корзина/избранное, завершение сделки, отзыв, уведомления и отказ в доступе к чужим данным. Тестовые записи и изображение убраны; исходные пользователи и товары сохранены. Владелец подтвердил Telegram-вход на компьютере и работу на телефоне.

Ограничения: пока нет auth rate limiting и серверного списка отозванных сессий. Не считать это полным независимым аудитом безопасности. Перед расширением аудитории добавить ограничение попыток входа; проверить с владельцем актуальность admin-ролей. Новые функции ShiftHub пока не реализованы.
