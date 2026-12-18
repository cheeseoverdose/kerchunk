# ball_profile.py - the radio's ballistic calculator's profile for the Pi's settings page (More > Ballistics >
# Settings): what each value is (the profile described, docs/spec/ballistics.md 4.1 in Tramper Nav Basic: the JSON its
# release carries in the pi-tools archive, from the radio's own tables; ballistics_profile.json beside this file is a
# copy for a Pi with no build yet), the record the radio keeps (codeplug settings key 0x000A, read with the debug
# link's CPKV GET) decoded, a change checked as the radio's row or picker would take it, and the sentence that carries
# it to the radio (7.4):
#
#   $PTNBS,<sequence>,<index>,<value>*hh                        $PTNBS,41823,7,200*4E   the zero range, 200 m
#
# The panel (tramper_pi.py) queues changes in the spool; the cable's owner (radio_link.py) sends each three times (the
# radio takes it once), with BALL_SET in the radio's features, then reads the profile back. With BALL_LIVE it reads
# the calculator as it is now with the debug link's BALL (Tramper Nav Basic's docs/spec/debuglink.md 3.36): the values,
# the solution and Coriolis's effect as the radio shows them, the weather sensor's reading and the dope chart's rows,
# twice a second while the settings page is open; decode_state and decode_rows read its replies.

import fcntl
import json
import os
import struct
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FALLBACK = os.path.join(HERE, "ballistics_profile.json")
SPOOL = os.environ.get("BALL_SPOOL", "/run/kestrel-bridge/ballistics")
KEY = 0x000A                    # the codeplug settings key of the profile
FEATURE = "BALL_SET"            # in the radio's VERSION features when its firmware takes settings
LIVE = "BALL_LIVE"              # ... and when it gives the calculator as it is now (the debug link's BALL)
CMD, OP_STATE, OP_ROWS = 0x2E, 1, 2
WANT_DOPE, WANT_EFFECT = 0x01, 0x02
LOADED, SOLVED, EFFECT, DOPE, CAPPED = 0x01, 0x02, 0x04, 0x08, 0x10
SENDS = 3
WAIT_S = 30                     # changes wait this long for the radio on the cable, then they are dropped
WATCH_S = 20                    # the settings page is open while it asked this recently: the profile read often


def checksum(body):
    c = 0
    for ch in body.encode("ascii"):
        c ^= ch
    return "%02X" % c


def sentence(seq, index, value):
    """The radio's sentence for one change, CR LF ended"""
    if not 0 <= int(index) <= 255:
        raise ValueError("No such setting")
    if not -32768 <= int(value) <= 32767:
        raise ValueError("Out of range")
    body = "PTNBS,%d,%d,%d" % (int(seq) % 100000, int(index), int(value))
    return "$%s*%s\r\n" % (body, checksum(body))


# --- What each value is ---------------------------------------------------------------------------------------------

def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("values") else None
    except (OSError, ValueError):
        return None


def description(release_dirs=()):
    """(the profile described, where from): the first of the builds' (the radio's own build first) that has it, else
    the copy beside this file"""
    for path in release_dirs:
        d = _read(os.path.join(path, "tools", "tools", "ballistics-profile.json"))
        if d is not None:
            return d, os.path.basename(path.rstrip("/"))
    return _read(FALLBACK), "copy"


def decode(rec):
    """The record's bytes as {version, values}: version, count, then int16 values, little endian. None when it isn't
    one"""
    if rec is None or len(rec) < 2:
        return None
    version, count = rec[0], rec[1]
    have = (len(rec) - 2) // 2
    values = [struct.unpack_from("<h", rec, 2 + 2 * i)[0] for i in range(min(count, have))]
    return {"version": version, "values": values}


def values_of(desc, rec):
    """Every described value as the radio has it: the record's, a default for one it doesn't hold (a shorter or no
    record: the radio's defaults)"""
    got = decode(rec) or {"values": []}
    out = []
    for v in desc["values"]:
        i = v["index"]
        out.append(got["values"][i] if i < len(got["values"]) else v["def"])
    return out


def by_key(desc, key):
    for v in desc["values"]:
        if v["key"] == key:
            return v
    raise ValueError("No such setting: %s" % key)


def check(desc, values, key, value):
    """A change as the radio's row or picker takes it: (index, value as stored). ValueError when it wouldn't be:
    a number outside its range, a choice it hasn't, a calibre the firearm can't have, a load of another calibre"""
    v = by_key(desc, key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise ValueError("%s: not a number" % v["label"])
    if value != int(value):
        raise ValueError("%s: a whole number as stored" % v["label"])
    value = int(value)
    if v["kind"] in ("num", "enum"):
        if not v["lo"] <= value <= v["hi"]:
            raise ValueError("%s: out of range" % v["label"])
        return v["index"], value
    current = dict(zip((x["key"] for x in desc["values"]), values))
    if v["picker"] == "gun":
        if value not in [g["value"] for g in desc["guns"]]:
            raise ValueError("No such firearm")
    elif v["picker"] == "cal":
        cals = {c["value"]: c for c in desc["calibres"]}
        if value not in cals or current.get("gun") not in cals[value]["guns"]:
            raise ValueError("That calibre isn't one for this firearm")
    elif v["picker"] == "load":
        if value != -1:
            loads = {lo["value"]: lo for lo in desc["loads"]}
            if value not in loads or loads[value]["cal"] != current.get("cal"):
                raise ValueError("That load isn't one of this calibre's")
    else:
        raise ValueError("%s can't be set from here" % v["label"])
    return v["index"], value


# --- The spool: changes from the panel to the cable's owner ----------------------------------------------------------

class _Locked:
    def __init__(self, spool):
        os.makedirs(spool, exist_ok=True)
        self.f = open(os.path.join(spool, ".lock"), "w")

    def __enter__(self):
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *a):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def _ops_path(spool):
    return os.path.join(spool, "ops.json")


def _load(spool):
    try:
        with open(_ops_path(spool)) as f:
            ops = json.load(f)
        return ops if isinstance(ops, list) else []
    except (OSError, ValueError):
        return []


_last = [None]


def put(changes, spool=None):
    """Queue changes [(index, value)] for the radio: their sequence numbers"""
    spool = spool or SPOOL
    seqs = []
    with _Locked(spool):
        ops = _load(spool)
        for index, value in changes:
            seq = int(time.time() * 10) % 100000
            if _last[0] is not None and seq <= _last[0] and _last[0] - seq < 1000:
                seq = (_last[0] + 1) % 100000   # one new number each, however soon
            _last[0] = seq
            ops.append({"seq": seq, "index": int(index), "value": int(value), "t": time.time()})
            seqs.append(seq)
        tmp = _ops_path(spool) + ".part"
        with open(tmp, "w") as f:
            json.dump(ops, f)
        os.replace(tmp, _ops_path(spool))
    return seqs


def peek(spool=None):
    """The changes waiting, oldest first"""
    return _load(spool or SPOOL)


def take(spool=None):
    """The changes waiting, taken"""
    spool = spool or SPOOL
    with _Locked(spool):
        ops = _load(spool)
        try:
            os.remove(_ops_path(spool))
        except OSError:
            pass
    return ops


def watch(wants=WANT_EFFECT, spool=None):
    """The settings page is open, wanting the chart and the effect (WANT_*): the cable's owner reads the calculator
    often for a while. Written again only when it says something new or a second has gone"""
    spool = spool or SPOOL
    path = os.path.join(spool, "watch")
    try:
        with open(path) as f:
            if int(f.read().strip() or -1) == wants and time.time() - os.path.getmtime(path) < 1.0:
                return
    except (OSError, ValueError):
        pass
    os.makedirs(spool, exist_ok=True)
    with open(path + ".part", "w") as f:
        f.write(str(int(wants)))
    os.replace(path + ".part", path)


def watched(spool=None):
    """What the open page wants (WANT_*, 0 for neither), or None when it isn't open"""
    path = os.path.join(spool or SPOOL, "watch")
    try:
        if time.time() - os.path.getmtime(path) >= WATCH_S:
            return None
        with open(path) as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return None


# --- The calculator as it is now: the debug link's BALL replies ------------------------------------------------------

def state_request(wants, have=None):
    """STATE's payload: what the computer wants, and the serial and flags it has (the radio sends the head alone then)"""
    serial, flags = have if have else (0, 0xFF)
    return struct.pack("<BBIB", OP_STATE, wants, serial & 0xFFFFFFFF, flags & 0xFF)


def _text(d, at):
    n = d[at]
    return d[at + 1:at + 1 + n].decode("latin-1"), at + 1 + n


def decode_state(d):
    """STATE's reply (after the status): {version, serial, flags, unit, count} and, unless it is the head alone,
    values (a list), main, effect, sensor (the radio's texts)"""
    if len(d) < 8:
        raise ValueError("A short state")
    version, serial, flags, unit, count = struct.unpack_from("<BIBBB", d, 0)
    out = {"version": version, "serial": serial, "flags": flags, "unit": unit, "count": count}
    if len(d) > 8:
        if len(d) < 8 + 2 * count + 3:
            raise ValueError("A short state")
        out["values"] = list(struct.unpack_from("<%dh" % count, d, 8))
        at = 8 + 2 * count
        out["main"], at = _text(d, at)
        out["effect"], at = _text(d, at)
        out["sensor"], at = _text(d, at)
    return out


def decode_rows(d):
    """ROWS' reply (after the status): {serial, flags, unit, rows: [{m, ok, up, wind, fps, ftlb, tof_ms}]}"""
    serial, flags, unit, n = struct.unpack_from("<IBBB", d, 0)
    rows = []
    for i in range(n):
        m, up, wind, fps, ftlb, tof = struct.unpack_from("<HiiHHH", d, 7 + 16 * i)
        rows.append({"m": m & 0x7FFF, "ok": bool(m & 0x8000), "up": up, "wind": wind, "fps": fps, "ftlb": ftlb,
                     "tof_ms": tof})
    return {"serial": serial, "flags": flags, "unit": unit, "rows": rows}
