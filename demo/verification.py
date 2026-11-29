"""Check a claim about a real in-memory basket write using the merchant's configured TraceWare schema."""
import hashlib
import json
import os
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def merchant_transport():
    key = os.environ["REZOLVE_API_KEY"]
    merchant = os.environ["REZOLVE_MERCHANT_ID"]
    url = os.environ["REZOLVE_VERIFY_URL"]
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "api.rezolvelabs.com" or not parsed.path.startswith("/api/v1/"):
        raise ValueError("Use the TraceWare operation URL from your Rezolve account.")
    template = json.loads(Path(os.environ["REZOLVE_REQUEST_TEMPLATE"]).read_text())
    def send(event, claim, check_id):
        fields = {"$event_id":event["id"],"$check_id":check_id,"$session_id":event["session"],
                  "$sku":event["sku"],"$qty":event["qty"],"$claim":claim}
        def fill(obj):
            if isinstance(obj, dict):
                return {k:fill(v) for k,v in obj.items()}
            if isinstance(obj,list):
                return [fill(v) for v in obj]
            return fields.get(obj,obj)
        payload = fill(template)
        payload.setdefault("metadata",{})["merchant_id"]=merchant
        req=Request(url,json.dumps(payload).encode(),{"X-API-KEY":key,"Content-Type":"application/json"})
        for attempt in range(2):
            try:
                with build_opener(NoRedirect()).open(req,timeout=4) as resp:
                    result=json.load(resp)
                return result["decision"]
            except HTTPError as e:
                if attempt or e.code not in (429,502,503,504):
                    raise
            except (TimeoutError,URLError):
                if attempt:
                    raise
    return send


class Basket:
    def __init__(self):
        self.session=uuid.uuid4().hex
        self.lines={}
        self.records={}
        self.checks={}

    def add(self, action_id, sku, qty):
        if action_id in self.records:
            event=self.records[action_id]
            if (sku,qty)!=(event["sku"],event["qty"]):
                raise ValueError("Action ID reused for different lines")
            return event.copy()
        if type(qty) is not int or qty<1:
            raise ValueError("Positive whole quantity required")
        self.lines[sku]=self.lines.get(sku,0)+qty
        event={"id":uuid.uuid4().hex,"session":self.session,"sku":sku,"qty":qty}
        self.records[action_id]=event
        return event.copy()

    def confirm(self, action_id, claimed_qty, transport):
        event=self.records[action_id]
        text=f"Added {claimed_qty} units of {event['sku']} to the demo basket."
        check=hashlib.sha256((event["id"]+text).encode()).hexdigest()
        if check not in self.checks:
            start=time.perf_counter()
            try:
                decision=transport(event.copy(),text,check)
                if decision not in ("PASS","WARN","BLOCK","REGENERATE"):
                    decision="UNKNOWN"
            except (OSError,ValueError,KeyError,TypeError):
                decision="UNAVAILABLE"
            self.checks[check]={"decision":decision,"event":event,"check_id":check,"claimed_qty":claimed_qty,
                                "latency_ms":round(1000*(time.perf_counter()-start),2),
                                "message":text if decision=="PASS" and claimed_qty==event["qty"] else ""}
        return self.checks[check]


def live_check():
    try:
        send=merchant_transport()
    except (KeyError, ValueError, OSError) as e:
        raise SystemExit(f"Pending merchant configuration: {e}")
    basket=Basket()
    basket.add("demo-action","S012",2)
    results=[basket.confirm("demo-action",q,send) for q in (2,3)]
    path=Path(__file__).resolve().parents[1]/"outputs/sponsor.json"
    path.write_text(json.dumps(results,indent=2))
    if not results[0]["message"] or results[1]["decision"] not in ("WARN","BLOCK","REGENERATE"):
        raise SystemExit("Sponsor mismatch or match remains unverified; inspect outputs/sponsor.json.")
