import unittest
from datetime import datetime

from fastapi.testclient import TestClient

from backend.app.main import app


class ConsoleAPITests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)

    def test_health_and_datasets_hide_credentials(self):
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertNotIn("api_key", health.text.casefold())

        datasets = self.client.get("/api/datasets")
        self.assertEqual(datasets.status_code, 200)
        self.assertEqual(
            {row["id"] for row in datasets.json()["datasets"]}, {"1000", "10000"}
        )
        status = self.client.get("/api/ai/status")
        self.assertEqual(status.status_code, 200)
        self.assertNotIn("api_key", status.text.casefold())

    def test_question_and_evidence_are_scoped_to_authorized_snapshot(self):
        questions = self.client.get(
            "/api/datasets/pilot/questions",
            params={"search": "x29e267e6f08b", "limit": 1},
        )
        self.assertEqual(questions.status_code, 200)
        item = questions.json()["items"][0]
        self.assertTrue(item["access_granted"])

        response = self.client.get(
            "/api/evidence",
            params={"dataset_id": "pilot", "question_id": "x29e267e6f08b"},
        )
        self.assertEqual(response.status_code, 200)
        ids = {row["id"] for row in response.json()["items"]}
        self.assertIn("xe0bab9171b00", ids)
        self.assertNotIn("x35ec18e5b3f6", ids)

    def test_overview_exposes_dataset_and_real_zero_run_state(self):
        response = self.client.get("/api/overview/pilot")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["dataset_id"], "pilot")
        self.assertGreater(response.json()["total_questions"], 0)
        self.assertEqual(response.json()["processed_questions"], 0)
        self.assertIsNone(response.json()["checker"])

    def test_timeline_respects_question_snapshot(self):
        response = self.client.get(
            "/api/timeline",
            params={"dataset_id": "pilot", "question_id": "x29e267e6f08b"},
        )
        self.assertEqual(response.status_code, 200)
        snapshot = datetime.fromisoformat(response.json()["snapshot_at"])
        self.assertTrue(
            all(datetime.fromisoformat(event["at"]) <= snapshot for event in response.json()["events"])
        )


if __name__ == "__main__":
    unittest.main()
