import json
import os
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient


class TestDayFlowEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp_dir.name, "test_dayflow.db")
        os.environ["DAYFLOW_DB_PATH"] = self.db_path
        os.environ.pop("GEMINI_API_KEY", None)

        from app import database as db
        from app.main import app

        db.init_db(self.db_path)
        self.client = TestClient(app)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_01_health_and_frontend_assets(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["status"], "ok")

        index = self.client.get("/")
        self.assertEqual(index.status_code, 200)
        self.assertIn("DayFlow AI", index.text)

        css = self.client.get("/static/styles.css")
        self.assertEqual(css.status_code, 200)

        js = self.client.get("/static/app.js")
        self.assertEqual(js.status_code, 200)

    def test_02_tasks_crud_and_filtering(self):
        r1 = self.client.post(
            "/api/tasks",
            json={
                "title": "Prepare Q4 board deck",
                "category": "office",
                "priority": "high",
                "due_date": "2026-12-13",
                "estimated_minutes": 60,
            },
        )
        self.assertEqual(r1.status_code, 201)
        t1 = r1.json()["task"]
        self.assertEqual(t1["category"], "office")

        r2 = self.client.post(
            "/api/tasks",
            json={
                "title": "Buy groceries",
                "category": "personal",
                "priority": "medium",
            },
        )
        self.assertEqual(r2.status_code, 201)

        office = self.client.get("/api/tasks?category=office").json()["tasks"]
        self.assertEqual(len(office), 1)
        self.assertEqual(office[0]["title"], "Prepare Q4 board deck")

        personal = self.client.get("/api/tasks?category=personal").json()["tasks"]
        self.assertEqual(len(personal), 1)

        patch_r = self.client.patch(f"/api/tasks/{t1['id']}", json={"completed": True})
        self.assertEqual(patch_r.status_code, 200)
        self.assertTrue(patch_r.json()["task"]["completed"])

        del_r = self.client.delete(f"/api/tasks/{t1['id']}")
        self.assertEqual(del_r.status_code, 200)

    def test_03_events_and_conflict_detection(self):
        bad = self.client.post(
            "/api/events",
            json={
                "title": "Invalid time",
                "category": "office",
                "date": "2026-12-13",
                "start_time": "14:00",
                "end_time": "13:00",
            },
        )
        self.assertEqual(bad.status_code, 400)

        ev1 = self.client.post(
            "/api/events",
            json={
                "title": "Team Standup",
                "category": "office",
                "date": "2026-12-13",
                "start_time": "10:00",
                "end_time": "11:00",
            },
        )
        self.assertEqual(ev1.status_code, 201)
        self.assertEqual(ev1.json()["conflicts"], [])

        ev2 = self.client.post(
            "/api/events",
            json={
                "title": "Client Call",
                "category": "office",
                "date": "2026-12-13",
                "start_time": "10:30",
                "end_time": "11:30",
            },
        )
        self.assertEqual(ev2.status_code, 201)
        self.assertEqual(len(ev2.json()["conflicts"]), 1)
        self.assertEqual(ev2.json()["conflicts"][0]["title"], "Team Standup")

    def test_04_reminders_and_briefing(self):
        rem = self.client.post(
            "/api/reminders",
            json={
                "title": "Submit expense report",
                "category": "office",
                "remind_at": "2026-12-13T17:00",
            },
        )
        self.assertEqual(rem.status_code, 201)
        rid = rem.json()["reminder"]["id"]

        briefing = self.client.get("/api/briefing").json()
        self.assertIn("summary", briefing)
        self.assertEqual(briefing["stats"]["active_reminders"], 1)

        dis = self.client.patch(f"/api/reminders/{rid}", json={"dismissed": True})
        self.assertEqual(dis.status_code, 200)
        self.assertTrue(dis.json()["reminder"]["dismissed"])

        active = self.client.get("/api/reminders").json()["reminders"]
        self.assertEqual(len(active), 0)

    def test_05_chat_local_actions_end_to_end(self):
        # Add task via chat
        c1 = self.client.post(
            "/api/chat",
            json={"message": "Add an office task to review budget tomorrow high priority"},
        )
        self.assertEqual(c1.status_code, 200)
        self.assertEqual(c1.json()["mode"], "local")
        self.assertEqual(len(c1.json()["actions_taken"]), 1)

        tasks = self.client.get("/api/tasks").json()["tasks"]
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0]["priority"], "high")

        # Schedule event via chat
        c2 = self.client.post(
            "/api/chat",
            json={"message": "Schedule a personal gym workout today from 18:00 to 19:00"},
        )
        self.assertEqual(c2.status_code, 200)
        events = self.client.get("/api/events").json()["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["category"], "personal")

        # Set reminder via chat
        c3 = self.client.post(
            "/api/chat",
            json={"message": "Remind me to call Mom at 7pm today"},
        )
        self.assertEqual(c3.status_code, 200)
        rems = self.client.get("/api/reminders").json()["reminders"]
        self.assertEqual(len(rems), 1)

        # Complete task via chat
        c4 = self.client.post(
            "/api/chat",
            json={"message": "Complete task review budget"},
        )
        self.assertEqual(c4.status_code, 200)
        pending = self.client.get("/api/tasks?completed=false").json()["tasks"]
        self.assertEqual(len(pending), 0)

        # Briefing via chat
        c5 = self.client.post(
            "/api/chat",
            json={"message": "Give me my daily briefing"},
        )
        self.assertEqual(c5.status_code, 200)
        self.assertIn("Schedule:", c5.json()["reply"])

    def test_06_chat_gemini_mode_with_mocked_api(self):
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "reply": "I've added your sprint planning task!",
                                        "actions": [
                                            {
                                                "type": "create_task",
                                                "data": {
                                                    "title": "Lead sprint planning",
                                                    "category": "office",
                                                    "priority": "high",
                                                    "estimated_minutes": 45,
                                                },
                                            }
                                        ],
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        }

        with patch("app.ai_engine.httpx.AsyncClient") as mock_client_cls:
            mock_client = AsyncMock()
            mock_client.post.return_value = mock_response
            mock_client_cls.return_value.__aenter__.return_value = mock_client

            r = self.client.post(
                "/api/chat",
                headers={"X-Gemini-Api-Key": "fake-test-key"},
                json={"message": "Add sprint planning to my office tasks"},
            )
            self.assertEqual(r.status_code, 200)
            data = r.json()
            self.assertEqual(data["mode"], "gemini")
            self.assertEqual(data["actions_taken"][0]["status"], "ok")

        tasks = self.client.get("/api/tasks").json()["tasks"]
        self.assertTrue(any(t["title"] == "Lead sprint planning" for t in tasks))



    def test_07_auth_protection_end_to_end(self):
        os.environ["APP_ACCESS_KEY"] = "super-secret-pin-123"
        try:
            health = self.client.get("/api/health").json()
            self.assertTrue(health["auth_required"])

            # Unauthenticated request should fail with 401
            unauth = self.client.get("/api/tasks")
            self.assertEqual(unauth.status_code, 401)

            # Wrong token should fail with 401
            wrong = self.client.get("/api/tasks", headers={"Authorization": "Bearer wrong"})
            self.assertEqual(wrong.status_code, 401)

            # Verify endpoint
            bad_verify = self.client.post("/api/auth/verify", json={"access_key": "wrong"})
            self.assertEqual(bad_verify.status_code, 401)
            ok_verify = self.client.post("/api/auth/verify", json={"access_key": "super-secret-pin-123"})
            self.assertEqual(ok_verify.status_code, 200)
            self.assertTrue(ok_verify.json()["authenticated"])

            # Valid Bearer token should succeed
            authed = self.client.get("/api/tasks", headers={"Authorization": "Bearer super-secret-pin-123"})
            self.assertEqual(authed.status_code, 200)
        finally:
            os.environ.pop("APP_ACCESS_KEY", None)


if __name__ == "__main__":
    unittest.main()
