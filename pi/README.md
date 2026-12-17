# Raspberry Pi: the radio's companion, run from your phone

Your Pi 2 sits beside the DM-32UV and makes its own Wi-Fi, so your iPhone joins
it directly (no router) and runs everything from Safari:

- **Send:** take or pick a photo, see it as an SSTV picture with your callsign
  (and the DROP's weather) on it, and send it into the radio.
- **Received:** every SSTV picture the radio hears, decoded in colour on the
  Pi (Robot 36 and 72, Martin 1 and 2, Scottie 1, 2 and DX, PD 50, 90, 120 and
  180), shown live while it comes in. Save any of them to Photos, or send one on.
- **GPS:** the radio's track, waypoints and courses, copied to the Pi by
  itself each time the programming cable goes in (only what's new after the
  first time). Each day's walk drawn with its height profile, and GPX files
  for any maps app. The radio's GPS also sets the Pi's clock.
- **Weather:** the Kestrel DROP read over Bluetooth and sent to the radio
  through an ordinary, **uncut** programming cable.
- **Packet:** APRS text messages with other stations, and packet radio
  through the radio: a terminal for BBSs, nodes and other stations, your own
  mailbox others connect to, the channel's chat, the stations heard. The
  radio can also be a KISS TNC for APRS apps on the Pi's Wi-Fi.
- **Voice:** a recording from your phone sent over the radio: as packet data
  for another Tramper Pi (which plays it back), or on FM for anyone listening,
  with your callsign in Morse after it.
- **Radio:** NZART's repeater maps and its 2 m / 70 cm band plan, kept on the
  Pi for the field. The radio's firmware: each new Tramper Nav Basic build
  fetched from GitHub by itself, installed from your phone over the
  programming cable. Its codeplug: backed up by itself, written back, and
  edited on your phone in RadioFoundry's Codeplug Editor.
- **Pi:** clock, temperature, storage, restart and shut down.

The page has five tabs: **Summary** (the radio, the GPS, the weather and packet
at a glance, and what's new), **Messages** (APRS, voice memos, and mail once it
is set up), **Pictures** (sent and heard, and **Send a picture**), **GPS** and
**More** (repeater maps, band plans, packet radio, the weather station,
firmware, codeplug backups, your settings and the Pi). A page under More or
Pictures has a back button at the top.

On an iPad in landscape, or a laptop, the same page turns into a sidebar with
the tabs, and a list beside what it opens: conversations beside the one you
read, More's list beside its page. The screen's width decides (1,000 points
and wider), so there is nothing to set and turning the iPad switches it.

```
DROP ))) USB Bluetooth adapter --+
iPhone ))) USB Wi-Fi adapter ----+-- Pi 2 --- USB programming cable ---> radio's K1 jack: weather, GPS copy
                                 +---------- USB sound card + APRS-K1 cable ---> radio's K1 jack: SSTV out and in
```

The radio has one K1 jack. With Tramper Nav Basic's SSTV on the radio, the
**programming cable does everything**: weather, the GPS copy, and SSTV both
ways (the radio sends the picture itself and forwards what it hears; see
below). The APRS-K1 cable and the sound card are still there for SSTV through
the radio's microphone and speaker. Leave both plugged into the Pi and swap the
plug at the radio; the Pi notices which one is in.

## What you need

| Part | Notes |
|---|---|
| USB Wi-Fi adapter that can be an **access point** | Only on a Pi 2: a Pi 3 or newer has Wi-Fi and Bluetooth built in and needs neither adapter. One with a Ralink **RT5370** or **RT5372** chip works out of the box (about NZ$10–15). Check any other with `iw list`: under "Supported interface modes" it must list `AP` |
| USB sound card with a 4-pole headset jack | For SSTV. The APRS-K1's plug is a phone-style 4-pole one. A card with separate mic and headphone jacks needs a headset splitter |
| Your BTECH APRS-K1 cable | Sound card to the radio for SSTV |
| Your programming cable | Pi to the radio for the weather and the GPS copy |
| 5 V 2.5 A micro-USB supply | Four USB devices on a Pi 2 need a good one |

The GPS copy needs the radio's firmware with the copy command (Tramper Nav
Basic with "NAV" in its debug link: the build after the weather update).
Packet radio and the Packet tab's messages need the build with packet radio
(the one after the start-up update).

## 1. The SD card

1. In Raspberry Pi Imager pick your Pi (**Raspberry Pi 2** or **3**), then
   **Raspberry Pi OS Lite (32-bit)**.
2. In its settings: a user and password, **Enable SSH**, and your time zone.
3. Leave the card in the computer for step 2.

## 2. Install

The Pi has no screen, so this is the one time it needs a computer, or
**Termius** on your iPhone (a free SSH app).

1. With the card still in the computer, copy this whole `pi` folder onto the
   card's **bootfs** drive (the one that opens on Windows or a Mac). Or skip
   this and download it from GitHub in step 4.
2. Put the card in the Pi, plug in the Bluetooth and Wi-Fi adapters and an
   Ethernet cable to your router, and power it up. Give it two minutes.
3. Connect to it: `ssh user@raspberrypi.local` from a computer, or a new host
   `raspberrypi.local` in Termius, with the user and password from step 1.
4. Run:

```
sudo sh /boot/firmware/pi/install.sh
```

Or straight from GitHub (the Pi needs the Ethernet cable for this):

```
curl -L https://github.com/cheeseoverdose/tramper-pi/archive/refs/heads/main.tar.gz | tar xz
sudo sh tramper-pi-main/pi/install.sh
```

It asks for a password for the Pi's Wi-Fi (8 or more characters), installs
everything, and starts the bridge, the SSTV receiver, the hotspot and the
panel. While it still has the internet it then fetches the newest firmware
build and NZART's maps in the background (a few minutes). It also renames the Pi **tramper**: from now on it is `tramper.local`
(in Termius too: change the host from `raspberrypi.local`). Run it again any
time to update them or change the password: copy the new `pi` folder over the
old one first (`scp -r pi user@tramper.local:` puts it in your home folder;
then `sudo sh pi/install.sh`), or run the two GitHub lines again.

## 3. Your phone

1. Settings > Wi-Fi > **TramperPi**, with the password you chose. The panel
   **pops up by itself** (the Pi is a captive portal, like a hotel's Wi-Fi
   sign-in page).
2. When you're done with it, tap **Cancel**, then **Use Without Internet**: the
   phone stays on the Pi's Wi-Fi and keeps using its mobile data for the
   internet. (At home, with the Pi on Ethernet, it says **Done** instead, and
   the phone gets the internet through the Pi.)
3. Any time after that, in Safari: **tramper.local** (or http://10.42.0.1).
   Share > **Add to Home Screen** there gives it an icon that opens full screen.
   The pop-up window can't download files and may not let you pick photos:
   use Safari for those.
4. More > **Callsign and pictures**: your callsign.

At home with Ethernet plugged in, the phone gets the internet through the Pi
too, and the panel is also at tramper.local on your home Wi-Fi.

If the phone sees **TramperPi** but can't join, run the install again (step 2,
the two GitHub lines, with the Ethernet cable in), then on the phone tap the
(i) beside TramperPi, **Forget This Network**, and join it again.

## Sending a picture

**Through the programming cable (the easy way):** on the radio, pick the FM
channel to send on and open **Tools > SSTV**. In Pictures > **Send a picture**, pick a photo or
a test pattern and a mode, then **Send picture**. The radio keys and sends it
by itself (no PTT to hold), and its screen shows **TX** and the picture going
out. If someone is talking on the channel it waits for it to clear. **Send
through** (More > Callsign and pictures) is **Auto** by default: the radio when its SSTV
screen is open with the programming cable in, the sound card otherwise. The
level is the radio's APRS level. The radio's own test patterns (press **#** on
its SSTV screen) work without the Pi at all.

**Through the sound card and the APRS-K1 cable:**

1. Radio: the FM channel to send on, the APRS-K1 cable in the K1 jack.
2. Pictures > **Send a picture**: **Add a photo**, pick the mode (Robot 36 is quickest), check
   the preview.
3. **Send picture**. When the countdown says **HOLD PTT**, press and hold the
   radio's PTT until it reaches 0. The DM-32UV's VOX can't be relied on, so PTT
   is by hand.
4. First time: set the audio level with a friend listening (More > Sound card,
   Send a test tone, holding PTT). Start at 40%.

**Test patterns** (under your photos in Send a picture): colour bars, gray
steps, a grid and a test card, each with your callsign, drawn at the size of
whichever mode you pick. The grid shows a slanted or squashed picture at a
glance; the bars and steps show the colours and the audio level.

Every picture you send is kept on the Pictures tab, marked **SENT**, beside
the ones heard. Pictures go out in Robot 36 (36 s), Scottie 1 (1 min 50 s),
Martin 1 (1 min 54 s) or PD 120 (2 min 7 s): all under 2.5 minutes on the air,
the most the Pi puts out for anything.

Keep the radio's transmit timeout longer than the picture: Robot 36 takes 39 s
with its lead-in, PD 120 a little over 2 minutes (the radio's default, 3
minutes, is fine).

## Receiving pictures

**Through the programming cable:** with **Tools > SSTV** open on the radio,
everything its SSTV screen hears comes to the Pi as the tone the radio measures
(not as sound: that came out grainy) and is decoded here in colour, while the
radio shows it in gray. Pictures the radio sends from its own menu come too,
marked **SENT**. The Pictures tab marks a picture going out **TX** and one
coming in **RX**.

**Through the APRS-K1 cable:** the Pi listens while **Listen for pictures** is
on (Pictures tab): set the radio's volume about halfway and leave it on the
channel. A picture shows up
on the Pictures tab as it comes in, line by line, marked **HEARD**, and stays
on the Pi (the newest 200). Tap one to see it full size, then touch and hold it to save it
to Photos. **Send it on** puts it with your photos, your callsign at the
bottom, to send back or on.

It finds each picture by its VIS header, straightens it by the sync pulses
(a sound card a little fast or slow doesn't slant it) and takes off a tuning
error, so SSB pictures on HF come out too. A picture that fades out partway is
kept as far as it came. While the Pi sends, it doesn't listen to itself.

## The GPS copy

Plug the programming cable into the radio and switch it on: the GPS tab says
**Copying**, then **Up to date**. The first copy of a full track log takes a
minute or two; after that only the new points cross the cable, every 10
seconds while it stays in. The radio only reads its memory for this: nothing
on it changes, and it carries on recording.

The Pi keeps everything it has copied, also after the radio deletes its track
or writes over its oldest points, so copy before you clear the radio. The
waypoints the radio no longer has stay on the Pi too. **Save this day as GPX** or
**Save every day as GPX** gives a GPX file: Safari puts it in Files, and Gaia GPS,
OsmAnd or Topo GPS open it.

## Packet radio

More > **Packet radio**, with the programming cable in (APRS messages are
under Messages). The radio is the Pi's
1200 baud modem on the FM channel it is on, and the Pi does the rest. Leave
Tools > APRS > **KISS on USB off** on the radio.

**Messages > APRS** are APRS text messages, through the radio's own APRS: its
callsign and APRS frequency (Tools > APRS), so they work with packet off too.
Tap **New message**, give the callsign with its SSID (ZL2XYZ-9), and send.
Each of yours says how it went: *sending* while the radio tries, *delivered*
when the other station's radio says so, *not delivered* when no answer came
(**Send again** queues it again), or *sent* with **Ask for delivery** off.
**Add my GPS position** puts where you are at the end (then 47 characters, not
67). Messages heard show up here with a badge on Messages until you read them,
and reading them here marks them read on the radio too. The radio keeps its
last 8; the Pi keeps them all. Deleting a conversation here deletes it from
the radio's list too.

**Packet on** (the button at the top, or the switch on the Summary) makes the radio hand every frame it
hears on its channel to the Pi and send the Pi's: on the APRS frequency and on
any other FM channel. The status strip shows **PKT** while it is on, and
**TX PKT** while it sends. Sending needs an FM simplex channel in the amateur
band that the radio may transmit on; the page says when the channel can't.
Packet goes off by itself 30 seconds after the Pi stops asking (the cable
out, the Pi off).

| Page | What it does |
|---|---|
| Terminal | **Connect** to a BBS, a node or another station (ZL2BBS-1, through digipeaters with **via** if it's out of reach). Type and **Send**; Enter alone sends an empty line (*more*, on most BBSs). Not connected, what you type goes to everyone listening (to CQ: unproto), and what others send that way shows up here too. **Save as text** keeps the session |
| Mailbox | Your own little BBS: stations connect to your callsign with SSID 1 (ZL1ABC-1), list what's for them (L), read it (R 3), leave you or someone else a message (S ZL3KEA) and say bye (B). You see every message here, and can leave one for someone to collect |
| Heard | Every station the radio heard on the channel, when, how often and through which digipeaters, and the monitor: each frame as it went by |
| Setup | The terminal's and the mailbox's SSIDs, the mailbox on or off, where unproto lines go and through which digipeaters, an ID beacon (off unless you set one), and KISS over Wi-Fi |

**KISS over Wi-Fi** makes the radio a KISS TNC for apps on a phone or laptop
on the Pi's Wi-Fi (APRSdroid, Xastir, YAAC, PinPoint: KISS over TCP to
tramper.local or 10.42.0.1, port 8001). Packet stays on while an app is
connected. The radio sends only frames from your callsign, whatever an app
asks. Off by default: at home anyone on your network could reach it.

Connected mode is AX.25 2.2's (modulo 8, 128 bytes a frame, two frames out
at a time to fit the radio's queue), so it works with FBB, BPQ and JNOS BBSs
and nodes, and with other Tramper Pis.

## Voice memos

Messages > **Voice**, with the programming cable in. Record in **Voice Memos** on
the phone, then on the recording tap **⋯ > Save to Files** and pick it in
**Add a recording** (or pick **Take Video** there: the Pi keeps only the
sound). The Pi trims the silence, evens out the level and keeps up to 60 s.
**Say your callsign in it.** Tap a recording to hear it, then send it one of
two ways:

- **As data** (for a Tramper Pi): the recording in Codec2 (**Clear**, 1300
  bit/s, or **Short**, 700 bit/s), sent in packet frames through the radio's
  modem, to a callsign or (left empty) to anyone. Packet goes on for it. A 10 s
  memo takes about 30 s on the air in Clear, 20 s in Short. Another Tramper Pi
  with packet on puts it back together and plays it under Messages > Voice,
  with a badge until you've heard it. When the memo was for that station, it asks once
  or twice for any pieces it missed; anyone else plays silence in their place.
- **On FM** (for anyone): the radio plays it on the FM channel it is on, at
  that channel's power, then sends your callsign in Morse. No PTT to hold:
  pick the channel first. The page says whether the radio's channel will take
  it (FM, in an amateur band, one it may transmit on, its time-out long
  enough). It waits up to 30 s for a busy channel to clear. **PTT on the
  radio** or **Stop the memo on FM** stops it. Needs Tramper Nav Basic with
  voice memos (More > Firmware updates it).

Nothing goes on the air for more than 2.5 minutes: a 60 s memo is about 90 s
as Clear data, 50 s as Short and 65 s on FM, and pieces asked for again stop at
2.5 minutes. The radio refuses an FM memo over 2 minutes itself.

### The law (New Zealand)

The General User Radio Licence for Amateur Radio Operators (Notice 2025,
section 6) is what applies. How the memos stay inside it:

| Condition | How |
|---|---|
| 2: your callsign at least every 15 minutes | Say it in the memo. Every data frame carries it as the sender (the radio refuses any other), and an FM memo ends with it in Morse |
| 3: amateur purposes, nothing for money | Your own messages, nothing commercial |
| 4: nothing encoded to hide its meaning | Codec2 is open and published; nothing is encrypted; every memo starts with a plain-text line naming the format and this page, and the format is below |
| 7: no beacons, repeaters or fixed links | You send each memo; nothing is relayed or repeated. A receiving Pi only asks for missing pieces of a memo sent to it |

Use a band-plan data frequency for data memos, not the APRS one (144.575).

### The data format

Version 1, for anyone who wants to decode the memos. Each memo is AX.25 UI
frames (PID F0) from the sender to the station it is for, or to `VMEMO` for
anyone. The information field starts with `VMEM`, then (big endian) the
version (1), the kind (`H` header, `D` data, `E` end, `R` ask again), the memo
number (16 bits), the mode (0: Codec2 1300, 1: Codec2 700C) and the number of
chunks (16 bits). Then:

| Kind | What follows |
|---|---|
| H | the Codec2 bytes in all (32 bits), the length in ms (32 bits), a plain-text note: who, how long, the mode, and this page |
| D | the chunk's number (16 bits), then its Codec2 frames: 32 frames (1.28 s) of 7 bytes in 1300, 56 frames (2.24 s) of 4 bytes in 700C |
| E | the CRC-32 of all the chunks' bytes in order |
| R | sent by the station the memo was for, to its sender: a count (8 bits), then the missing chunks' numbers (16 bits each) |

The Codec2 frames are the codec's own (`c2enc` from codec2 1.2 makes them),
with nothing around them. A missing chunk plays as silence.

## Maps, band plans, firmware and codeplug (More)

**Repeater maps** shows NZART's ten repeater maps (VHF and UHF for each island,
data and digipeaters, Wellington and Wairarapa, the National System, the
AREC ZL TRBO DMR network and the beacons). Tap one to open it: **+** and **−**
zoom, **Open** gives it to Safari to zoom further or save to Photos. **Band
plans** shows NZART's 2 m and 70 cm band plan page by page, with the PDFs of
it and of the whole band plan. The Pi fetches them from nzart.org.nz while it
has the internet (at home on Ethernet), looks for newer ones once a day, and
finds next year's maps by itself. They are NZART's: they stay on the Pi, for
you.

**Firmware** says what the radio runs and what the Pi has. Each push to
Tramper Nav Basic that builds clean is a release on GitHub, and the Pi looks
for a new one every hour while it has the internet, checks every file against
the release's checksums, and keeps the newest five and the one on the radio.
**Install** writes it over the programming cable with the radio on and
running Tramper Nav Basic: no keys to hold, only the parts that changed are
written, and the codeplug, the settings and the codec stay. The Pi backs up
the codeplug first, and checks the radio runs the new build after its
restart.

If the radio won't start, or runs Baofeng's firmware, it can only go through
its update mode (**The radio won't start?**). That erases the codec too, so the
Pi needs your stock firmware file once (DM32.01.01.049 or DM32.00.01.046) to
make it again; the file stays on the Pi. Tap **Install the newest through
update mode**, switch the radio off, hold PTT and SK1, switch it on and let
go: the screen stays dark while it writes. This way hasn't been tried through
the Pi on a radio yet; the RadioFoundry web installer is the tried way back.

**Codeplug backups** lists them. The bridge backs the codeplug up whenever the
radio comes onto the cable and checks it every 10 minutes (only the parts
that changed are read, so a check takes a moment); one the same as the last
isn't kept twice, and the newest 30 are kept. **Back up now**, **Download** (a
.bin that opens in the Codeplug Editor and RadioFoundry's tools), and **Write
it to the radio** (the Pi backs up what the radio has first, so you can go
back; only to the radio the backup is from).

**Codeplug Editor** opens RadioFoundry's editor from the newest build, in a new
tab. It reads and writes the radio through the Pi's cable, so it works in
Safari on the phone (no Web Serial needed). While it reads or writes, the
cable is the editor's: weather, the GPS copy and packet pause, and carry on
a minute and a half after its last read or write, or when its tab closes
(**Give the cable back** does it at once).

The Pi runs the RadioFoundry tools that come with each build, as root: it
trusts the releases of github.com/cheeseoverdose/tramper-nav-basic as it
trusts the install from GitHub.

## Weather

As before: the radio needs Tools > APRS > **KISS on USB off**, and Kestrel LiNK
closed (or the bridge stopped in More > Weather station, to use LiNK). The Pi's green
LED blinks once per reading and flashes quickly while it looks for the DROP.
The weather sentences and the GPS copy share the cable: the Pi takes turns.

## Good to know

- **Read-only card:** `sudo sh install.sh --readonly` lets you pull the power
  at any time, but photos, pictures heard and the GPS copy then only last until
  the next restart. Otherwise use the panel's **Shut down** first.
- **Hum in pictures heard or sent:** the Pi and the radio joined by two cables
  can make a ground loop. A USB isolator (an ADUM3160 board) between the Pi and
  the sound card breaks it.
- **Logs:** `journalctl -u tramper-pi -u kestrel-bridge -u sstv-rx -u tramper-fetch -f`.
- **Tests:** `python3 -m unittest discover -s tests` from the repository's top
  folder: packet radio against a stand-in for the radio, two Pis talking, the
  firmware builds and NZART's maps against stand-ins for GitHub and
  nzart.org.nz, the codeplug backups and the Radio tab. With a Tramper Nav
  Basic checkout beside it (`RFOUNDRY_CHECKOUT=../tramper-nav-basic`, cpsSim
  built) they also drive RadioFoundry's tools against a simulated radio, and
  with `RFOUNDRY_EDITOR` (the site's build) the Codeplug Editor in a headless
  browser through the Pi.
- **Anyone on the Pi's Wi-Fi can use the panel,** so keep the password to yourself.
- **A laptop instead of the Pi** for the weather and the GPS copy:
  `pip install bleak pyserial`, then `python kestrel_serial_bridge.py`
  (Windows, macOS or Linux); `--no-drop` for the GPS copy alone. The copy goes
  into `tramper-gps.db` beside it, packet radio's store into
  `tramper-packet.db` (the panel isn't there, so only the messages list is
  copied: `--no-packet` leaves it out). Decode a recording with
  `python sstv_rx.py --file recording.wav`.
- The Pi draws too much for a day in the bush on a power bank; the Pico W is
  the field version of the weather bridge.
