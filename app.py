from flask import Flask, render_template, request, send_file
from datetime import datetime
import os
from io import BytesIO

import requests
import pandas as pd
from dotenv import load_dotenv

# Подгружаем переменные окружения из .env
load_dotenv()

API_KEY  = os.getenv("TRELLO_API_KEY")
TOKEN    = os.getenv("TRELLO_TOKEN")
BOARD_ID = os.getenv("TRELLO_BOARD_ID")

app = Flask(__name__)


# -------- Trello helpers --------
def _trello_get(url_path, **params):
    """Вспомогательный GET к Trello API с ключом/токеном."""
    base = f"https://api.trello.com/1/{url_path.lstrip('/')}"
    qp = {'key': API_KEY, 'token': TOKEN}
    qp.update(params)
    r = requests.get(base, params=qp)
    r.raise_for_status()
    return r.json()


def get_members():
    """Список участников доски: [{id, name, username}, ...]."""
    raw = _trello_get(f"boards/{BOARD_ID}/members")
    members = []
    for m in raw:
        members.append({
            "id": m["id"],
            "name": m.get("fullName") or m.get("username") or "Без имени",
            "username": m.get("username", "")
        })
    return members


def get_lists_map():
    """Карта id списка -> имя списка."""
    raw = _trello_get(f"boards/{BOARD_ID}/lists")
    return {lst["id"]: lst["name"] for lst in raw}


def fetch_cards():
    """Все карточки доски."""
    return _trello_get(f"boards/{BOARD_ID}/cards")


# -------- Логика отчёта --------
def build_tasks(start_date, end_date, selected_member_ids):
    """
    Возвращает структуру:
    {
      'Имя участника': {
          'Название списка Trello': [card name, ...],
          ...
      }, ...
    }
    """
    members = get_members()
    member_id_to_name = {m["id"]: m["name"] for m in members}

    if not selected_member_ids:
        selected_member_ids = list(member_id_to_name.keys())

    lists_map = get_lists_map()
    cards = fetch_cards()

    # Соберем все уникальные названия списков
    all_statuses = list(set(lists_map.values()))

    # Заготовка для задач
    tasks = {
        member_id_to_name[mid]: {status: [] for status in all_statuses}
        for mid in selected_member_ids if mid in member_id_to_name
    }

    for card in cards:
        date_str = card.get("dateLastActivity")
        if not date_str:
            continue
        try:
            card_date = datetime.fromisoformat(date_str.replace("Z", "+00:00")).date()
        except ValueError:
            continue

        if not (start_date <= card_date <= end_date):
            continue

        list_name = lists_map.get(card["idList"], "Unknown")

        card_member_ids = card.get("idMembers", [])
        matched = [mid for mid in card_member_ids if mid in selected_member_ids]
        if not matched:
            continue

        for mid in matched:
            full_name = member_id_to_name.get(mid, "❓ Неизвестный")
            if full_name not in tasks:
                tasks[full_name] = {status: [] for status in all_statuses}
            tasks[full_name][list_name].append(card["name"])

    return tasks


def build_excel(tasks):
    """tasks -> BytesIO Excel-файл."""
    rows = []
    for user, statuses in tasks.items():
        for status, cards in statuses.items():
            if cards:
                for card_name in cards:
                    rows.append({"Участник": user, "Список": status, "Задача": card_name})
            else:
                rows.append({"Участник": user, "Список": status, "Задача": "(пусто)"})

    df = pd.DataFrame(rows, columns=["Участник", "Список", "Задача"])

    output = BytesIO()
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        df.to_excel(writer, index=False, sheet_name="Отчет")
        ws = writer.sheets["Отчет"]
        for idx, col in enumerate(df.columns):
            width = max(df[col].astype(str).map(len).max(), len(col)) + 2
            ws.set_column(idx, idx, width)
    output.seek(0)
    return output


# -------- Маршруты --------
@app.route("/", methods=["GET", "POST"])
def index():
    members = get_members()  # для формы

    if request.method == "POST":
        start_str = request.form.get("start_date")
        end_str = request.form.get("end_date")
        selected_member_ids = request.form.getlist("members")

        start_date = datetime.strptime(start_str, "%Y-%m-%d").date()
        end_date = datetime.strptime(end_str, "%Y-%m-%d").date()

        tasks = build_tasks(start_date, end_date, selected_member_ids)

        if request.form.get("download") == "1":
            excel_io = build_excel(tasks)
            return send_file(
                excel_io,
                as_attachment=True,
                download_name="trello_report.xlsx",
                mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )

        return render_template("report.html", tasks=tasks)

    return render_template("form.html", members=members)


if __name__ == "__main__":
    missing = [k for k, v in [("TRELLO_API_KEY", API_KEY),
                              ("TRELLO_TOKEN", TOKEN),
                              ("TRELLO_BOARD_ID", BOARD_ID)] if not v]
    if missing:
        print("⚠ ВНИМАНИЕ! В .env не заданы переменные:", ", ".join(missing))
        print("Приложение может не работать до их заполнения.")
    app.run(debug=True)
