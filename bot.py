import asyncio
import base64
import html
import logging
import math
import random
import re
import time
from datetime import date
from io import BytesIO

import aiohttp
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import (BufferedInputFile, CallbackQuery, InputMediaPhoto,
                           Message)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from PIL import Image, ImageDraw

import config
import database
import games
from config import BOT_NAME, TOKEN


if not TOKEN:
    raise SystemExit("Не задан токен: установите переменную окружения BOT_TOKEN.")

bot = Bot(
    token=TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML)
)
dp = Dispatcher()

# Временные игры в памяти. Если бот перезапустится, незаконченные партии сбросятся.
guess_games = {}
ttt_games = {}


def main_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="🎮 Играть", callback_data="menu_games")
    kb.button(text="🏆 Топ мира", callback_data="menu_top")
    kb.button(text="👤 Мой профиль", callback_data="menu_profile")
    kb.button(text="ℹ️ О боте", callback_data="menu_about")
    kb.button(text="🤖 ИИ чатик", callback_data="menu_ai")
    kb.button(text="🎨 Генерация фото", callback_data="menu_img")
    kb.adjust(2, 2, 2)
    return kb.as_markup()


def games_menu():
    kb = InlineKeyboardBuilder()
    kb.button(text="✊ Камень, ножницы, бумага", callback_data="game_rps")
    kb.button(text="🔢 Угадай число", callback_data="game_guess")
    kb.button(text="🕹 DOOM 3D", callback_data="d3_new")
    kb.button(text="❌ Крестики-нолики", callback_data="game_ttt")
    kb.button(text="🎲 Бросить кубик", callback_data="game_dice")
    kb.button(text="🔙 Главное меню", callback_data="menu_home")
    kb.adjust(1)
    return kb.as_markup()


def back_to_games():
    kb = InlineKeyboardBuilder()
    kb.button(text="🎮 К списку игр", callback_data="menu_games")
    kb.button(text="🏠 Главное меню", callback_data="menu_home")
    kb.adjust(1)
    return kb.as_markup()


async def safe_edit(message, text, reply_markup=None):
    try:
        await message.edit_text(text, reply_markup=reply_markup)
    except Exception:
        # Если сообщение нельзя отредактировать, отправляем новое.
        await message.answer(text, reply_markup=reply_markup)


def user_name(user):
    return user.first_name or user.username or "Игрок"


def save_result(user, points, won):
    database.add_game_result(user.id, user_name(user), points, won)


paid_wins = {}  # (user_id, игра) -> (дата, число оплаченных побед)


def award(user, game, points):
    """Засчитывает победу и возвращает начисленные очки с учётом дневного лимита."""
    day, count = paid_wins.get((user.id, game), (date.today(), 0))
    if day != date.today():
        count = 0
    if count >= config.DAILY_PAID_WINS:
        points = 0
    else:
        paid_wins[(user.id, game)] = (date.today(), count + 1)
    save_result(user, points, True)
    return points


@dp.message(CommandStart())
async def start(message: Message):
    database.register_user(message.from_user.id, user_name(message.from_user))
    await message.answer(
        f"🦉 <b>{BOT_NAME}</b>\n\n"
        "Привет! Добро пожаловать в игрового бота.\n\n"
        "🎮 Играй в мини-игры\n"
        "⭐ Зарабатывай очки\n"
        "🏆 Попадай в топ игроков\n\n"
        "Выбирай кнопку ниже!",
        reply_markup=main_menu()
    )


@dp.callback_query(F.data == "menu_home")
async def menu_home(callback: CallbackQuery):
    await safe_edit(
        callback.message,
        f"🦉 <b>{BOT_NAME}</b>\n\n"
        "Привет! Добро пожаловать в игрового бота.\n\n"
        "🎮 Играй в мини-игры\n"
        "⭐ Зарабатывай очки\n"
        "🏆 Попадай в топ игроков\n\n"
        "Выбирай кнопку ниже!",
        main_menu()
    )
    await callback.answer()


@dp.callback_query(F.data == "menu_games")
async def menu_games(callback: CallbackQuery):
    await safe_edit(
        callback.message,
        "🎮 <b>ИГРЫ</b>\n\nВыбери игру:",
        games_menu()
    )
    await callback.answer()


@dp.callback_query(F.data == "menu_profile")
async def menu_profile(callback: CallbackQuery):
    row = database.get_profile(callback.from_user.id)

    if row:
        name, points, wins, played, kills = row
    else:
        name, points, wins, played, kills = user_name(callback.from_user), 0, 0, 0, 0

    safe_name = html.escape(name)
    await safe_edit(
        callback.message,
        "👤 <b>ТВОЙ ПРОФИЛЬ</b>\n\n"
        f"Игрок: {safe_name}\n"
        f"⭐ Очки: <b>{points}</b>\n"
        f"🏆 Победы: <b>{wins}</b>\n"
        f"🎮 Сыграно игр: <b>{played}</b>\n"
        f"💀 Убито демонов: <b>{kills}</b>",
        back_to_games()
    )
    await callback.answer()


@dp.callback_query(F.data == "menu_top")
async def menu_top(callback: CallbackQuery):
    players = database.get_top(10)
    medals = ["🥇", "🥈", "🥉"]

    text = "🏆 <b>ТОП-10 STRIX BOT</b>\n\n"
    if not players:
        text += "Пока игроков нет. Стань первым! 🚀"
    else:
        for number, (name, points, wins) in enumerate(players, start=1):
            medal = medals[number - 1] if number <= 3 else "👤"
            text += (
                f"{medal} <b>{number}. {html.escape(name)}</b>\n"
                f"   ⭐ {points} очков · 🏅 {wins} побед\n"
            )

    await safe_edit(callback.message, text, back_to_games())
    await callback.answer()


@dp.callback_query(F.data == "menu_about")
async def menu_about(callback: CallbackQuery):
    await safe_edit(
        callback.message,
        "ℹ️ <b>О STRIX Bot</b>\n\n"
        "💀 STRIX BOT — небольшой бот с играми и ЫЫ в Telegram.\n"
        "Играй, набирай очки и соревнуйся с другими игроками \n"
        "Разработчик: Сардор М. \n"
        "Поддержать: @SRbot_owner\n"
        "Об ошибках и предложениях: @SRbot_owner\n"
        "Фраза 2026: Когда уж ыы пузыр лопнет мне нужны дырдыр5 для гта 6. \n",

   back_to_games()
    )
    await callback.answer()


# -------- Камень, ножницы, бумага --------

@dp.callback_query(F.data == "game_rps")
async def game_rps(callback: CallbackQuery):
    kb = InlineKeyboardBuilder()
    kb.button(text="🪨 Камень", callback_data="rps_rock")
    kb.button(text="📄 Бумага", callback_data="rps_paper")
    kb.button(text="✂️ Ножницы", callback_data="rps_scissors")
    kb.button(text="🔙 Назад", callback_data="menu_games")
    kb.adjust(3, 1)

    await safe_edit(
        callback.message,
        "✊ <b>КАМЕНЬ, НОЖНИЦЫ, БУМАГА</b>\n\nВыбери свой ход:",
        kb.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.in_({"rps_rock", "rps_paper", "rps_scissors"}))
async def rps_play(callback: CallbackQuery):
    player_choice = callback.data.replace("rps_", "")
    computer_choice, result = games.play_rps(player_choice)

    player_text = games.RPS_CHOICES[player_choice]
    computer_text = games.RPS_CHOICES[computer_choice]

    if result == "win":
        got = award(callback.from_user, "rps", 10)
        result_text = (f"🏆 Ты победил! +{got} очков." if got else
                       "🏆 Ты победил! Дневной лимит очков в этой игре исчерпан.")
    elif result == "draw":
        save_result(callback.from_user, 0, False)
        result_text = "🤝 Ничья! Попробуй ещё раз."
    else:
        save_result(callback.from_user, 0, False)
        result_text = "😅 На этот раз компьютер победил."

    kb = InlineKeyboardBuilder()
    kb.button(text="🔁 Играть ещё", callback_data="game_rps")
    kb.button(text="🎮 Все игры", callback_data="menu_games")
    kb.button(text="🏠 Меню", callback_data="menu_home")
    kb.adjust(1)

    await safe_edit(
        callback.message,
        "✊ <b>РЕЗУЛЬТАТ</b>\n\n"
        f"Ты: {player_text}\n"
        f"Компьютер: {computer_text}\n\n"
        f"{result_text}",
        kb.as_markup()
    )
    await callback.answer()


# -------- Угадай число --------

@dp.callback_query(F.data == "game_guess")
async def game_guess(callback: CallbackQuery):
    user_id = callback.from_user.id
    guess_games[user_id] = games.new_guess_number()

    kb = InlineKeyboardBuilder()
    for number in range(1, 6):
        kb.button(text=str(number), callback_data=f"guess_{number}")
    kb.button(text="🔙 Назад", callback_data="menu_games")
    kb.adjust(5, 1)

    await safe_edit(
        callback.message,
        "🔢 <b>УГАДАЙ ЧИСЛО</b>\n\n"
        "Я загадал число от 1 до 5.\n"
        "Выбери одну цифру:",
        kb.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("guess_"))
async def guess_play(callback: CallbackQuery):
    user_id = callback.from_user.id

    if user_id not in guess_games:
        await callback.answer("Начни игру заново 🙂", show_alert=True)
        return

    answer = int(callback.data.replace("guess_", ""))
    secret = guess_games.pop(user_id)

    if answer == secret:
        got = award(callback.from_user, "guess", 15)
        result_text = (f"🎉 Угадал! Ты получил +{got} очков." if got else
                       "🎉 Угадал! Дневной лимит очков в этой игре исчерпан.")
    else:
        save_result(callback.from_user, 0, False)
        result_text = f"Не угадал! Я загадал число {secret}. Попробуй ещё раз!"

    kb = InlineKeyboardBuilder()
    kb.button(text="🔁 Играть ещё", callback_data="game_guess")
    kb.button(text="🎮 Все игры", callback_data="menu_games")
    kb.button(text="🏠 Меню", callback_data="menu_home")
    kb.adjust(1)

    await safe_edit(
        callback.message,
        f"🔢 <b>ТВОЙ ОТВЕТ: {answer}</b>\n\n{result_text}",
        kb.as_markup()
    )
    await callback.answer()


# -------- Крестики-нолики --------

def ttt_keyboard(board, user_id):
    kb = InlineKeyboardBuilder()
    for index, cell in enumerate(board):
        label = cell if cell else "▫️"
        kb.button(text=label, callback_data=f"ttt_{index}")
    kb.button(text="🚪 Завершить игру", callback_data="ttt_exit")
    kb.adjust(3, 3, 3, 1)
    return kb.as_markup()


def render_board(board):
    symbols = [cell if cell else "▫️" for cell in board]
    return (
        f"{symbols[0]} {symbols[1]} {symbols[2]}\n"
        f"{symbols[3]} {symbols[4]} {symbols[5]}\n"
        f"{symbols[6]} {symbols[7]} {symbols[8]}"
    )


@dp.callback_query(F.data == "game_ttt")
async def game_ttt(callback: CallbackQuery):
    user_id = callback.from_user.id
    board = [""] * 9
    ttt_games[user_id] = board

    await safe_edit(
        callback.message,
        "❌ <b>КРЕСТИКИ-НОЛИКИ</b>\n\n"
        "Ты играешь за ❌, компьютер — за ⭕.\n"
        "Нажми на свободную клетку:\n\n"
        + render_board(board),
        ttt_keyboard(board, user_id)
    )
    await callback.answer()


@dp.callback_query(F.data == "ttt_exit")
async def ttt_exit(callback: CallbackQuery):
    ttt_games.pop(callback.from_user.id, None)
    await safe_edit(
        callback.message,
        "Игра завершена. Выбери следующий раздел:",
        games_menu()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("ttt_"))
async def ttt_play(callback: CallbackQuery):
    user_id = callback.from_user.id
    if user_id not in ttt_games:
        await callback.answer("Начни новую игру 🙂", show_alert=True)
        return

    index = int(callback.data.replace("ttt_", ""))
    board = ttt_games[user_id]

    if index < 0 or index > 8 or board[index]:
        await callback.answer("Эта клетка уже занята!", show_alert=True)
        return

    board[index] = "❌"
    winner = games.tic_tac_toe_winner(board)

    if winner is None:
        move = games.computer_tic_tac_toe_move(board)
        if move is not None:
            board[move] = "⭕"
        winner = games.tic_tac_toe_winner(board)

    if winner == "❌":
        save_result(callback.from_user, 20, True)
        result_text = "\n\n🏆 Ты победил! +20 очков."
        ttt_games.pop(user_id, None)
        markup = back_to_games()
    elif winner == "⭕":
        save_result(callback.from_user, 0, False)
        result_text = "\n\n🤖 Компьютер победил. Попробуй ещё!"
        ttt_games.pop(user_id, None)
        markup = back_to_games()
    elif winner == "draw":
        save_result(callback.from_user, 2, False)
        result_text = "\n\n🤝 Ничья! +2 очка за игру."
        ttt_games.pop(user_id, None)
        markup = back_to_games()
    else:
        result_text = "\n\nТвой ход: ❌"
        markup = ttt_keyboard(board, user_id)

    await safe_edit(
        callback.message,
        "❌ <b>КРЕСТИКИ-НОЛИКИ</b>\n\n"
        + render_board(board)
        + result_text,
        markup
    )
    await callback.answer()


# -------- Кубик Telegram --------

@dp.callback_query(F.data == "game_dice")
async def game_dice(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer_dice(emoji="🎲")
    database.add_played_game(callback.from_user.id, user_name(callback.from_user))
    await callback.message.answer(
        "🎲 Кубик брошен! За эту игру очки не начисляются.",
        reply_markup=back_to_games()
    )

# -------- ИИ-чат и картинки --------

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
SD_URL = "http://127.0.0.1:7860/sdapi/v1/txt2img"
SYSTEM_PROMPT = "Всегда отвечай на русском языке."

# Простой фильтр по началу слова. Он не ловит всё, это только первый барьер.
BLOCKED = re.compile(
    r"\b(nsfw|nude|naked|porn|sex|hentai|erotic|loli|gore|"
    r"голы|голая|обнаж|порн|секс|эрот)", re.IGNORECASE)

chat_history = {}   # user_id -> последние сообщения
last_request = {}   # (user_id, вид) -> время
busy = set()        # (user_id, вид): запрос ещё выполняется
ollama_queue = asyncio.Semaphore(1)
sd_queue = asyncio.Semaphore(1)


async def post(url, data):
    timeout = aiohttp.ClientTimeout(total=300)
    async with aiohttp.ClientSession(timeout=timeout) as session:
        async with session.post(url, json=data) as response:
            response.raise_for_status()
            return await response.json()


async def may_use_ai(m: Message, kind: str, cooldown: int) -> bool:
    uid = m.from_user.id
    if config.AI_ALLOWED_IDS and uid not in config.AI_ALLOWED_IDS:
        await m.answer("Эта функция вам недоступна.")
        return False
    if (uid, kind) in busy:
        await m.answer("Подождите, предыдущий запрос ещё выполняется.")
        return False
    wait = cooldown - (time.monotonic() - last_request.get((uid, kind), -cooldown))
    if wait > 0:
        await m.answer(f"Слишком часто. Подождите {math.ceil(wait)} сек.")
        return False
    last_request[(uid, kind)] = time.monotonic()
    return True


@dp.message(Command("img"))
async def ai_image(m: Message, command: CommandObject):
    if not command.args:
        return await m.answer("Пример: /img red cat")
    if len(command.args) > 500 or BLOCKED.search(command.args):
        return await m.answer("Такой запрос не принимается. Измените описание.")
    if not await may_use_ai(m, "img", config.AI_IMAGE_COOLDOWN):
        return
    key = (m.from_user.id, "img")
    busy.add(key)
    try:
        await m.answer("Рисую...")
        async with sd_queue:
            r = await post(SD_URL, {
                "prompt": command.args,
                "negative_prompt": "nsfw, nude, naked, gore",
                "steps": 25, "width": 1024, "height": 1024})
        img = base64.b64decode(r["images"][0])
        await m.answer_photo(BufferedInputFile(img, "image.png"))
    except Exception:
        logging.exception("Ошибка генерации картинки")
        await m.answer("Не получилось нарисовать. Попробуйте позже.")
    finally:
        busy.discard(key)


@dp.message(Command("reset"))
async def ai_reset(m: Message):
    chat_history.pop(m.from_user.id, None)
    await m.answer("История диалога очищена.")


# Только личные сообщения, чтобы бот не отвечал на всё подряд в группах.
@dp.message(F.chat.type == "private", F.text & ~F.text.startswith("/"))
async def ai_chat(m: Message):
    if not await may_use_ai(m, "chat", config.AI_CHAT_COOLDOWN):
        return
    uid = m.from_user.id
    key = (uid, "chat")
    busy.add(key)
    history = chat_history.get(uid, []) + [{"role": "user", "content": m.text}]
    try:
        async with ollama_queue:
            r = await post(OLLAMA_URL, {
                "model": "qwen3:8b", "stream": False, "think": False,
                "keep_alive": "5m",
                "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + history})
        answer = r["message"]["content"].strip()
        if not answer:
            raise ValueError("пустой ответ модели")
        chat_history[uid] = (history + [{"role": "assistant", "content": answer}])[-10:]
        for i in range(0, len(answer), 4000):
            await m.answer(answer[i:i + 4000], parse_mode=None)
    except Exception:
        logging.exception("Ошибка ИИ-чата")
        await m.answer("ИИ сейчас недоступен. Попробуйте позже.")
    finally:
        busy.discard(key)


@dp.callback_query(F.data == "menu_ai")
async def menu_ai(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "👋 Привет! Я ИИ-помощник STRIX. Напишите мне что угодно.\n"
        "Очистить историю диалога: /reset")


@dp.callback_query(F.data == "menu_img")
async def menu_img(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "🎨 Напишите /img и описание на английском. Примеры:\n\n"
        "<code>/img red cat in space</code>\n"
        "<code>/img mountain lake at sunset</code>\n"
        "<code>/img cyberpunk city, neon</code>",
        reply_markup=main_menu()
    )


# -------- DOOM 3D --------

d3_games = {}
D3_MAP = ["########", "#......#", "#..##..#", "#......#",
          "#.#....#", "#....#.#", "#......#", "########"]

def d3_wall(g, angle):
    d = 0.02
    while D3_MAP[int(g["y"] + math.sin(angle) * d)][int(g["x"] + math.cos(angle) * d)] != "#":
        d += 0.02
    return d

def d3_look(g):
    dx, dy = g["demon"][0] - g["x"], g["demon"][1] - g["y"]
    t = math.atan2(dy, dx) - g["a"]
    return math.atan2(math.sin(t), math.cos(t)), math.hypot(dx, dy)

def d3_view(g, note):
    img = Image.new("RGB", (640, 400), (40, 40, 70))
    p = ImageDraw.Draw(img)
    p.rectangle([0, 200, 640, 400], fill=(80, 55, 30))

    walls = []
    for i in range(320):
        ray = g["a"] - 0.5 + i / 320
        d = d3_wall(g, ray)
        walls.append(d)
        h = min(400, 320 / (d * math.cos(ray - g["a"])))
        k = max(0.25, 1 - d / 9)
        p.rectangle([i * 2, 200 - h / 2, i * 2 + 1, 200 + h / 2],
                    fill=(int(200 * k), int(60 * k), int(40 * k)))

    angle, dist = d3_look(g)
    if abs(angle) < 0.5 and dist < walls[int((angle + 0.5) * 319)]:
        x = (angle + 0.5) * 640
        s = min(300, 260 / max(dist, 0.1))
        p.ellipse([x - s*.4, 200 - s*.4, x + s*.4, 200 + s*.5], fill=(60, 190, 70))
        for side in (-.18, .18):
            p.ellipse([x + s*side - s*.08, 200 - s*.1,
                       x + s*side + s*.08, 200 + s*.04], fill=(255, 230, 0))
        p.rectangle([x - s*.22, 200 + s*.18, x + s*.22, 200 + s*.3], fill=(90, 0, 0))

    p.line([(310, 200), (330, 200)], fill="white", width=2)
    p.line([(320, 190), (320, 210)], fill="white", width=2)
    p.polygon([(290, 400), (305, 320), (335, 320), (350, 400)], fill=(110, 110, 120))

    buf = BytesIO()
    img.save(buf, "PNG")

    kb = InlineKeyboardBuilder()
    for text, act in [("⬆️", "fwd"), ("↩️", "left"), ("🔫", "fire"),
                      ("↪️", "right"), ("⬇️", "back")]:
        kb.button(text=text, callback_data=f"d3_{act}")
    kb.button(text="🔙 К играм", callback_data="menu_games")
    kb.adjust(1, 3, 1, 1)
    caption = f"💀 Убито: {g['score']}  Ход: {g['turn']}\n{note}"
    return BufferedInputFile(buf.getvalue(), "doom.png"), caption, kb.as_markup()

@dp.callback_query(F.data.startswith("d3_"))
async def d3_play(callback: CallbackQuery):
    act = callback.data.split("_")[1]
    uid = callback.from_user.id
    note = "Найдите демона!"

    if act == "new" or uid not in d3_games:
        d3_games[uid] = {"x": 1.5, "y": 1.5, "a": 0.5, "score": 0,
                         "turn": 0, "demon": (6.5, 6.5)}
    g = d3_games[uid]
    g["turn"] += 1

    if act == "left":
        g["a"] -= 0.4
    elif act == "right":
        g["a"] += 0.4
    elif act in ("fwd", "back"):
        step = 0.6 if act == "fwd" else -0.6
        nx = g["x"] + math.cos(g["a"]) * step
        ny = g["y"] + math.sin(g["a"]) * step
        if D3_MAP[int(ny)][int(nx)] != "#":
            g["x"], g["y"] = nx, ny
        else:
            note = "🧱 Стена!"
    elif act == "fire":
        angle, dist = d3_look(g)
        if abs(angle) < 0.2 and dist < d3_wall(g, g["a"]):
            g["score"] += 1
            database.add_doom_kill(uid, user_name(callback.from_user))
            here = (int(g["x"]), int(g["y"]))
            g["demon"] = random.choice([
                (c + 0.5, r + 0.5) for r in range(8) for c in range(8)
                if D3_MAP[r][c] == "." and (c, r) != here])
            note = "💥 Демон убит!"
        else:
            note = "💨 Мимо!"

    photo, caption, markup = d3_view(g, note)
    if callback.message.photo:
        await callback.message.edit_media(
            InputMediaPhoto(media=photo, caption=caption), reply_markup=markup)
    else:
        await callback.message.answer_photo(photo, caption=caption, reply_markup=markup)
    await callback.answer()

# -------- Запуск --------

async def main():

    logging.basicConfig(level=logging.INFO)
    database.init_db()
    print("🦉 STRIX BOT запущен!")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
