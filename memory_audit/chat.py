"""Calls to the model that runs an audit as an agent: requests with tools, prices, and a scripted stand-in."""
import json
import time
import urllib.error
import urllib.request

from memory_audit.readers import HAIKU, OPUS, SONNET, URL, Fatal

# US dollars per million tokens: input, output, cache write (5 minutes), cache read.
# Read on 27 December 2026 from https://platform.claude.com/docs/en/about-claude/pricing
PRICE = {HAIKU: (0.10, 0.50, 0.125, 0.01), SONNET: (2.00, 10.00, 2.50, 0.10), OPUS: (4.00, 20.00, 5.00, 0.20),
         "scripted": (0.0, 0.0, 0.0, 0.0)}


def dollars(model, usage):
    """Cost of one answer, from the token counts that the API reports."""
    price_in, price_out, price_write, price_read = PRICE[model]
    return (usage.get("input_tokens", 0) * price_in + usage.get("output_tokens", 0) * price_out
            + (usage.get("cache_creation_input_tokens") or 0) * price_write
            + (usage.get("cache_read_input_tokens") or 0) * price_read) / 1e6


class ApiChat:
    """Sends one request with tools to the Messages API and returns the parsed answer. The key stays in memory."""

    def __init__(self, key, effort="low", cache=True):
        self.key = key
        # Optional fields. If the API refuses one of them, it is dropped for the rest of the run.
        self.optional = {"output_config": {"effort": effort}}
        if cache:
            self.optional["cache_control"] = {"type": "ephemeral"}

    def __call__(self, model, system, messages, tools, max_tokens=8000):
        for attempt in range(8):
            body = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages, "tools": tools, **self.optional}
            request = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
                "content-type": "application/json", "anthropic-version": "2023-06-01", "x-api-key": self.key})
            try:
                with urllib.request.urlopen(request, timeout=600) as answer:
                    return json.loads(answer.read())
            except urllib.error.HTTPError as error:
                said = error.read().decode(errors="ignore")[:600]
                refused = [name for name in self.optional if error.code == 400 and name in said]
                if refused:
                    for name in refused:
                        del self.optional[name]
                    continue
                if error.code in (429, 500, 502, 503, 504, 529) and attempt < 7:
                    wait = error.headers.get("retry-after") or ""
                    time.sleep(float(wait) if wait.replace(".", "", 1).isdigit() else min(120, 5 * 2 ** attempt))
                    continue
                raise Fatal(f"The API answered with error {error.code}: {said}")
            except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as error:
                if attempt < 7:
                    time.sleep(min(120, 5 * 2 ** attempt))
                    continue
                raise Fatal(f"No connection to the API: {error}")
        raise Fatal("The API did not answer after eight tries.")


class Scripted:
    """Plays back prepared answers, one per call. Used by the tests and the offline demo.

    Each step is a list of content blocks, or a function that gets the messages so far and returns such a list.
    """

    def __init__(self, steps):
        self.steps, self.calls = list(steps), 0

    def __call__(self, model, system, messages, tools, max_tokens=8000):
        if self.calls >= len(self.steps):
            raise Fatal("The script has no more steps.")
        step = self.steps[self.calls]
        self.calls += 1
        content = step(messages) if callable(step) else step
        used_tool = any(block.get("type") == "tool_use" for block in content)
        return {"model": model, "content": content, "stop_reason": "tool_use" if used_tool else "end_turn",
                "usage": {"input_tokens": 1000, "output_tokens": 100}}


def tool_use(name, arguments, call_id=None):
    """A tool call block as the API returns it. Handy for scripts."""
    return {"type": "tool_use", "id": call_id or f"call_{name}_{abs(hash(json.dumps(arguments, sort_keys=True))) % 10 ** 8}",
            "name": name, "input": arguments}
