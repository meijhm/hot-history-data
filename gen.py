#!/usr/bin/env python3
"""Hourly THS hot-list archive (standby channel). Writes into data/ dir
checked out from the data branch: index.json + YYYY-MM-DD.json."""
import json, os, urllib.request
from datetime import datetime, timezone, timedelta

BJ = timezone(timedelta(hours=8))
DATA = os.environ.get("DATA_DIR", "data")
URL = ("https://dq.10jqka.com.cn/fuyao/hot_list_data/out/hot_list/v1/stock"
       "?stock_type=a&type={t}&list_type=normal")

def fetch(t):
    req = urllib.request.Request(URL.format(t=t),
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    items = []
    for i, it in enumerate((d.get("data") or {}).get("stock_list") or []):
        if i >= 80:
            break
        items.append({
            "rank": i + 1, "code": it.get("code"), "name": it.get("name"),
            "heat": it.get("rate"), "pct": it.get("rise_and_fall"),
            "chg": it.get("hot_rank_chg"),
            "concepts": [c if isinstance(c,str) else c.get("name") for c in (it.get("tag") or {}).get("concept_tag") or []],
            "pop": ((it.get("tag") or {}).get("popularity_tag") or "")})
    return items

UPP = "https://zo8os358-flask-probe-test.apps-1.websson.cloud/hot_history"

def fetch_upp(date, hour, t):
    """Primary server's snapshot for this slot, so both copies are identical."""
    url = f"{UPP}?date={date}&hour={hour}&type={t}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    return d.get("items")

def main():
    now = datetime.now(BJ)
    date, hour = now.strftime("%Y-%m-%d"), now.strftime("%H")
    os.makedirs(DATA, exist_ok=True)
    path = os.path.join(DATA, date + ".json")
    day = {"date": date, "hour": {}, "day": None, "concept": {}}
    if os.path.exists(path):
        day = json.load(open(path))
    try:
        items = fetch_upp(date, hour, "hour")
    except Exception:
        items = None
    day["hour"][hour] = items if items else fetch("hour")
    day.setdefault("concept", {})
    try:
        items = fetch_upp(date, hour, "concept")
    except Exception:
        items = None
    if items:
        day["concept"][hour] = items
    if hour == "09" and not day.get("day"):
        try:
            items = fetch_upp(date, "09", "day")
        except Exception:
            items = None
        day["day"] = items if items else fetch("day")
    # backfill missing slots for today and the previous 2 days from
    # primary only (mirror stays identical; never fabricate past slots
    # from the live list). Cross-midnight gaps heal on the next run.
    for back in range(3):
        d = (now - timedelta(days=back)).strftime("%Y-%m-%d")
        last_h = int(hour) if back == 0 else 23
        if d == date:
            target, tpath = day, path
        else:
            tpath = os.path.join(DATA, d + ".json")
            target = (json.load(open(tpath)) if os.path.exists(tpath)
                      else {"date": d, "hour": {}, "day": None, "concept": {}})
        changed = False
        for h in range(last_h + 1):
            hh = f"{h:02d}"
            for kind in ("hour", "concept"):
                if hh not in target.setdefault(kind, {}):
                    try:
                        items = fetch_upp(d, hh, kind)
                    except Exception:
                        items = None
                    if items:
                        target[kind][hh] = items
                        changed = True
        if not target.get("day"):
            try:
                items = fetch_upp(d, "09", "day")
            except Exception:
                items = None
            if items:
                target["day"] = items
                changed = True
        if changed and d != date:
            json.dump(target, open(tpath, "w"), ensure_ascii=False)
    json.dump(day, open(path, "w"), ensure_ascii=False)
    dates = sorted(f[:-5] for f in os.listdir(DATA)
                   if f.endswith(".json") and f != "index.json")
    json.dump({"dates": dates}, open(os.path.join(DATA, "index.json"), "w"))
    print("archived", date, hour, "day" if day.get("day") else "")

if __name__ == "__main__":
    main()
