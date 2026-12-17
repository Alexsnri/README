"""Simula la API de Capital.com con precios reales (Yahoo) y corre Hydra día por día.
"balance" de la cuenta incluye la ganancia abierta, como en Capital.com real."""
import os, sys, json, shutil, itertools, io, contextlib
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..")); sys.path.insert(0, os.path.join(HERE, "..", "..", "backtest"))
import pandas as pd
import hydra_capital as H
from backtest import load
D = os.environ["HYDRA_TEST_DATA"]      # carpeta con los JSON de Yahoo (backtest/download_data.py)
FILES = {"EURUSD":"EURUSDX","GBPUSD":"GBPUSDX","USDJPY":"USDJPYX","AUDUSD":"AUDUSDX","USDCAD":"USDCADX","GOLD":"GCF","SILVER":"SIF",
         "OIL_CRUDE":"CLF","US500":"GSPC","US100":"NDX","US30":"DJI","DE40":"GDAXI","BTCUSD":"BTC-USD"}
CUR = {"USDJPY":"JPY","USDCAD":"CAD","DE40":"EUR"}
DATA = {e: load(f"{D}/{f}.json") for e, f in FILES.items()}
ids = itertools.count(1)
FAIL_AFTER = {"n": None}          # para simular una corrida que se cae a la mitad
class Fake:
    today=None; cash=4000.0; pos={}; confirms={}; posts=0
    def __init__(self,*a): pass
    def bar(self, e):
        df = DATA[e]; df = df[df.index <= Fake.today]; return df.iloc[-1]
    def vpp(self, e): return 1.0 if e not in CUR else (1/self.bar(e).c if e != "DE40" else 1.1)
    def upl(self): return sum(p["dir"]*(self.bar(p["epic"]).c-p["level"])*p["size"]*p["vpp"] for p in Fake.pos.values())
    def req(self, m, path, params=None, json=None):
        parts = path.strip("/").split("/")
        if path == "/accounts":
            u = self.upl(); return {"accounts":[{"preferred":True,"balance":{"balance":Fake.cash+u,"profitLoss":u,"deposit":Fake.cash,"available":Fake.cash}}]}
        if path == "/accounts/preferences": return {}
        if path == "/accounts/topUp": Fake.cash += json["amount"]; return {}
        if parts[0] == "prices" and params and params.get("resolution") == "HOUR":
            # velas "horarias": se aproximan con las diarias desde la fecha pedida hasta hoy (incluida)
            since = pd.Timestamp(params["from"]).normalize(); df = DATA[parts[1]]
            df = df[(df.index >= since) & (df.index <= Fake.today)]
            return {"prices":[{"snapshotTimeUTC": t.strftime("%Y-%m-%dT%H:%M:%S"), "lowPrice":{"bid":r.l*0.9999,"ask":r.l*1.0001},
                               "highPrice":{"bid":r.h*0.9999,"ask":r.h*1.0001}} for t,r in df.iterrows()]}
        if parts[0] == "prices":
            df = DATA[parts[1]]; df = df[df.index < Fake.today].iloc[-1000:]
            return {"prices":[{"snapshotTimeUTC": t.strftime("%Y-%m-%dT%H:%M:%S"),
                    **{k:{"bid":v*0.9999,"ask":v*1.0001} for k,v in (("openPrice",r.o),("highPrice",r.h),("lowPrice",r.l),("closePrice",r.c))}} for t,r in df.iterrows()]}
        if parts[0] == "markets":
            e = parts[1]
            if e not in DATA: raise H.ApiError("404")
            b = self.bar(e)
            return {"instrument":{"lotSize":1,"currency":CUR.get(e,"USD")},"dealingRules":{"minDealSize":{"value":0.001},"minSizeIncrement":{"value":0.001},"maxDealSize":{"value":1e7}},
                    "snapshot":{"marketStatus":"TRADEABLE","bid":b.c*0.9999,"offer":b.c*1.0001,"decimalPlacesFactor":5}}
        if path == "/positions" and m == "GET":
            return {"positions":[{"position":{"dealId":k,"size":p["size"],"level":p["level"],"upl":p["dir"]*(self.bar(p["epic"]).c-p["level"])*p["size"]*p["vpp"],"direction":"BUY" if p["dir"]==1 else "SELL"},"market":{"epic":p["epic"]}} for k,p in Fake.pos.items()]}
        if path == "/positions" and m == "POST":
            Fake.posts += 1
            if FAIL_AFTER["n"] is not None and Fake.posts > FAIL_AFTER["n"]:
                k = f"D{next(ids)}"; b = self.bar(json["epic"])  # la orden SÍ se ejecuta, pero la corrida se cae
                Fake.pos[k] = dict(epic=json["epic"], dir=1 if json["direction"]=="BUY" else -1, size=json["size"], level=b.c, stop=json["stopLevel"], vpp=self.vpp(json["epic"]))
                raise RuntimeError("se cayó la corrida")
            b = self.bar(json["epic"]); d = 1 if json["direction"]=="BUY" else -1; k = f"D{next(ids)}"
            Fake.pos[k] = dict(epic=json["epic"], dir=d, size=json["size"], level=b.c, stop=json["stopLevel"], vpp=self.vpp(json["epic"]))
            Fake.confirms[k] = {"dealStatus":"ACCEPTED","affectedDeals":[{"dealId":k}],"level":b.c}; return {"dealReference":k}
        if parts[0] == "positions" and m == "PUT": Fake.pos[parts[1]]["stop"] = json["stopLevel"]; return {"dealReference":"x"}
        if parts[0] == "positions" and m == "DELETE":
            p = Fake.pos.pop(parts[1]); px = self.bar(p["epic"]).c
            Fake.cash += p["dir"]*(px-p["level"])*p["size"]*p["vpp"]
            Fake.confirms[parts[1]+"c"] = {"dealStatus":"ACCEPTED","level":px}; return {"dealReference":parts[1]+"c"}
        raise RuntimeError(path)
    def confirm(self, ref): return Fake.confirms[ref]
    @staticmethod
    def hit_stops():
        for k, p in list(Fake.pos.items()):
            b = Fake().bar(p["epic"])
            if (p["dir"]==1 and b.l <= p["stop"]) or (p["dir"]==-1 and b.h >= p["stop"]):
                Fake.cash += p["dir"]*(p["stop"]-p["level"])*p["size"]*p["vpp"]; del Fake.pos[k]
H.Capital = Fake
class FakeDT(H.datetime):
    @classmethod
    def now(cls, tz=None): return datetime.combine(Fake.today.date(), datetime.min.time(), tzinfo=timezone.utc) + timedelta(hours=15)
H.datetime = FakeDT
def simulate(d0, d1, state, runs_per_day=1, verbose=False):
    shutil.rmtree(state, ignore_errors=True)
    Fake.cash, Fake.pos, Fake.confirms, Fake.posts = 4000.0, {}, {}, 0
    FAIL_AFTER["n"] = None
    os.environ.update(CAPITAL_API_KEY="x", CAPITAL_IDENTIFIER="x", CAPITAL_API_PASSWORD="x", STATE_DIR=state, HYDRA_MODE="turbo")
    for day in pd.bdate_range(d0, d1):
        Fake.today = day; Fake.hit_stops()
        for _ in range(runs_per_day):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf): H.run()
            if verbose: print(buf.getvalue())
    return json.load(open(state + "/state.json"))
