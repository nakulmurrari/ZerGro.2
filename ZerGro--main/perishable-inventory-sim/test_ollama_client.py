import io
import json
import unittest
from unittest.mock import patch

from src.llm.ollama_client import OllamaClient


class OllamaCloudClientTests(unittest.TestCase):
    def setUp(self):
        self.client = OllamaClient(
            model="gemma4:31b",
            base_url="https://ollama.com",
            api_mode="cloud",
            api_key="test-key",
        )

    @patch("src.llm.ollama_client.urllib.request.urlopen")
    def test_connection_check_uses_bearer_auth_and_cloud_tags(self, urlopen):
        urlopen.return_value = io.BytesIO(json.dumps({
            "models": [{"name": "gemma4:31b"}]
        }).encode("utf-8"))

        result = self.client.check_connection()

        request = urlopen.call_args.args[0]
        self.assertEqual(request.full_url, "https://ollama.com/api/tags")
        self.assertEqual(
            request.get_header("Authorization"),
            "Bearer test-key",
        )
        self.assertTrue(result["connected"])
        self.assertTrue(result["model_available"])

    @patch("src.llm.ollama_client.urllib.request.urlopen")
    def test_cloud_chat_parses_json_without_structured_output_format(self, urlopen):
        parsed = {
            "action_id": "A1",
            "action_type": "Transfer",
            "reason_ids": ["E01"],
            "risk_ids": ["R01"],
            "requires_approval": True,
        }
        urlopen.return_value = io.BytesIO(json.dumps({
            "message": {"content": json.dumps(parsed)},
            "done_reason": "stop",
        }).encode("utf-8"))

        result = self.client.generate(
            prompt="Return the required JSON.",
            system_prompt="Follow the schema.",
            json_mode=True,
            json_schema={"type": "object"},
        )

        request = urlopen.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "https://ollama.com/api/chat")
        self.assertEqual(payload["model"], "gemma4:31b")
        self.assertEqual(payload["messages"][0]["role"], "system")
        self.assertNotIn("format", payload)
        self.assertTrue(result["success"])
        self.assertEqual(result["parsed_response"], parsed)


if __name__ == "__main__":
    unittest.main()
