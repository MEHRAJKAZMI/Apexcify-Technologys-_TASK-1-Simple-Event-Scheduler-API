import json
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from app import create_app


class EventApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_file = Path(self.temp_dir.name) / "events.json"
        self.app = create_app({"TESTING": True, "DATA_FILE": self.data_file})
        self.client = self.app.test_client()
        self.future_date = (date.today() + timedelta(days=7)).isoformat()
        self.later_date = (date.today() + timedelta(days=14)).isoformat()

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_event(self, **overrides):
        payload = {
            "title": "Planning Session",
            "date": self.future_date,
            "description": "Prepare roadmap",
        }
        payload.update(overrides)
        return self.client.post("/events", json=payload)

    def test_health_check_reports_ok(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "ok")

    def test_events_are_created_persisted_and_sorted(self):
        later_response = self.create_event(title="Later event", date=self.later_date)
        earlier_response = self.create_event(title="Earlier event", date=self.future_date)

        self.assertEqual(later_response.status_code, 201)
        self.assertEqual(earlier_response.status_code, 201)

        list_response = self.client.get("/events")
        events = list_response.get_json()

        self.assertEqual(list_response.status_code, 200)
        self.assertEqual([event["title"] for event in events], ["Earlier event", "Later event"])
        self.assertTrue(self.data_file.exists())

        stored_events = json.loads(self.data_file.read_text(encoding="utf-8"))
        self.assertEqual(len(stored_events), 2)

    def test_past_date_is_rejected(self):
        past_date = (date.today() - timedelta(days=1)).isoformat()

        response = self.create_event(date=past_date)

        self.assertEqual(response.status_code, 400)
        self.assertIn("date must not be in the past", response.get_json()["errors"])

    def test_single_event_can_be_replaced_and_patched(self):
        created_event = self.create_event().get_json()

        replace_response = self.client.put(
            f"/events/{created_event['id']}",
            json={
                "title": "Updated planning session",
                "date": self.later_date,
                "description": "Updated details",
            },
        )

        self.assertEqual(replace_response.status_code, 200)
        self.assertEqual(replace_response.get_json()["title"], "Updated planning session")

        patch_response = self.client.patch(
            f"/events/{created_event['id']}",
            json={"description": "Patched description"},
        )

        self.assertEqual(patch_response.status_code, 200)
        self.assertEqual(patch_response.get_json()["description"], "Patched description")

        get_response = self.client.get(f"/events/{created_event['id']}")
        self.assertEqual(get_response.status_code, 200)
        self.assertEqual(get_response.get_json()["date"], self.later_date)

    def test_event_can_be_deleted(self):
        created_event = self.create_event().get_json()

        delete_response = self.client.delete(f"/events/{created_event['id']}")
        list_response = self.client.get("/events")

        self.assertEqual(delete_response.status_code, 200)
        self.assertEqual(delete_response.get_json()["id"], created_event["id"])
        self.assertEqual(list_response.get_json(), [])

    def test_events_support_search_and_status_filters(self):
        self.create_event(title="Design Review", description="Review homepage flow")
        self.create_event(title="Budget Meeting", date=self.later_date, description="Monthly numbers")

        response = self.client.get("/events?q=budget&status=upcoming")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.get_json()), 1)
        self.assertEqual(response.get_json()[0]["title"], "Budget Meeting")


if __name__ == "__main__":
    unittest.main()
