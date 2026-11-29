"""Local Ollama buyers. A model selects an action and a price on each buyer turn."""
import json
import os
import time
import urllib.request
from buyers import Buyer

MODEL = os.getenv("OLLAMA_MODEL", "qwen3-vl:4b-instruct-q4_K_M")
calls = []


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
            req = urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps(payload).encode(),
                                         {"Content-Type":"application/json"})
            with urllib.request.urlopen(req, timeout=180) as response:
                data = json.load(response)
            record = {"model":data["model"], "ms":round(1000*(time.perf_counter()-start)), "retry":attempt,
                      "in":data.get("prompt_eval_count"),"out":data.get("eval_count"),"valid":False}
            calls.append(record)
            try:
                choice = json.loads(data["response"])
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
