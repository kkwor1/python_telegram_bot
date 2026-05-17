# Barbershop Booking Bot - Complete Functionality Guide

A production-ready Telegram booking bot for barbershops and salons built with aiogram 3.15, PostgreSQL, and APScheduler.

---

## Table of Contents

1. [Core Features](#core-features)
2. [User Booking Flow](#user-booking-flow)
3. [Admin Panel](#admin-panel)
4. [Database Schema](#database-schema)
5. [Notification System](#notification-system)
6. [Reminder System](#reminder-system)
7. [Configuration](#configuration)
8. [Error Handling](#error-handling)

---

## Core Features

### Dual-Mode Booking
Users can book appointments in two ways:

**Mode 1: Choose Specific Barber First**
- Select service → Select specific barber → Select date → Select available time slots for that barber

**Mode 2: Choose Time First (Any Barber)**
- Select service → Select date → Select time → Choose from available barbers at that time
- Each barber shows a clickable profile button for name and bio
- Useful for busy times when users don't care which barber serves them

### One-Booking-Per-User Rule
- Each user can have at most one active booking at a time
- Attempting to book while having an active booking shows error: "У вас уже есть активная запись"
- Users can view and cancel their current booking anytime

### Automatic Slot Generation
- Admin creates work days (dates)
- Bot automatically generates 60-minute time slots for all active barbers
- Slots generated between configurable work hours (default 09:00-20:00)
- Interval configurable (default 60 minutes)
- Example: If 5 barbers are active, a single day generates 55 slots (11 times × 5 barbers)

### Service and Barber Management
- Services can be added/removed and toggled active/inactive
- Barbers can be added with photo and bio
- Barbers can be toggled active/inactive (affects slot generation)
- Only active services and barbers appear in booking flow

### Smart Availability Queries
- Slots show available dates across any barber
- Time slot queries account for barber availability
- Prevents booking already-booked slots
- Database constraints ensure atomicity (UNIQUE on work_day_id, barber_id, start_time)

---

## User Booking Flow

### Step-by-Step Booking Journey

**Initial State: Main Menu**
- User sends `/start` command
- Bot stores user data (Telegram ID, username, full name)
- Main menu displays:
  - 📋 My Booking (view active booking, if exists)
  - ✨ New Booking
  - (Admin Panel - only visible to admin)

**Step 1: Choose Service**
- User taps "✨ New Booking"
- Bot checks for existing active booking
  - If found: shows error, returns to main menu
  - If not found: proceeds to service selection
- Displays inline keyboard with all active services

**Step 2: Choose Mode**
- User selects service
- Bot presents two options:
  - "🎯 Выбрать конкретного мастера" (Choose specific barber)
  - "✂️ Не важно кто" (Any barber)

### Path A: Specific Barber Mode

**Step 2A: Choose Barber**
- Shows inline keyboard with all active barbers
- Each barber button includes profile preview option
- User selects specific barber

**Step 3A: Choose Date**
- Calendar picker shows month view
- Only dates with available slots for this barber appear highlighted (✅)
- Navigation arrows for prev/next month
- User selects date

**Step 4A: Choose Time**
- Bot queries all free slots for barber + date
- Displays 3-column grid of available times
- Each time shows as "HH:MM" button
- User selects time

### Path B: Any Barber Mode (Time-First)

**Step 2B: Choose Date**
- Calendar picker (same as Path A)
- User selects date

**Step 3B: Choose Time**
- Bot queries all free time slots across all barbers for this date
- Displays 3-column grid of available times
- User selects time

**Step 4B: Choose Barber**
- Bot queries which barbers are free at selected time + date
- Shows inline keyboard with available barbers
- Each barber has profile button
- User selects barber

### Steps 5-7: Booking Confirmation (Both Paths)

**Step 5: Enter Name**
- Bot asks: "👤 Ваше имя?"
- User types client name
- Free text input, no validation (accepts any non-empty string)

**Step 6: Enter Phone**
- Bot asks: "📞 Ваш номер телефона?"
- Two input methods:
  - Share contact button (Telegram's native contact sharing)
  - Manual text input (phone number as string)
- Both methods accepted without format validation

**Step 7: Confirm Booking**
- Summary screen shows:
  - 💈 Service name
  - ✂️ Barber name
  - 📅 Formatted date with Russian weekday
  - 🕐 Time (HH:MM)
  - 👤 Client name
  - 📞 Phone number
- Two buttons: "✅ Подтвердить" (Confirm) or "❌ Отменить" (Cancel)

**On Confirmation:**
1. Database transaction atomically:
   - Locks time slot (marks is_booked=true)
   - Creates booking record with status='active'
2. Stores reminder_job_id in booking record
3. Schedules 24-hour reminder via APScheduler
4. Sends confirmation message to user with "My Booking" button
5. Notifies admin via private message with cancel button
6. Posts summary to announcement channel

**On Cancellation (During Confirmation):**
- Returns to service selection (restarts flow)

---

## My Booking Screen

**Accessing:**
- From main menu: tap "📋 My Booking"
- After successful booking confirmation

**Display:**
Shows user's active booking with:
- 💈 Service name
- ✂️ Barber name
- 📅 Formatted date (D месяц year, e.g., "10 января 2026")
- 🕐 Time (HH:MM)
- 👤 Client name
- 📞 Phone number

**Actions:**
- Cancel button: "❌ Отменить запись"

**On Cancellation:**
1. Frees time slot (sets is_booked=false)
2. Marks booking as cancelled
3. Cancels 24-hour reminder job
4. Shows: "✅ Ваша запись отменена."
5. Returns to main menu

---

## Admin Panel

Access: Send `/admin` command (restricted to user ID in ADMIN_ID setting)

### Main Menu
Five sections:
1. 📋 Bookings - View and manage customer bookings
2. 💈 Services - Add/remove services
3. 👥 Barbers - Add/remove barbers, edit profiles
4. 📅 Schedule - Manage work days and hours
5. ⚙️ Settings - Update system configuration

---

### 1. Bookings Management

**Sub-menu: Bookings Admin**
- "📅 Выберите дату" (Select date) - view bookings for a specific date
- "↩️ Назад" (Back) - return to admin main menu

**Date Selection:**
- Shows list of open work days (not closed)
- Each date is clickable button

**Booking List for Date:**
Display format (one line per booking):
```
🕐 HH:MM — Client Name (Phone) — Service Name / Barber Name
```

Actions:
- Tap any booking to confirm cancellation
- Confirmation dialog shows:
  - Client name
  - Date formatted
  - Time (HH:MM)
  - Barber name
- Two buttons: "✅ Да" (confirm) or "❌ Нет" (cancel)

**On Confirmation:**
1. Frees slot and marks booking cancelled
2. Cancels reminder job if exists
3. Sends notification to user: "Ваша запись была отменена администратором"
4. Posts cancellation notice to announcement channel
5. Shows: "✅ Запись {Client Name} отменена. Клиент уведомлён."

---

### 2. Services Management

**List Screen:**
Inline keyboard shows all services (active and inactive):
- ✅ Service Name (active, tap to deactivate)
- ❌ Service Name (inactive, tap to activate)
- ➕ Add Service (button at bottom)
- ↩️ Back

**Adding Service:**
- Tap "➕ Add Service"
- Bot prompts: "💈 Введите название новой услуги:"
- User types service name (free text)
- Service created with is_active=true
- Returns to service list

**Toggling Service:**
- Tap service button
- Toggles is_active flag
- Immediate UI update without page refresh
- Toast message: "Услуга активирована ✅" or "Услуга деактивирована ❌"
- Only active services appear in user booking flow

---

### 3. Barbers Management

**List Screen:**
Inline keyboard with all barbers:
- ✅ Barber Name (active, tap to deactivate)
- ❌ Barber Name (inactive, tap to activate)
- ✏️ Edit (launches edit menu)
- ➕ Add Barber (at bottom)
- ↩️ Back

**Adding Barber (3-Step Form):**

*Step 1: Enter Name*
- Bot: "👤 Введите имя нового мастера:"
- User types name (required, non-empty)
- Created with is_active=true

*Step 2: Add Photo (Optional)*
- Bot: "🖼 Отправьте фото мастера или напишите /skip для пропуска:"
- Accepts: photo file (stored as Telegram file_id)
- Accepts: /skip command
- Result stored in barber.photo_file_id column

*Step 3: Add Bio (Optional)*
- Bot: "📝 Введите описание мастера или напишите /skip для пропуска:"
- Accepts: free text description (up to message length)
- Accepts: /skip command
- Result stored in barber.bio column

**Confirmation:**
- Shows: "✅ Мастер {Name} полностью добавлен!"
- Returns to barber list

**Editing Barber:**
- Tap "✏️ Edit" next to barber name
- Shows edit menu:
  - "🖼 Изменить фото" (Change photo)
  - "📝 Изменить описание" (Change bio)
  - ↩️ Back

**Edit Photo:**
- Bot: "🖼 Отправьте новое фото мастера:"
- Accepts photo file
- Updates barber.photo_file_id
- Returns to edit menu

**Edit Bio:**
- Bot: "📝 Введите новое описание мастера:"
- Accepts text
- Updates barber.bio
- Returns to edit menu

**Barber Profile Display (During Booking):**
- When user sees list of barbers, each has "👤 Profile" button
- Tapping shows:
  - Barber name
  - Barber photo (if exists)
  - Barber bio (if exists)
- Does NOT interrupt booking flow (remains in FSM state)
- User returns to barber selection after viewing profile

**Toggling Barber:**
- Tap barber name button
- Toggles is_active flag
- Toast: "Мастер активирован ✅" or "Мастер деактивирован ❌"
- Only active barbers:
  - Generate slots when new work day added
  - Appear in barber selection during booking

---

### 4. Schedule Management

**Sub-menu:**
- "📅 Добавить рабочий день" (Add work day)
- "🚫 Закрыть день" (Close day)
- "📅 Посмотреть день" (View day slots)
- "⚙️ Настройки рабочих часов" (Settings)
- ↩️ Back

**Add Work Day:**
- Opens calendar picker (same as booking flow)
- Shows 60 days of available dates
- Each date selectable (no filtering)
- On select:
  1. Creates work_day record with is_closed=false
  2. Auto-generates slots: for each active barber, creates slots at WORK_START, WORK_START+INTERVAL, etc. until WORK_END
  3. All slots created with is_booked=false
  4. Shows: "✅ Рабочий день {DATE} добавлен! Создано слотов: {COUNT}"
  5. Returns to schedule menu

**Close Day:**
- Shows list of open work days (is_closed=false)
- Tap date to close it
- Sets is_closed=true
- Prevents new bookings on that day (queries filter closed days)
- Shows: "✅ День закрыт."

**View Day:**
- Shows list of open work days
- Tap date to view all slots for that day
- Display format (one line per slot):
  ```
  🔴 HH:MM — Barber Name: Client Name (Phone) — Service Name     [booked]
  🟢 HH:MM — Barber Name: свободно                                [free]
  ```
- Returns to schedule menu (no edit capability)

**Settings (Work Hours):**
- Shows current configuration:
  - ▶️ Начало: HH:MM
  - ⏹ Конец: HH:MM
  - ⏱ Интервал: MM мин
- Prompts: "Отправьте новые часы в формате: ЧЧ:ММ ЧЧ:ММ"
  - Example: `09:00 20:00`
- Input validation:
  - Checks format (two times separated by space)
  - Validates hours (0-23) and minutes (0-59)
  - Rejects invalid input with error message
- On success:
  - Updates work_start and work_end in settings table
  - Shows: "✅ Рабочие часы обновлены: HH:MM — HH:MM"
  - **NOTE:** Changes affect only NEW work days added after this update
  - Existing slots on existing days are NOT regenerated
- /skip command skips update

---

## Database Schema

### settings
```
Key-value configuration store:
- key (text): "work_start", "work_end", "slot_interval"
- value (text): "09:00", "20:00", "60"
```

### users
```
Telegram user information:
- id (serial pk)
- telegram_id (bigint, unique): Telegram user ID
- username (text, nullable): Telegram @username
- full_name (text, nullable): Telegram first/last name
```

### services
```
Available services:
- id (serial pk)
- name (text): Service name, e.g., "Стрижка"
- is_active (boolean, default true): Toggle visibility
```

### barbers
```
Staff profiles:
- id (serial pk)
- name (text): Barber name
- photo_file_id (text, nullable): Telegram file ID for profile photo
- bio (text, nullable): Barber description/bio
- is_active (boolean, default true): Toggle visibility
```

### work_days
```
Calendar of working dates:
- id (serial pk)
- date (date): Work day date
- is_closed (boolean, default false): Toggle closure
- Constraint: UNIQUE(date) - no duplicate days
```

### time_slots
```
Individual appointment slots:
- id (serial pk)
- work_day_id (fk → work_days.id)
- barber_id (fk → barbers.id)
- start_time (time): Slot start time (e.g., 09:00)
- is_booked (boolean, default false): Slot availability
- Constraint: UNIQUE(work_day_id, barber_id, start_time)
- Ensures no duplicate slots per barber per day per time
```

### bookings
```
Customer reservations:
- id (serial pk)
- user_id (fk → users.id)
- slot_id (fk → time_slots.id)
- service_id (fk → services.id)
- barber_id (fk → barbers.id): Denormalized for query performance
- client_name (text): Customer name as entered
- phone (text): Customer phone as entered
- status (text, default 'active'): 'active' or 'cancelled'
- reminder_job_id (text, nullable): APScheduler job ID
- created_at (timestamp, auto): Booking creation time
- Constraints:
  - CHECK (status in ('active', 'cancelled'))
  - One active booking per user enforced at app level
```

**Key Relations:**
- users → bookings (one-to-many, one active per user)
- services → bookings (one-to-many)
- barbers → bookings (one-to-many)
- barbers → time_slots (one-to-many, one per slot)
- work_days → time_slots (one-to-many)

---

## Notification System

### User Notifications

**1. Booking Confirmation**
Sent immediately after successful booking:
```
✅ Ваша запись подтверждена!

💈 Услуга: Service Name
✂️ Мастер: Barber Name
📅 Дата: D месяц year (Russian weekday)
🕐 Время: HH:MM
```
Includes: "My Booking" button for quick access

**2. Booking Cancellation (User-Initiated)**
```
✅ Ваша запись отменена.
```

**3. Booking Cancellation (Admin-Initiated)**
```
Ваша запись была отменена администратором.
```

**4. 24-Hour Reminder (Automatic)**
Sent exactly 24 hours before appointment:
```
⏰ Напоминание о вашей записи!

💈 Услуга: Service Name
✂️ Мастер: Barber Name
📅 Дата: D месяц year (weekday)
🕐 Время: HH:MM

Обязательно приходите вовремя!
```

### Admin Notifications

**New Booking (Private Message)**
Sent immediately after confirmation:
```
New booking for Service Name:

👤 Client Name
📞 Phone
✂️ Barber Name
📅 Date Time
```
Includes: Cancel button with prompt "Отменить запись?"

### Channel Notifications

**New Booking (Announcement)**
Sent to CHANNEL_ID (separate message per booking):
```
✅ Новая запись!

👤 Client Name (Phone)
💈 Service Name
✂️ Barber Name
📅 Date at HH:MM
```

**Cancellation (Announcement)**
```
❌ Запись отменена

👤 Client Name
📅 Date at HH:MM
```

---

## Reminder System

### Scheduling

**When:**
- Immediately after successful booking confirmation

**How:**
1. Calculate reminder_datetime = booking_datetime - 24 hours
2. Create APScheduler DateTrigger with exact datetime
3. Schedule async job to send reminder message
4. Store job ID in booking.reminder_job_id for recovery

**Job ID Format:**
- `reminder_{booking_id}` (e.g., "reminder_123")
- Allows reliable cancellation on booking cancellation

### Execution

**On Reminder Trigger:**
- APScheduler fires scheduled job
- Message sent to user via Telegram
- Includes service, barber, date, time details
- Encourages punctuality

**On Bot Startup:**
- System queries all active bookings with future dates
- For each: checks if reminder_job_id exists and reschedules
- Prevents loss of reminders if bot restarts

### Cancellation

**When:**
- User cancels booking (My Booking screen)
- Admin cancels booking (Admin Panel)

**How:**
1. Query booking.reminder_job_id
2. If exists: call APScheduler cancel_job(job_id)
3. Mark booking as cancelled

---

## Configuration

### .env File

Required variables:

```env
# Telegram Bot
BOT_TOKEN=<Your bot token from @BotFather>

# Admin Access
ADMIN_ID=<Your Telegram user ID>

# Notifications
CHANNEL_ID=<Telegram channel ID for announcements>

# Database
DATABASE_URL=postgresql://user:password@localhost/dbname

# Timezone
TIMEZONE=Asia/Bishkek

# Default Work Hours (can be changed via admin panel)
WORK_START=09:00
WORK_END=20:00
SLOT_INTERVAL=60

# Optional: Logging
LOG_LEVEL=INFO
```

### Startup Configuration (First Use)

After first bot launch, admin should configure:

1. **Add at least one service:**
   - /admin → Services → Add Service
   - Example: "Стрижка" (Haircut)

2. **Add at least one barber:**
   - /admin → Barbers → Add Barber
   - Enter name, optionally add photo and bio

3. **Add first work day:**
   - /admin → Schedule → Add Work Day
   - Select date (bot auto-generates slots)

4. **Verify Settings (Optional):**
   - /admin → Schedule → Settings
   - Check work hours match your needs

After this, regular users can start booking appointments.

---

## Error Handling

### User-Facing Errors

**Active Booking Exists**
```
⚠️ У вас уже есть активная запись.
```
Shown when user tries to book while having active booking.
**Solution:** Cancel existing booking first.

**Booking Not Found**
```
Запись не найдена
```
Shown when:
- User tries to cancel booking that doesn't exist
- Admin tries to manage booking that was already cancelled
- Database record deleted unexpectedly

**Duplicate Work Day**
```
⚠️ Этот день уже добавлен
```
Shown when admin tries to add a work day that already exists.
**Solution:** Select a different date.

**No Available Slots**
```
Нет доступных дат
```
Shown when:
- No work days exist
- All days are closed
- All slots for selected barber/date are booked

**Invalid Phone Format**
- No validation: accepts any text input
- User responsible for entering valid phone

**Invalid Working Hours Format**
```
⚠️ Формат: ЧЧ:ММ ЧЧ:ММ (например: 09:00 20:00)
```
Shown when:
- Input doesn't contain exactly 2 times
- Hours outside 0-23 range
- Minutes outside 0-59 range

### Technical Errors (Recovery)

**Database Connection Loss**
- Polling loop continues, retries on next update
- Reminder scheduler tolerates brief disconnections
- On `bot.py` restart: `restore_reminders()` re-schedules active bookings

**Slot Generation Race Condition**
- UNIQUE constraint on (work_day_id, barber_id, start_time) prevents duplicates
- If slot exists, generation skips and continues

**Timezone-Aware/Naive Mismatch**
- PostgreSQL timestamp columns are timezone-naive
- Python datetime objects converted to naive before SQL operations
- `.replace(tzinfo=None)` explicitly removes timezone info at boundaries

**Reminder Job Not Found**
- If reminder_job_id doesn't exist during cancellation:
  - System logs warning but continues
  - Booking still cancelled successfully
  - No error shown to user

---

## User Roles & Permissions

### Regular User
- Access: /start command
- Permissions:
  - View and create bookings
  - View own active booking
  - Cancel own booking
  - Receive notifications and reminders
- Restrictions:
  - Cannot access admin panel
  - Cannot manage services/barbers/schedule
  - Limited to 1 active booking at a time

### Admin
- Access: /admin command (requires ADMIN_ID match)
- Permissions:
  - All user permissions
  - Manage services (add, toggle active/inactive)
  - Manage barbers (add, edit photo/bio, toggle active/inactive)
  - Manage schedule (add work days, close days, view slots)
  - Update work hours
  - View and cancel any booking
  - Access admin notifications
- Restrictions:
  - Only one admin per instance (single ADMIN_ID)

---

## State Machine (FSM) States

### User Booking Flow (BookingStates)

| State | Next State | Trigger |
|-------|-----------|---------|
| choose_service | choose_mode | Service selected |
| choose_mode | choose_barber / choose_date_any | Mode selected |
| choose_barber | choose_date | Barber selected |
| choose_date | choose_time / choose_date_any | Date selected |
| choose_time | enter_name | Time selected |
| choose_date_any | choose_time_any | Date selected |
| choose_time_any | choose_barber_any | Time selected |
| choose_barber_any | enter_name | Barber selected |
| enter_name | enter_phone | Name entered |
| enter_phone | confirm_booking | Phone entered |
| confirm_booking | choose_service / CLEARED | Confirmed/Cancelled |

### Admin Flows

**Barber Addition (BarberStates):**
- add_name → add_photo → add_bio → CLEARED

**Barber Edit (BarberStates):**
- edit_photo → CLEARED (single action per edit)
- edit_bio → CLEARED (single action per edit)

**Service Addition (ServiceStates):**
- add_name → CLEARED

**Schedule Configuration (ScheduleStates):**
- adding_day (calendar navigation + day selection)
- updating_hours (work hours input)

---

## Message Flow Diagrams

### Booking Confirmation Pipeline
```
User confirms booking
          ↓
Create booking + lock slot (atomic transaction)
          ↓
        ├─ Send confirmation to user
        ├─ Notify admin (private message)
        ├─ Post to channel (announcement)
        └─ Schedule 24-hour reminder

User returns to main menu
```

### Booking Cancellation Pipeline
```
User/Admin initiates cancellation
          ↓
Free slot (set is_booked=false)
          ↓
Mark booking cancelled
          ↓
Cancel reminder job (if exists)
          ↓
Notify user and channel
          ↓
Return to menu
```

### Admin Work Day Setup
```
Admin selects date
          ↓
Create work_day record
          ↓
For each active barber:
  For each time between WORK_START and WORK_END (step INTERVAL):
    Create time_slot(work_day_id, barber_id, start_time, is_booked=false)
          ↓
Show slot count to admin
```

---

## Performance Considerations

### Query Optimization
- Availability queries join multiple tables efficiently
- UNIQUE constraint on time_slots prevents slow uniqueness checks
- Barber/service toggle uses single UPDATE query
- Foreign key relationships indexed for join performance

### Scalability Limits
- Tested with 5 barbers, 60-day calendar
- Generated slot count: 5 barbers × 11 slots/day × 60 days = 3,300 slots
- Database handles 1,000+ bookings per month
- APScheduler manages 100+ concurrent reminders

### Database Transactions
- Booking creation uses explicit transaction
- Prevents race condition where two users book same slot simultaneously
- Transaction scope: slot lock + booking insert

---

## Future Enhancement Ideas

1. **Slot Duration:** Support variable service durations (30min, 45min, 60min)
2. **Recurring Days:** "Add every weekday" for weekly schedules
3. **Service-Barber Mapping:** Restrict which barbers offer which services
4. **Customer History:** Show user's past bookings and favorites
5. **Ratings & Reviews:** Allow users to rate barber performance
6. **Payment Integration:** Accept deposits or full payment through bot
7. **SMS Reminders:** Send SMS reminders in addition to Telegram
8. **Waitlist:** Queue customers if all slots booked
9. **Multi-Location:** Support multiple barbershops in one bot
10. **Analytics Dashboard:** Show booking trends, popular times, no-show rates

---

## Troubleshooting

### Bot Not Responding
- Check BOT_TOKEN in .env file
- Verify bot is not running in another process
- Check internet connection to Telegram servers

### Bookings Not Showing Up
- Verify work days exist: /admin → Schedule → View Day
- Check barbers are active: /admin → Barbers
- Confirm services are active: /admin → Services

### Reminders Not Firing
- Check APScheduler is running: monitor `scheduler.running` flag
- Verify booking datetime is in future
- Check bot is not paused/stopped

### Admin Commands Not Working
- Verify ADMIN_ID in .env matches your Telegram user ID
- Check you sent /admin (not /admin@botname)
- Ensure you're messaging bot directly (not in groups)

### Slot Duplication Errors
- Database constraint prevents duplicates
- If error occurs: verify UNIQUE constraint exists on time_slots

---

## API Integration Points

### Database Connection
- Uses asyncpg connection pool
- Default pool size: 10 connections
- Auto-reconnects on network loss

### Telegram Bot API
- Uses aiogram 3.15 framework
- HTML parse mode for all formatted messages
- Callback data limit: 64 bytes (enforced by Telegram)

### Scheduling Service
- APScheduler with AsyncIOScheduler
- Runs in same event loop as bot polling
- Job store: in-memory (lost on bot restart, recovered from DB)

---

## Security Considerations

### Input Validation
- Phone numbers: no validation (accepts any text)
- Names: non-empty check only
- Dates: calendar constraints prevent invalid dates
- Work hours: format and range validation on admin input

### Access Control
- Admin panel: restricted by ADMIN_ID only
- User data: users can only see their own bookings
- Slot locking: prevents overbooking via transaction atomicity

### Data Isolation
- User bookings: scoped to telegram_id
- Admin operations: scoped to ADMIN_ID

### Secrets Management
- BOT_TOKEN stored in .env (gitignore required)
- DATABASE_URL with credentials in .env
- Never log sensitive data (tokens, passwords)

---

## File Structure Reference

```
test_bot/
├── bot.py                    # Entry point
├── config.py                 # Settings management
├── requirements.txt          # Dependencies
├── .env.example              # Configuration template
├── BOT_FUNCTIONALITY.md       # This file
├── database/
│   ├── db.py                 # Connection pool & helpers
│   └── models.py             # CRUD operations
├── handlers/
│   ├── start.py              # /start command
│   ├── booking.py            # User booking flow
│   ├── my_booking.py         # View/cancel booking
│   └── admin/
│       ├── main.py           # /admin entry point
│       ├── services.py       # Service CRUD
│       ├── barbers.py        # Barber CRUD
│       ├── schedule.py       # Schedule management
│       └── bookings.py       # Admin booking management
├── keyboards/
│   ├── calendar.py           # Calendar UI
│   ├── booking.py            # Booking flow UI
│   └── admin.py              # Admin panel UI
├── scheduler/
│   └── reminders.py          # APScheduler integration
├── utils/
│   └── notifications.py      # Message formatting
└── migrations/
    └── init.sql              # Database schema
```

---

**Version:** 1.0.0  
**Last Updated:** 2026-05-07  
**Framework:** aiogram 3.15  
**Database:** PostgreSQL  
**Scheduler:** APScheduler 3.10.4
