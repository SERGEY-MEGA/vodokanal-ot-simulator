"""Карточка учебного разбора из событий, которые уже были показаны."""
from datetime import datetime


def format_time(timestamp):
    return datetime.fromisoformat(timestamp).strftime("%d.%m.%Y %H:%M:%S (%z)")


def elapsed(start, end):
    seconds = int((datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())
    minutes, seconds = divmod(seconds, 60)
    return f"{minutes} мин {seconds:02d} с"


def build_outage_report(scenario, step):
    if scenario["id"] != "outage" or not 1 <= step <= len(scenario["events"]):
        raise ValueError("Неверный шаг сценария")
    shown = scenario["events"][:step]
    by_id = {event["id"]: event for event in shown}
    alert = next(
        (item for item in scenario["alerts"]
         if item["rule"] == "UC-03" and all(key in by_id for key in item["evidence"])),
        None,
    )
    if alert is None:
        raise ValueError("На этом шаге сигнал ещё не сформирован")

    lines = [
        "ВОДОКАНАЛ НА СВЯЗИ",
        "Учебная карточка разбора · UC-03 · площадка НС-01",
        "Данные синтетические. Карточка предназначена для разбора учения.",
        "",
        f"Снимок на шаге {step} из {len(scenario['events'])}",
        f"Сигнал: {alert['title']}",
        "",
        "Основание сигнала",
    ]
    for key in alert["evidence"]:
        event = by_id[key]
        lines.append(f"{format_time(event['timestamp'])} · {key} · {event['source']} · {event['label']}")
    lines.extend([
        "",
        "Выбранное учебное действие",
        "Связаться с площадкой по согласованному регламенту и уточнить фактическое состояние.",
        "Решение о штатном режиме принимает технолог после сверки.",
        "",
        "Состояние восстановления",
    ])
    reserve = next((event for event in shown if event["channel"] == "backup" and event["kind"] == "up"), None)
    fresh = next((event for event in shown if event["kind"] == "telemetry_fresh"), None)
    lines.append(
        f"{format_time(reserve['timestamp'])} · {reserve['id']} · резервный канал вернулся"
        if reserve else "Возврат резервного канала ещё не зарегистрирован."
    )
    if fresh:
        lines.append(f"{format_time(fresh['timestamp'])} · {fresh['id']} · поступили свежие показания")
        if reserve:
            lines.append(f"От возврата резервного канала до свежих показаний: {elapsed(reserve['timestamp'], fresh['timestamp'])}.")
    else:
        lines.append("Свежие показания ещё не подтверждены.")
    return "\n".join(lines) + "\n"
