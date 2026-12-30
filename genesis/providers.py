"""Optional intelligence providers behind a small protocol. Offline planners never need them."""

import json
import os
import urllib.parse
import urllib.request

from .planning import check

MAX_RESPONSE = 131072
PROMPT = (
    "You are the planning provider of GENESIS, a verified local automation runtime. "
    "Return ONLY one JSON object: a Mission V2 with schema=2, a valid id and steps. "
    "Use only tools and argument names from the provided catalog. A write tool requires a "
    "single attempt and an observable postcondition (after). Never invent tools, commands, "
    "URLs or credentials. Prefer the smallest plan that satisfies the goal."
)


class OpenAICompatible:
    """Chat-completions compatible transport (local runtime or official HTTPS API)."""

    name = "openai-compatible"

    def __init__(self, base_url, model, api_key=None, timeout=30):
        check(isinstance(base_url, str) and isinstance(model, str) and model, "provider config")
        parsed = urllib.parse.urlparse(base_url)
        check(parsed.scheme in ("http", "https") and parsed.hostname, "provider url")
        if parsed.scheme == "http":
            check(parsed.hostname in ("127.0.0.1", "localhost", "::1"), "http only for localhost")
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.key = api_key or ""
        self.timeout = timeout

    @classmethod
    def from_env(cls):
        base = os.environ.get("GENESIS_LLM_URL", "").strip()
        model = os.environ.get("GENESIS_LLM_MODEL", "").strip()
        if not base or not model:
            raise ValueError("provedor LLM exige GENESIS_LLM_URL e GENESIS_LLM_MODEL")
        return cls(base, model, os.environ.get("GENESIS_LLM_KEY", "").strip() or None)

    def complete(self, system, prompt):
        payload = json.dumps(
            {
                "model": self.model,
                "temperature": 0,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            }
        ).encode("utf8")
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        request = urllib.request.Request(self.url, data=payload, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                body = response.read(MAX_RESPONSE + 1)
        except Exception as exc:
            raise ConnectionError("provedor indisponível: " + type(exc).__name__) from exc
        check(len(body) <= MAX_RESPONSE, "resposta do provedor grande demais")
        try:
            data = json.loads(body.decode("utf8"))
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ValueError("resposta do provedor inválida") from exc
        check(isinstance(content, str), "conteúdo do provedor")
        return content


class LLMPlanner:
    """Asks a provider for Mission V2 JSON. The result is revalidated like any other proposal."""

    name = "llm"

    def __init__(self, provider):
        self.provider = provider

    def propose(self, goal, catalog, context=None):
        context = context or {}
        request = json.dumps(
            {
                "goal": goal,
                "catalog": catalog,
                "approved": context.get("approved", []),
                "attempt": context.get("attempt", 1),
                "failures": context.get("failures", []),
                "world": context.get("world"),
            },
            ensure_ascii=False,
        )
        text = self.provider.complete(PROMPT, request)
        check(isinstance(text, str) and len(text) <= MAX_RESPONSE, "resposta do provedor")
        start, end = text.find("{"), text.rfind("}")
        check(start >= 0 and end > start, "JSON ausente na resposta do provedor")
        try:
            mission = json.loads(text[start : end + 1])
        except ValueError as exc:
            raise ValueError("JSON inválido do provedor") from exc
        check(isinstance(mission, dict), "missão JSON")
        return mission
