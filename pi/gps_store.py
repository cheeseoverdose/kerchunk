# gps_store.py - the radio's GPS data as the Pi keeps it: every track point, waypoint and course copied from the
# radio (radio_link.py writes them), a summary of each day walked, and GPX files made from them (tramper_pi.py serves
# them). One SQLite file, /var/lib/tramper-pi/gps/gps.db; the Pi keeps what the radio has deleted or written over.
#
# Positions are kept as the radio gives them: integers in 10^-7 degree, heights in meters, times in Unix seconds.
# Days are the Pi's local days (install.sh sets New Zealand time).

import json
import math
import os
import sqlite3
import time
from xml.sax.saxutils import escape

DEFAULT_PATH = os.environ.get("TRAMPER_GPS_DB", "/var/lib/tramper-pi/gps/gps.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS points (
    t INTEGER NOT NULL, lat INTEGER NOT NULL, lon INTEGER NOT NULL, alt INTEGER, seg INTEGER NOT NULL,
    PRIMARY KEY (t, lat, lon)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS waypoints (
    t INTEGER NOT NULL, lat INTEGER NOT NULL, lon INTEGER NOT NULL, name TEXT NOT NULL,
    number INTEGER, alt INTEGER, symbol INTEGER, first_seen REAL, last_seen REAL, on_radio INTEGER,
    PRIMARY KEY (t, lat, lon, name)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS courses (
    name TEXT NOT NULL, points TEXT NOT NULL, number INTEGER, last_seen REAL, on_radio INTEGER,
    PRIMARY KEY (name, points)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS days (
    day TEXT PRIMARY KEY, points INTEGER, segs INTEGER, first_t INTEGER, last_t INTEGER, dist_m REAL,
    up_m REAL, down_m REAL, min_lat INTEGER, max_lat INTEGER, min_lon INTEGER, max_lon INTEGER,
    min_alt INTEGER, max_alt INTEGER);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""

SYMBOLS = {1: "Target", 2: "Shot"}


def distance_m(lat1, lon1, lat2, lon2):
    """Meters between two points in 10^-7 degree (a flat earth is plenty at a track's spacing)"""
    k = math.pi / 180e7
    x = (lon2 - lon1) * k * math.cos((lat1 + lat2) / 2 * k)
    y = (lat2 - lat1) * k
    return 6371000.0 * math.hypot(x, y)


def local_day(t):
    return time.strftime("%Y-%m-%d", time.localtime(t))


def day_span(day):
    """The Unix seconds a local day starts and ends at"""
    y, m, d = (int(x) for x in day.split("-"))
    start = time.mktime((y, m, d, 0, 0, 0, 0, 0, -1))
    end = time.mktime((y, m, d + 1, 0, 0, 0, 0, 0, -1))
    return int(start), int(end)


class Store:
    def __init__(self, path=DEFAULT_PATH):
        folder = os.path.dirname(path)
        if folder:
            os.makedirs(folder, exist_ok=True)
        self.db = sqlite3.connect(path, timeout=10, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=NORMAL")
        self.db.executescript(SCHEMA)
        self.db.commit()

    def close(self):
        self.db.close()

    # --- meta: the copy's place on each radio, and the like ---
    def get(self, key, default=None):
        row = self.db.execute("SELECT v FROM meta WHERE k = ?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    def put(self, key, value):
        self.db.execute("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", (key, json.dumps(value)))
        self.db.commit()

    # --- writing (radio_link.py) ---
    def add_points(self, pts):
        """Track points from the radio, oldest first (dicts: lat, lon in degrees, time Unix seconds, alt, seg).
        Points the Pi has already are left as they are. Returns how many were new"""
        if not pts:
            return 0
        rows = [(p["time"] or 0, round(p["lat"] * 1e7), round(p["lon"] * 1e7), p["alt"], 1 if p["seg"] else 0)
                for p in pts]
        before = self.db.total_changes
        self.db.executemany("INSERT OR IGNORE INTO points (t, lat, lon, alt, seg) VALUES (?, ?, ?, ?, ?)", rows)
        new = self.db.total_changes - before
        for day in sorted({local_day(r[0]) for r in rows if r[0]}):
            self._summarize(day)
        self.db.commit()
        return new

    def _summarize(self, day):
        start, end = day_span(day)
        rows = self.db.execute("SELECT t, lat, lon, alt, seg FROM points WHERE t >= ? AND t < ? ORDER BY t",
                               (start, end)).fetchall()
        if not rows:
            self.db.execute("DELETE FROM days WHERE day = ?", (day,))
            return
        dist = up = down = 0.0
        segs = 0
        prev = None
        smooth = None
        for t, lat, lon, alt, seg in rows:
            new_seg = prev is None or seg or t - prev[0] > 600
            segs += 1 if new_seg else 0
            if not new_seg:
                dist += distance_m(prev[1], prev[2], lat, lon)
            if alt is not None:
                if smooth is None or new_seg:
                    smooth = float(alt)
                else:   # GPS heights wander: count climbs and descents of 10 m or more from a smoothed height
                    if alt - smooth >= 10:
                        up += alt - smooth
                        smooth = float(alt)
                    elif smooth - alt >= 10:
                        down += smooth - alt
                        smooth = float(alt)
            prev = (t, lat, lon)
        lats = [r[1] for r in rows]
        lons = [r[2] for r in rows]
        alts = [r[3] for r in rows if r[3] is not None]
        self.db.execute("INSERT OR REPLACE INTO days VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (day, len(rows), segs, rows[0][0], rows[-1][0], dist, up, down, min(lats), max(lats),
                         min(lons), max(lons), min(alts) if alts else None, max(alts) if alts else None))

    def set_waypoints(self, wpts, now=None):
        """The radio's waypoints now (dicts as rfoundry_debug's): new ones added, every one seen marked on the radio,
        the rest kept and marked gone from it"""
        now = now or time.time()
        self.db.execute("UPDATE waypoints SET on_radio = 0")
        for w in wpts:
            key = (w["time"] or 0, round(w["lat"] * 1e7), round(w["lon"] * 1e7), w["name"])
            self.db.execute("INSERT OR IGNORE INTO waypoints (t, lat, lon, name, number, alt, symbol, first_seen) "
                            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", key + (w["number"], w["alt"], w["symbol"], now))
            self.db.execute("UPDATE waypoints SET number = ?, alt = ?, symbol = ?, last_seen = ?, on_radio = 1 "
                            "WHERE t = ? AND lat = ? AND lon = ? AND name = ?",
                            (w["number"], w["alt"], w["symbol"], now) + key)
        self.db.commit()

    def set_courses(self, courses, wpts, now=None):
        """The radio's courses now, each kept with its waypoints' names and places (a course on the radio holds
        waypoint numbers, which the radio gives again after a delete)"""
        now = now or time.time()
        by_number = {w["number"]: w for w in wpts}
        self.db.execute("UPDATE courses SET on_radio = 0")
        for c in courses:
            pts = [{"name": by_number[n]["name"], "lat": round(by_number[n]["lat"] * 1e7),
                    "lon": round(by_number[n]["lon"] * 1e7), "alt": by_number[n]["alt"]}
                   for n in c["points"] if n in by_number]
            text = json.dumps(pts, separators=(",", ":"))
            self.db.execute("INSERT OR REPLACE INTO courses (name, points, number, last_seen, on_radio) "
                            "VALUES (?, ?, ?, ?, 1)", (c["name"], text, c["number"], now))
        self.db.commit()

    # --- reading (tramper_pi.py) ---
    def summary(self):
        days = [dict(zip(("day", "points", "segs", "first_t", "last_t", "dist_m", "up_m", "down_m", "min_lat",
                          "max_lat", "min_lon", "max_lon", "min_alt", "max_alt"), r))
                for r in self.db.execute("SELECT * FROM days ORDER BY day DESC")]
        n_pts = self.db.execute("SELECT COUNT(*) FROM points").fetchone()[0]
        n_wpt, n_on = self.db.execute("SELECT COUNT(*), COALESCE(SUM(on_radio), 0) FROM waypoints").fetchone()
        n_crs = self.db.execute("SELECT COUNT(*) FROM courses WHERE on_radio = 1").fetchone()[0]
        return {"days": days, "points": n_pts, "waypoints": n_wpt, "waypoints_on_radio": n_on, "courses": n_crs}

    def day_points(self, day, max_points=None):
        start, end = day_span(day)
        rows = self.db.execute("SELECT t, lat, lon, alt, seg FROM points WHERE t >= ? AND t < ? ORDER BY t",
                               (start, end)).fetchall()
        if max_points and len(rows) > max_points:
            step = len(rows) / max_points
            keep = {int(i * step) for i in range(max_points)} | {len(rows) - 1}
            keep |= {i for i, r in enumerate(rows) if r[4] or (i and r[0] - rows[i - 1][0] > 600)}
            rows = [r for i, r in enumerate(rows) if i in keep]
        return rows

    def waypoints(self, box=None, on_radio_only=False):
        sql = "SELECT t, lat, lon, name, number, alt, symbol, on_radio FROM waypoints"
        args = []
        cond = []
        if box:
            cond.append("lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?")
            args += list(box)
        if on_radio_only:
            cond.append("on_radio = 1")
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        return self.db.execute(sql + " ORDER BY t", args).fetchall()

    def courses(self):
        return [(name, json.loads(pts), number) for name, pts, number in
                self.db.execute("SELECT name, points, number FROM courses WHERE on_radio = 1 ORDER BY number")]

    def gpx(self, day=None, name="Tramper Nav"):
        """A GPX 1.1 file: one day's track and the waypoints near it, or everything (day None): every track as a
        day of its own, every waypoint and the courses the radio has now as routes"""
        out = ['<?xml version="1.0" encoding="UTF-8"?>',
               '<gpx version="1.1" creator="Tramper Pi" xmlns="http://www.topografix.com/GPX/1/1">',
               f"<metadata><name>{escape(name)}</name></metadata>"]

        def when(t):
            return f"<time>{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))}</time>" if t else ""

        def ele(a):
            return f"<ele>{a}</ele>" if a is not None else ""

        def ll(lat, lon):
            return f'lat="{lat / 1e7:.7f}" lon="{lon / 1e7:.7f}"'

        if day:
            d = self.db.execute("SELECT min_lat, max_lat, min_lon, max_lon FROM days WHERE day = ?", (day,)).fetchone()
            pad = 20000     # about 2 km round the day's track
            box = (d[0] - pad, d[1] + pad, d[2] - pad, d[3] + pad) if d else None
            wpts = self.waypoints(box) if box else []
            days = [day]
        else:
            wpts = self.waypoints()
            days = [r[0] for r in self.db.execute("SELECT day FROM days ORDER BY day")]
        for t, lat, lon, wname, number, alt, symbol, on_radio in wpts:
            sym = f"<sym>{SYMBOLS[symbol]}</sym>" if symbol in SYMBOLS else ""
            out.append(f"<wpt {ll(lat, lon)}>{ele(alt)}{when(t)}<name>{escape(wname)}</name>{sym}</wpt>")
        if not day:
            for cname, pts, number in self.courses():
                out.append(f"<rte><name>{escape(cname)}</name>")
                for p in pts:
                    out.append(f"<rtept {ll(p['lat'], p['lon'])}>{ele(p['alt'])}<name>{escape(p['name'])}</name>"
                               "</rtept>")
                out.append("</rte>")
        for dd in days:
            rows = self.day_points(dd)
            if not rows:
                continue
            out.append(f"<trk><name>{dd}</name><trkseg>")
            prev_t = None
            for t, lat, lon, alt, seg in rows:
                if prev_t is not None and (seg or t - prev_t > 600):
                    out.append("</trkseg><trkseg>")
                out.append(f"<trkpt {ll(lat, lon)}>{ele(alt)}{when(t)}</trkpt>")
                prev_t = t
            out.append("</trkseg></trk>")
        out.append("</gpx>")
        return "\n".join(out) + "\n"
