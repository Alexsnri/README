"""
Descarga los precios diarios (Yahoo Finance) de los 13 mercados de Hydra, desde 2005 hasta hoy.

Uso: python download_data.py <carpeta_destino>
"""
import os, sys, time, urllib.request

TICKERS = {"EURUSDX": "EURUSD=X", "GBPUSDX": "GBPUSD=X", "USDJPYX": "USDJPY=X", "AUDUSDX": "AUDUSD=X",
           "USDCADX": "USDCAD=X", "GCF": "GC=F", "SIF": "SI=F", "CLF": "CL=F", "GSPC": "^GSPC", "NDX": "^NDX",
           "DJI": "^DJI", "GDAXI": "^GDAXI", "BTC-USD": "BTC-USD"}

folder = sys.argv[1]
os.makedirs(folder, exist_ok=True)
end = int(time.time())
for name, ticker in TICKERS.items():
    url = f"https://query2.finance.yahoo.com/v8/finance/chart/{ticker}?period1=1104537600&period2={end}&interval=1d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for attempt in range(4):
        try:
            data = urllib.request.urlopen(req, timeout=60).read()
            break
        except Exception as e:
            if attempt == 3:
                sys.exit(f"No pude bajar {ticker}: {e}")
            time.sleep(3 * (attempt + 1))
    open(os.path.join(folder, name + ".json"), "wb").write(data)
    print(f"{ticker}: {len(data):,} bytes")
    time.sleep(1)
