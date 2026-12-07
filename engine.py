"""Open-data ingestion, matchup form and empirical simulation.

Sources: nflverse and SportsDataverse CC BY 4.0; only factual schedules and
statistics are used. No logos, premium articles, sportsbook odds or credentials
are taken from ESPN/CBS/SportsLine. Source files are cached on ephemeral disk.
"""
import csv, gzip, hashlib, json, math, os, re, threading, time, tempfile
from collections import defaultdict, OrderedDict
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
import numpy as np

SPORTS=("NBA","NHL","NFL","NCAA Football","NCAA Basketball")
CT=ZoneInfo("America/Chicago")
ET=ZoneInfo("America/New_York")
SD="https://github.com/sportsdataverse/sportsdataverse-data/releases/download/"
NFL="https://github.com/nflverse/nflverse-data/releases/download/"
CACHE=Path(tempfile.gettempdir())/"chudline-v2"; CACHE.mkdir(exist_ok=True)
LOCK=threading.RLock()
FETCH_SLOTS=threading.BoundedSemaphore(2)
FILES={}
DETAILS=OrderedDict()
MAX_FILE=180_000_000
MISSING={"","na","nan","null","none","n/a","--","-"}

def current_day(): return datetime.now(CT).date().isoformat()
def now(): return datetime.now(timezone.utc).isoformat()
def pick(r,*keys,default=""):
    for k in keys:
        v=r.get(k)
        if v is not None and str(v).strip().lower() not in MISSING:
            return str(v).strip()
    return default
def number(r,*keys):
    try:
        v=float(pick(r,*keys))
        return v if math.isfinite(v) else None
    except (TypeError,ValueError): return None
def yes(v): return str(v).strip().lower() in ("true","t","1","yes")
def season(sport,day):
    y,m=int(day[:4]),int(day[5:7])
    if sport in ("NFL","NCAA Football"): return y-1 if m<=2 else y
    return y+1 if m>=8 else y
def date_time(raw, fallback=""):
    try:
        if len(raw)<=10:
            return raw[:10], "Time unavailable"
        d=datetime.fromisoformat(raw.replace("Z","+00:00"))
        if d.tzinfo is None: d=d.replace(tzinfo=timezone.utc)
        d=d.astimezone(CT)
        return d.date().isoformat(),d.strftime("%I:%M %p CT").lstrip("0")
    except (TypeError,ValueError): return fallback[:10] or raw[:10], "Time unavailable"
def namekey(s): return re.sub(r"[^a-z0-9]","",s.lower())

def fetch_worker(url, record, dest):
    with FETCH_SLOTS:
        temp=dest.with_suffix(".part")
        try:
            req=Request(url,headers={"User-Agent":"Chudline/0.2 public open-data research dashboard"})
            size=0
            with urlopen(req,timeout=35) as res, open(temp,"wb") as out:
                modified=res.headers.get("Last-Modified")
                while True:
                    chunk=res.read(65536)
                    if not chunk: break
                    size+=len(chunk)
                    if size>MAX_FILE: raise ValueError("Source file exceeds safe size")
                    out.write(chunk)
            if not size: raise ValueError("Empty dataset")
            opener=gzip.open if url.endswith(".gz") else open
            with opener(temp,"rt",encoding="utf-8-sig",newline="") as f:
                hdr=next(csv.reader(f),[])
                if len(hdr)<3: raise ValueError("Not a CSV dataset")
            os.replace(temp,dest)
            with LOCK: record.update(path=str(dest),checked=now(),modified=modified,success=time.time(),error=None)
        except Exception as e:
            try: temp.unlink(missing_ok=True)
            except OSError: pass
            with LOCK: record["error"]=type(e).__name__
            print("Source refresh failed",url,type(e).__name__,flush=True)
        finally:
            with LOCK: record.update(busy=False,attempt=time.time())

def source_file(url,ttl):
    """Return cached file immediately and refresh in background when stale."""
    with LOCK:
        record=FILES.setdefault(url,{"path":None,"busy":False,"attempt":0,"success":0,"error":None})
        elapsed=time.time()-record["success"]
        if not record["busy"] and elapsed>=ttl and time.time()-record["attempt"]>60:
            record["busy"]=True
            dest=CACHE/(hashlib.sha256(url.encode()).hexdigest()+(".csv.gz" if url.endswith(".gz") else ".csv"))
            threading.Thread(target=fetch_worker,args=(url,record,dest),daemon=True).start()
        return dict(record)

def rows(meta):
    if not meta.get("path"): return
    opener=gzip.open if meta["path"].endswith(".gz") else open
    with opener(meta["path"],"rt",encoding="utf-8-sig",newline="") as f:
        for r in csv.DictReader(f):
            yield r
def info(meta,label):
    return {"dataset":label,"retrieved":meta.get("checked"),"source_modified":meta.get("modified"),"refreshing":meta.get("busy",False),"error":meta.get("error")}
def urls(sport,day):
    y=season(sport,day)
    if sport=="NFL":
        return NFL+"schedules/games.csv",NFL+f"stats_player/stats_player_week_{y}.csv",NFL+f"rosters/roster_{y}.csv",NFL+f"injuries/injuries_{y}.csv"
    if sport=="NBA":
        return SD+f"espn_nba_schedules/nba_schedule_{y}.csv",SD+f"espn_nba_player_boxscores/player_box_{y}.csv",SD+f"espn_nba_rosters/rosters_{y}.csv",None
    if sport=="NCAA Basketball":
        return SD+f"espn_mens_college_basketball_schedules/mbb_schedule_{y}.csv",SD+f"espn_mens_college_basketball_player_boxscores/player_box_{y}.csv",SD+f"espn_mens_college_basketball_rosters/rosters_{y}.csv",None
    if sport=="NHL":
        return SD+f"nhl_schedules/nhl_schedule_{y}.csv",SD+f"nhl_player_boxscores/player_box_{y}.csv",SD+f"nhl_rosters/rosters_{y}.csv",None
    return SD+f"cfb_schedules/cfb_schedules_{y}.csv.gz",SD+f"espn_cfb_player_box/player_box_{y}.csv",SD+f"espn_cfb_rosters/roster_{y}.csv",None

def schedule(sport,meta):
    games={}
    for r in rows(meta):
        gid=pick(r,"game_id","id")
        if not gid: continue
        if sport=="NFL":
            raw=pick(r,"gameday")
            home=pick(r,"home_team"); away=pick(r,"away_team")
            day=raw[:10]; start=pick(r,"gametime")
            try:
                start=datetime.fromisoformat(day+"T"+start).replace(tzinfo=ET).astimezone(CT).strftime("%I:%M %p CT").lstrip("0")
            except ValueError: start="Time unavailable"
            hn,an=home,away
            hs,as_=number(r,"home_score"),number(r,"away_score")
            final=hs is not None and as_ is not None and day<current_day()
            # nflverse schedule supplies completed scores; same-day scores aren't assumed final.
            status="Final" if final else "Scheduled / status unconfirmed"
            weather=[]
            roof=pick(r,"roof")
            if roof: weather.append("Roof: "+roof)
            temp,wind=number(r,"temp"),number(r,"wind")
            if temp is not None: weather.append(f"{temp:g}°F (source observation)")
            if wind is not None: weather.append(f"Wind {wind:g} mph (source observation)")
            weather=" · ".join(weather) or "Forecast not connected"
        elif sport=="NHL":
            raw=pick(r,"game_time","start_time_utc","game_date")
            day,start=date_time(raw,pick(r,"game_date"))
            home=pick(r,"home_team_abbr","home_team_abbrev","home_team")
            away=pick(r,"away_team_abbr","away_team_abbrev","away_team")
            hn=pick(r,"home_team_name",default=home); an=pick(r,"away_team_name",default=away)
            hs,as_=number(r,"home_score"),number(r,"away_score")
            status=pick(r,"game_state",default="Status unknown")
            final=status.upper() in ("FINAL","OFF","COMPLETED") and hs is not None and as_ is not None
            weather="Indoor (typical NHL venue)"
        else:
            raw=pick(r,"start_date","date","game_date","game_date_time")
            day,start=date_time(raw)
            home=pick(r,"home_id","home_team_id"); away=pick(r,"away_id","away_team_id")
            hn=pick(r,"home_display_name","home_team","home_team_name","home_name",default=home)
            an=pick(r,"away_display_name","away_team","away_team_name","away_name",default=away)
            hs,as_=number(r,"home_score","home_points"),number(r,"away_score","away_points")
            status=pick(r,"status_type_detail","status_type_description","status","status_type_name",default="Status unknown")
            final=(yes(pick(r,"status_type_completed","completed")) or status.upper() in ("FINAL","STATUS_FINAL")) and hs is not None and as_ is not None
            weather="Indoor (typical basketball venue)" if sport!="NCAA Football" else "Forecast not connected"
        if not home or not away or not day or len(day)!=10: continue
        games[gid]={"id":gid,"date":day,"home_id":home,"away_id":away,"home":hn,"away":an,"start":start,"status":status,"final":final,"home_score":hs if final else None,"away_score":as_ if final else None,"venue":pick(r,"stadium","venue","venue_full_name"),"weather":weather,"week":pick(r,"week"),"season":pick(r,"season")}
    return games
def forms(games,team,day):
    past=[]
    for g in games.values():
        if not g["final"] or g["date"]>=day or team not in (g["home_id"],g["away_id"]): continue
        home=team==g["home_id"]; scored=g["home_score" if home else "away_score"]; allowed=g["away_score" if home else "home_score"]
        past.append({"date":g["date"],"opponent":g["away" if home else "home"],"result":"W" if scored>allowed else "L" if scored<allowed else "T","score":scored,"allowed":allowed})
    return sorted(past,key=lambda x:x["date"],reverse=True)[:5]

def slate(sport,day):
    su,_,_,_=urls(sport,day)
    meta=source_file(su,300 if sport=="NFL" else 900)
    out={"sport":sport,"date":day,"source":"nflverse" if sport=="NFL" else "SportsDataverse","source_info":[info(meta,"Schedule")],"games":[],"mode":"LOADING" if meta.get("busy") else "UNAVAILABLE","odds_configured":bool(os.getenv("ODDS_API_KEY"))}
    if not meta.get("path"): return out
    sched=schedule(sport,meta)
    if not sched:
        out.update(mode="UNAVAILABLE",message="Schedule schema could not be validated."); return out
    out["mode"]="DATA"
    for g in sorted((g for g in sched.values() if g["date"]==day),key=lambda g:g["id"]):
        out["games"].append({**g,"home_form":forms(sched,g["home_id"],day),"away_form":forms(sched,g["away_id"],day)})
    return out

BB={"Points":("points",),"Rebounds":("rebounds","total_rebounds"),"Assists":("assists",),"3-pointers made":("three_point_field_goals_made",),"Steals":("steals",),"Blocks":("blocks",),"Turnovers":("turnovers",)}
HK={"Goals":("goals",),"Assists":("assists",),"Points":("points",),"Shots on goal":("shots_on_goal",),"Blocked shots":("blocked_shots",),"Hits":("hits",),"Saves":("saves",),"Goals against":("goals_against",)}
FB={"Passing yards":("passing_yards",),"Passing TD":("passing_tds","passing_touchdowns"),"Rushing yards":("rushing_yards",),"Rushing TD":("rushing_tds","rushing_touchdowns"),"Receiving yards":("receiving_yards",),"Receiving TD":("receiving_tds","receiving_touchdowns"),"Receptions":("receptions",),"Tackles":("def_tackles","total_tackles"),"Sacks":("def_sacks","sacks")}
def stats_values(r,kind):
    mapping=BB if kind in ("NBA","NCAA Basketball") else HK if kind=="NHL" else FB
    out={k:v for k,cols in mapping.items() if (v:=number(r,*cols)) is not None}
    if kind in ("NBA","NCAA Basketball") and all(k in out for k in ("Points","Rebounds","Assists")):
        out["Points + rebounds + assists"]=out["Points"]+out["Rebounds"]+out["Assists"]
    if kind in ("NFL","NCAA Football") and all(k in out for k in ("Rushing TD","Receiving TD")):
        out["Rush + receiving TD"]=out["Rushing TD"]+out["Receiving TD"]
    return out

def identities(sport,r):
    if sport=="NFL":
        return pick(r,"player_id","gsis_id"),pick(r,"team","recent_team"),pick(r,"player_display_name","full_name","player_name"),pick(r,"position")
    if sport=="NHL":
        return pick(r,"player_id","id"),pick(r,"team_abbrev","team_abbr","team","team_abbreviation"),pick(r,"player_name","full_name","name"),pick(r,"position","position_code")
    return pick(r,"athlete_id","player_id","id"),pick(r,"team_id"),pick(r,"athlete_display_name","athlete_name","full_name","player_name","display_name"),pick(r,"athlete_position_abbreviation","position_abbreviation","position","position_name")

@lru_cache(maxsize=4096)
def simulation(vals):
    # Actual one million independently sampled historical-game indices.
    # Equivalent to a recent-game empirical predictive distribution, not calibrated.
    seed=int.from_bytes(hashlib.sha256(repr(vals).encode()).digest()[:8],"big")
    rng=np.random.default_rng(seed)
    index=rng.integers(0,len(vals),size=1_000_000,dtype=np.uint8)
    counts=np.bincount(index,minlength=len(vals))
    ordered=sorted(zip(vals,counts),key=lambda x:x[0])
    def quantile(p):
        target=int((len(index)-1)*p); total=0
        for value,count in ordered:
            total+=int(count)
            if total>target: return float(value)
        return float(ordered[-1][0])
    return {"mean":round(float(np.dot(np.array(vals,dtype=float),counts)/len(index)),2),"p10":quantile(.1),"p90":quantile(.9),"trials":int(len(index)),"n":len(vals),"distribution":[[float(v),int(c)] for v,c in ordered]}

def game_detail(sport,day,gid):
    su,pu,ru,iu=urls(sport,day)
    sm=source_file(su,300 if sport=="NFL" else 900)
    if not sm.get("path"): return {"mode":"LOADING" if sm.get("busy") else "UNAVAILABLE","source_info":[info(sm,"Schedule")]}
    games=schedule(sport,sm); g=games.get(gid)
    if not g or g["date"]!=day: return {"mode":"UNAVAILABLE","message":"Game is not in this schedule."}
    pm=source_file(pu,1800); rm=source_file(ru,3600) if ru else {}; im=source_file(iu,1800) if iu else {}
    metas=[info(sm,"Schedule"),info(pm,"Player box scores"),info(rm,"Season roster")]
    if iu: metas.append(info(im,"NFL injury report"))
    out={"mode":"DATA" if pm.get("path") else "LOADING" if pm.get("busy") else "UNAVAILABLE","game":g,"players":[],"source_info":metas,"roster_note":"Season rosters or recent participants, not confirmed game-day active lists.","model":"Recent-game empirical bootstrap; one million draws per eligible statistic, at least 3 observed games; not opponent-, injury-, minutes- or weather-adjusted, not backtested."}
    if not pm.get("path"): return out
    # Cache the derived view by versions of every input file. Preserve freshness metadata.
    key=(sport,day,gid,*(m.get("success",0) for m in (sm,pm,rm,im)))
    with LOCK:
        if key in DETAILS:
            DETAILS.move_to_end(key); return {**DETAILS[key],"source_info":metas}
    teams={g["home_id"],g["away_id"]}
    roster={}
    # Latest team assignments among roster rows. For NFL choose latest update or row.
    for r in rows(rm):
        pid,t,n,pos=identities(sport,r)
        if pid and t in teams and n:
            roster[pid]={"name":n,"team":t,"position":pos,"origin":"Season roster"}
    candidates=set(roster)
    latest={}
    for r in rows(pm):
        pid,t,n,pos=identities(sport,r)
        game=games.get(pick(r,"game_id"))
        d=game["date"] if game else pick(r,"game_date")[:10]
        if not pid or not t or not d or d>=day: continue
        if game and not game["final"]: continue
        if pid not in latest or d>=latest[pid][0]: latest[pid]=(d,t,n,pos)
        if t in teams: candidates.add(pid)
    for pid,(d,t,n,pos) in latest.items():
        if pid in roster: continue
        if t in teams and pid in candidates:
            roster[pid]={"name":n or pid,"team":t,"position":pos,"origin":"Recent participant; roster unconfirmed"}
    # Merge college football category rows per athlete/game and keep only real observations.
    history=defaultdict(dict)
    for r in rows(pm):
        pid,t,n,pos=identities(sport,r)
        if pid not in roster: continue
        gid2=pick(r,"game_id"); game=games.get(gid2)
        if not game or not game["final"] or game["date"]>=day: continue
        if t not in (game["home_id"],game["away_id"]): continue
        if yes(pick(r,"did_not_play","dnp")): continue
        if sport in ("NBA","NCAA Basketball"):
            mins=pick(r,"minutes")
            if mins in ("0","0.0","0:00","00:00"): continue
        vals=stats_values(r,sport)
        if not vals: continue
        opp=game["away_id"] if t==game["home_id"] else game["home_id"]
        opname=game["away"] if t==game["home_id"] else game["home"]
        entry=history[pid].setdefault(gid2,{"date":game["date"],"opponent_id":opp,"opponent":opname,"stats":{}})
        entry["stats"].update(vals)
    injuries={}
    for r in rows(im):
        if pick(r,"week")!=g["week"] or pick(r,"team") not in teams: continue
        pid=pick(r,"gsis_id","player_id")
        status=pick(r,"report_status")
        if status and pid:
            injuries[pid]={"status":status,"description":pick(r,"report_primary_injury","report_secondary_injury"),"updated":pick(r,"date_modified")}
    for pid,p in roster.items():
        logs=sorted(history[pid].values(),key=lambda v:v["date"],reverse=True)
        last=logs[:5]; opp=g["away_id"] if p["team"]==g["home_id"] else g["home_id"]
        h2h=[x for x in logs if x["opponent_id"]==opp][:5]
        injury=injuries.get(pid)
        metrics={}
        keys=set().union(*(x["stats"].keys() for x in last)) if last else set()
        for k in sorted(keys):
            vals=tuple(x["stats"][k] for x in last if k in x["stats"])
            # Don't display irrelevant zero-only football categories for players.
            if sport in ("NFL","NCAA Football") and not any(v!=0 for v in vals): continue
            if len(vals)>=3 and not (injury and injury["status"].lower()=="out"):
                metrics[k]=simulation(vals)
        out["players"].append({**p,"id":pid,"availability":injury["status"] if injury else "UNKNOWN","injury":injury,"last_five":last,"opponent_games":h2h,"projections":metrics})
    out["players"].sort(key=lambda p:(p["team"],not bool(p["projections"]),p["name"]))
    out["simulation_count"]=sum(m["trials"] for p in out["players"] for m in p["projections"].values())
    with LOCK:
        DETAILS[key]=out
        while len(DETAILS)>10: DETAILS.popitem(last=False)
    return out


def warmup():
    """Validate the simulation and prefetch a small default slate on startup."""
    try:
        test=simulation((1.,2.,3.,4.,5.))
        assert test["trials"]==1_000_000 and sum(c for _,c in test["distribution"])==1_000_000 and 2.98<test["mean"]<3.02
        print("CHUDLINE self-test: 1,000,000 simulation draws validated.",flush=True)
        day=current_day()
        for sport in ("NBA","NFL"):
            stop=time.monotonic()+65
            while time.monotonic()<stop:
                d=slate(sport,day)
                if d["mode"]=="DATA":
                    print("CHUDLINE warmup:",sport,"schedule games",len(d["games"]),flush=True)
                    if d["games"]:
                        gid=d["games"][0]["id"]
                        while time.monotonic()<stop:
                            g=game_detail(sport,day,gid)
                            if g["mode"]=="DATA" and g["players"]:
                                print("CHUDLINE warmup:",sport,"players",len(g["players"]),"simulated draws",g.get("simulation_count",0),flush=True)
                                break
                            if g["mode"]=="UNAVAILABLE": break
                            time.sleep(3)
                    break
                if d["mode"]=="UNAVAILABLE": break
                time.sleep(3)
    except Exception as exc:
        print("CHUDLINE warmup could not complete:",type(exc).__name__,flush=True)
