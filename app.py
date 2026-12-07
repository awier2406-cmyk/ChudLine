"""CHUDLINE demo server. No sports-data provider is connected."""
import json
import os
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SPORTS = ["NBA", "NHL", "NFL", "NCAA Football", "NCAA Basketball"]
EXAMPLES = {
 "NBA": {"Points":[18,24,20,27,22],"Rebounds":[5,7,4,6,8],"Assists":[4,7,5,6,8]},
 "NHL": {"Goals":[0,1,0,2,0],"Assists":[1,0,2,0,1],"Shots":[3,4,2,5,4]},
 "NFL": {"Rushing yards":[62,85,41,110,73],"Receiving yards":[12,24,9,16,28],"Touchdowns":[0,1,0,2,1]},
 "NCAA Football": {"Passing yards":[215,267,198,301,242],"Passing touchdowns":[1,3,2,4,2],"Rushing yards":[12,31,20,8,25]},
 "NCAA Basketball": {"Points":[15,21,18,24,17],"Rebounds":[6,9,7,5,8],"Assists":[3,4,2,6,5]}
}

def slate(sport, date, demo):
    if demo:
        return {"mode":"DEMO","sport":sport,"date":date,"updated":None,"games":[{"id":"demo","away":"Example Away","home":"Example Home","start":"Illustrative only","weather":"Not supplied","players":[{"name":"Synthetic example player","status":"UNKNOWN","recent":EXAMPLES[sport],"opponent_history":None,"injury":None}]}]}
    path = ROOT / "data" / "live_snapshot.json"
    if path.exists():
        try:
            snap = json.loads(path.read_text(encoding="utf-8"))
            if snap.get("sport")==sport and snap.get("date")==date and snap.get("source") and snap.get("updated") and isinstance(snap.get("games"),list):
                return {**snap,"mode":"SNAPSHOT"}
        except (OSError, ValueError, TypeError):
            pass
    return {"mode":"UNAVAILABLE","sport":sport,"date":date,"updated":None,"games":[]}

class Handler(BaseHTTPRequestHandler):
    def send_data(self, content, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        self.wfile.write(content)
    def send_json(self, data, status=200):
        self.send_data(json.dumps(data).encode(), "application/json; charset=utf-8", status)
    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/":
            self.send_data((ROOT/"index.html").read_bytes(),"text/html; charset=utf-8")
        elif url.path == "/health":
            self.send_json({"status":"ok","service":"CHUDLINE","live_feed_configured":(ROOT/"data"/"live_snapshot.json").exists()})
        elif url.path == "/api/slate":
            q = parse_qs(url.query)
            sport = q.get("sport",["NBA"])[0]
            day = q.get("date",[datetime.now(ZoneInfo("America/Chicago")).date().isoformat()])[0]
            if sport not in SPORTS:
                return self.send_json({"error":"Unsupported sport"},400)
            try:
                datetime.strptime(day,"%Y-%m-%d")
            except ValueError:
                return self.send_json({"error":"Invalid date"},400)
            self.send_json(slate(sport,day,q.get("demo",["0"])[0]=="1"))
        else:
            self.send_json({"error":"Not found"},404)

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0",int(os.environ.get("PORT","8000"))),Handler).serve_forever()
