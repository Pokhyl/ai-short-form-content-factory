"""Loopback HTTP checks with fresh SQLite files, no worker or upstream credentials."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4
from zipfile import ZipFile


# app loads settings and creates its default data directory at import time.
with TemporaryDirectory() as config:
    empty = Path(config, "empty.json")
    empty.write_text("{}")
    settings = dict.fromkeys(("FACTORY_SETTINGS", "VISUAL_CREDENTIALS", "PROJECT_SETTINGS"), str(empty))
    with patch.dict(os.environ, settings), patch.object(Path, "mkdir"):
        import app


class QueueChecks(unittest.TestCase):
    def setUp(self):
        data = Path(self.enterContext(TemporaryDirectory()))
        root = data / "factory-universal"
        root.mkdir()
        worker = Mock(side_effect=AssertionError("Unexpected job execution"))
        self.enterContext(patch.multiple(
            app, DATA=data, ROOT=root, DB=root / "jobs.sqlite3", BASE_PATH="",
            RENDER=data / "renders", VISUAL=data / "visuals", VOICE=data / "voiceovers",
            cleanup=Mock(), execute_job=worker, google_connection_status=Mock(return_value={"ready": True}),
        ))
        self.addCleanup(worker.assert_not_called)
        self.enterContext(patch.object(app.shutil, "disk_usage", return_value=Mock(free=100 << 30)))
        app.init_db()
        self.server = self.enterContext(app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler))
        thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": .02}, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.batch = dict(topics=["Марс", "Венера", "Земля"], language="uk", duration_s=45, request_id=str(uuid4()))

    def call(self, path, body=None, expected=200):
        client = HTTPConnection(*self.server.server_address, timeout=10)
        try:
            data = None if body is None else json.dumps(body).encode()
            client.request("GET" if body is None else "POST", "/api/" + path, data, {"Content-Type": "application/json"})
            response = client.getresponse()
            raw = response.read()
            self.assertEqual(response.status, expected, raw[:200])
            if expected == 200 and path.endswith("/archive"):
                self.assertEqual(response.headers.get_content_type(), "application/zip")
                return raw
            return json.loads(raw)
        finally:
            client.close()

    def submit(self, **changes):
        return self.call("batches", self.batch | changes, 202)

    def test_worker_continues_after_error(self):
        first, second, third = self.submit()["job_ids"]
        calls = []
        def execute(jid):
            calls.append(jid)
            self.assertEqual(app.get_job(jid)["status"], "running")
            if jid == first:
                raise RuntimeError("fixture error")
            app.update(jid, status="ready", stage="review")
        with patch.object(app, "execute_job", execute):
            for _ in range(3):
                self.assertTrue(app.production.run_next(app))
            self.assertFalse(app.production.run_next(app))
        self.assertEqual(calls, [first, second, third])
        self.assertEqual([app.get_job(j)["status"] for j in calls], ["failed","ready","ready"])

    def test_validation(self):
        for topics in ([], ["One"], ["One", " ONE "], ["One", "ab"], ["One", "s"*181],
                       ["One", None], "One\nTwo", [f"Entry {i}" for i in range(21)]):
            with self.subTest(topics=topics):
                self.call("batches", self.batch | {"topics": topics}, 400)
        for change in (dict(language="fr"), dict(duration_s=25), dict(request_id="bad-id")):
            self.call("batches", self.batch | change, 400)
        self.assertEqual(self.call("jobs")["jobs"], [])
        self.assertEqual(self.call("batches")["batches"], [])
        self.assertEqual(len(self.submit(topics=[f"Entry {i}" for i in range(20)])["job_ids"]), 20)

    def test_queue_limit_no_partial_insert(self):
        self.submit(topics=[f"First {i}" for i in range(20)])
        self.submit(topics=[f"Next {i}" for i in range(12)], request_id=str(uuid4()))
        error = self.call("batches", self.batch | dict(topics=["First 0","New topic"], request_id=str(uuid4())),429)
        self.assertEqual(error["code"], "QUEUE_FULL")
        self.assertEqual(len(self.call("jobs")["jobs"]), 32)
        self.assertEqual(len(self.call("batches")["batches"]), 2)

    def test_single_and_batch_share_queue(self):
        one = dict(topic="Марс", language="uk", duration_s=45)
        existing = self.call("jobs", one, 202)["id"]
        result = self.submit(topics=["  Нейтронные   звезды ", "Марс", "нейтронные звезды", "Земля"])
        self.assertEqual(result["reused"], 1)
        self.assertEqual(result["job_ids"][1], existing)
        summary, = self.call("batches")["batches"]
        self.assertEqual(summary["id"], result["id"])
        self.assertEqual(summary["first_topic"], "Нейтронные звезды")
        self.assertTrue(summary["created_at"])
        self.assertEqual((summary["total"], summary["active_count"]), (3, 3))
        jobs = self.call("batches/" + result["id"])["jobs"]
        self.assertEqual([j["topic"] for j in jobs], ["Нейтронные звезды", "Марс", "Земля"])
        self.assertEqual([j["id"] for j in jobs], result["job_ids"])
        self.assertEqual([j["queue_position"] for j in jobs], [2, 1, 3])
        self.assertEqual(self.call("jobs", one | {"topic": "Земля"}, 202)["id"], jobs[-1]["id"])

    def test_restart_and_idempotency_after_completion(self):
        batch = self.submit()
        first, second, third = batch["job_ids"]
        app.update(first, status="running", stage="voice")
        with app.connect() as db:
            db.execute("INSERT INTO voice_attempts(job_id,attempt,text_sha256,voice,state) VALUES(?,1,?,?,?)",
                       (first, "a"*64, "fixture", "sent"))
        app.init_db()
        self.assertEqual([app.get_job(j)["status"] for j in batch["job_ids"]], ["failed", "queued", "queued"])
        jobs = self.call("batches/" + batch["id"])["jobs"]
        self.assertEqual([j["queue_position"] for j in jobs[1:]], [1, 2])
        with app.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM voice_attempts WHERE job_id=?", (first,)).fetchone()[0], 1)
        for jid in (second, third):
            app.update(jid, status="failed", stage="failed")
        replay = self.submit()
        self.assertEqual((replay["id"], replay["job_ids"]), (batch["id"], batch["job_ids"]))
        for changed in (dict(language="pl"), dict(duration_s=30), dict(topics=["Other", "Topics"])):
            self.call("batches", self.batch | changed, 409)
        self.assertEqual(len(self.call("jobs")["jobs"]), 3)
        self.assertEqual(len(self.call("batches")["batches"]), 1)

    def test_concurrent_retries(self):
        barrier = Barrier(4)
        def submit(_):
            barrier.wait(timeout=5)
            return self.submit()
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(submit, range(4)))
        self.assertEqual(len({(r["id"], tuple(r["job_ids"])) for r in replies}), 1)
        self.assertEqual(len(self.call("jobs")["jobs"]), 3)
        self.assertEqual(len(self.call("batches")["batches"]), 1)

    def test_atomic_submission(self):
        with app.connect() as db:
            db.execute("""CREATE TRIGGER reject_second BEFORE INSERT ON jobs WHEN NEW.topic='Венера'
                          BEGIN SELECT RAISE(ABORT,'internal fixture detail'); END""")
        error = self.call("batches", self.batch, 503)
        self.assertNotIn("internal fixture detail", str(error))
        self.assertEqual(self.call("batches")["batches"], [])
        self.assertEqual(self.call("jobs")["jobs"], [])
        with app.connect() as db:
            db.execute("DROP TRIGGER reject_second")
        self.assertEqual(len(self.submit()["job_ids"]), 3)

    def test_partial_archive(self):
        batch = self.submit()
        path = "batches/" + batch["id"]
        self.call(path + "/archive", expected=409)
        expected = {}
        for index, jid in enumerate(batch["job_ids"], 1):
            folder = app.RENDER / jid
            folder.mkdir(parents=True)
            manifest = json.dumps({"job_id": jid, "subtitle_count": 1})
            files = {"final.mp4": jid.encode(), "captions.srt": b"subtitles",
                     "credits.txt": b"credits", "universal-manifest.json": manifest.encode()}
            for name, contents in files.items():
                (folder / name).write_bytes(contents)
            if index == 2:
                # Even if files are present for a failed job they must never be shipped.
                app.update(jid, status="failed", stage="failed")
                continue
            app.update(jid, status="ready", stage="review", manifest=manifest)
            for name, contents in files.items():
                prefix = f"{index:02} - {self.batch['topics'][index-1]}/"
                expected[prefix + ("video.mp4" if name == "final.mp4" else name)] = contents
        summary, = self.call("batches")["batches"]
        self.assertEqual((summary["ready_count"], summary["failed_count"], summary["active_count"]), (2, 1, 0))
        with ZipFile(BytesIO(self.call(path + "/archive"))) as archive:
            self.assertIsNone(archive.testzip())
            self.assertCountEqual(archive.namelist(), [*expected, "summary.json"])
            self.assertTrue(json.loads(archive.read("summary.json")))
            for name, contents in expected.items():
                self.assertEqual(archive.read(name), contents)


if __name__ == "__main__":
    unittest.main()
