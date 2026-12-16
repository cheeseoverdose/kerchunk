#!/usr/bin/env python3
# test_radio_tools_sim.py - the panel's radio jobs (pi/radio_tools.py) with RadioFoundry's real tools against a
# simulated DM-32UV (fake_radio.py: RadioFoundry's cpsSim on a pseudo-terminal): the radio found, its codeplug read over
# the fast protocol, read again with the backup as cache (one block moves), a restore written and compared.
#
# Needs a Tramper Nav Basic checkout with cpsSim built (make -C tests/host cpsSim):
#   RFOUNDRY_CHECKOUT=../tramper-nav-basic python3 -m unittest discover -s tests

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "pi"))
import codeplug_store  # noqa: E402
from fake_radio import FakeRadio  # noqa: E402

CHECKOUT = os.environ.get("RFOUNDRY_CHECKOUT", "")
CPSSIM = os.path.join(CHECKOUT, "tests", "host", "cpsSim")


def tools(*args):
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "..", "pi", "radio_tools.py"), "--tools", CHECKOUT]
                       + list(args), capture_output=True, text=True, timeout=120)
    lines = [json.loads(x) for x in p.stdout.splitlines() if x.startswith("{")]
    end = lines[-1] if lines else {"error": p.stdout + p.stderr}
    return end, lines


@unittest.skipUnless(CHECKOUT and os.access(CPSSIM, os.X_OK), "needs RFOUNDRY_CHECKOUT with tests/host/cpsSim built")
class TestRadioToolsSim(unittest.TestCase):
    def test_probe_backup_restore(self):
        tmp = tempfile.TemporaryDirectory()
        with FakeRadio(CPSSIM) as radio:
            end, _ = tools("--port", radio.port, "probe")
            self.assertEqual(end["result"]["board"], "DM-32UV", end)
            self.assertEqual(end["result"]["uid"], bytes(range(0x30, 0x3C)).hex())
            self.assertFalse(end["result"]["stub"])          # cpsSim has no stub entry
            first = os.path.join(tmp.name, "first.bin")
            end, lines = tools("--port", radio.port, "backup", "--out", first)
            self.assertIn("result", end, end)
            self.assertGreater(end["result"]["moved"], 0)
            with open(first, "rb") as f:
                img = bytearray(f.read())
            self.assertEqual(len(img), codeplug_store.IMAGE_SIZE)
            self.assertGreaterEqual(codeplug_store.summary(img)["channels"], 1)
            self.assertTrue(any("progress" in x for x in lines))
            # again with it as the cache: nothing moves
            again = os.path.join(tmp.name, "again.bin")
            end, _ = tools("--port", radio.port, "backup", "--out", again, "--cache", first)
            self.assertEqual(end["result"]["moved"], 0, end)
            # a channel renamed in the backup, written back and compared, then read back
            name_at = 0x3790                    # channel 1's record in bank 0 (cps_client.channel_addr)
            img[name_at:name_at + 16] = b"Tramper Pi test".ljust(16, b"\xff")
            changed = os.path.join(tmp.name, "changed.bin")
            with open(changed, "wb") as f:
                f.write(img)
            end, _ = tools("--port", radio.port, "restore", "--image", changed)
            self.assertIn("result", end, end)
            self.assertGreaterEqual(end["result"]["written"], 1)
            end, _ = tools("--port", radio.port, "backup", "--out", again, "--cache", first)
            with open(again, "rb") as f:
                back = f.read()
            self.assertEqual(back[name_at:name_at + 16], b"Tramper Pi test".ljust(16, b"\xff"))
            self.assertEqual(end["result"]["moved"], 1)
        tmp.cleanup()

    def test_no_radio(self):
        master, slave = os.openpty()
        try:
            end, _ = tools("--port", os.ttyname(slave), "backup", "--out", "/dev/null")
            self.assertIn("doesn't answer", end["error"])
        finally:
            os.close(master)
            os.close(slave)


if __name__ == "__main__":
    unittest.main()
