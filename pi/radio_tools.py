#!/usr/bin/env python3
# radio_tools.py - the radio jobs the phone panel runs on the programming cable, with the RadioFoundry tools of a
# Tramper Nav Basic build (fw_store.py keeps them): run by tramper_pi.py as its own process while the bridge is
# stopped, one job at a time, telling the panel how it goes as JSON lines on stdout ({"log"}, {"progress"},
# {"state"}, then {"result"} or {"error"}).
#
#   radio_tools.py --tools DIR --port DEV probe
#   radio_tools.py --tools DIR --port DEV backup --out FILE [--cache FILE]
#   radio_tools.py --tools DIR --port DEV restore --image FILE [--keep-settings]
#   radio_tools.py --tools DIR --port DEV update --image BIN --manifest JSON [--route auto|bootloader]
#                                                [--stock FILE] [--wait 120]
#   radio_tools.py --tools DIR stock --stock FILE
#
# probe     the running firmware: board, commit, codec, chip ID, whether it offers stub entry
# backup    the codeplug (codeplug_store.REGIONS) over the fast codeplug protocol, into a flat image; with a cache (an
#           earlier backup) only the blocks that changed are read
# restore   the codeplug back: only the 4 KB blocks that differ, then compared with the radio's again; with
#           --keep-settings not the codeplug settings area (the Pi's codeplug editor: the radio's own settings, as
#           the ballistics calculator's, stay as the radio has them)
# update    the firmware, as rfoundry flash does on the serial route (RadioFoundry's tools/rfoundry/rfoundry/
#           serialflash.py): auto through stub entry, with the radio running RadioFoundry (no keys to hold, the codec and
#           the codeplug stay), and nothing else; bootloader through Baofeng's update mode (PTT and SK1 at power-on),
#           which erases the codec slot, so it needs the codec made from the stock firmware file. Then the radio's
#           VERSION after its restart
# stock     check a stock firmware file holds the codec the update mode route needs

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import codeplug_store  # noqa: E402

BOARD = "dm32"


class JobError(Exception):
    pass


class Out:
    """The job's lines to the panel"""

    def __init__(self, stream=None):
        self.stream = stream or sys.stdout
        self.last = 0.0

    def send(self, **kw):
        self.stream.write(json.dumps(kw) + "\n")
        self.stream.flush()

    def log(self, *a):
        text = " ".join(str(x) for x in a).strip()
        if text:
            self.send(log=text)

    def progress(self, done, total, what=""):
        now = time.monotonic()
        if done >= total or now - self.last >= 0.25:
            self.last = now
            self.send(progress={"done": done, "total": total, "what": what})

    def state(self, text):
        self.send(state=text)


def use_tools(tools):
    """The build's tools on the path: tools/ (cps_fast, cps_client, serial_loader, hrc7000_codec), stub/ (stubtool),
    tools/rfoundry (the rfoundry package)"""
    for sub in ("stub", "tools", os.path.join("tools", "rfoundry")):
        path = os.path.join(tools, sub)
        if not os.path.isdir(path):
            raise JobError("the build's tools are incomplete (%s is missing): check for a new build" % sub)
        sys.path.insert(0, path)


def probe(dev, stub=True):
    from rfoundry import serialflash as sf
    p = sf.probe(dev)
    if not p:
        return None
    p = dict(p)
    if stub:
        p["stub"] = sf.stub_offered(dev)
    return p


def need_rfoundry(dev):
    p = probe(dev, stub=False)
    if not p:
        raise JobError("The radio doesn't answer on the programming cable: is it switched on, running Tramper Nav "
                       "Basic, with the cable in?")
    from rfoundry import boards
    b = boards.from_debuglink_name(p.get("board") or "")
    if b is None or b.id != BOARD:
        raise JobError("The radio on the cable reports board %r, not a DM-32UV" % p.get("board"))
    if "CPS_FAST" not in str(p.get("features", "")).split(","):
        raise JobError("This firmware has no fast codeplug protocol: update the radio first")
    return p


def fast_link(dev):
    import cps_client
    import cps_fast
    return cps_fast.FastLink(cps_client.SerialTransport(dev), timeout=2.0)


def cmd_probe(a, out):
    p = probe(a.port)
    return {"answer": bool(p), **(p or {})}


def cmd_backup(a, out):
    p = need_rfoundry(a.port)
    cache = None
    if a.cache:
        with open(a.cache, "rb") as f:
            cache = f.read()
    link = fast_link(a.port)
    t0 = time.monotonic()
    try:
        out.state("Reading the codeplug")
        img = link.read_image(codeplug_store.REGIONS, cache=cache,
                              progress=lambda n, t: out.progress(n, t, "blocks read"))
    finally:
        link.close()
    with open(a.out, "wb") as f:
        f.write(img)
    return {"uid": p.get("uid") or "radio", "git": p.get("git"), "board": p.get("board"), "moved": link.moved,
            "seconds": round(time.monotonic() - t0, 1), "bytes": len(img)}


def cmd_restore(a, out):
    with open(a.image, "rb") as f:
        img = bytearray(f.read())
    if len(img) < codeplug_store.IMAGE_SIZE:
        img += b"\xff" * (codeplug_store.IMAGE_SIZE - len(img))
    regions = codeplug_store.REGIONS_NOT_SETTINGS if a.keep_settings else codeplug_store.REGIONS
    p = need_rfoundry(a.port)
    link = fast_link(a.port)
    t0 = time.monotonic()
    try:
        info = link.info()
        if not info.get("writable"):
            raise JobError("The radio's codeplug storage can't be written now (storage not ready)")
        out.state("Writing the codeplug")
        n, sent = link.write_image(img, regions, progress=lambda d, t: out.progress(d, t, "blocks written"))
        out.state("Comparing")
        bad = link.verify(img, regions)
    finally:
        link.close()
    if bad:
        raise JobError("After the write, %d block(s) differ from the backup (the first at 0x%X)" % (len(bad), bad[0]))
    return {"uid": p.get("uid") or "radio", "written": n, "stream_bytes": sent,
            "seconds": round(time.monotonic() - t0, 1)}


def cmd_stock(a, out):
    from rfoundry import boards
    from rfoundry import serialflash as sf
    board = boards.get(BOARD)
    with open(a.stock, "rb") as f:
        data = f.read()
    dc = sf.tool("hrc7000_codec")
    try:
        prof, code, tables = dc.extract(data, board=board.id)
    except dc.ExtractError as e:
        raise JobError("Not a stock DM-32UV firmware file this build knows: %s" % e)
    return {"name": prof.get("name"), "bytes": len(data)}


def cmd_update(a, out):
    from rfoundry import boards, manifest as mf
    from rfoundry import serialflash as sf
    board = boards.get(BOARD)
    with open(a.image, "rb") as f:
        image = f.read()
    try:
        m = mf.load(a.manifest)
        mf.verify(m, image, board.id)
    except mf.ManifestError as e:
        raise JobError("The build doesn't check out: %s" % e)
    app, slot = sf.split_slot(board, image)
    stock = None
    if a.stock:
        with open(a.stock, "rb") as f:
            stock = f.read()
    dev = a.port
    found = None
    offered = False
    if a.route != sf.BOOTLOADER:
        found = sf.probe(dev)
        if found:
            pb = boards.from_debuglink_name(found.get("board") or "")
            if pb is None or pb.id != board.id:
                raise JobError("The radio on the cable reports board %r, the build is for the DM-32UV: refused"
                               % found.get("board"))
            offered = sf.stub_offered(dev)
            out.log("The radio runs RadioFoundry %s (codec %s), stub entry %s"
                    % (found.get("git"), found.get("codec"), "offered" if offered else "not offered"))
    try:
        route, why = sf.choose_route(a.route, found, offered)
        out.log("Route: %s: %s" % (route, why))
        if a.route == "auto" and route != sf.STUB:
            # Install means the way without keys; update mode is asked for by its own button
            if not found:
                raise JobError("The radio doesn't answer on the programming cable: switch it on, with the cable in. If "
                               "it won't start, or runs Baofeng's firmware, install through update mode instead")
            raise JobError("The firmware on the radio can't take an update without keys (it has no stub entry): "
                           "install through update mode instead")
        # the radio's own codec stays on the stub route; the update mode route needs one made from the stock file
        asked = "keep" if route == sf.STUB and board.codec_present((found or {}).get("codec")) else "auto"
        mode, cwhy, risk, expect_codec, source = sf.decide_codec(board, route, asked, slot is not None,
                                                                 stock is not None, found)
        if mode == "merge" and source == "file":
            slot, name = sf.slot_from_file(board, app, stock)
            out.log("Codec made from your stock file (%s)" % name)
        out.log("Codec: %s: %s" % (mode, cwhy))
        if risk:
            out.log("Note: " + risk)
        raw = sf.contiguous(board, app, slot if mode == "merge" else None)
        for line in sf.describe(board, route, raw, mode):
            out.log(line)
        if route == sf.STUB:
            out.state("Writing the firmware")
            written, same = sf.flash_stub(dev, raw, log=out.log,
                                          progress=lambda d, t: out.progress(d, t, "changed sectors"))
            out.log("%d sector(s) written, %d unchanged, each checked by CRC" % (written, same))
        else:
            for line in sf.update_mode_steps(board):
                out.log(line)
            out.state("Waiting for the radio in update mode (PTT and SK1 at power-on)")
            sf.flash_bootloader(dev, raw, board, log=out.log, wait_s=a.wait, name=os.path.basename(a.image),
                                progress=lambda d, t: out.progress(d, t, "blocks written"))
    except sf.SerialError as e:
        raise JobError(str(e))
    out.state("Waiting for the radio to start")
    after = sf.wait_for_rfoundry(dev, 30)
    want = m.get("git")
    result = {"route": route, "codec_mode": mode, "expected_git": want, "git": (after or {}).get("git"),
              "codec": (after or {}).get("codec")}
    if after is None:
        result["note"] = ("The radio didn't answer after the restart. If its screen shows the start-up, all is well; if "
                          "it stays dark, install again through update mode")
    elif want and not str(after.get("git") or "").startswith(want):
        raise JobError("The radio restarted with %s, not the build's %s" % (after.get("git"), want))
    elif not board.codec_present(after.get("codec")):
        result["note"] = "The radio has no codec (codec=%s): FM works, DMR voice is off" % after.get("codec")
    return result


COMMANDS = {"probe": cmd_probe, "backup": cmd_backup, "restore": cmd_restore, "update": cmd_update,
            "stock": cmd_stock}


def main(argv=None, stream=None):
    ap = argparse.ArgumentParser(description="The panel's radio jobs on the programming cable")
    ap.add_argument("--tools", required=True, help="a build's tools (fw_store.tools_dir())")
    ap.add_argument("--port", help="the programming cable's serial port")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    b = sub.add_parser("backup")
    b.add_argument("--out", required=True)
    b.add_argument("--cache")
    r = sub.add_parser("restore")
    r.add_argument("--image", required=True)
    r.add_argument("--keep-settings", action="store_true", help="leave the radio's codeplug settings area as it is")
    u = sub.add_parser("update")
    u.add_argument("--image", required=True)
    u.add_argument("--manifest", required=True)
    u.add_argument("--route", choices=("auto", "bootloader"), default="auto")
    u.add_argument("--stock")
    u.add_argument("--wait", type=int, default=120)
    s = sub.add_parser("stock")
    s.add_argument("--stock", required=True)
    a = ap.parse_args(argv)
    out = Out(stream)
    try:
        use_tools(a.tools)
        if a.cmd != "stock" and not a.port:
            raise JobError("No programming cable found")
        out.send(result=COMMANDS[a.cmd](a, out))
        return 0
    except JobError as e:
        out.send(error=str(e))
    except Exception as e:      # the tools' own errors (a cable pulled out, a radio that stopped answering)
        out.send(error="%s: %s" % (type(e).__name__, e))
    return 1


if __name__ == "__main__":
    sys.exit(main())
