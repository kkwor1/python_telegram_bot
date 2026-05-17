# Barbershop Telegram Bot — Design Spec
**Date:** 2026-05-07  
**Status:** Approved  
**Timezone:** Asia/Bishkek  
**Language:** Russian  

---

## 1. Overview

Telegram-бот для барбершопов, парикмахерских и салонов красоты на базе **aiogram 3.x** и **PostgreSQL**. Позволяет клиентам онлайн-записываться к мастерам, а владельцу — управлять расписанием, мастерами и услугами через встроенную админ-панель.

---

## 2. Tech Stack

| Компонент | Технология |
|---|---|
| Язык | Python 3.11+ |
| Telegram-фреймворк | aiogram 3.x |
| База данных | PostgreSQL 15+ |
| ORM/драйвер | asyncpg + вручную SQL (без ORM) |
| Планировщик | APScheduler 3.x (AsyncIOScheduler) |
| Конфигурация | pydantic-settings + .env |
| Часовой пояс | Asia/Bishkek (UTC+6) |

---

## 3. Структура проекта

```
barbershop_bot/
├── bot.py                      # точка входа: инициализация, запуск polling
├── config.py                   # настройки через pydantic-settings
├── database/
│   ├── db.py                   # пул соединений asyncpg, хелперы execute/fetch
│   └── models.py               # SQL CREATE TABLE + CRUD-функции
├── handlers/
│   ├── start.py                # /start, главное меню
│   ├── booking.py              # FSM бронирования
│   ├── my_booking.py           # просмотр и отмена своей записи
│   └── admin/
│       ├── main.py             # /admin, главное меню панели
│       ├── services.py         # управление услугами
│       ├── barbers.py          # управление мастерами + профили
│       ├── schedule.py         # рабочие дни, настройки часов
│       └── bookings.py         # просмотр и отмена записей клиентов
├── keyboards/
│   ├── calendar.py             # inline-календарь
│   ├── booking.py              # кнопки выбора услуги/мастера/времени
│   └── admin.py                # кнопки всех разделов админ-панели
├── scheduler/
│   └── reminders.py            # APScheduler: создание/удаление/восстановление задач
├── utils/
│   └── notifications.py        # отправка уведомлений админу и в канал
├── migrations/
│   └── init.sql                # DDL: CREATE TABLE для всех сущностей
├── .env.example                # шаблон переменных окружения
├── requirements.txt
└── README.md
```

---

## 4. База данных

### Таблицы

```sql
-- Настройки бота (рабочие часы и т.д.)
settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
)
-- Дефолтные значения: work_start=09:00, work_end=18:00, slot_interval=60

-- Пользователи Telegram
users (
  telegram_id  BIGINT PRIMARY KEY,
  username     TEXT,
  full_name    TEXT,
  created_at   TIMESTAMPTZ DEFAULT NOW()
)

-- Услуги
services (
  id         SERIAL PRIMARY KEY,
  name       TEXT NOT NULL,
  is_active  BOOLEAN DEFAULT TRUE
)

-- Мастера
barbers (
  id            SERIAL PRIMARY KEY,
  name          TEXT NOT NULL,
  photo_file_id TEXT,        -- Telegram file_id фото профиля
  bio           TEXT,        -- описание профиля
  is_active     BOOLEAN DEFAULT TRUE
)

-- Рабочие дни
work_days (
  id         SERIAL PRIMARY KEY,
  date       DATE UNIQUE NOT NULL,
  is_closed  BOOLEAN DEFAULT FALSE
)

-- Временные слоты
time_slots (
  id          SERIAL PRIMARY KEY,
  work_day_id INTEGER REFERENCES work_days(id) ON DELETE CASCADE,
  barber_id   INTEGER REFERENCES barbers(id) ON DELETE CASCADE,
  start_time  TIME NOT NULL,
  is_booked   BOOLEAN DEFAULT FALSE,
  UNIQUE(work_day_id, barber_id, start_time)
)

-- Записи клиентов
bookings (
  id              SERIAL PRIMARY KEY,
  user_id         BIGINT REFERENCES users(telegram_id),
  slot_id         INTEGER REFERENCES time_slots(id),
  service_id      INTEGER REFERENCES services(id),
  barber_id       INTEGER REFERENCES barbers(id),
  client_name     TEXT NOT NULL,
  phone           TEXT NOT NULL,
  status          TEXT DEFAULT 'active',  -- active | cancelled
  reminder_job_id TEXT,                   -- ID задачи APScheduler
  created_at      TIMESTAMPTZ DEFAULT NOW()
)
```

### Ключевые ограничения

- **Один активный букинг на пользователя**: при попытке записаться проверяется `SELECT * FROM bookings WHERE user_id=$1 AND status='active'`
- **Атомарность бронирования**: `UPDATE time_slots SET is_booked=TRUE WHERE id=$1 AND is_booked=FALSE RETURNING id` — если возвращает 0 строк, слот уже занят
- **Освобождение слота при отмене**: `is_booked = FALSE` + `status = 'cancelled'` в одной транзакции

---

## 5. FSM-флоу бронирования

```
BookingStates:
  choose_service   → inline-кнопки активных услуг
  choose_barber    → кнопки активных мастеров + "👁 Профиль" + "🎲 Любой мастер"
  [view_profile]   → показ фото + bio, затем возврат к choose_barber
  choose_date      → inline-календарь (только дни с доступными слотами для мастера)
  choose_time      → кнопки доступных слотов

  -- Ветка "Любой мастер":
  choose_time_any  → показывает все свободные слоты (объединение по всем мастерам)
  choose_barber_any → мастера, у которых свободен именно этот слот

  enter_name       → текстовый ввод имени
  enter_phone      → текст или кнопка "📱 Поделиться контактом"
  confirm          → сводка + кнопки ✅ Подтвердить / ❌ Отмена
```

**После подтверждения:**
1. Транзакция: `time_slots.is_booked = TRUE` + INSERT в `bookings`
2. HTML-сообщение клиенту с деталями записи
3. Уведомление админу с кнопкой отмены
4. Сообщение в Telegram-канал
5. Планирование напоминания (если до визита > 24ч)

---

## 6. Админ-панель

Доступ: только пользователь с `telegram_id == ADMIN_ID` из `.env`.  
Вход: команда `/admin` или кнопка в главном меню.

```
📊 Главное меню
├── 👥 Мастера
│   ├── Список → toggle активности
│   ├── Добавить → имя → фото → описание
│   └── Редактировать → выбор мастера → изменить поля
├── 💈 Услуги
│   ├── Список → toggle активности
│   └── Добавить → название
├── 📅 Расписание
│   ├── Добавить рабочий день → календарь → автогенерация слотов для всех активных мастеров
│   ├── Закрыть день → выбор из открытых дней
│   └── Просмотр дня → выбор даты → все слоты (свободные/занятые) + данные клиента
├── 📋 Записи
│   ├── Записи на дату → список с именем/телефоном/услугой/мастером/временем
│   └── Отменить запись → выбор → подтверждение → уведомление клиенту
└── ⚙️ Настройки
    └── Рабочие часы → ввод start_time и end_time → сохранение в settings
```

**Автогенерация слотов** при добавлении рабочего дня:  
Читает `work_start`, `work_end`, `slot_interval` из таблицы `settings`, создаёт слоты для **каждого активного мастера** за этот день.

---

## 7. Уведомления

### Клиенту — подтверждение записи
```html
✅ <b>Запись подтверждена!</b>

💈 <b>Услуга:</b> Стрижка
✂️ <b>Мастер:</b> Алексей
📅 <b>Дата:</b> 10 мая 2026 (воскресенье)
🕐 <b>Время:</b> 14:00

Ждём вас! Если планы изменились — отмените запись через кнопку ниже.
```

### Клиенту — напоминание за 24ч
```
⏰ Напоминаем, что вы записаны на Стрижку
завтра в 14:00 у мастера Алексей.
Ждём вас! ✂️
```

### Клиенту — отмена записи (инициирована админом)
```html
❌ <b>Ваша запись отменена</b>

📅 10 мая 2026 — 14:00
✂️ Мастер: Алексей

Приносим извинения. Вы можете записаться заново.
```

### Админу — новая запись
```html
🆕 <b>Новая запись!</b>

👤 Клиент: Иван Иванов
📞 Телефон: +996 700 123456
💈 Услуга: Стрижка
✂️ Мастер: Алексей
📅 Дата: 10 мая 2026
🕐 Время: 14:00
```
+ inline-кнопка `[❌ Отменить запись]`

### В Telegram-канал — новая запись
```html
✅ <b>Новая запись</b>

💈 Услуга: Стрижка
✂️ Мастер: Алексей
📅 10 мая 2026 — 14:00
```

---

## 8. APScheduler — напоминания

- **Создание:** при подтверждении бронирования, если `booking_datetime - now() > 24h`
- **Job ID:** `reminder_{booking_id}` — сохраняется в `bookings.reminder_job_id`
- **Удаление:** при отмене записи (клиентом или админом)
- **Восстановление:** при старте бота — выборка всех `status='active'` записей с `datetime > now() + 24h`, перепланирование задач
- **Тип триггера:** `DateTrigger` с конкретным `run_date = booking_datetime - timedelta(hours=24)`

---

## 9. Конфигурация (.env)

```env
BOT_TOKEN=your_bot_token
ADMIN_ID=123456789
CHANNEL_ID=-100xxxxxxxxxx   # ID канала для расписания
DATABASE_URL=postgresql://user:pass@localhost:5432/barbershop
TIMEZONE=Asia/Bishkek
```

---

## 10. requirements.txt

```
aiogram==3.15.0
asyncpg==0.29.0
APScheduler==3.10.4
pydantic-settings==2.2.1
python-dotenv==1.0.1
pytz==2024.1
```

---

## 11. Инструкция по запуску

```bash
# 1. Клонировать / создать папку проекта
cd barbershop_bot

# 2. Создать виртуальное окружение
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 3. Установить зависимости
pip install -r requirements.txt

# 4. Создать .env на основе .env.example
cp .env.example .env
# Заполнить BOT_TOKEN, ADMIN_ID, CHANNEL_ID, DATABASE_URL

# 5. Создать базу данных PostgreSQL
createdb barbershop

# 6. Применить миграции
psql -d barbershop -f migrations/init.sql

# 7. Запустить бота
python bot.py
```

---

## 12. Ключевые бизнес-правила

1. Один пользователь = одна активная запись одновременно
2. Слот становится недоступным сразу после бронирования (транзакционно)
3. При отмене — слот освобождается, напоминание удаляется
4. Календарь показывает только даты с хотя бы одним свободным слотом
5. Расписание генерируется на 1 месяц вперёд (только добавленные админом дни)
6. Мастера и услуги можно деактивировать без удаления (soft delete)
7. Напоминание не создаётся, если до визита < 24 часа
8. При перезапуске бота напоминания восстанавливаются из БД
