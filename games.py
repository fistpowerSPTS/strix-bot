# Вспомогательные функции для игр
import random

RPS_CHOICES = {
    "rock": "🪨 Камень",
    "paper": "📄 Бумага",
    "scissors": "✂️ Ножницы",
}


def play_rps(player_choice: str):
    computer_choice = random.choice(list(RPS_CHOICES.keys()))

    if player_choice == computer_choice:
        result = "draw"
    elif (player_choice, computer_choice) in [
        ("rock", "scissors"),
        ("scissors", "paper"),
        ("paper", "rock"),
    ]:
        result = "win"
    else:
        result = "lose"

    return computer_choice, result


def new_guess_number():
    return random.randint(1, 5)


def tic_tac_toe_winner(board):
    # board — список из 9 клеток: ❌, ⭕ или пустая строка
    lines = [
        (0, 1, 2), (3, 4, 5), (6, 7, 8),
        (0, 3, 6), (1, 4, 7), (2, 5, 8),
        (0, 4, 8), (2, 4, 6),
    ]

    for a, b, c in lines:
        if board[a] and board[a] == board[b] == board[c]:
            return board[a]

    if all(board):
        return "draw"

    return None


def computer_tic_tac_toe_move(board):
    # Сначала компьютер пытается выиграть, затем блокирует игрока.
    for mark in ("⭕", "❌"):
        for i in range(9):
            if board[i] == "":
                test_board = board.copy()
                test_board[i] = mark
                if tic_tac_toe_winner(test_board) == mark:
                    return i

    empty = [i for i, cell in enumerate(board) if cell == ""]
    return random.choice(empty) if empty else None
