"""Private administrator menu; one access corresponds to one device."""

from __future__ import annotations

import asyncio

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from ..api import ApiError
from ..telemost_api import TelemostClient

router = Router()
# Never disclose access links in a group, including forwarded admin callbacks.
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")

STATUS = {
    "ready": "Готов",
    "creating": "Запускается",
    "revoking": "Отзывается",
    "revoked": "Отозван",
    "error": "Ошибка",
    "auth_required": "Обновите сессию Яндекса",
}


class NewAccess(StatesGroup):
    label = State()


def keyboard(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=text, callback_data=data) for text, data in row]
            for row in rows
        ]
    )


async def show_list(message: Message, telemost: TelemostClient):
    try:
        accesses = await telemost.list()
    except ApiError as exc:
        await message.answer(str(exc))
        return
    active = [r for r in accesses if r["status"] != "revoked"]
    buttons = [
        [
            (
                f"{r['label']} · {STATUS.get(r['status'], r['status'])}",
                f"tm:get:{r['id']}",
            )
        ]
        for r in active
    ]
    buttons += [[("Создать доступ", "tm:new"), ("Обновить", "tm:list")]]
    await message.answer(
        "Телемост: максимум два Creator одновременно. Один доступ — одно устройство.\n"
        "Ссылку и QR передайте получателю вручную.",
        reply_markup=keyboard(buttons),
    )


async def show_access(
    message: Message, telemost: TelemostClient, access_id: str, *, wait: bool = False
):
    try:
        row = await telemost.get(access_id)
        if wait:
            for _ in range(35):
                if row["status"] not in {"creating", "revoking"}:
                    break
                await asyncio.sleep(2)
                row = await telemost.get(access_id)
        rows = [[("Обновить / получить QR", f"tm:get:{access_id}")]]
        if row["status"] not in {"revoked", "revoking"}:
            rows += [
                [("Перезапустить", f"tm:restart:{access_id}")],
                [
                    ("Новая ссылка", f"tm:recreate:{access_id}"),
                    ("Отозвать", f"tm:revoke:{access_id}"),
                ],
            ]
        rows += [[("Список", "tm:list")]]
        text = f"{row['label']}\nСтатус: {STATUS.get(row['status'], row['status'])}"
        if row["status"] == "ready" and row.get("link"):
            await message.answer_photo(
                BufferedInputFile(
                    await telemost.qr(access_id), filename="telemost.png"
                ),
                caption=text + "\n" + row["link"] + "\nРежим Video.",
                reply_markup=keyboard(rows),
            )
        else:
            await message.answer(text, reply_markup=keyboard(rows))
    except ApiError as exc:
        await message.answer(str(exc))


@router.message(Command("telemost"))
async def command(message: Message, state: FSMContext, telemost: TelemostClient):
    await state.clear()
    await show_list(message, telemost)


@router.callback_query(F.data == "tm:list")
async def listing(callback: CallbackQuery, state: FSMContext, telemost: TelemostClient):
    await callback.answer()
    await state.clear()
    await show_list(callback.message, telemost)


@router.callback_query(F.data == "tm:new")
async def new(callback: CallbackQuery, state: FSMContext):
    await callback.answer()
    await state.set_state(NewAccess.label)
    await callback.message.answer("Название получателя / устройства (до 80 символов):")


@router.message(NewAccess.label, F.text, ~F.text.startswith("/"))
async def create(message: Message, state: FSMContext, telemost: TelemostClient):
    label = (message.text or "").strip()
    if not label or len(label) > 80 or any(ord(c) < 32 for c in label):
        await message.answer("Введите название от 1 до 80 символов одной строкой.")
        return
    if label.startswith("/"):
        return
    await state.clear()
    try:
        row = await telemost.create(label, f"tg:{message.chat.id}:{message.message_id}")
    except ApiError as exc:
        await message.answer(str(exc))
        return
    await message.answer("Создаю отдельную встречу. Обычно это занимает до минуты.")
    await show_access(message, telemost, row["id"], wait=True)


@router.callback_query(F.data.startswith("tm:get:"))
async def get(callback: CallbackQuery, telemost: TelemostClient):
    await callback.answer()
    await show_access(callback.message, telemost, callback.data.split(":")[2])


@router.callback_query(F.data.startswith("tm:restart:"))
@router.callback_query(F.data.startswith("tm:recreate:"))
@router.callback_query(F.data.startswith("tm:revoke:"))
async def confirm(callback: CallbackQuery):
    await callback.answer()
    _, action, access_id = callback.data.split(":")
    explanations = {
        "restart": "Перезапустить Creator с той же ссылкой? Подключение прервётся.",
        "recreate": "Создать новую встречу? Старая ссылка перестанет давать доступ.",
        "revoke": "Отозвать доступ? Creator будет остановлен.",
    }
    await callback.message.answer(
        explanations[action],
        reply_markup=keyboard(
            [[("Подтвердить", f"tm:do:{action}:{access_id}"), ("Отмена", "tm:list")]]
        ),
    )


@router.callback_query(F.data.startswith("tm:do:"))
async def perform(callback: CallbackQuery, telemost: TelemostClient):
    await callback.answer()
    parts = callback.data.split(":")
    if len(parts) != 4 or parts[2] not in {"restart", "recreate", "revoke"}:
        return
    _, _, action, access_id = parts
    try:
        await telemost.action(access_id, action)
    except ApiError as exc:
        await callback.message.answer(str(exc))
        return
    await callback.message.answer("Операция поставлена в очередь.")
    await show_access(callback.message, telemost, access_id, wait=True)
