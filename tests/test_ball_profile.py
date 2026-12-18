#!/usr/bin/env python3
# test_ball_profile.py - the radio's calculator's profile for the settings page (pi/ball_profile.py): the sentence the
# radio's own test reads (tramper-nav-basic: tests/host/compassTest.c takes this very line), the record decoded with
# the radio's defaults for what it doesn't hold, a change checked as the radio's row or picker would take it, the
# description from the radio's own build before another's and the copy last, the changes' spool and the page's watch.
#
#   python3 -m unittest discover -s tests

import json
import os
import struct
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pi"))
import ball_profile as bp  # noqa: E402

DESC, _ = bp.description()


def record(values, version=3, count=None):
    count = len(values) if count is None else count
    return bytes([version, count]) + b"".join(struct.pack("<h", v) for v in values)


def defaults():
    return [v["def"] for v in DESC["values"]]


class TestSentence(unittest.TestCase):
    def test_the_radios_line(self):
        self.assertEqual(bp.sentence(41823, 7, 200), "$PTNBS,41823,7,200*4E\r\n")

    def test_fields(self):
        line = bp.sentence(123456, 1, -1)
        self.assertTrue(line.startswith("$PTNBS,23456,1,-1*"))
        body = line[1:line.index("*")]
        self.assertEqual(line[line.index("*") + 1:-2], bp.checksum(body))
        for args in ((1, 256, 0), (1, -1, 0), (1, 7, 32768), (1, 7, -32769)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                bp.sentence(*args)


class TestDescription(unittest.TestCase):
    def test_the_copy(self):
        self.assertEqual(DESC["record"], {"key": 10, "version": 3, "count": 64})
        self.assertEqual(len(DESC["values"]), 64)
        self.assertEqual(bp.by_key(DESC, "zero")["index"], 7)
        self.assertIn("rifle", [p["key"] for p in DESC["pages"]])

    def test_the_builds_first(self):
        with tempfile.TemporaryDirectory() as d:
            mine, other = os.path.join(d, "tnb-mine"), os.path.join(d, "tnb-other")
            for path, label in ((mine, "Zero, mine"), (other, "Zero, other")):
                os.makedirs(os.path.join(path, "tools", "tools"))
                desc = json.loads(json.dumps(DESC))
                desc["values"][7]["label"] = label
                with open(os.path.join(path, "tools", "tools", "ballistics-profile.json"), "w") as f:
                    json.dump(desc, f)
            got, src = bp.description([os.path.join(d, "tnb-none"), mine, other])
            self.assertEqual((got["values"][7]["label"], src), ("Zero, mine", "tnb-mine"))
            with open(os.path.join(mine, "tools", "tools", "ballistics-profile.json"), "w") as f:
                f.write("{spoilt")
            got, src = bp.description([mine, other])
            self.assertEqual(src, "tnb-other")
            self.assertEqual(bp.description([os.path.join(d, "nothing")])[1], "copy")


class TestValues(unittest.TestCase):
    def test_decode(self):
        self.assertIsNone(bp.decode(b""))
        self.assertIsNone(bp.decode(None))
        v = defaults()
        v[7] = 200
        got = bp.decode(record(v))
        self.assertEqual((got["version"], got["values"][7], len(got["values"])), (3, 200, 64))
        self.assertEqual(bp.decode(record([-1, 5]))["values"], [-1, 5])

    def test_defaults_for_what_isnt_there(self):
        self.assertEqual(bp.values_of(DESC, b""), defaults())             # none saved: the radio's defaults
        self.assertEqual(bp.values_of(DESC, None), defaults())
        short = defaults()[:62]
        short[7] = 250
        got = bp.values_of(DESC, record(short))                           # an older radio's 62 values
        self.assertEqual((got[7], got[62], got[63], len(got)), (250, DESC["values"][62]["def"],
                                                                 DESC["values"][63]["def"], 64))
        cut = record(defaults())[:2 + 2 * 63]                             # the count says 64, 63 came
        self.assertEqual(len(bp.values_of(DESC, cut)), 64)


class TestCheck(unittest.TestCase):
    def setUp(self):
        self.v = defaults()                     # a rifle, 6.5 Creedmoor, its first load

    def test_numbers_and_choices(self):
        self.assertEqual(bp.check(DESC, self.v, "zero", 200), (7, 200))
        self.assertEqual(bp.check(DESC, self.v, "lat", -378), (24, -378))
        self.assertEqual(bp.check(DESC, self.v, "drag", 1), (3, 1))
        self.assertEqual(bp.check(DESC, self.v, "w1d", 12), (27, 12))
        self.assertEqual(bp.check(DESC, self.v, "zero", 200.0), (7, 200))
        for key, value in (("zero", 5), ("zero", 1001), ("drag", 2), ("w1d", 0), ("zero", 200.5), ("zero", "200"),
                           ("zero", True), ("zero", float("nan")), ("nonesuch", 1), ("scope", 3)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                bp.check(DESC, self.v, key, value)

    def test_picks(self):
        cal = {c["text"]: c["value"] for c in DESC["calibres"]}
        guns = {g["text"]: g["value"] for g in DESC["guns"]}
        self.assertEqual(bp.check(DESC, self.v, "cal", cal[".308 Win"]), (0, cal[".308 Win"]))
        # a rifle and a pistol are one firearm: a pistol's calibre is the rifle's too, and the type has one choice
        self.assertEqual(bp.check(DESC, self.v, "cal", cal["9mm Luger"]), (0, cal["9mm Luger"]))
        self.assertEqual(bp.check(DESC, self.v, "gun", guns["Rifle or pistol"]), (54, 0))
        for gun in (1, 2):                      # no shotgun in the radio's build; no pistol of its own any more
            with self.subTest(gun=gun), self.assertRaises(ValueError):
                bp.check(DESC, self.v, "gun", gun)
        mine = [lo for lo in DESC["loads"] if lo["cal"] == self.v[0]]
        other = [lo for lo in DESC["loads"] if lo["cal"] != self.v[0]]
        self.assertEqual(bp.check(DESC, self.v, "load", mine[-1]["value"]), (1, mine[-1]["value"]))
        self.assertEqual(bp.check(DESC, self.v, "load", -1), (1, -1))      # one's own
        with self.assertRaises(ValueError):
            bp.check(DESC, self.v, "load", other[0]["value"])
        with self.assertRaises(ValueError):
            bp.check(DESC, self.v, "load", 999)


class TestOlderRadio(unittest.TestCase):
    """The description of an older radio's build, where a pistol was a type of its own: a calibre is checked against
    the firearm as that radio checks it"""

    def test_pistol_of_its_own(self):
        old = json.loads(json.dumps(DESC))
        old["guns"] = [{"value": 2, "text": "Pistol"}, {"value": 0, "text": "Rifle"}]
        nine = next(c for c in old["calibres"] if c["text"] == "9mm Luger")
        nine["guns"] = [2]
        v = defaults()
        with self.assertRaises(ValueError):
            bp.check(old, v, "cal", nine["value"])                          # not a rifle's
        self.assertEqual(bp.check(old, v, "gun", 2), (54, 2))
        v[54] = 2
        self.assertEqual(bp.check(old, v, "cal", nine["value"])[1], nine["value"])


class TestSpool(unittest.TestCase):
    def test_put_take(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(bp.peek(d), [])
            s1 = bp.put([(7, 200), (2, 505)], spool=d)
            s2 = bp.put([(0, 5)], spool=d)
            self.assertEqual(len(set(s1 + s2)), 3)                          # one new number each
            ops = bp.peek(d)
            self.assertEqual([(o["index"], o["value"]) for o in ops], [(7, 200), (2, 505), (0, 5)])
            self.assertEqual([o["seq"] for o in ops], s1 + s2)
            self.assertEqual(len(bp.take(d)), 3)
            self.assertEqual(bp.take(d), [])
            self.assertFalse(os.path.exists(os.path.join(d, "ops.json.part")))
            with open(os.path.join(d, "ops.json"), "w") as f:
                f.write("[spoilt")
            self.assertEqual(bp.peek(d), [])

    def test_watch(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(bp.watched(d))
            bp.watch(spool=d)
            self.assertEqual(bp.watched(d), bp.WANT_EFFECT)
            bp.watch(bp.WANT_EFFECT | bp.WANT_DOPE, spool=d)              # the chart too: said at once
            self.assertEqual(bp.watched(d), bp.WANT_EFFECT | bp.WANT_DOPE)
            old = time.time() - bp.WATCH_S - 1
            os.utime(os.path.join(d, "watch"), (old, old))
            self.assertIsNone(bp.watched(d))


# The debug link's BALL replies as Tramper Nav Basic's tests/host/ballLiveTest.c makes the radio send them
def state_reply(serial=77, flags=0x0B, unit=1, values=None, main="Up 1.4 mil = 14 clicks\nNo wind to dial",
                effect="", sensor="22.6\xb0 59% 1012hPa", head_only=False):
    values = values if values is not None else [i * 3 - 20 for i in range(64)]
    d = struct.pack("<BIBBB", 1, serial, flags, unit, len(values))
    if head_only:
        return d
    d += struct.pack("<%dh" % len(values), *values)
    for t in (main, effect, sensor):
        b = t.encode("latin-1")
        d += bytes([len(b)]) + b
    return d


def rows_reply(serial=77, flags=0x0B, unit=1, rows=((100, True, -150, 20, 2600, 2100, 120), (3000, False, 0, 0, 0, 0, 0))):
    d = struct.pack("<IBBB", serial, flags, unit, len(rows))
    for m, ok, up, wind, fps, ftlb, tof in rows:
        d += struct.pack("<HiiHHH", m | (0x8000 if ok else 0), up, wind, fps, ftlb, tof)
    return d


class TestLive(unittest.TestCase):
    def test_request(self):
        self.assertEqual(bp.state_request(bp.WANT_EFFECT), bytes([1, 2]) + struct.pack("<I", 0) + bytes([0xFF]))
        self.assertEqual(bp.state_request(3, (77, 0x0B)), bytes([1, 3]) + struct.pack("<I", 77) + bytes([0x0B]))

    def test_state(self):
        s = bp.decode_state(state_reply())
        self.assertEqual((s["version"], s["serial"], s["flags"], s["unit"], s["count"]), (1, 77, 0x0B, 1, 64))
        self.assertEqual((s["values"][0], s["values"][63]), (-20, 169))
        self.assertEqual((s["main"], s["effect"], s["sensor"]), ("Up 1.4 mil = 14 clicks\nNo wind to dial", "",
                                                                  "22.6\xb0 59% 1012hPa"))
        head = bp.decode_state(state_reply(head_only=True))
        self.assertNotIn("values", head)
        self.assertEqual(head["serial"], 77)
        with self.assertRaises(ValueError):
            bp.decode_state(state_reply()[:50])

    def test_rows(self):
        r = bp.decode_rows(rows_reply())
        self.assertEqual((r["serial"], r["unit"], len(r["rows"])), (77, 1, 2))
        self.assertEqual(r["rows"][0], {"m": 100, "ok": True, "up": -150, "wind": 20, "fps": 2600, "ftlb": 2100,
                                        "tof_ms": 120})
        self.assertEqual((r["rows"][1]["m"], r["rows"][1]["ok"]), (3000, False))


if __name__ == "__main__":
    unittest.main()
