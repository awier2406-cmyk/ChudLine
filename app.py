"""CHUDLINE sports dashboard. Source attribution and freshness are explicit."""
import json, os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from engine import SPORTS, slate, game_detail, current_day, warmup
from market import view as market_view
import threading
ROOT=Path(__file__).resolve().parent

class Handler(BaseHTTPRequestHandler):
    def send_data(self, data, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type",mime)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        try: self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError): pass
    def js(self,data,status=200):
        self.send_data(json.dumps(data,allow_nan=False).encode(),"application/json; charset=utf-8",status)
    def do_GET(self):
        u=urlparse(self.path)
        if u.path=="/": return self.send_data((ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        if u.path=="/health": return self.js({"status":"ok","service":"CHUDLINE","version":"0.2.1","historical_sources":["nflverse","SportsDataverse"],"sportsbook_feed_configured":bool(os.getenv("ODDS_API_KEY"))})
        if u.path not in ("/api/slate","/api/game","/market-view"): return self.js({"error":"Not found"},404)
        q=parse_qs(u.query)
        sport=q.get("sport",["NBA"])[0]
        day=q.get("date",[current_day()])[0]
        if sport not in SPORTS: return self.js({"error":"Unknown sport"},400)
        try:
            d=datetime.strptime(day,"%Y-%m-%d").date()
            if abs((d-datetime.strptime(current_day(),"%Y-%m-%d").date()).days)>370: raise ValueError()
        except ValueError: return self.js({"error":"Date must be within 370 days of today."},400)
        try:
            if u.path=="/api/slate": result=slate(sport,day)
            else:
                gid=q.get("id",[""])[0]
                if not gid or len(gid)>40: return self.js({"error":"Missing game id"},400)
                if u.path=="/market-view": return self.send_data(market_view(sport,day,gid).encode(),"text/html; charset=utf-8")
                result=game_detail(sport,day,gid)
            return self.js(result)
        except Exception as e:
            print("Dashboard error:",type(e).__name__,str(e)[:250],flush=True)
            return self.js({"mode":"ERROR","message":"Data could not be processed. Refresh later; no missing values are estimated."},503)
if __name__=="__main__":
    threading.Thread(target=warmup,daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8000"))),Handler).serve_forever()
