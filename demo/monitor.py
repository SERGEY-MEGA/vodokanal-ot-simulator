"""Учебный коррелятор событий из локального JSONL-файла."""
import argparse
import json
import sys
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

RULES = {
    "UC-01": ("Высокая", "Успешный вход после серии отказов"),
    "UC-02": ("Высокая", "Изменение без активного согласованного окна"),
    "UC-03": ("Высокая", "Оба канала недоступны, телеметрия устарела"),
}
TYPES = {
    ("vpn", "auth_failed"): ("actor",),
    ("vpn", "auth_succeeded"): ("actor",),
    ("change_registry", "window_open"): ("change", "actor"),
    ("change_registry", "window_closed"): ("change",),
    ("scada", "config_changed"): ("change", "actor"),
    ("link", "down"): ("channel",),
    ("link", "up"): ("channel",),
    ("scada", "telemetry_stale"): (),
    ("scada", "telemetry_fresh"): (),
}
LOGIN_WINDOW = timedelta(minutes=5)
LINK_WINDOW = timedelta(minutes=2)


def nonempty_string(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def read_events(path):
    events = {}
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                event = json.loads(line)
                if not isinstance(event, dict):
                    raise ValueError("ожидается объект JSON")
                for key in ("id", "timestamp", "site", "source", "kind"):
                    if not nonempty_string(event.get(key)):
                        raise ValueError(f"обязательное текстовое поле {key}")
                fields = TYPES.get((event["source"], event["kind"]))
                if fields is None:
                    raise ValueError("неизвестное сочетание источника и типа события")
                for key in fields:
                    if not nonempty_string(event.get(key)):
                        raise ValueError(f"обязательное текстовое поле {key}")
                if event["source"] == "link" and event["channel"] not in {"primary", "backup"}:
                    raise ValueError("канал должен быть primary или backup")
                if "via" in event and (event["kind"] != "telemetry_fresh" or event["via"] not in ("primary", "backup")):
                    raise ValueError("via указывает канал только для свежей телеметрии")
                when = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
                if when.tzinfo is None:
                    raise ValueError("время должно содержать часовой пояс")
                event["time"] = when.astimezone(timezone.utc)
                previous = events.get(event["id"])
                if previous is not None and previous != event:
                    raise ValueError(f"идентификатор {event['id']} повторён с другим содержимым")
                events[event["id"]] = event
            except (ValueError, OverflowError) as exc:
                raise ValueError(f"строка {line_number}: {exc}") from exc
    return sorted(events.values(), key=lambda event: event["time"])


def correlate(events):
    failures = defaultdict(deque)
    approvals = {}
    link_down = defaultdict(dict)
    stale = {}
    outage_alerted = set()
    alerts = []

    def report(rule, event, evidence):
        severity, title = RULES[rule]
        alerts.append({
            "rule": rule, "severity": severity, "title": title, "site": event["site"],
            "time": event["time"].isoformat(), "evidence": [item["id"] for item in evidence],
        })

    for event in events:
        site = event["site"]
        kind = event["kind"]
        now = event["time"]

        if kind in {"auth_failed", "auth_succeeded"}:
            attempts = failures[site, event["actor"]]
            while attempts and now - attempts[0]["time"] > LOGIN_WINDOW:
                attempts.popleft()
            if kind == "auth_failed":
                attempts.append(event)
            else:
                if len(attempts) >= 3:
                    report("UC-01", event, [*attempts, event])
                attempts.clear()

        if kind == "window_open":
            approvals[site, event["change"]] = event
        elif kind == "window_closed":
            approvals.pop((site, event["change"]), None)
        elif kind == "config_changed":
            approval = approvals.get((site, event["change"]))
            if approval is None or approval["actor"] != event["actor"]:
                evidence = [event] if approval is None else [approval, event]
                report("UC-02", event, evidence)

        if kind == "down":
            link_down[site][event["channel"]] = event
        elif kind == "up":
            link_down[site].pop(event["channel"], None)
            outage_alerted.discard(site)
        elif kind == "telemetry_stale":
            stale[site] = event
        elif kind == "telemetry_fresh":
            stale.pop(site, None)
            outage_alerted.discard(site)
        else:
            continue

        if site not in outage_alerted and len(link_down[site]) == 2 and site in stale:
            evidence = [link_down[site]["primary"], link_down[site]["backup"], stale[site]]
            earliest = min(item["time"] for item in evidence)
            if now - earliest <= LINK_WINDOW:
                report("UC-03", event, evidence)
                outage_alerted.add(site)
    return alerts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("events", type=Path, help="файл событий в формате JSON Lines")
    parser.add_argument("--json", action="store_true", help="показать результаты в JSON")
    args = parser.parse_args()
    try:
        alerts = correlate(read_events(args.events))
    except (OSError, ValueError) as exc:
        print(f"Не удалось обработать журнал: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(alerts, ensure_ascii=False, indent=2))
    else:
        for entry in alerts:
            evidence = ", ".join(entry["evidence"])
            print(f"{entry['time']}  {entry['rule']}  {entry['site']}  {entry['title']}")
            print(f"  Критичность: {entry['severity']}. События: {evidence}")
        print(f"Всего сигналов: {len(alerts)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
