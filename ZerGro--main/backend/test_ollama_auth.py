import unittest
from unittest.mock import patch

from backend.server import create_ollama_client


class OllamaAuthTests(unittest.TestCase):
    @patch("backend.server.ollama.Client")
    def test_client_adds_bearer_auth_for_cloud(self, ollama_client):
        create_ollama_client("https://ollama.com", "test-key")

        ollama_client.assert_called_once_with(
            host="https://ollama.com",
            headers={"Authorization": "Bearer test-key"},
        )


if __name__ == "__main__":
    unittest.main()
