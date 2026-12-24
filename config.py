# Настройки STRIX BOT
import os

# Токен берётся из переменной окружения BOT_TOKEN. Не пишите его в код.
TOKEN = os.environ.get("BOT_TOKEN", "9296853388:AAE4oKcBjfP7l90jkyJLLbjjzSYL2J69Tas")

BOT_NAME = "STRIX Bot"

# Кому доступны ИИ-чат и генерация картинок.
# Пустое множество = всем. Пример: {123456789, 987654321}
AI_ALLOWED_IDS = set()

AI_CHAT_COOLDOWN = 5     # секунд между вопросами одного пользователя
AI_IMAGE_COOLDOWN = 60   # секунд между картинками одного пользователя

# Сколько побед с очками в день в «Угадай число» и «КНБ» (в каждой игре)
DAILY_PAID_WINS = 20
