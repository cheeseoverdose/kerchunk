#!/usr/bin/env python3
# test_panel_voice.py - the phone panel's voice memos (pi/tramper_pi.py, the Voice tab): a recording added (any sound
# file ffmpeg reads), listened to, sent as packet data (packet turned on, the command for the bridge, the Codec2 kept)
# and on FM (the job for radio_link.py), a memo heard played (and so read), deleting, errors as the panel shows them.
#
#   python3 -m unittest discover -s tests

import io
import json
import math
import os
import struct
import sys
import tempfile
import unittest
import wave

TMP = tempfile.TemporaryDirectory()
os.environ.setdefault("TRAMPER_PI_DATA", TMP.name)
os.environ.setdefault("TRAMPER_PI_RUN", os.path.join(TMP.name, "run"))
os.environ.setdefault("KESTREL_STATUS", os.path.join(TMP.name, "status.json"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pi"))
import tramper_pi  # noqa: E402
import voice_memo  # noqa: E402


def wav_bytes(seconds=3.0, rate=22050):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(9000 * math.sin(2 * math.pi * 220 * i / rate) *
                                                         math.sin(math.pi * i / (rate * seconds))))
                               for i in range(int(rate * seconds))))
    return buf.getvalue()


@unittest.skipUnless(voice_memo.have_ffmpeg() and voice_memo.have_codec(), "needs ffmpeg and codec2")
class TestPanelVoice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = tramper_pi.app.test_client()
        cls.spool = tempfile.TemporaryDirectory()
        tramper_pi.VOICE_SPOOL = cls.spool.name

    @classmethod
    def tearDownClass(cls):
        cls.spool.cleanup()

    def post(self, path, body=None):
        return self.c.post(path, json=body or {}, base_url="http://localhost")

    def get(self, path):
        return self.c.get(path, base_url="http://localhost")

    def add(self, name="Hut at six.m4a", data=None):
        r = self.c.post("/api/memos", data={"audio": (io.BytesIO(data or wav_bytes()), name)},
                        content_type="multipart/form-data", base_url="http://localhost")
        return r

    def test_flow(self):
        db = tramper_pi.pkt()
        db.set_settings({"on": False})
        r = self.add()
        self.assertEqual(r.status_code, 200, r.get_json())
        rec = r.get_json()["recording"]
        self.assertEqual((rec["name"], rec["cut"]), ("Hut at six", False))
        self.assertTrue(2700 <= rec["ms"] <= 3200, rec["ms"])
        j = self.get("/api/memos").get_json()
        self.assertEqual([x["id"] for x in j["recordings"]][:1], [rec["id"]])
        self.assertTrue(j["codec"] and j["ffmpeg"])
        wav = self.get("/memos/rec/%s.wav" % rec["id"])
        self.assertEqual((wav.status_code, wav.mimetype), (200, "audio/wav"))
        wav.close()
        self.assertEqual(self.get("/memos/rec/zzzzzzzzzzzz.wav").status_code, 404)

        # As data: to a station, Short; packet turned on for it, the bridge's command, the Codec2 kept
        r = self.post("/api/memos/rec/%s/packet" % rec["id"], {"to": "zl2xyz", "mode": "700C"})
        self.assertEqual(r.status_code, 200, r.get_json())
        self.assertTrue(r.get_json()["packet_turned_on"])
        self.assertTrue(db.settings()["on"])
        mid = r.get_json()["id"]
        m = db.memo_get(mid)
        self.assertEqual((m["dir"], m["via"], m["peer"], m["mode"], m["state"]), ("out", "packet", "ZL2XYZ", "700C",
                                                                                   "queued"))
        self.assertIn(("memo", {"id": mid}), db.take_cmds())
        self.assertTrue(os.path.exists(os.path.join(tramper_pi.MEMO_REC, rec["id"], "memo-700C.c2")))
        r = self.post("/api/memos/rec/%s/packet" % rec["id"], {"to": "not a call"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("isn't a callsign", r.get_json()["error"])
        self.assertEqual(self.post("/api/memos/rec/%s/packet" % rec["id"], {"mode": "3200"}).status_code, 400)

        # On FM: the job for the cable's owner, one at a time
        r = self.post("/api/memos/rec/%s/fm" % rec["id"])
        self.assertEqual(r.status_code, 200, r.get_json())
        with open(os.path.join(self.spool.name, "job.json")) as f:
            job = json.load(f)
        self.assertEqual((job["id"], job["rec"]), (r.get_json()["id"], rec["id"]))
        self.assertEqual(voice_memo.read_wav(os.path.join(self.spool.name, "job.wav"))[:100],
                         voice_memo.read_wav(os.path.join(tramper_pi.MEMO_REC, rec["id"], "memo.wav"))[:100])
        self.assertIn("waiting to go on FM already", self.post("/api/memos/rec/%s/fm" % rec["id"]).get_json()["error"])
        self.post("/api/memos/fm/stop")
        self.assertTrue(os.path.exists(os.path.join(self.spool.name, "cancel")))

        # A memo heard: played, and so read; deleted with its file
        hid = db.memo_add("in", "packet", peer="ZL1ABC-7", to="", mode="1300", state="heard")
        voice_memo.write_wav(os.path.join(tramper_pi.MEMOS, "heard-%d.wav" % hid), bytes(1600))
        db.memo_set(hid, file="heard-%d.wav" % hid)
        self.assertEqual(self.get("/api/status").get_json()["memos_unread"], 1)
        r = self.get("/memos/heard/%d.wav" % hid)
        self.assertEqual(r.status_code, 200)
        r.close()
        self.assertEqual(db.memo_get(hid)["read"], 1)
        self.assertEqual(self.get("/api/status").get_json()["memos_unread"], 0)
        self.assertTrue(self.c.delete("/api/memos/%d" % hid, base_url="http://localhost").get_json()["ok"])
        self.assertFalse(os.path.exists(os.path.join(tramper_pi.MEMOS, "heard-%d.wav" % hid)))
        self.assertEqual(self.get("/memos/heard/%d.wav" % mid).status_code, 404)     # ours: no such file

        self.assertTrue(self.c.delete("/api/memos/rec/%s" % rec["id"], base_url="http://localhost").get_json()["ok"])
        self.assertEqual(self.get("/memos/rec/%s.wav" % rec["id"]).status_code, 404)

    def test_not_sound(self):
        r = self.add("notes.m4a", b"this is not sound at all" * 100)
        self.assertEqual(r.status_code, 400)
        self.assertIn("no sound", r.get_json()["error"])
        self.assertEqual(self.c.post("/api/memos", data={}, content_type="multipart/form-data",
                                     base_url="http://localhost").status_code, 400)


if __name__ == "__main__":
    unittest.main()
