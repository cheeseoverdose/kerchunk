#!/usr/bin/env python3
# test_panel_layout.py - the phone panel's five tabs (pi/panel.html, pi/tramper_pi.py): every element the page's script
# asks for by id is in the page, every link to a page goes somewhere, the status carries what the Summary and the
# badges show, the Summary's list of what's new, pictures go out only in modes under 2.5 minutes on the air, and the
# GPS tab's map gets its script and the radio's two map files (and nothing else from that folder).
#
#   python3 -m unittest discover -s tests

import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

TMP = tempfile.TemporaryDirectory()
os.environ["TRAMPER_PI_DATA"] = TMP.name
os.environ["TRAMPER_PI_RUN"] = os.path.join(TMP.name, "run")
os.environ["KESTREL_STATUS"] = os.path.join(TMP.name, "status.json")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pi"))
import tramper_pi  # noqa: E402

PANEL = os.path.join(HERE, "..", "pi", "panel.html")


class TestPanelPage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(PANEL, encoding="utf-8") as f:
            cls.page = f.read()
        cls.html, cls.js = cls.page.split("<script>", 1)
        cls.ids = set(re.findall(r'\bid="([^"]+)"', cls.html))

    def test_ids_the_script_uses(self):
        used = set(re.findall(r'\$\("([^"]+)"\)', self.js))
        self.assertEqual(sorted(used - self.ids), [])

    def test_ids_once(self):
        ids = re.findall(r'\bid="([^"]+)"', self.html)
        self.assertEqual(sorted({i for i in ids if ids.count(i) > 1}), [])

    def test_pages(self):
        sections = re.findall(r'<section id="([^"]+)"([^>]*)>', self.html)
        names = {s for s, _ in sections}
        tabs = re.findall(r'<button data-s="([^"]+)"', self.html)
        self.assertEqual(tabs, ["s-sum", "s-msg", "s-pics", "s-gps", "s-more"])
        self.assertTrue(set(tabs) <= names)
        for sid, attrs in sections:
            self.assertIn('data-title="', attrs, sid)
            parent = re.search(r'data-tab="([^"]+)"', attrs)
            if parent:
                self.assertIn(parent.group(1), tabs, sid)
        for target in re.findall(r'data-go="([^"]+)"', self.html):
            self.assertIn(target, names)
        # every page under More has its row there, and nothing is left without a way to it
        more = [s for s, a in sections if 'data-tab="s-more"' in a]
        go = set(re.findall(r'data-go="([^"]+)"', self.html))
        self.assertEqual(sorted(set(more) - go), [])

    def test_questions_in_the_page(self):
        # The window an iPhone opens as it joins the Pi's Wi-Fi never shows the browser's own pop-ups: confirm()
        # answers Cancel there unseen, so a button that asked with it did nothing. The page asks with its own sheet
        for name in ("confirm", "alert", "prompt"):
            self.assertIsNone(re.search(r"(?<![\w.$])%s\(" % name, self.js), name)
        self.assertIn("function ask(", self.js)
        self.assertIn('id="ask"', self.html)

    def test_wide_layout(self):
        self.assertIn("@media (min-width: 1000px)", self.page)
        self.assertIn('matchMedia("(min-width: 1000px)")', self.js)

    def test_map(self):
        self.assertIn('<script src="/map.js"></script>', self.html)
        for name in tramper_pi.MAP_FILES:
            self.assertIn('"/maps/%s"' % name, self.js)


class TestPanelStatus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = tramper_pi.app.test_client()

    def get(self, path):
        return self.c.get(path, base_url="http://localhost")

    def post(self, path, body=None):
        return self.c.post(path, json=body or {}, base_url="http://localhost")

    def test_restart_and_shut_down(self):
        # The Pi page's two buttons: systemctl reboot or poweroff a second after the answer (run here at once, and
        # stood in for); only from the panel; if systemctl says no, the Pi page says why
        ran = []

        class Now:
            def __init__(self, delay, fn, args=()):
                self.fn, self.args = fn, args

            def start(self):
                self.fn(*self.args)
        answers = {"poweroff": (1, "Failed to power off system via logind: Access denied")}
        with mock.patch.object(tramper_pi.threading, "Timer", Now), \
                mock.patch.object(tramper_pi, "run", lambda *cmd, **kw: (ran.append(cmd), answers.get(cmd[-1], (0, "")))[1]):
            for action in ("reboot", "poweroff"):
                r = self.c.post("/api/system/" + action, json={}, base_url="http://localhost")
                self.assertEqual(r.status_code, 403, action)                # not from the panel: refused
                r = self.c.post("/api/system/" + action, json={}, headers={"X-Tramper": "1"}, base_url="http://localhost")
                self.assertEqual(r.get_json(), {"ok": True}, action)
            self.assertEqual([c for c in ran if c[0] == "systemctl"], [("systemctl", "reboot"), ("systemctl", "poweroff")])
            self.assertEqual(tramper_pi.pi_status()["power_error"],
                             "Didn't shut down: Failed to power off system via logind: Access denied")
            self.assertEqual(self.c.post("/api/system/halt", headers={"X-Tramper": "1"}, base_url="http://localhost").status_code, 404)
            self.c.post("/api/system/reboot", json={}, headers={"X-Tramper": "1"}, base_url="http://localhost")
            self.assertNotIn("power_error", tramper_pi.pi_status())          # that one went

    def test_status(self):
        j = self.get("/api/status").get_json()
        self.assertEqual([m["id"] for m in j["modes"]], ["robot36", "scottie1", "martin1", "pd120"])
        self.assertEqual(set(j["unread"]), {"aprs", "mailbox", "memos", "email"})
        self.assertIs(j["packet_on"], False)

    def test_modes_under_the_most_on_air(self):
        self.assertTrue(all(tramper_pi.MODE_SECONDS[m] < tramper_pi.AIR_MAX_S for m in tramper_pi.SEND_MODES))
        self.assertEqual(tramper_pi.AIR_MAX_S, 150)
        r = self.post("/api/settings", {"mode": "scottie2"})
        self.assertEqual(r.status_code, 400)
        with open(tramper_pi.SETTINGS_FILE, "w") as f:
            json.dump({"mode": "scottie2"}, f)
        self.assertEqual(tramper_pi.load_settings()["mode"], "robot36")
        os.remove(tramper_pi.SETTINGS_FILE)

    def test_summary(self):
        self.assertEqual(self.get("/api/summary").get_json()["items"], [])
        db = tramper_pi.pkt()
        db.aprs_import("ZL1ABC-7", [{"ms": 1000, "state": 0, "state_name": "received", "station": "ZL2XYZ-7",
                                     "msgno": "1", "text": "Saw your track", "read": 0, "age": 60}], [], now=1797400000)
        items = self.get("/api/summary").get_json()["items"]
        self.assertEqual([(i["kind"], i["who"], i["ref"]) for i in items], [("aprs", "ZL2XYZ-7", "ZL2XYZ-7")])
        self.assertIn("Saw your track", items[0]["text"])
        self.assertEqual(self.get("/api/status").get_json()["unread"]["aprs"], 1)
        db.aprs_read("ZL2XYZ-7")
        self.assertEqual(self.get("/api/summary").get_json()["items"], [])
        db.aprs_delete("ZL2XYZ-7")          # the module, and so its packet file, is shared with the other tests

    def test_map_files(self):
        r = self.get("/map.js")
        self.assertEqual(r.status_code, 200)
        self.assertIn("javascript", r.headers["Content-Type"])
        self.assertIn(b"class TramperMap", r.data)
        r.close()
        for name in tramper_pi.MAP_FILES:
            r = self.get("/maps/" + name)
            self.assertEqual(r.status_code, 200, name)
            self.assertIn("ETag", r.headers)
            self.assertEqual(int(r.headers["Content-Length"]), os.path.getsize(os.path.join(tramper_pi.MAPS, name)))
            etag = r.headers["ETag"]
            r.close()
            # The phone asks again each time and gets "not modified" while the file is the same
            r = self.c.get("/maps/" + name, base_url="http://localhost", headers={"If-None-Match": etag})
            self.assertEqual(r.status_code, 304, name)
            r.close()
        for bad in ("README.md", "..%2Fpanel.html", "../tramper_pi.py", "nope.bin"):
            self.assertEqual(self.get("/maps/" + bad).status_code, 404, bad)


if __name__ == "__main__":
    unittest.main()
