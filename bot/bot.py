"""
Telegram-бот «Лапы на диване» — детский сад для собак в Екатеринбурге.

Что умеет:
- коротко рассказывает о формате и отвечает на частые вопросы;
- проводит анкету из 5 шагов (собака/порода, прививки, группа А/Б, район, контакт);
- отправляет заявку на почту (Яндекс SMTP) и/или владельцу в Telegram.
"""

import asyncio
import logging
import os
import smtplib
from email.message import EmailMessage

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "").strip()

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.yandex.ru").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASS = os.getenv("SMTP_PASS", "").strip()
MAIL_TO = os.getenv("MAIL_TO", "lapynadivane@yandex.ru").strip()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("lapynadivane-bot")

router = Router()


class Form(StatesGroup):
    dog = State()
    vax = State()
    vax_wait = State()
    group = State()
    district = State()
    contact = State()


# ------------------------------------------------------------------ клавиатуры

def kb_start() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Записаться на знакомство", callback_data="form:start")],
        [InlineKeyboardButton(text="Как устроен сад и цена", callback_data="info:main")],
        [InlineKeyboardButton(text="Частые вопросы", callback_data="info:faq")],
    ])


def kb_back_to_start() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Записаться на знакомство", callback_data="form:start")],
        [InlineKeyboardButton(text="В начало", callback_data="nav:start")],
    ])


def kb_vax() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Взрослая, привита", callback_data="vax:adult")],
        [InlineKeyboardButton(text="Привитый щенок", callback_data="vax:puppy_ok")],
        [InlineKeyboardButton(text="Щенок без прививок", callback_data="vax:puppy_no")],
    ])


def kb_vax_no() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Оставить контакт на будущее", callback_data="vax:continue")],
        [InlineKeyboardButton(text="В начало", callback_data="nav:start")],
    ])


def kb_group() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="Группа А (пн / ср / пт)", callback_data="grp:a")],
        [InlineKeyboardButton(text="Группа Б (вт / чт / сб)", callback_data="grp:b")],
        [InlineKeyboardButton(text="Пока не знаю", callback_data="grp:any")],
    ])


def kb_contact(username: str | None) -> InlineKeyboardMarkup | None:
    if not username:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"Связаться тут (@{username})", callback_data="contact:self")],
    ])


# ------------------------------------------------------------------ отправка

def send_email_sync(subject: str, body: str) -> bool:
    if not (SMTP_USER and SMTP_PASS and MAIL_TO):
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SMTP_USER
    msg["To"] = MAIL_TO
    msg.set_content(body)
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15) as server:
        server.login(SMTP_USER, SMTP_PASS)
        server.send_message(msg)
    return True


async def deliver_application(bot: Bot, data: dict, user) -> tuple[bool, bool]:
    tg_handle = f"@{user.username}" if user.username else f"id:{user.id}"
    full_name = " ".join(filter(None, [user.first_name, user.last_name])) or "—"

    summary = "\n".join([
        "Новая анкета на знакомство — Лапы на диване",
        "",
        f"Собака: {data.get('dog', '—')}",
        f"Прививки: {data.get('vax', '—')}",
        f"Группа: {data.get('group', '—')}",
        f"Район: {data.get('district', '—')}",
        f"Контакт / особенности: {data.get('contact', '—')}",
        "",
        f"Telegram клиента: {full_name} ({tg_handle})",
    ])

    mail_ok = False
    if SMTP_USER and SMTP_PASS and MAIL_TO:
        try:
            subject = f"Знакомство — Лапы на диване ({data.get('dog', 'новая заявка')})"
            mail_ok = await asyncio.to_thread(send_email_sync, subject, summary)
        except Exception as exc:
            log.exception("Не удалось отправить письмо на почту: %s", exc)

    tg_ok = False
    if ADMIN_CHAT_ID:
        try:
            await bot.send_message(chat_id=int(ADMIN_CHAT_ID), text=summary)
            tg_ok = True
        except Exception as exc:
            log.exception("Не удалось отправить заявку в ADMIN_CHAT_ID: %s", exc)

    return mail_ok, tg_ok


# ------------------------------------------------------------------ тексты

WELCOME_TEXT = (
    "Привет! Это «Лапы на диване» — детский сад для собак в Екатеринбурге.\n\n"
    "В отличие от передержки, где за собаками приглядывают по остаточному принципу, здесь весь день "
    "выстроен вокруг пяти собак: своя постоянная стая, три нюхательные прогулки, игры, личный контакт, "
    "питание по карте и врач.\n\n"
    "Забираем утром от двери и привозим вечером — с вас снято 99% быта и тревоги. "
    "Сезон на месяц — 20 000 ₽ (всё включено). Знакомство и один пробный день бесплатные, до оплаты."
)

INFO_TEXT = (
    "Как устроен детский сад:\n\n"
    "• Закрытая стая до 5 собак одного размера и совместимого нрава — постоянный состав на весь месяц.\n"
    "• Отлаженный дневной ритм: три нюхательные прогулки, игры, расчёсывание или спокойный отдых рядом без муштры. "
    "По случаю скидываем в чат живые кружочки с прогулки.\n"
    "• Группа А: пн / ср / пт. Группа Б: вт / чт / сб.\n"
    "• Индивидуальный трансфер от двери до двери под ваш график.\n"
    "• В 20 000 ₽ входит всё: дорога туда-обратно, три прогулки, корм по карте собаки "
    "(покупаем сами) и осмотр с анализом крови раз в месяц в клинике рядом.\n"
    "• Разовых заходов на один день нет — место закрепляется на месяц.\n\n"
    "Сначала знакомимся, заполняем карту особенностей и проводим один бесплатный пробный день — "
    "платите, только если остаётесь."
)

FAQ_TEXT = (
    "Частые вопросы:\n\n"
    "— Чем это отличается от домашней передержки или выгула?\n"
    "Выгульщик заходит на 40 минут. На домашней передержке приглядывают «между делом» на фоне своих дел "
    "и берут разных собак. У нас выстроен полный дневной ритм для постоянной группы из 5 собак: стая, три прогулки, корм и врач внутри.\n\n"
    "— Можно ли взять один день?\n"
    "Нет, только месяц целиком: иначе состав постоянно меняется и пропадает спокойная компания.\n\n"
    "— Во сколько забираете и привозите?\n"
    "Жёсткого графика нет — договариваемся на знакомстве и держим ваше время.\n\n"
    "— А если собака не вольётся?\n"
    "Узнаем до оплаты на знакомстве и бесплатном пробном дне. Если не подойдёт — просто не начинаем сезон.\n\n"
    "— Какие прививки нужны?\n"
    "Полный курс прививок и обработка от паразитов. Невакцинированных щенков в группу взять не сможем.\n\n"
    "— Что с аллергиями?\n"
    "Записываем рацион и ограничения в карту собаки, корм покупаем сами, случайных лакомств нет."
)


# ------------------------------------------------------------------ хэндлеры

@router.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(WELCOME_TEXT, reply_markup=kb_start())


@router.message(Command("id"))
async def cmd_id(message: Message) -> None:
    """Помогает владельцу узнать свой chat_id для ADMIN_CHAT_ID."""
    await message.answer(f"Ваш chat_id: `{message.chat.id}`", parse_mode="Markdown")


@router.callback_query(F.data == "nav:start")
async def cb_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await callback.message.answer(WELCOME_TEXT, reply_markup=kb_start())
    await callback.answer()


@router.callback_query(F.data == "info:main")
async def cb_info(callback: CallbackQuery) -> None:
    await callback.message.answer(INFO_TEXT, reply_markup=kb_back_to_start())
    await callback.answer()


@router.callback_query(F.data == "info:faq")
async def cb_faq(callback: CallbackQuery) -> None:
    await callback.message.answer(FAQ_TEXT, reply_markup=kb_back_to_start())
    await callback.answer()


# --- Шаг 1: собака и порода
@router.callback_query(F.data == "form:start")
async def form_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await state.set_state(Form.dog)
    await callback.message.answer(
        "Отлично, это займёт минуту.\n\n"
        "1/5. Как зовут собаку и какая она породы?\n"
        "Например: Марсель, корги"
    )
    await callback.answer()


@router.message(Form.dog, F.text)
async def form_dog(message: Message, state: FSMContext) -> None:
    await state.update_data(dog=message.text.strip())
    await state.set_state(Form.vax)
    await message.answer(
        "2/5. Сколько ей лет и сделаны ли прививки?",
        reply_markup=kb_vax(),
    )


# --- Шаг 2: прививки
VAX_LABELS = {
    "vax:adult": "Взрослая, привита",
    "vax:puppy_ok": "Привитый щенок",
    "vax:puppy_no": "Щенок без прививок",
}


@router.callback_query(Form.vax, F.data.in_(VAX_LABELS.keys()))
async def form_vax(callback: CallbackQuery, state: FSMContext) -> None:
    label = VAX_LABELS[callback.data]
    await state.update_data(vax=label)
    await callback.answer()

    if callback.data == "vax:puppy_no":
        await state.set_state(Form.vax_wait)
        await callback.message.answer(
            "В группу берём только после полного курса прививок — так безопасно для всех собак.\n\n"
            "Можем записать вас заранее на следующий сезон, когда прививки будут готовы.",
            reply_markup=kb_vax_no(),
        )
        return

    await state.set_state(Form.group)
    await callback.message.answer(
        "3/5. Какая группа удобнее?",
        reply_markup=kb_group(),
    )


@router.callback_query(Form.vax_wait, F.data == "vax:continue")
async def form_vax_continue(callback: CallbackQuery, state: FSMContext) -> None:
    await callback.answer()
    await state.set_state(Form.group)
    await callback.message.answer(
        "3/5. Какая группа будет удобнее, когда сделаете прививки?",
        reply_markup=kb_group(),
    )


# --- Шаг 3: группа
GROUP_LABELS = {
    "grp:a": "Группа А (пн / ср / пт)",
    "grp:b": "Группа Б (вт / чт / сб)",
    "grp:any": "Пока не знаю",
}


@router.callback_query(Form.group, F.data.in_(GROUP_LABELS.keys()))
async def form_group(callback: CallbackQuery, state: FSMContext) -> None:
    await state.update_data(group=GROUP_LABELS[callback.data])
    await callback.answer()
    await state.set_state(Form.district)
    await callback.message.answer(
        "4/5. В каком районе Екатеринбурга живёте?\n"
        "Нужно, чтобы прикинуть маршрут трансфера."
    )


# --- Шаг 4: район
@router.message(Form.district, F.text)
async def form_district(message: Message, state: FSMContext) -> None:
    await state.update_data(district=message.text.strip())
    await state.set_state(Form.contact)
    await message.answer(
        "5/5. Оставьте телефон или напишите особенности (характер, аллергии) — "
        "или просто нажмите кнопку ниже, чтобы мы ответили вам прямо сюда в Telegram.",
        reply_markup=kb_contact(message.from_user.username),
    )


# --- Шаг 5: контакт и финал
async def finalize_form(target_message: Message, bot: Bot, state: FSMContext, user, contact_text: str) -> None:
    await state.update_data(contact=contact_text)
    data = await state.get_data()
    await state.clear()

    mail_ok, tg_ok = await deliver_application(bot, data, user)
    log.info("Заявка от %s обработана (mail=%s, tg=%s)", user.id, mail_ok, tg_ok)

    await target_message.answer(
        "Готово! Анкета записана — ответим вам в течение дня и договоримся о знакомстве.\n\n"
        f"• Собака: {data.get('dog')}\n"
        f"• Прививки: {data.get('vax')}\n"
        f"• Группа: {data.get('group')}\n"
        f"• Район: {data.get('district')}\n"
        f"• Контакт: {data.get('contact')}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="В начало", callback_data="nav:start")],
        ]),
    )


@router.callback_query(Form.contact, F.data == "contact:self")
async def form_contact_self(callback: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    await callback.answer()
    uname = callback.from_user.username
    contact_text = f"Telegram @{uname}" if uname else f"Telegram id:{callback.from_user.id}"
    await finalize_form(callback.message, bot, state, callback.from_user, contact_text)


@router.message(Form.contact, F.text)
async def form_contact_text(message: Message, state: FSMContext, bot: Bot) -> None:
    await finalize_form(message, bot, state, message.from_user, message.text.strip())


# ------------------------------------------------------------------ запуск

async def main() -> None:
    if not BOT_TOKEN:
        raise RuntimeError("Не задан BOT_TOKEN в .env")
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(router)
    log.info("Бот «Лапы на диване» запущен.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
