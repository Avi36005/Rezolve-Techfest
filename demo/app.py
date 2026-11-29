"""Local judge console. All buyer text is rendered with textContent in the client."""
import json
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/"kit/ps2-selling-to-machines")]
from harness import load_store,load_policy
from seller import Seller

def rows(name):
    return [json.loads(line) for line in (ROOT/"outputs"/name).read_text(encoding="utf8").splitlines()]

def replay():
    st,po=load_store(),load_policy()
    baseline,champ=rows("baseline.jsonl"),rows("default.jsonl")
    data=[]
    for a,b in zip(baseline,champ):
        assert a["id"]==b["id"]
        s=Seller(st,po)
        for r in (a,b):
            r["profit"]=s.catalog.profit(r["deal"] or [])
        history=b["transcript"]
        for i,m in enumerate(history):
            if m["from"]=="seller":
                out=s.respond(history[i-1])
                assert (out["type"],out.get("items"))==(m["type"],m.get("items"))
                m["estimates"]=s.trace[-1].get("estimates",{})
        data.append({"baseline":a,"champion":b})
    return sorted(data,key=lambda x:(not x["baseline"]["deal"] and bool(x["champion"]["deal"]),
                                     x["champion"]["score"]-x["baseline"]["score"]),reverse=True)


def simulate(messages):
    if not isinstance(messages,list) or not 1<=len(messages)<=11:
        raise ValueError("Send one to eleven buyer turns.")
    s=Seller(load_store(),load_policy())
    last=None
    for i,msg in enumerate(messages,1):
        if not isinstance(msg,dict):
            raise ValueError("Expected an object.")
        if msg.get("type")=="accept" and last and last["type"]=="offer":
            return {"type":"deal","items":last["items"],"profit":s.catalog.profit(last["items"])}
        if i>10:
            return {"type":"deadlock"}
        last=s.respond(dict(msg,round=i))
        if last["type"]=="accept":
            return dict(last,items=msg["items"],profit=s.catalog.profit(msg["items"]))
        if last["type"]=="walk_away":
            return last
    return dict(last,estimates=s.trace[-1].get("estimates",{}))


def serve(port=8765):
    data=replay()
    class Handler(BaseHTTPRequestHandler):
        def send(self,data,kind="application/json",status=200):
            content=data if isinstance(data,bytes) else json.dumps(data).encode()
            self.send_response(status)
            self.send_header("Content-Type",kind)
            self.send_header("Content-Length",str(len(content)))
            self.end_headers()
            self.wfile.write(content)
        def do_GET(self):
            if self.path=="/":
                self.send((ROOT/"demo/index.html").read_bytes(),"text/html; charset=utf-8")
            elif self.path=="/cases":
                self.send(data)
            elif self.path=="/catalog":
                cat=Seller(load_store(),load_policy()).catalog
                self.send([dict(sku=k,name=v["name"],category=v["category"],list_price=v["price"],floor=cat.floor(k),
                                stock=v["stock"]) for k,v in cat.store.items()])
            else:
                self.send_error(404)
        def do_POST(self):
            if self.path!="/bid":
                return self.send_error(404)
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=32000:
                    raise ValueError("Request too large or missing.")
                self.send(simulate(json.loads(self.rfile.read(n))))
            except (ValueError,TypeError,KeyError) as e:
                self.send({"error":str(e)},status=400)
    server=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    print(f"Judge console at http://127.0.0.1:{server.server_port}",flush=True)
    server.serve_forever()

if __name__=="__main__":
    serve(int(sys.argv[1]) if len(sys.argv)>1 else 8765)
