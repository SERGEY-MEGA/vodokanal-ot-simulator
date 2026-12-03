"""Локальная проверка учебных журналов и восстановления контрольного файла."""
import json
import shutil
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

if __package__:
    from .monitor import correlate, read_events
else:
    from monitor import correlate, read_events

ROOT = Path(__file__).parent
RESERVE_IDS = ("N06", "N08", "N07")
OUTAGE_IDS = ("E06", "E07", "E08", "E10", "E11")


def observe(events):
    """Снимки диспетчерской после каждого события одной учебной площадки."""
    links = {"primary": True, "backup": True}
    telemetry, via = "fresh", "primary"
    states = [{"links": dict(links), "telemetry": telemetry, "via": via}]
    for event in events:
        kind = event["kind"]
        if kind in {"up", "down"}:
            channel = event["channel"]
            links[channel] = kind == "up"
            if kind == "down" and via == channel:
                via = None
                if telemetry == "fresh":
                    telemetry = "waiting"
        elif kind == "telemetry_stale":
            telemetry, via = "stale", None
        elif kind == "telemetry_fresh":
            channel = event.get("via")
            if channel is None and any(links.values()):
                # Ранние журналы сообщали о свежести без указания пути.
                telemetry, via = "fresh", None
            elif channel is not None and links[channel]:
                telemetry, via = "fresh", channel
        if not any(links.values()) and telemetry == "fresh":
            telemetry, via = "waiting", None
        states.append({"links": dict(links), "telemetry": telemetry, "via": via})
    return states


def restore_verified(backup, target, expected):
    """Проверить эталонный хеш и восстановить файл в отдельном каталоге."""
    payload = backup.read_bytes()
    if sha256(payload).hexdigest() != expected:
        return False
    with TemporaryDirectory(dir=target.parent) as directory:
        staged = Path(directory) / "verified.json"
        staged.write_bytes(payload)
        staged.replace(target)
    return True


def run_checks():
    normal = [e for e in read_events(ROOT / "normal.jsonl") if e["id"] in RESERVE_IDS]
    outage = [e for e in read_events(ROOT / "exercise.jsonl") if e["id"] in OUTAGE_IDS]
    reserve = {e["id"]: state for e, state in zip(normal, observe(normal)[1:])}
    loss = {e["id"]: state for e, state in zip(outage, observe(outage)[1:])}
    reserve_ok = (
        reserve.get("N06", {}).get("telemetry") == "waiting"
        and reserve.get("N08", {}).get("telemetry") == "fresh"
        and reserve["N08"]["via"] == "backup"
        and not reserve["N08"]["links"]["primary"]
        and not correlate(normal)
    )
    alerts = correlate(outage)
    outage_ok = (
        loss.get("E08", {}).get("telemetry") == "stale"
        and not any(loss["E08"]["links"].values())
        and [(item["rule"], item["evidence"]) for item in alerts]
        == [("UC-03", ["E06", "E07", "E08"])]
    )
    events = {event["id"]: event for event in outage}
    gap = (
        int((events["E11"]["time"] - events["E10"]["time"]).total_seconds())
        if {"E10", "E11"} <= events.keys() else None
    )
    renewed = loss.get("E11", {})
    renewal_ok = (
        loss.get("E10", {}).get("telemetry") == "stale"
        and renewed.get("telemetry") == "fresh"
        and renewed.get("via") == "backup"
        and gap == 30
    )
    with TemporaryDirectory() as directory:
        root = Path(directory)
        reference = root / "reference.json"
        backup = root / "backup.json"
        target = root / "recovered.json"
        reference.write_bytes(b'{"site":"NS-01","version":1}\n')
        expected = sha256(reference.read_bytes()).hexdigest()
        shutil.copyfile(reference, backup)
        restore_ok = restore_verified(backup, target, expected) and target.read_bytes() == reference.read_bytes()
        backup.write_bytes(b'{"site":"NS-01","version":2}\n')
        rejection_ok = not restore_verified(backup, target, expected) and target.read_bytes() == reference.read_bytes()

    return [
        {"id": "FT-1", "title": "Отказ основного канала", "passed": reserve_ok,
         "evidence": "N06: ожидание данных. N08: свежая телеметрия по резерву. UC-03 не возник."},
        {"id": "FT-2", "title": "Отказ обоих каналов", "passed": outage_ok,
         "evidence": "На E08 телеметрия устарела. UC-03 связан с событиями E06, E07 и E08."},
        {"id": "FT-3", "title": "Возврат связи и данных", "passed": renewal_ok,
         "evidence": f"Канал вернулся на E10, данные поступили на E11. Интервал: {gap} с."},
        {"id": "FT-4", "title": "Восстановление контрольного файла", "passed": restore_ok and rejection_ok,
         "evidence": "Восстановлена версия с эталонным SHA-256. Изменённая копия отклонена."},
    ]


if __name__ == "__main__":
    results = run_checks()
    print(json.dumps(results, ensure_ascii=False, indent=2))
    raise SystemExit(0 if all(case["passed"] for case in results) else 1)
