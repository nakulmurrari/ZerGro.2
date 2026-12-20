
import json
import os
import re
import urllib.request
import urllib.error


class OllamaClient:

    def __init__(
        self,
        model=None,
        base_url=None,
        timeout=180,
        api_mode=None,
        api_key=None
    ):

        self.api_mode = (
            api_mode
            or os.environ.get("OLLAMA_API_MODE", "local")
        ).strip().lower()

        if self.api_mode not in {"local", "cloud"}:
            raise ValueError(
                "OLLAMA_API_MODE must be 'local' or 'cloud'."
            )

        default_model = (
            "gemma4:31b"
            if self.api_mode == "cloud"
            else "qwen3.5:4b"
        )

        self.model = model or os.environ.get(
            "OLLAMA_MODEL",
            default_model
        )

        default_url = (
            "https://ollama.com"
            if self.api_mode == "cloud"
            else "http://127.0.0.1:11434"
        )

        self.base_url = (
            base_url
            or os.environ.get("OLLAMA_HOST")
            or default_url
        ).rstrip("/")

        self.api_key = (
            api_key
            if api_key is not None
            else os.environ.get("OLLAMA_API_KEY")
        )
        self.timeout = timeout

        print("Ollama Client initialized successfully.")

    def request(self, endpoint, payload=None):

        url = self.base_url + endpoint

        data = None

        if payload is not None:
            data = json.dumps(payload).encode("utf-8")

        headers = {
            "Content-Type": "application/json"
        }

        if self.api_key:
            headers["Authorization"] = (
                f"Bearer {self.api_key}"
            )

        request = urllib.request.Request(
            url,
            data=data,
            headers=headers,
            method="POST" if payload is not None else "GET"
        )

        with urllib.request.urlopen(
            request,
            timeout=self.timeout
        ) as response:

            return json.loads(
                response.read().decode("utf-8")
            )

    def check_connection(self):

        try:

            response = self.request("/api/tags")

            models = [
                model["name"]
                for model in response.get("models", [])
            ]

            return {
                "connected": True,
                "model_available": self.model in models,
                "selected_model": self.model,
                "available_models": models,
                "error": None
            }

        except Exception as error:

            return {
                "connected": False,
                "model_available": False,
                "selected_model": self.model,
                "available_models": [],
                "error": str(error)
            }

    def clean_response(self, text):

        text = re.sub(
            r"<think>.*?</think>",
            "",
            text,
            flags=re.DOTALL | re.IGNORECASE
        )

        if "</think>" in text.lower():

            text = re.split(
                r"</think>",
                text,
                flags=re.IGNORECASE
            )[-1]

        if "<think>" in text.lower():
            return ""

        return text.strip()

    def generate(
       self,
       prompt,
       system_prompt=None,
       json_mode=False,
       max_tokens=512,
       json_schema=None
):

        if not isinstance(prompt, str) or not prompt.strip():

            return {
                "success": False,
                "response": "",
                "error": "Prompt cannot be empty."
            }

        if self.api_mode == "cloud":
            messages = []

            if system_prompt:
                messages.append({
                    "role": "system",
                    "content": system_prompt
                })

            messages.append({
                "role": "user",
                "content": prompt
            })

            payload = {
                "model": self.model,
                "messages": messages,
                "stream": False,
                "options": {
                    "temperature": 0,
                    "num_predict": max_tokens
                }
            }

            endpoint = "/api/chat"

        else:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "think": False,
                "keep_alive": "5m",
                "options": {
                    "temperature": 0,
                    "num_predict": max_tokens,
                    "num_ctx": 4096
                }
            }

            if system_prompt:
                payload["system"] = system_prompt

            if json_schema is not None:
                payload["format"] = json_schema

            elif json_mode:
                payload["format"] = "json"

            endpoint = "/api/generate"

        try:

            result = self.request(
                endpoint,
                payload
            )

            if result.get("error"):

                raise ValueError(result["error"])

            if result.get("done_reason") == "length":

                raise ValueError(
                    "Model response was truncated."
                )

            response_text = (
                result.get("message", {}).get("content", "")
                if self.api_mode == "cloud"
                else result.get("response", "")
            )

            text = self.clean_response(response_text)

            if not text:

                raise ValueError(
                    "Ollama returned an empty response."
                )

            parsed_response = None

            if json_mode:

                parsed_response = json.loads(text)

            return {
                "success": True,
                "model": self.model,
                "response": text,
                "parsed_response": parsed_response,
                "duration_seconds": round(
                    result.get("total_duration", 0)
                    / 1_000_000_000,
                    2
                ),
                "generated_tokens": result.get(
                    "eval_count", 0
                ),
                "error": None
            }

        except Exception as error:

            return {
                "success": False,
                "model": self.model,
                "response": "",
                "parsed_response": None,
                "error": str(error)
            }
