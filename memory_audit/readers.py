"""Three ways to get an answer: a live model, the saved answers of an earlier run, or a made-up reader.

All three are called the same way:

    text = ask(model, text_id, stage, run, system, user, effort)

`stage` names the step, for example "ask_usual" or "date_hidden". The live
client saves every answer at once in cache.jsonl, so a stopped run goes on
where it was and no answer is paid for twice. It stops when the money spent in
its folder reaches the limit.
"""
import datetime
import hashlib
import json
import os
import threading
import time
import urllib.error
import urllib.request

URL = "https://api.anthropic.com/v1/messages"
HAIKU, SONNET, OPUS = "claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"
ALIAS = {"haiku": HAIKU, "sonnet": SONNET, "opus": OPUS}
# US dollars per million tokens, input and output. Read on 27 December 2026 from
# https://platform.claude.com/docs/en/about-claude/pricing
PRICE = {HAIKU: (0.10, 0.50), SONNET: (2.00, 10.00), OPUS: (4.00, 20.00)}
# Output tokens of one call by kind of step, from the 7,000 calls of the Fed study of December 2026.
# They only feed the first cost estimate. After ten calls of a step the estimate uses what was paid.
EXPECTED_OUT = {"ask": 350, "date": 900, "mask": 1000, "rewrite": 550}


class OverBudget(Exception):
    """The dollar limit of this audit is reached."""


class Fatal(Exception):
    """The API cannot be used: wrong key, refused request, no connection."""


class NotRecorded(Exception):
    """The saved answers do not hold this step."""


def model_id(name):
    return ALIAS.get(name, name)


def api_send(model, system, user, effort, key):
    """One request to the Messages API. Returns the text and the token counts."""
    body = {"model": model, "system": system, "messages": [{"role": "user", "content": user}], "max_tokens": 16000,
            "output_config": {"effort": effort}}
    request = urllib.request.Request(URL, data=json.dumps(body).encode(), headers={
        "content-type": "application/json", "anthropic-version": "2023-06-01", "x-api-key": key})
    for attempt in range(8):
        try:
            with urllib.request.urlopen(request, timeout=600) as answer:
                r = json.loads(answer.read())
            text = "".join(b.get("text", "") for b in r["content"] if b.get("type") == "text").strip()
            return text, r["usage"]["input_tokens"], r["usage"]["output_tokens"]
        except urllib.error.HTTPError as error:
            said = error.read().decode(errors="ignore")[:400]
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


def kind_of(stage):
    """ask_usual -> ask, date_hidden -> date, mask -> mask."""
    return stage.split("_")[0]


class Live:
    """Asks a model, saves each answer in cache.jsonl, counts the money and stops at the limit."""

    def __init__(self, folder, key, max_usd, send=api_send):
        os.makedirs(folder, exist_ok=True)
        self.path, self.key, self.max_usd, self.send = os.path.join(folder, "cache.jsonl"), key, max_usd, send
        self.lock, self.saved, self.paid = threading.Lock(), {}, []        # paid: (stage, model, usd) of every saved call
        if os.path.exists(self.path):
            with open(self.path, encoding="utf-8") as f:
                for row in f:
                    try:
                        r = json.loads(row)
                    except ValueError:                    # a line that was cut when the run was stopped
                        continue
                    self.saved[r["key"]] = r["text"]
                    self.paid.append((r["stage"], r["model"], r["usd"]))
            with open(self.path, "rb") as f:
                ends_well = f.read()[-1:] in (b"", b"\n")
            if not ends_well:
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write("\n")                         # so that the next answer starts on its own line

    def total(self):
        return sum(usd for _, _, usd in self.paid)

    def mean_cost(self, stage, model):
        """What one call of this kind of step cost so far, or None if fewer than ten were made."""
        costs = [usd for s, m, usd in self.paid if kind_of(s) == kind_of(stage) and m == model]
        return sum(costs) / len(costs) if len(costs) >= 10 else None

    def has(self, model, text_id, stage, run, system, user, effort="medium"):
        return self._key(model_id(model), text_id, stage, run, system, user, effort) in self.saved

    @staticmethod
    def _key(model, text_id, stage, run, system, user, effort):
        digest = hashlib.sha256((model + effort + system + "\n###\n" + user).encode()).hexdigest()[:16]
        return f"{model}|{text_id}|{stage}|{run}|{digest}"

    def __call__(self, model, text_id, stage, run, system, user, effort="medium"):
        model = model_id(model)
        key = self._key(model, text_id, stage, run, system, user, effort)
        with self.lock:
            if key in self.saved:
                return self.saved[key]
            if self.total() >= self.max_usd:
                raise OverBudget(f"The limit of ${self.max_usd:.2f} is reached.")
        text, tokens_in, tokens_out = self.send(model, system, user, effort, self.key)
        usd = (tokens_in * PRICE[model][0] + tokens_out * PRICE[model][1]) / 1e6
        with self.lock:
            self.saved[key] = text
            self.paid.append((stage, model, usd))
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "model": model, "id": text_id, "stage": stage, "run": str(run),
                                    "in": tokens_in, "out": tokens_out, "usd": usd,
                                    "asked": f"{datetime.datetime.now():%Y-%m-%d %H:%M}", "text": text}, ensure_ascii=False) + "\n")
        return text


class Recorded:
    """The saved answers of a finished study. Asks no model and costs nothing."""

    max_usd, no_model = 0.0, True

    def __init__(self, table):
        self.table = table                                # (model, text id, stage) -> the answer as text

    def total(self):
        return 0.0

    def mean_cost(self, stage, model):
        return 0.0

    def has(self, model, text_id, stage, *rest):
        return (model_id(model), text_id, stage) in self.table

    def __call__(self, model, text_id, stage, run, system, user, effort="medium"):
        try:
            return self.table[(model_id(model), text_id, stage)]
        except KeyError:
            raise NotRecorded(f"The saved answers have no {stage} of {model} for {text_id}.")
