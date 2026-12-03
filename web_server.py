"""Локальный веб-стенд для защиты проекта «Безопасный Водоканал — КИИ РФ (Тема 5)»."""
import argparse
import json
import re
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from demo.monitor import correlate, read_events
from demo.outage_report import build_outage_report
from demo.resilience import OUTAGE_IDS, RESERVE_IDS, observe, run_checks

ROOT = Path(__file__).resolve().parent
FILM_MP4 = ROOT / "Безопасный Водоканал — КИИ РФ (Кинообзор).mp4"
TRAILER_MP4 = ROOT / "Безопасный Водоканал — Голливудский тизер (10 сек).mp4"
FILM_SRT = ROOT / "Безопасный Водоканал — КИИ РФ (Кинообзор).srt"
FILM_VTT = ROOT / "cinema" / "build" / "subtitles.vtt"
FILM_TIMELINE = ROOT / "cinema" / "build" / "timeline.json"

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/waterworks.jpg": ("waterworks.jpg", "image/jpeg"),
}
LABELS = {
    "auth_failed": "Вход отклонён",
    "auth_succeeded": "Вход выполнен",
    "window_open": "Окно работ открыто",
    "window_closed": "Окно работ закрыто",
    "config_changed": "Зарегистрировано изменение",
    "telemetry_stale": "Показания устарели",
    "telemetry_fresh": "Поступили свежие показания",
}
SOURCE_NAMES = {
    "vpn": "Шлюз входа",
    "scada": "Диспетчерская",
    "link": "Журнал связи",
    "change_registry": "Реестр работ",
}
SCENARIOS = {
    "normal": ("normal.jsonl", ("N01", "N02", "N03", "N04", "N05"), "Штатная смена"),
    "reserve": ("normal.jsonl", RESERVE_IDS, "Отказ основного канала"),
    "outage": ("exercise.jsonl", OUTAGE_IDS, "Диспетчер теряет связь"),
    "access": ("exercise.jsonl", ("E01", "E02", "E03", "E04", "E05"), "Подозрительная сессия"),
}

ARCHITECTURE_DATA = {
    "meta": {
        "title": "Безопасный Водоканал — КИИ РФ",
        "topic": "Тема 5 · Городское водопроводно-канализационное хозяйство",
        "laws": ["187-ФЗ", "ПП РФ № 127", "Приказ ФСТЭК № 239", "Приказ ФСБ № 547", "NIST SP 800-82 Rev. 3"],
    },
    "chapters": [
        {"id": 1, "title": "Пролог · Артерия города и статус КИИ", "time": 0},
        {"id": 2, "title": "Архитектура · Разделение миров IT и OT", "time": 42},
        {"id": 3, "title": "Оборона · Три рубежа по ФСТЭК № 239", "time": 80},
        {"id": 4, "title": "Инцидент · 10:15 МСК на станции НС-01", "time": 131},
        {"id": 5, "title": "Реагирование · Люди, регламент и ГосСОПКА", "time": 168},
        {"id": 6, "title": "Устойчивость · Правило 3–2–1 и возврат в строй", "time": 195},
    ],
    "sections": [
        {
            "num": 1,
            "role": "Участник № 1 · Аналитик КИИ",
            "title": "Паспорт объекта и категорирование",
            "summary": "Определение периметра (ЦДП, SCADA, ПЛК/RTU, станции 1–3 подъёма, дозаторы реагентов), исключение офисного контура, активы A1–A7 и оценка значимости по ПП РФ № 127 (социальная и экологическая безопасность).",
            "facts": ["Платформа: отечественное ПО на Linux", "7 ключевых групп активов (A1–A7)", "5 групп критериев значимости ПП РФ № 127"],
        },
        {
            "num": 2,
            "role": "Участник № 2 · Сетевой архитектор",
            "title": "Архитектурные схемы и зоны доверия",
            "summary": "Разделение IT и OT через промышленную DMZ (IDMZ), технологическая DMZ для удалённых станций, матрица потоков F1–F7 с полным запретом F7 (IT → ПЛК) и дублирование каналов (оптика + защищённый LTE).",
            "facts": ["5 доверенных зон: IT, IDMZ, OT-L3, Тех. DMZ, OT-L2/L1", "Поток F7 (IT → контроллеры) — ЗАПРЕЩЁН", "Проектный резерв связи, ЦДП и коллектора. Общие зависимости подлежат проверке"],
        },
        {
            "num": 3,
            "role": "Участник № 3 · Аналитик угроз",
            "title": "Модель нарушителя и угроз ИБ",
            "summary": "Внешние и внутренние нарушители, 15 записей БДУ ФСТЭК для оценки применимости и 5 сценариев компьютерных атак T1–T5 с привязкой к тактикам MITRE ATT&CK for ICS.",
            "facts": ["15 записей БДУ ФСТЭК (УТП + УБИ)", "5 сценариев атак T1–T5 по MITRE ATT&CK for ICS", "Ключевой риск: перехват дозирования реагентов (хлор/озон)"],
        },
        {
            "num": 4,
            "role": "Участник № 4 · Архитектор DevSecOps",
            "title": "Меры защиты и безопасный ЖЦ ПО",
            "summary": "Трассировочная матрица покрытия угроз мерами приказа ФСТЭК № 239 (ИАФ, УПД, ОДС, АВЗ, СЗИ, ЦИС, УСК, РИС), внедрение NGFW, PAM, IDS/IPS и конвейера CI/CD (SAST, DAST, SCA, проверка подписи).",
            "facts": ["PAM + MFA + запись сессии для подрядчиков", "Обязательная проверка криптоподписи обновлений ПО", "Блокировка сборки при провале SAST/DAST/SCA"],
        },
        {
            "num": 5,
            "role": "Участник № 5 · Архитектор SOC",
            "title": "Мониторинг, реагирование и DR 3–2–1",
            "summary": "Сбор событий в SIEM (TLS Syslog 6514, IPFIX), 3 правила корреляции UC-01..UC-03, регламент реагирования, карточка НКЦКИ (приказ ФСБ № 547), стратегия копирования 3–2–1 и метрики RPO/RTO.",
            "facts": ["UC-01, UC-02 и UC-03 на учебных журналах", "ФСБ № 547: 3 ч (значимый) / 24 ч (иной объект КИИ)", "3–2–1: RPO ≤ 15 мин (архив), RTO ≤ 60 мин (HMI)"],
        },
    ],
    "attacks": [
        {
            "id": "T1",
            "title": "Подозрительная сессия подрядчика",
            "bdu": "УТП:10 · УБИ.212 · УБИ.213",
            "mitre": "Initial Access (External Remote Services)",
            "targetZone": "idmz",
            "measure": "PAM-шлюз, многофакторная проверка (MFA), именной доступ по заявке, запись сессии",
            "siem": "UC-01 · 3+ отказа и вход за 5 мин (E01–E04)",
            "outcome": "Ожидаемое действие: сверить заявку и владельца сессии, согласовать ограничение доступа.",
        },
        {
            "id": "T2",
            "title": "Несанкционированное изменение ПЛК",
            "bdu": "УТП:05 · УБИ.204 · УБИ.212",
            "mitre": "Impair Process Control",
            "targetZone": "ot",
            "measure": "Выделенный сегмент управления OT-L3, версионирование, аппаратные блокировки дозаторов",
            "siem": "UC-02 · Изменение конфигурации вне окна работ (E05)",
            "outcome": "На пилоте проверить ограничение инженерных прав и независимость местных блокировок.",
        },
        {
            "id": "T3",
            "title": "Потеря каналов связи станции НС-01",
            "bdu": "УБИ.140 · Отказ в обслуживании",
            "mitre": "Inhibit Response Function",
            "targetZone": "links",
            "measure": "Два независимых канала (оптика + LTE), местная автоматика ПЛК, контроль свежести",
            "siem": "UC-03 · Оба канала вниз + устаревание за 2 мин (E06–E08)",
            "outcome": "Диспетчер сверяет состояние с площадкой. Работу местной автоматики проверяют на пилоте.",
        },
        {
            "id": "T4",
            "title": "Компрометация цепочки поставки ПО",
            "bdu": "УТП:02 · УБИ.210 · УБИ.217",
            "mitre": "Initial Access (Supply Chain Compromise)",
            "targetZone": "idmz",
            "measure": "Шлюз поставки F6, проверка криптоподписи, SAST/DAST/SCA, испытания на стенде",
            "siem": "Аудит целостности и запрет выпуска при ошибке подписи",
            "outcome": "Ожидаемое поведение шлюза: отклонить пакет, не прошедший проверку.",
        },
        {
            "id": "T5",
            "title": "Шифровальщик из офисной сети IT",
            "bdu": "УБИ.170 · Неправомерное шифрование",
            "mitre": "Lateral Movement / Impact",
            "targetZone": "it",
            "measure": "Запрет прямого потока F7 (IT → OT), раздельные учётные записи, копии 3–2–1 вне домена",
            "siem": "Блокировка на МЭ 1/МЭ 2 и алерт массового отказа доступа в IT",
            "outcome": "На пилоте проверить запрет F7 и изоляцию копий от офисных учётных записей.",
        },
    ],
    "flows": [
        {"id": "F1", "src": "IT / Подрядчик", "dst": "Шлюз сессий IDMZ", "proto": "HTTPS / TCP 443", "ctrl": "MFA, заявка, запись PAM"},
        {"id": "F2", "src": "Шлюз сессий IDMZ", "dst": "Инженерное АРМ OT-L3", "proto": "Защищённый RDP/SSH", "ctrl": "Временное разрешение"},
        {"id": "F3", "src": "SCADA ↔ Тех. DMZ", "dst": "Станция НС-01 (ПЛК/RTU)", "proto": "VPN + тех. протокол", "ctrl": "Белые списки, контроль свежести"},
        {"id": "F4", "src": "Все зоны → Коллекторы", "dst": "Ядро SIEM", "proto": "Syslog TLS 6514 / IPFIX", "ctrl": "Буферизация, только исходящий"},
        {"id": "F5", "src": "SCADA / Инж. АРМ", "dst": "Контур копирования 3–2–1", "proto": "Выделенный канал DR", "ctrl": "Отдельные учётные записи"},
        {"id": "F6", "src": "Поставщик ПО", "dst": "Шлюз поставки → Стенд", "proto": "Подписанный пакет", "ctrl": "Подпись и испытания. Для собственной сборки также проверки CI/CD"},
        {"id": "F7", "src": "Офисная сеть IT", "dst": "SCADA / Контроллеры напрямую", "proto": "ЛЮБОЙ", "ctrl": "ЗАПРЕЩЕНО (блокировка МЭ)"},
    ],
}


def describe(event):
    if event["source"] == "link":
        channel = "Основной канал" if event["channel"] == "primary" else "Резервный канал"
        return f"{channel} {'недоступен' if event['kind'] == 'down' else 'восстановлен'}"
    if event["kind"] == "telemetry_fresh" and event.get("via") == "backup":
        return "Свежие показания по резерву"
    return LABELS[event["kind"]]


def load_scenarios():
    journals = {
        file: read_events(ROOT / "demo" / file)
        for file in ("normal.jsonl", "exercise.jsonl")
    }
    scenarios = {}
    for key, (file, ids, title) in SCENARIOS.items():
        events = [event for event in journals[file] if event["id"] in ids]
        if len(events) != len(ids):
            raise ValueError(f"В сценарии {key} отсутствуют учебные события")
        scenarios[key] = {
            "id": key,
            "title": title,
            "events": [
                {
                    "id": event["id"],
                    "timestamp": event["timestamp"],
                    "source": SOURCE_NAMES[event["source"]],
                    "kind": event["kind"],
                    "label": describe(event),
                    "channel": event.get("channel"),
                }
                for event in events
            ],
            "alerts": correlate(events),
            "states": observe(events),
        }
    return scenarios


class Handler(BaseHTTPRequestHandler):
    server_version = "VodokanalDemo"

    def do_GET(self):
        if self.headers.get("Host") not in self.server.allowed_hosts:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        try:
            url = urlsplit(self.path)
        except ValueError:
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        path = url.path
        if path == "/api/outage/report":
            self.send_report(url.query)
            return
        if path == "/api/resilience":
            try:
                checks = run_checks()
            except (OSError, ValueError):
                self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
                return
            payload = json.dumps(checks, ensure_ascii=False).encode("utf-8")
            self.send_payload("application/json; charset=utf-8", payload)
            return
        if path == "/api/architecture":
            data = dict(ARCHITECTURE_DATA)
            if FILM_TIMELINE.exists():
                try:
                    tl = json.loads(FILM_TIMELINE.read_text(encoding="utf-8"))
                    data["chapters"] = [
                        {"id": s["id"], "title": s["chapter"], "time": round(s["start"], 2)}
                        for s in tl.get("scenes", [])
                    ]
                except (OSError, ValueError, KeyError):
                    pass
            payload = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_payload("application/json; charset=utf-8", payload)
            return
        if path == "/cinema.mp4":
            self.send_media_file(FILM_MP4, "video/mp4")
            return
        if path == "/trailer.mp4":
            self.send_media_file(TRAILER_MP4, "video/mp4")
            return
        if path == "/cinema.srt":
            if not FILM_SRT.exists():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_payload("text/plain; charset=utf-8", FILM_SRT.read_bytes())
            return
        if path == "/cinema.vtt":
            if not FILM_VTT.exists():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_payload("text/vtt; charset=utf-8", FILM_VTT.read_bytes())
            return
        if path in STATIC:
            filename, content_type = STATIC[path]
            try:
                payload = (ROOT / "web" / filename).read_bytes()
            except FileNotFoundError:
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            self.send_payload(content_type, payload)
            return

        prefix = "/api/scenarios/"
        if path.startswith(prefix):
            scenario = self.server.scenarios.get(path[len(prefix):])
            if scenario is not None:
                payload = json.dumps(scenario, ensure_ascii=False).encode("utf-8")
                self.send_payload("application/json; charset=utf-8", payload)
                return
        self.send_error(HTTPStatus.NOT_FOUND)

    def send_media_file(self, file_path: Path, content_type: str):
        if not file_path.exists():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        size = file_path.stat().st_size
        range_hdr = self.headers.get("Range")
        start, end = 0, size - 1
        status = HTTPStatus.OK
        if range_hdr:
            m = re.match(r"bytes=(\d+)-(\d*)", range_hdr)
            if not m:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            start = int(m.group(1))
            if m.group(2):
                end = min(int(m.group(2)), size - 1)
            if start >= size or start > end:
                self.send_error(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                return
            status = HTTPStatus.PARTIAL_CONTENT

        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "bytes")
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        try:
            self.end_headers()
            with file_path.open("rb") as f:
                f.seek(start)
                remaining = length
                while remaining > 0:
                    chunk = f.read(min(65536, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            return

    def send_report(self, query):
        try:
            fields = parse_qs(query, strict_parsing=True, max_num_fields=2)
            steps = fields["step"]
            if len(steps) != 1 or len(steps[0]) != 1 or fields["decision"] != ["verify"]:
                raise ValueError("Неверные параметры карточки")
            report = build_outage_report(self.server.scenarios["outage"], int(steps[0]))
        except (KeyError, ValueError):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return
        self.send_payload("text/plain; charset=utf-8", report.encode("utf-8-sig"), "vodokanal-uc03.txt")

    def send_payload(self, content_type, payload, download_name=None):
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(payload)))
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; media-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(payload)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    options = parser.parse_args()
    if not 1024 <= options.port <= 65535:
        parser.error("выберите порт от 1024 до 65535")
    try:
        scenarios = load_scenarios()
        with ThreadingHTTPServer(("127.0.0.1", options.port), Handler) as server:
            server.allowed_hosts = {f"127.0.0.1:{options.port}", f"localhost:{options.port}"}
            server.scenarios = scenarios
            print(f"Откройте http://127.0.0.1:{options.port} · Ctrl+C для остановки", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return
    except (OSError, ValueError) as error:
        parser.exit(1, f"Не удалось запустить стенд: {error}\n")


if __name__ == "__main__":
    main()
