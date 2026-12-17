#!/usr/bin/env python3
# test_map_js.py - the GPS page's map (pi/map.js) reads the radio's own map files as the radio does. For the files in
# pi/maps, every vertex and point of the basemap and every height of the height map come out with the CRC-32 the
# firmware's readers give (tramper-nav-basic: core/navigate/basemap.c through a dump, and tests/host/topoTool check);
# for any other copy of them, every line and name lies in the North Island's box, the water's rings close and every
# height tile decodes. The NZTM2000 grid is the radio's own (core/navigate/nav_nz.c) to a centimeter. Needs node;
# skipped without it.
#
#   python3 -m unittest discover -s tests

import hashlib
import json
import os
import shutil
import subprocess
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PI = os.path.join(HERE, "..", "pi")
MAPS = os.path.join(PI, "maps")

# The files the radio's readers were run on: pi/maps as committed (the firmware at 357ffa1)
BASEMAP_SHA256 = "d276e59609babaadcc5a572b3da895bfbbfb06a26c64a96b78a07daf603e70a5"
TOPO_SHA256 = "e89d81a3c007c9482debfbde27233bed99c87b28ed3dfc30772b50e6c0dd28ad"


def sha256(name):
    with open(os.path.join(MAPS, name), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

SCRIPT = r"""
const fs = require("fs"), path = require("path");
const L = require(path.join(process.argv[process.argv.length - 1], "map.js")).lib;
function crc32(crc, bytes) {
  crc = ~crc >>> 0;
  for (const b of bytes) { crc ^= b; for (let k = 0; k < 8; k++) crc = (crc >>> 1) ^ (0xEDB88320 & -(crc & 1)); crc >>>= 0; }
  return ~crc >>> 0;
}
const le32 = v => [v & 255, (v >> 8) & 255, (v >> 16) & 255, (v >>> 24) & 255];
const ab = b => b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
const out = {};
const bm = fs.readFileSync(path.join(process.argv[process.argv.length - 1], "maps", "basemap.bin"));
let lc = 0, pc = 0, outside = 0, names = 0, badName = 0;
const kinds = Array(7).fill(0), spots = [];
// The region: 172.30 to 178.95 degrees east, 34.10 to 41.95 south
const away = (lat, lon) => lat < -419500000 || lat > -341000000 || lon < 1723000000 || lon > 1789500000;
L.walkBasemap(ab(bm), (kind, cls, first, lat, lon) => {
    lc = crc32(lc, [kind, first ? 1 : 0, ...le32(lat), ...le32(lon)]); kinds[kind]++; if (away(lat, lon)) outside++;
  },
  (kind, cls, lat, lon, h, name) => {
    pc = crc32(pc, [kind, cls, ...le32(lat), ...le32(lon), h & 255, h >> 8, ...Buffer.from(name, "latin1"), 0]);
    if (away(lat, lon)) outside++;
    if (name) names++;
    if (/[\x00-\x1f]/.test(name)) badName++;
  },
  (cls, lat, lon, h) => { spots.push([cls, lat, lon, h]); if (away(lat, lon)) outside++; });
for (const [cls, lat, lon, h] of spots) pc = crc32(pc, [3, cls, ...le32(lat), ...le32(lon), h & 255, h >> 8, 0]);
out.lines = lc; out.points = pc; out.kinds = kinds; out.spots = spots.length;
out.outside = outside; out.names = names; out.badName = badName;
const B = L.readBasemap(ab(bm));
out.rings = B.rings.length; out.outline = B.rings.filter(r => r.outline).length;
out.open = B.rings.filter(r => Math.hypot(r.xy[0] - r.xy[r.xy.length - 2], r.xy[1] - r.xy[r.xy.length - 1]) > 1).length;
const tb = fs.readFileSync(path.join(process.argv[process.argv.length - 1], "maps", "north-island.topo")), tp = new L.Topo(ab(tb));
let crc = 0, base = 0, fine = 0, bad = 0, top = 0;
for (let by = 0; by < tp.by; by++) for (let bx = 0; bx < tp.bx; bx++) {
  const blk = tp.block(bx, by);
  if (!blk) continue;
  for (let k = -1; k < 9; k++) {
    if (k < 0 ? !blk.len[0] : !((blk.mask >> k) & 1)) continue;
    const s = tp.tile(blk, k);
    if (!s) { bad++; continue; }
    crc = crc32(crc, new Uint8Array(s.buffer.slice(0)));
    for (const v of s) if (v > top) top = v;
    if (k < 0) base++; else fine++;
  }
  blk.tiles.clear();
}
out.topo = crc; out.base = base; out.fine = fine; out.bad = bad; out.top = top * tp.step + tp.step / 2;
out.grid = [[-39.2812345, 175.5678901], [-36.9, 174.75], [-41.29, 174.77], [-34.6, 172.9], [-38.0, 178.0]]
  .map(([la, lo]) => L.grid(la, lo).map((v, i) => v + (i ? L.OY : L.OX)));
const c = L.contours(new Uint16Array([10, 30, 10, 30]), 2, 0, 0, 32, 1, 20, null);
out.contour = Array.from(c.lines).map(v => Math.round(v * 100) / 100);
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "needs node")
class TestMapReaders(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = subprocess.run(["node", "-e", SCRIPT, "--", PI], capture_output=True, text=True, timeout=300)
        if r.returncode:
            raise AssertionError(r.stderr)
        cls.out = json.loads(r.stdout)

    def test_basemap(self):
        # Any basemap: everything in the region, the names readable, the water's rings whole (one outline, none open)
        self.assertGreater(sum(self.out["kinds"]), 10000)
        self.assertEqual(self.out["outside"], 0)
        self.assertGreater(self.out["names"], 1000)
        self.assertEqual(self.out["badName"], 0)
        self.assertEqual((self.out["outline"], self.out["open"]), (1, 0))
        self.assertGreater(self.out["rings"], 100)

    def test_basemap_as_the_radio(self):
        if sha256("basemap.bin") != BASEMAP_SHA256:
            self.skipTest("pi/maps/basemap.bin isn't the one the radio's reader was run on")
        # The radio's basemap_lines and basemap_points over the whole region, every record in order
        self.assertEqual("%08X" % self.out["lines"], "E70E8481")
        self.assertEqual("%08X" % self.out["points"], "18BD8DD5")
        self.assertEqual(self.out["kinds"], [6883, 10906, 47021, 224, 1271, 36561, 286])
        self.assertEqual(self.out["spots"], 3200)
        self.assertEqual(self.out["rings"], 885)

    def test_heights(self):
        # Any height map: every tile decodes, and the highest is Ruapehu's (2797 m), give or take the code's steps
        self.assertEqual(self.out["bad"], 0)
        self.assertGreater(self.out["base"], 10000)
        self.assertTrue(2700 < self.out["top"] < 2800, self.out["top"])

    def test_heights_as_the_radio(self):
        if sha256("north-island.topo") != TOPO_SHA256:
            self.skipTest("pi/maps/north-island.topo isn't the one topoTool check was run on")
        # topoTool check: 20426 base tiles and 22923 fine tiles, the samples' CRC-32 29D2735C
        self.assertEqual((self.out["base"], self.out["fine"]), (20426, 22923))
        self.assertEqual("%08X" % self.out["topo"], "29D2735C")

    def test_grid(self):
        # nav_nztm_mm's millimeters for the same places
        radio = [(1821490.038, 5648870.149), (1755918.613, 5914790.929), (1748208.429, 5427538.509),
                 (1590830.652, 6171309.413), (2039122.411, 5782371.760)]
        for (e, n), (x, y) in zip(radio, self.out["grid"]):
            self.assertAlmostEqual(x, e, delta=0.01)
            self.assertAlmostEqual(y, n, delta=0.01)

    def test_contour(self):
        # A square 32 m a side, 10.5 m on its west side and 30.5 m on its east: the 20 m line runs north to south,
        # 9.5 / 20 of the way across
        self.assertEqual(self.out["contour"], [15.2, 0, 15.2, -32])


if __name__ == "__main__":
    unittest.main()
