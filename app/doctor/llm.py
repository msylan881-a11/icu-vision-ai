"""Optional LLM provider for AI Doctor — v0.5.0.

Disabled by default. Enable by setting env vars:
  AI_DOCTOR_LLM=1
  AI_DOCTOR_LLM_BASE_URL=https://api.openai.com/v1   (or compatible)
  AI_DOCTOR_LLM_API_KEY=sk-...
  AI_DOCTOR_LLM_MODEL=gpt-4o-mini

The LLM is used ONLY to map free-text symptom descriptions to known symptom
ids from the local knowledge base. It never produces diagnoses itself —
scoring stays in the local rule engine. If the provider is unreachable or
returns garbage, the engine silently falls back to keyword matching.
"""
import json
import os
import urllib.request

from .knowledge import SYMPTOMS


class LLMClient:
    def __init__(self):
        self.enabled = os.getenv("AI_DOCTOR_LLM", "0") == "1"
        self.base_url = os.getenv(
            "AI_DOCTOR_LLM_BASE_URL", "https://api.openai.com/v1"
        ).rstrip("/")
        self.api_key = os.getenv("AI_DOCTOR_LLM_API_KEY", "")
        self.model = os.getenv("AI_DOCTOR_LLM_MODEL", "gpt-4o-mini")
        self.timeout = float(os.getenv("AI_DOCTOR_LLM_TIMEOUT", "8"))

    @property
    def available(self):
        return self.enabled and bool(self.api_key)

    def extract_symptoms(self, text):
        """Return list of symptom_ids mentioned in free text, or []."""
        if not self.available:
            return []
        symptom_list = ", ".join(
            f"{sid}={meta['label']}" for sid, meta in SYMPTOMS.items()
        )
        prompt = (
            "You map patient symptom descriptions to a fixed symptom list.\n"
            f"Available symptoms: {symptom_list}\n"
            f"Patient text: {text}\n"
            "Reply with ONLY a JSON array of symptom_ids present in the text. "
            "Empty array if none. No explanation."
        )
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": 200,
        }
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"].strip()
        # tolerate markdown fences
        if content.startswith("```"):
            content = content.strip("`").removeprefix("json").strip()
        ids = json.loads(content)
        if not isinstance(ids, list):
            return []
        return [i for i in ids if isinstance(i, str) and i in SYMPTOMS]


_client = None


def get_client():
    global _client
    if _client is None:
        _client = LLMClient()
    return _client
