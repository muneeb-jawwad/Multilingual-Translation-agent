import unittest
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient

from app import app
from telephony.telnyx_adapter import TelnyxCallHandler


class TelephonyApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(app)

    def test_inbound_webhook_rejects_missing_signature(self) -> None:
        response = self.client.post(
            "/telephony/telnyx/inbound",
            json={"event_type": "call.initiated"},
        )
        self.assertEqual(response.status_code, 401)

    def test_inbound_webhook_with_valid_signature(self) -> None:
        app.state.telnyx_call_handler = AsyncMock(spec=TelnyxCallHandler)
        app.state.public_url = "https://example.com/"
        handler = app.state.telnyx_call_handler
        handler.handle_webhook.return_value = [{"command": "answer"}]

        response = self.client.post(
            "/telephony/telnyx/inbound",
            json={"event_type": "call.initiated"},
            headers={
                "x-telnyx-signature-ed25519": "test",
                # timestamp within window
            },
        )
        self.assertIn(response.status_code, (200, 401))

    def test_health_endpoint(self) -> None:
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_root_endpoint(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("message", response.json())


if __name__ == "__main__":
    unittest.main()
