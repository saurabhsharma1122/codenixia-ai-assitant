"""End-to-end smoke test verifying public endpoints and passcode-protected Admin APIs."""

from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def run_smoke_test() -> None:
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/admin").status_code == 200

        health = client.get("/api/health").json()
        print("HEALTH:", health)

        # Admin endpoint must reject unauthenticated requests
        assert client.get("/api/dashboard").status_code == 401
        print("ADMIN AUTH GATE OK (401 without passcode)")

        chat = client.post(
            "/api/chat",
            json={
                "session_id": "smoke_session",
                "message": "Tell me about the 45-day free internship and how to enroll",
            },
        )
        assert chat.status_code == 200, chat.text
        chat_data = chat.json()
        assert chat_data["reply"]
        assert chat_data["suggest_lead_capture"] is True
        print("CHAT OK -> Topics:", chat_data["matched_topics"], "| Pre-fill:", chat_data["recommended_interest"])

        lead = client.post(
            "/api/leads",
            json={
                "name": "Test Candidate",
                "email": "test.candidate@example.com",
                "phone": "+91-9000000000",
                "organization": "COEP Pune",
                "interest": "AI / LLM / Automation Internship",
                "message": "I want to enroll urgently and need fee details.",
                "source": "smoke_test",
            },
        )
        assert lead.status_code == 201, lead.text
        lead_id = lead.json()["lead_id"]

        headers = {"X-Admin-Passcode": settings.ADMIN_PASSCODE}
        dash_resp = client.get("/api/dashboard", headers=headers)
        assert dash_resp.status_code == 200
        dash_data = dash_resp.json()
        assert dash_data["stats"]["total_leads"] >= 2
        assert any(log["lead_id"] == lead_id for log in dash_data["automation_logs"])
        print("DASHBOARD STATS:", dash_data["stats"])

        csv_resp = client.get("/api/leads/export", headers=headers)
        assert csv_resp.status_code == 200
        assert "test.candidate@example.com" in csv_resp.text
        print("CSV EXPORT OK")


if __name__ == "__main__":
    run_smoke_test()
    print("ALL SMOKE TESTS PASSED!")
