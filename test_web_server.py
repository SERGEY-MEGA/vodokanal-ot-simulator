import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import web_server
from web_server import Handler, load_scenarios


class WebServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = cls.server.server_address[1]
        cls.server.allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        cls.server.scenarios = load_scenarios()
        cls.base = f"http://127.0.0.1:{port}"
        cls.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def test_architecture_api_returns_all_five_sections_and_attacks(self):
        with self.opener.open(f"{self.base}/api/architecture") as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
        self.assertEqual(len(data["sections"]), 5)
        self.assertEqual(len(data["attacks"]), 5)
        self.assertEqual(len(data["flows"]), 7)
        self.assertEqual(len(data["chapters"]), 6)

    def test_index_and_scenarios_ok(self):
        with self.opener.open(f"{self.base}/") as resp:
            self.assertEqual(resp.status, 200)
            html = resp.read().decode("utf-8")
            self.assertIn("Безопасный", html)
        with self.opener.open(f"{self.base}/api/scenarios/outage") as resp:
            self.assertEqual(resp.status, 200)
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(data["id"], "outage")

    def test_reserve_waits_for_explicit_telemetry(self):
        with self.opener.open(f"{self.base}/api/scenarios/reserve") as response:
            data = json.load(response)
        self.assertEqual([event["id"] for event in data["events"]], ["N06", "N08", "N07"])
        self.assertEqual([state["telemetry"] for state in data["states"]], ["fresh", "waiting", "fresh", "fresh"])
        self.assertEqual(data["states"][2]["via"], "backup")
        self.assertFalse(data["states"][2]["links"]["primary"])
        self.assertEqual(data["alerts"], [])

    def test_resilience_endpoint_runs_checks(self):
        with self.opener.open(f"{self.base}/api/resilience") as response:
            checks = json.load(response)
        self.assertEqual([check["id"] for check in checks], ["FT-1", "FT-2", "FT-3", "FT-4"])
        self.assertTrue(all(check["passed"] for check in checks))

    def test_srt_vtt_and_mp4_range_endpoints(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            srt = directory / "subtitles.srt"
            vtt = directory / "subtitles.vtt"
            media = directory / "range-fixture.mp4"
            srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nУчебный стенд\n", encoding="utf-8")
            vtt.write_text("WEBVTT\n\n00:00.000 --> 00:01.000\nУчебный стенд\n", encoding="utf-8")
            media.write_bytes(bytes(range(256)) * 8)
            with patch.multiple(web_server, FILM_SRT=srt, FILM_VTT=vtt,
                                FILM_MP4=media, TRAILER_MP4=media):
                for resource, expected in (("cinema.srt", srt), ("cinema.vtt", vtt)):
                    with self.opener.open(f"{self.base}/{resource}") as response:
                        self.assertEqual(response.status, 200)
                        self.assertEqual(response.read(), expected.read_bytes())
                for resource in ("cinema.mp4", "trailer.mp4"):
                    request = urllib.request.Request(f"{self.base}/{resource}",
                                                     headers={"Range": "bytes=0-1023"})
                    with self.opener.open(request) as response:
                        self.assertEqual(response.status, 206)
                        self.assertEqual(response.headers["Content-Range"], "bytes 0-1023/2048")
                        self.assertEqual(response.read(), media.read_bytes()[:1024])
