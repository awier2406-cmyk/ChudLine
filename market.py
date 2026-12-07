"""Optional, authorized Odds API integration for user-facing HTML only."""
import html, json, os, re, time, threading, unicodedata
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from engine import current_day, game_detail, CT, now
KEYS={"NBA":"basketball_nba","NHL":"icehockey_nhl","NFL":"americanfootball_nfl","NCAA Football":"americanfootball_ncaaf","NCAA Basketball":"basketball_ncaab"}
BB={"player_points":"Points","player_rebounds":"Rebounds","player_assists":"Assists"}
FB={"player_pass_yds":"Passing yards","player_rush_yds":"Rushing yards","player_reception_yds":"Receiving yards"}
HK={"player_shots_on_goal":"Shots on goal","player_goals":"Goals","player_total_saves":"Saves"}
EXT_BB={"player_threes":"3-pointers made","player_steals":"Steals","player_blocks":"Blocks","player_points_rebounds_assists":"Points + rebounds + assists"}
EXT_FB={"player_pass_tds":"Passing TD","player_rush_tds":"Rushing TD","player_reception_tds":"Receiving TD","player_receptions":"Receptions","player_tackles_assists":"Tackles","player_sacks":"Sacks","player_rush_reception_tds":"Rush + receiving TD"}
EXT_HK={"player_points":"Points","player_assists":"Assists","player_blocked_shots":"Blocked shots"}
NFL_NAMES=dict(zip("ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LAC LAR LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS".split(),["Arizona Cardinals","Atlanta Falcons","Baltimore Ravens","Buffalo Bills","Carolina Panthers","Chicago Bears","Cincinnati Bengals","Cleveland Browns","Dallas Cowboys","Denver Broncos","Detroit Lions","Green Bay Packers","Houston Texans","Indianapolis Colts","Jacksonville Jaguars","Kansas City Chiefs","Los Angeles Chargers","Los Angeles Rams","Las Vegas Raiders","Miami Dolphins","Minnesota Vikings","New England Patriots","New Orleans Saints","New York Giants","New York Jets","Philadelphia Eagles","Pittsburgh Steelers","Seattle Seahawks","San Francisco 49ers","Tampa Bay Buccaneers","Tennessee Titans","Washington Commanders"]))
NHL_NAMES=dict(zip("ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH".split(),["Anaheim Ducks","Boston Bruins","Buffalo Sabres","Carolina Hurricanes","Columbus Blue Jackets","Calgary Flames","Chicago Blackhawks","Colorado Avalanche","Dallas Stars","Detroit Red Wings","Edmonton Oilers","Florida Panthers","Los Angeles Kings","Minnesota Wild","Montreal Canadiens","New Jersey Devils","Nashville Predators","New York Islanders","New York Rangers","Ottawa Senators","Philadelphia Flyers","Pittsburgh Penguins","Seattle Kraken","San Jose Sharks","St Louis Blues","Tampa Bay Lightning","Toronto Maple Leafs","Utah Mammoth","Vancouver Canucks","Vegas Golden Knights","Winnipeg Jets","Washington Capitals"]))
LOCK=threading.RLock()
EVENTS={}
ODDS={}
REMAINING=None
REQUESTS=0
MONTH=""
TTL=3600
def normalized(s):
    return re.sub(r"[^a-z0-9]","",unicodedata.normalize("NFKD",str(s)).encode("ascii","ignore").decode().lower())
def teamname(sport,g,side):
    name=g[side]
    if sport=="NFL": return NFL_NAMES.get(g[side+"_id"],name)
    if sport=="NHL": return NHL_NAMES.get(g[side+"_id"],name)
    return name
def api(path,params):
    key=os.getenv("ODDS_API_KEY","").strip()
    if not key: raise RuntimeError("key")
    url="https://api.the-odds-api.com/v4/sports/"+path+"?"+urlencode({**params,"apiKey":key})
    with urlopen(Request(url,headers={"User-Agent":"CHUDLINE dashboard"}),timeout=12) as res:
        return json.loads(res.read(8_000_000)),res.headers.get("x-requests-remaining"),res.headers.get("x-requests-last")
def data(sport,g):
    global REMAINING,REQUESTS,MONTH
    if not os.getenv("ODDS_API_KEY"): return [],"No authorized market API key configured."
    if g["date"]!=current_day() or g["final"]: return [],"Live market snapshots are available only for today's non-final events."
    mapping=BB if sport in ("NBA","NCAA Basketball") else HK if sport=="NHL" else FB
    if os.getenv("ODDS_EXPANDED_MARKETS","0")=="1":
        mapping={**mapping,**(EXT_BB if sport in ("NBA","NCAA Basketball") else EXT_HK if sport=="NHL" else EXT_FB)}
    path=KEYS[sport]
    with LOCK:
        month=datetime.now(CT).strftime("%Y-%m")
        if MONTH!=month: MONTH=month; REQUESTS=0; REMAINING=None
        cache=ODDS.get((sport,g["id"]))
        if cache and time.time()-cache[0]<TTL: return cache[1],cache[2]
        try:
            ev=EVENTS.get(path)
            if not ev or time.time()-ev[0]>600:
                payload,_,_=api(path+"/events",{})
                ev=(time.time(),payload);EVENTS[path]=ev
            home,away=normalized(teamname(sport,g,"home")),normalized(teamname(sport,g,"away"))
            matches=[]
            for x in ev[1]:
                try: day=datetime.fromisoformat(x["commence_time"].replace("Z","+00:00")).astimezone(CT).date().isoformat()
                except (ValueError,KeyError): continue
                if day==g["date"] and normalized(x.get("home_team",""))==home and normalized(x.get("away_team",""))==away: matches.append(x)
            if len(matches)!=1: return [],"No uniquely matched market event. No odds are guessed."
            budget=min(500,int(os.getenv("ODDS_MONTHLY_CREDIT_LIMIT","400")))
            if REQUESTS+len(mapping)>budget or (REMAINING is not None and REMAINING<len(mapping)):
                return (cache[1],cache[2]+" · Quota reached; cached snapshot") if cache else ([],"Free API quota reached; no additional request made.")
            # Query one event only; one region. Free plan is deliberately capped.
            payload,remaining,cost=api(path+"/events/"+matches[0]["id"]+"/odds",{"regions":"us","markets":",".join(mapping),"oddsFormat":"american"})
            REQUESTS+=int(cost or len(mapping))
            if remaining is not None: REMAINING=int(remaining)
            result=[]
            for book in payload.get("bookmakers",[]):
                for m in book.get("markets",[]):
                    metric=mapping.get(m.get("key"))
                    if not metric: continue
                    for o in m.get("outcomes",[]):
                        if o.get("description") and o.get("point") is not None and o.get("name") in ("Over","Under"):
                            result.append((str(o["description"]),metric,str(o["point"]),str(o["name"]),str(o.get("price","")),str(book.get("title","Bookmaker")),str(m.get("last_update") or book.get("last_update") or "not supplied")))
            status="Source: The Odds API · Retrieved "+now()+" · Hourly cache while this matchup is open · Remaining credits: "+str(REMAINING if REMAINING is not None else "unknown")
            # Keep a bounded view cache; never log the key or raw response.
            ODDS[(sport,g["id"])]=(time.time(),result,status)
            if len(ODDS)>80: ODDS.pop(next(iter(ODDS)))
            return result,status
        except Exception as exc:
            # Never print request URLs or exception text containing the key.
            print("Market refresh unavailable:",type(exc).__name__,flush=True)
            if cache: return cache[1],cache[2]+" · Refresh failed; older snapshot"
            return [],"Market feed unavailable. Check authorization, quota and provider coverage."
def view(sport,day,gid):
    esc=lambda x:html.escape(str(x),quote=True)
    prefix='<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="refresh" content="3600"><style>:root{color-scheme:dark}body{font:14px system-ui;background:#0b1320;color:#edf5ff;margin:10px}p{color:#a0afc3}table{border-collapse:collapse;width:100%}td,th{padding:8px;border-bottom:1px solid #27374d;text-align:left;white-space:nowrap}a{color:#8ec7ff}</style></head><body><h3>Published sportsbook player lines</h3>'
    if not os.getenv("ODDS_API_KEY"): return prefix+'<p>Not connected. The site owner can register for a free <a href="https://the-odds-api.com/" target="_blank" rel="noopener">The Odds API</a> key, then enter it as ODDS_API_KEY in Render environment settings. No passwords or keys belong in GitHub.</p></body></html>'
    detail=game_detail(sport,day,gid)
    g=detail.get("game")
    if not g: return prefix+'<p>Game source not available; no market request made.</p></body></html>'
    offers,status=data(sport,g)
    parts=[prefix,"<p>"+esc(status)+"</p>"]
    if not offers: return "".join(parts)+'<p>No market lines available for this game.</p></body></html>'
    players={}
    for p in detail.get("players",[]): players.setdefault(normalized(p["name"]),[]).append(p)
    parts.append("<div style='overflow:auto'><table><tr>"+"".join("<th>"+x+"</th>" for x in ("Player","Stat","Market line","Side","Price","Book","Model projection","Book timestamp"))+"</tr>")
    for player,metric,line,side,price,book,updated in sorted(offers,key=lambda r:(r[0],r[1],r[5],r[3]))[:600]:
        candidates=players.get(normalized(player),[])
        m=candidates[0]["projections"].get(metric) if len(candidates)==1 else None
        proj=m["mean"] if m else "—"
        parts.append("<tr>"+"".join("<td>"+esc(x)+"</td>" for x in (player,metric,line,side,price,book,proj,updated))+"</tr>")
    parts.append("</table></div><p>For information only. Market lines can change. Model projections are not guaranteed outcomes. Source: <a href='https://the-odds-api.com/' target='_blank' rel='noopener'>The Odds API</a>.</p></body></html>")
    return "".join(parts)
