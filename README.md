# Barbershop Telegram Bot

Telegram-бот для онлайн-записи в барбершоп / парикмахерскую / салон красоты.

**Стек:** Python 3.11+, aiogram 3.15, PostgreSQL, APScheduler, asyncpg

---

## Быстрый старт

### 1. Виртуальное окружение

```bash
python -m venv venv
source venv/bin/activate      # Linux / Mac
venv\Scripts\activate         # Windows
```

### 2. Установить зависимости

```bash
pip install -r requirements.txt
```

### 3. Настроить переменные окружения

```bash
cp .env.example .env
```

Заполнить `.env`:

| Переменная | Описание |
|---|---|
| `BOT_TOKEN` | Токен от @BotFather |
| `ADMIN_ID` | Ваш Telegram user ID (узнать: @userinfobot) |
| `CHANNEL_ID` | ID канала для расписания (бот — администратор канала) |
| `DATABASE_URL` | `postgresql://user:password@localhost:5432/barbershop` |
| `TIMEZONE` | `Asia/Bishkek` |

### 4. Создать базу данных

```bash
createdb barbershop
psql -d barbershop -f migrations/init.sql
```

### 5. Запустить бота

```bash
python bot.py
```

---

## Команды

| Команда | Описание |
|---|---|
| `/start` | Главное меню |
| `/admin` | Админ-панель (только администратор) |

---

## Структура проекта

```
bot.py                      — точка входа
config.py                   — конфигурация (.env)
database/
  db.py                     — пул подключений asyncpg
  models.py                 — все CRUD-функции
handlers/
  start.py                  — /start, главное меню
  booking.py                — FSM запись к мастеру
  my_booking.py             — просмотр и отмена своей записи
  admin/
    main.py                 — /admin, вход в панель
    services.py             — управление услугами
    barbers.py              — управление мастерами
    schedule.py             — рабочие дни и настройки
    bookings.py             — просмотр и отмена записей
keyboards/
  calendar.py               — inline-календарь
  booking.py                — кнопки флоу бронирования
  admin.py                  — кнопки админ-панели
scheduler/
  reminders.py              — APScheduler напоминания
utils/
  notifications.py          — уведомления пользователям и каналу
migrations/
  init.sql                  — CREATE TABLE для всех таблиц
```

---

## Флоу записи

```
/start
  → Выбор услуги
  → Выбор мастера (или «Любой мастер»)
  → Выбор даты (inline-календарь)
  → Выбор времени
  → Ввод имени
  → Ввод телефона
  → Подтверждение
  → Сохранение в БД + уведомление админу + пост в канал
```

---

## Первый запуск — что нужно сделать в боте

1. Открыть бота, нажать `/start`
2. Нажать **⚙️ Админ-панель** (или `/admin`)
3. В разделе **💈 Услуги** → **➕ Добавить услугу**
4. В разделе **👥 Мастера** → **➕ Добавить мастера**
5. В разделе **📅 Расписание** → **➕ Добавить рабочий день**

После этого пользователи смогут записываться.
