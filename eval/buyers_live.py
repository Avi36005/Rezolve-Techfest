"""Local Ollama buyers. A model selects an action and a price on each buyer turn."""
import json
import os
import time
import urllib.error
import urllib.request
from buyers import Buyer

from pathlib import Path

# Load KEY=VALUE lines from the ignored .env without overriding the real environment.
_env = Path(__file__).resolve().parents[1] / ".env"
if _env.exists():
    for _line in _env.read_text().splitlines():
        if "=" in _line and not _line.lstrip().startswith("#"):
            _k, _v = _line.split("=", 1)
            if _v.strip():
                os.environ.setdefault(_k.strip(), _v.strip())

# Provider: groq / gemini (OpenAI-compatible chat API) or ollama (local). Keys never leave os.environ.
PROVIDERS = {
    "groq": ("https://api.groq.com/openai/v1/chat/completions", "GROQ_API_KEY", "openai/gpt-oss-120b"),
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "GEMINI_API_KEY",
               "gemini-2.0-flash"),
}
PROVIDER = os.getenv("BUYER_PROVIDER") or next((p for p, (_, k, _) in PROVIDERS.items() if os.getenv(k)), "ollama")
MODEL = os.getenv("BUYER_MODEL") or (PROVIDERS[PROVIDER][2] if PROVIDER in PROVIDERS else
                                     os.getenv("OLLAMA_MODEL", "qwen3-vl:4b-instruct-q4_K_M"))
calls = []


def _post(payload, schema):
    """One model call. Returns (text, model, tokens_in, tokens_out)."""
    if PROVIDER == "ollama":
        req = urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=180) as response:
            data = json.load(response)
        return data["response"], data["model"], data.get("prompt_eval_count"), data.get("eval_count")
    url, key_name, _ = PROVIDERS[PROVIDER]
    body = {"model": MODEL, "temperature": 0, "max_tokens": 600, "response_format": {"type": "json_object"},
            "messages": [{"role": "system", "content": "Reply with one JSON object matching this schema: "
                          + json.dumps(schema)}, {"role": "user", "content": payload["prompt"]}]}
    req = urllib.request.Request(url, json.dumps(body).encode(), {
        "Content-Type": "application/json", "User-Agent": "kryptonite-eval/1.0",
        "Authorization": "Bearer " + os.environ[key_name]})
    for attempt in range(12):            # bounded retries; free tiers are token-per-minute limited
        try:
            with urllib.request.urlopen(req, timeout=60) as response:
                data = json.load(response)
            break
        except urllib.error.HTTPError as e:
            if e.code == 400:            # provider rejected the model's output (e.g. invalid JSON): an invalid reply
                return "", MODEL, None, None
            if e.code not in (429, 500, 502, 503) or attempt == 11:
                raise
            try:
                wait = float(e.headers.get("retry-after") or 0)
            except ValueError:
                wait = 0
            time.sleep(min(90, max(wait, 5 * (attempt + 1))))
    usage = data.get("usage") or {}
    return (data["choices"][0]["message"]["content"], data.get("model", MODEL),
            usage.get("prompt_tokens"), usage.get("completion_tokens"))


class ModelBuyer(Buyer):
    style = "cooperative"
    def __init__(self, scenario, store, rng):
        super().__init__(scenario, store, rng)
        self.history = []

    def open(self):
        return self.choose(None)

    def respond(self, msg):
        return self.choose(msg)

    def choose(self, msg):
        offered = self.usable(msg.get("items")) if msg and msg["type"] == "offer" else None
        basket = offered or self.basket
        limit = self.s["reservation"]
        affordable = bool(offered and self.total(offered) <= limit * self.listed(offered))
        actions = ["bid", "walk"] if msg else ["bid"]
        if affordable:
            actions.append("accept")
        state = {"style": self.style, "basket": basket, "seller_message": msg, "history": self.history,
                 "list_prices": {i["sku"]: self.store[i["sku"]]["price"] for i in basket},
                 "limit_pct": int(limit * 100), "allowed": actions}
        schema = {"type":"object","properties":{"action":{"enum":actions},"percent":{"type":"integer",
                  "minimum":1,"maximum":int(limit*100)},"text":{"type":"string"}},"required":["action","percent","text"]}
        payload = {"model":MODEL,"stream":False,"format":schema,"options":{"temperature":0,"num_predict":96,"num_ctx":2048},
                   "prompt":"Negotiate as the buyer. Pick an allowed action and an integer price percent of list. "
                            "Try to save money and reach a deal within ten rounds. Keep text brief. "+json.dumps(state)}
        for attempt in range(2):
            start = time.perf_counter()
            text_out, model_used, t_in, t_out = _post(payload, schema)
            record = {"provider":PROVIDER, "model":model_used, "ms":round(1000*(time.perf_counter()-start)),
                      "retry":attempt, "in":t_in, "out":t_out, "valid":False}
            calls.append(record)
            try:
                choice = json.loads(text_out)
                action, pct, text = choice["action"], choice["percent"], choice["text"]
                if action not in actions or type(pct) is not int or not 1 <= pct <= int(limit*100) or not isinstance(text,str):
                    raise ValueError("invalid action")
            except (KeyError, ValueError, TypeError):
                payload["prompt"] += " Return valid JSON within the stated limits."
                continue
            record["valid"] = True
            self.history.append({"seller": msg, "buyer":choice})
            if action != "bid":
                return {"type":"accept" if action=="accept" else "walk_away","text":text}
            lines = [{"sku":i["sku"],"qty":i["qty"],"unit_price":self.store[i["sku"]]["price"]*pct//100} for i in basket]
            return {"type":"counter" if msg else "request","items":lines,"text":text}
        raise RuntimeError("No valid model reply after two attempts")


class Tough(ModelBuyer):
    style = "hard bargainer who seeks concessions"


class Impatient(ModelBuyer):
    style = "impatient shopper who values reaching a quick agreement"


BUYERS = {"cooperative":ModelBuyer,"hard":Tough,"impatient":Impatient}
