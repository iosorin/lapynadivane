# Telegram-бот «Лапы на диване»

Принимает заявки на знакомство (5 коротких вопросов: собака, прививки, группа А/Б, район, контакт), отвечает на частые вопросы и отправляет анкеты на почту (`lapynadivane@yandex.ru`) и в личку владельцу в Telegram.

## Запуск за 3 минуты

1. **Создайте бота в Telegram:** напишите `@BotFather` → `/newbot` → получите `BOT_TOKEN`.
2. **Установите зависимости** (Python 3.10+):
   ```powershell
   cd bot
   pip install -r requirements.txt
   ```
3. **Настройте `.env`:** скопируйте `.env.example` в `.env` и заполните:
   - `BOT_TOKEN` — токен от BotFather.
   - `SMTP_USER`, `SMTP_PASS`, `MAIL_TO` — чтобы заявки прилетали на почту. Для Яндекса нужен **пароль приложения** (`id.yandex.ru → Безопасность → Пароли приложений → Почта`).
   - `ADMIN_CHAT_ID` — чтобы заявки дублировались в ваш Telegram. Запустите бота, напишите ему `/id`, скопируйте число в `.env` и перезапустите.
4. **Запуск локально (для теста):**
   ```powershell
   python bot.py
   ```

## Запуск 24/7 на Linux-сервере (VPS)

Бот потребляет ~30–40 МБ RAM — спокойно встанет на любой минимальный VPS (или на существующий сервер от других проектов).

```bash
# 1. Скопировать папку bot/ на сервер, например в /opt/lapynadivane-bot
cd /opt/lapynadivane-bot
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

Создайте сервис `/etc/systemd/system/lapynadivane-bot.service`:

```ini
[Unit]
Description=Lapy na divane Telegram Bot
After=network.target

[Service]
WorkingDirectory=/opt/lapynadivane-bot
ExecStart=/opt/lapynadivane-bot/.venv/bin/python /opt/lapynadivane-bot/bot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Включите автозапуск:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now lapynadivane-bot
sudo systemctl status lapynadivane-bot
```

> На сайте (`index.html`, `baza-znaniy.html`, `wiki/*.html`) замените заглушку `https://t.me/lapy_na_divane` на username созданного бота, чтобы все кнопки Telegram вели прямо в него.
