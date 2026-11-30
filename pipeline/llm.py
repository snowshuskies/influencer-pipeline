"""Claude: weekly planning and captions."""
import json, re
from . import http, costs
from .config import get, CLAUDE_MODEL


def ask(system, user, max_tokens=8000):
    costs.guard(max_tokens * costs.PRICES["claude"]["out"] / 1e6 + 0.02)  # worst case for this reply
    r = http.ok(http.request("POST", "https://api.anthropic.com/v1/messages", headers={
        "x-api-key": get("ANTHROPIC_API_KEY", required=True),
        "anthropic-version": "2023-06-01", "content-type": "application/json"},
        json={"model": CLAUDE_MODEL, "max_tokens": max_tokens, "system": system,
              "messages": [{"role": "user", "content": user}]}))
    u = r.json().get("usage", {})
    costs.tokens("claude", u.get("input_tokens", 0), u.get("output_tokens", 0), CLAUDE_MODEL)
    return "".join(b.get("text", "") for b in r.json()["content"] if b.get("type") == "text")


def ask_json(system, user, **kw):
    text = ask(system + "\nReply with JSON only, no other text.", user, **kw)
    m = re.search(r"(\[.*\]|\{.*\})", text, re.S)
    return json.loads(m.group(1) if m else text)
