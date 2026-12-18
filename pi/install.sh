#!/bin/sh
# install.sh - turn a Raspberry Pi running Raspberry Pi OS Lite into the radio's companion: the Kestrel DROP to radio
# bridge, the radio's GPS copy on a topographic map of the North Island, SSTV sending and colour SSTV receiving, packet
# radio, email by radio (to and from a home station's Gmail), the radio's firmware updates and codeplug backups, NZART's
# repeater maps and band plans, with its own Wi-Fi hotspot and a control panel for your phone, all started at power-up
# and nothing else. Run it once, with the Pi on the internet by Ethernet:
#
#     sudo sh install.sh                                   asks for a password for the Pi's Wi-Fi (the first time)
#     sudo sh install.sh --wifi-password 'longpassword'    the same without asking, or a new one
#     sudo sh install.sh --wifi-name MyPi                  another network name (default TramperPi; the panel can
#                                                          rename it too: More > The Pi)
#     sudo sh install.sh --name mypi                       the Pi's name: the panel at http://mypi.local (default
#                                                          tramper: http://tramper.local, and ssh user@tramper.local)
#     sudo sh install.sh --readonly                        also make the SD card read-only, so pulling the plug
#                                                          can't hurt it (photos and settings then last until a reboot)
#
# Run it again to update the programs: the Wi-Fi keeps its name and password unless given. Undo the read-only card
# with:
#     sudo raspi-config nonint disable_overlayfs && sudo reboot
set -e
cd "$(dirname "$0")"
[ "$(id -u)" = 0 ] || { echo "Run it with sudo: sudo sh install.sh"; exit 1; }

SSID=
NAME=tramper
PASS=
READONLY=
while [ $# -gt 0 ]; do
	case "$1" in
	--wifi-name) SSID="$2"; shift 2 ;;
	--name) NAME="$2"; shift 2 ;;
	--wifi-password) PASS="$2"; shift 2 ;;
	--readonly) READONLY=1; shift ;;
	*) echo "Unknown option: $1"; exit 1 ;;
	esac
done
# An update keeps the hotspot's name and password (the panel may have renamed it), unless given above
[ -n "$SSID" ] || SSID=$(nmcli -e no -g 802-11-wireless.ssid connection show tramper-hotspot 2>/dev/null || true)
[ -n "$SSID" ] || SSID=TramperPi
[ -n "$PASS" ] || PASS=$(nmcli -s -e no -g 802-11-wireless-security.psk connection show tramper-hotspot 2>/dev/null || true)
while [ ${#PASS} -lt 8 ]; do
	[ -n "$PASS" ] && echo "At least 8 characters, please."
	printf "A password for the Pi's Wi-Fi \"%s\" (8 or more characters): " "$SSID"
	read -r PASS
done

echo "== Packages: Bluetooth LE, serial, the web panel, SSTV pictures and sound, the band plan's pages, the hotspot,"
echo "   voice memos (ffmpeg reads a phone's recordings, Codec2 squeezes them for packet), the panel's own certificate"
echo "   for HTTPS (openssl: the Sight's camera)"
apt-get update
apt-get install -y python3-bleak python3-serial bluez rfkill \
	python3-flask python3-waitress python3-pil python3-numpy python3-venv python3-pip fonts-dejavu-core \
	alsa-utils dnsmasq-base iw poppler-utils ffmpeg codec2 openssl
command -v nmcli >/dev/null || { echo "This needs Raspberry Pi OS Bookworm or newer (NetworkManager)."; exit 1; }

echo "== The programs, started at boot: the cable's bridge (weather, GPS copy, packet, DMR data, email by radio,"
echo "   codeplug backups), the SSTV receiver, the panel, the home station's mailbox, the chronograph's listener (it"
echo "   listens only when the panel asks), and the hourly fetch (firmware builds, NZART's maps)"
install -d /opt/tramper-pi
install -m 755 kestrel_serial_bridge.py tramper_pi.py sstv_rx.py fw_store.py nzart_store.py radio_tools.py \
	mail_home.py rangefinder_explorer.py chrono.py /opt/tramper-pi/
install -m 644 radio_link.py radio_sstv.py radio_packet.py gps_store.py packet_store.py packet.py ax25.py panel.html \
	radio_panel.py codeplug_store.py pi_link.js voice_memo.py radio_voice.py mail_link.py mail_store.py \
	mail_format.py mail_filter.py map.js codeplug_edit.py aprs.py radio_aprs.py radio_dgram.py dmr_link.py \
	dmr_store.py aim.py certs.py wmm.py sight.html sight.js ball_profile.py ballistics_profile.json ble_agent.py \
	/opt/tramper-pi/
install -d /opt/tramper-pi/maps             # the GPS page's map: the radio's own basemap and height map
install -m 644 maps/basemap.bin maps/north-island.topo /opt/tramper-pi/maps/
rm -rf /opt/kestrel-bridge                  # where an earlier install put the bridge
[ -x /opt/tramper-pi/venv/bin/python ] || python3 -m venv --system-site-packages /opt/tramper-pi/venv
/opt/tramper-pi/venv/bin/pip install --quiet --disable-pip-version-check "pysstv==0.5.10"
install -m 644 kestrel-bridge.service sstv-rx.service tramper-pi.service tramper-fetch.service tramper-fetch.timer \
	tramper-mail.service tramper-chrono.service /etc/systemd/system/

systemctl daemon-reload
systemctl enable bluetooth.service kestrel-bridge.service sstv-rx.service tramper-pi.service tramper-fetch.timer \
	tramper-mail.service tramper-chrono.service

# Days in the GPS tab are New Zealand days, unless the Pi was given its own time zone
[ "$(timedatectl show -p Timezone --value 2>/dev/null)" = "Etc/UTC" ] && timedatectl set-timezone Pacific/Auckland

echo "== The Pi's name: $NAME.local (the panel at http://$NAME.local, SSH to $NAME.local)"
if [ "$(hostname)" != "$NAME" ]; then
	raspi-config nonint do_hostname "$NAME" 2>/dev/null || hostnamectl set-hostname "$NAME"
	grep -q "^127.0.1.1" /etc/hosts && sed -i "s/^127.0.1.1.*/127.0.1.1\t$NAME/" /etc/hosts \
		|| echo "127.0.1.1	$NAME" >> /etc/hosts
	systemctl restart avahi-daemon 2>/dev/null || true
fi

echo "== The captive portal: a phone joining \"$SSID\" opens the panel by itself"
# Phones ask one of these whether a Wi-Fi has internet; on the hotspot they get the Pi, which answers with the panel
# (tramper_pi.py). NetworkManager's DNS for the hotspot reads this directory
install -d /etc/NetworkManager/dnsmasq-shared.d
{
	echo "# Tramper Pi's captive portal (install.sh): the phones' internet checks come to the Pi"
	for h in captive.apple.com www.appleiphonecell.com www.itools.info www.ibook.info www.airport.us \
		 www.thinkdifferent.us connectivitycheck.gstatic.com connectivitycheck.android.com clients3.google.com \
		 www.msftconnecttest.com www.msftncsi.com detectportal.firefox.com; do
		echo "address=/$h/10.42.0.1"
	done
} > /etc/NetworkManager/dnsmasq-shared.d/tramper-portal.conf

echo "== The Wi-Fi hotspot \"$SSID\" on the Pi's own Wi-Fi or a USB adapter: the Pi is 10.42.0.1"
raspi-config nonint do_wifi_country NZ 2>/dev/null || true
rfkill unblock wifi 2>/dev/null || true
nmcli connection delete tramper-hotspot >/dev/null 2>&1 || true
# WPA2 with AES and no protected management frames (pmf): the built-in Wi-Fi of a Pi 3 or newer offers them but can't
# keep them, so a phone that uses them sees the network and can't join
nmcli connection add type wifi ifname '*' con-name tramper-hotspot autoconnect yes ssid "$SSID" \
	802-11-wireless.mode ap 802-11-wireless.band bg 802-11-wireless.channel 6 802-11-wireless.powersave 2 \
	ipv4.method shared ipv4.addresses 10.42.0.1/24 ipv6.method disabled \
	wifi-sec.key-mgmt wpa-psk wifi-sec.proto rsn wifi-sec.pairwise ccmp wifi-sec.group ccmp wifi-sec.pmf disable \
	wifi-sec.psk "$PASS" >/dev/null
if nmcli connection up tramper-hotspot >/dev/null 2>&1; then
	echo "Hotspot up. A phone that joined it before the update: forget $SSID on it, then join again."
else
	echo "The hotspot starts when the Pi has Wi-Fi that can be an access point: its own (a Pi 3 or newer) or a USB"
	echo "adapter (see README.md)."
fi

echo "== Nothing else: boot to the console, without what an appliance doesn't need"
systemctl set-default multi-user.target
for s in triggerhappy.service cups.service cups-browsed.service ModemManager.service \
	 apt-daily.timer apt-daily-upgrade.timer man-db.timer; do
	systemctl disable --now "$s" 2>/dev/null || true
done

systemctl restart kestrel-bridge.service sstv-rx.service tramper-pi.service tramper-mail.service tramper-chrono.service
systemctl restart tramper-fetch.timer
# The first fetch now, while the Pi is on the internet: the newest firmware build (its tools back up the codeplug), and
# NZART's maps and band plans. It goes on in the background: journalctl -u tramper-fetch -f
systemctl start --no-block tramper-fetch.service
echo
echo "== Done. On your phone: join the Wi-Fi \"$SSID\" and the panel pops up. In Safari it's http://$NAME.local"
echo "   (Share > Add to Home Screen gives it an icon). SSH from now on: ssh $(logname 2>/dev/null || echo user)@$NAME.local"
echo "   Logs: journalctl -u tramper-pi -u kestrel-bridge -u sstv-rx -u tramper-fetch -u tramper-mail -u tramper-chrono -f"

if [ -n "$READONLY" ]; then
	echo "== Read-only SD card (takes effect after the reboot)"
	raspi-config nonint enable_overlayfs
	echo "Reboot now: sudo reboot"
fi
