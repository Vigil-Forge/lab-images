#!/usr/bin/env python3
"""Write office.pcap: the Wi-Fi capture for Networking lesson 3 (Wireless).

Deterministic: standard library only, a fixed seed, fixed timestamps. The
same Python 3 gives the same bytes; the SHA-256 is recorded in
office.pcap.sha256 and checked with --check.

What the capture holds (link type 127, 802.11 with a radiotap header that
carries the signal strength):
  - beacons from the office access point, SSID "atlas-office" (WPA2-PSK);
  - a laptop joining: authentication, association, then the WPA2 4-way
    handshake (four EAPOL-Key frames);
  - a little data;
  - a deauthentication flood: 64 frames that CLAIM to come from the access
    point (source and BSSID = the AP), sent to the laptop, reason 7, at a
    much weaker signal (-78 dBm instead of about -41 dBm) and with sequence
    numbers that don't follow the AP's own;
  - the laptop joining again: a second 4-way handshake.

So the learner finds the handshake, the burst, and that the "AP" in the
burst is an impostor: signal and sequence numbers betray it, because a
deauth frame's source MAC can be forged. That is the point of 802.11w
(protected management frames). Only locally administered MAC addresses
(02:...) are used, so no real vendor is named.

Usage: make-office-pcap.py [OUT]          (default: office.pcap here)
       make-office-pcap.py --check [OUT]  (fails unless the SHA-256 matches)
"""
import hashlib
import random
import struct
import sys
from pathlib import Path

SEED = 20261214
T0 = 1_797_210_000  # 2026-12-14 09:00:00 UTC, fixed

AP = bytes.fromhex("02a1b2000001")      # atlas-office access point (BSSID)
LAPTOP = bytes.fromhex("02a1b2000042")  # an office laptop
BCAST = b"\xff" * 6
SSID = b"atlas-office"
AP_DBM, LAPTOP_DBM, ATTACK_DBM = -41, -55, -78


def radiotap(dbm):
    # version 0, pad, length 9, present = TSFT? no: only bit 5 (antenna signal, dBm)
    return struct.pack("<BBHIb", 0, 0, 9, 1 << 5, dbm)


def mgmt(subtype, da, sa, bssid, seq, body, dbm):
    fc = struct.pack("<BB", subtype << 4, 0)  # type 0 (management)
    hdr = fc + struct.pack("<H", 0x013a) + da + sa + bssid + struct.pack("<H", seq << 4)
    return radiotap(dbm) + hdr + body


def data(da, sa, bssid, seq, payload, to_ds, dbm):
    flags = 0x01 if to_ds else 0x02  # ToDS from the laptop, FromDS from the AP
    fc = struct.pack("<BB", 0x08, flags)
    if to_ds:
        addrs = bssid + sa + da
    else:
        addrs = da + bssid + sa
    hdr = fc + struct.pack("<H", 0x002c) + addrs + struct.pack("<H", seq << 4)
    return radiotap(dbm) + hdr + payload


def ie(eid, value):
    return struct.pack("<BB", eid, len(value)) + value


RSN = ie(48, bytes.fromhex("0100" "000fac04" "0100" "000fac04" "0100" "000fac02" "0000"))  # WPA2-PSK, CCMP
RATES = ie(1, bytes([0x82, 0x84, 0x8b, 0x96, 0x0c, 0x12, 0x18, 0x24]))


def beacon(seq, ts_us):
    body = struct.pack("<QHH", ts_us, 100, 0x0411) + ie(0, SSID) + RATES + ie(3, b"\x06") + RSN
    return mgmt(8, BCAST, AP, AP, seq, body, AP_DBM)


def llc(ethertype):
    return bytes.fromhex("aaaa03000000") + struct.pack(">H", ethertype)


def eapol_key(info, replay, nonce, mic, key_data):
    # EAPOL v2, type 3 (Key), descriptor 2 (RSN)
    body = (struct.pack(">BH", 2, info) + struct.pack(">H", 16) + struct.pack(">Q", replay) + nonce
            + b"\x00" * 16 + b"\x00" * 8 + b"\x00" * 8 + mic + struct.pack(">H", len(key_data)) + key_data)
    return llc(0x888E) + struct.pack(">BBH", 2, 3, len(body)) + body


def handshake(rng, ap_seq, sta_seq, replay):
    anonce, snonce = rng.randbytes(32), rng.randbytes(32)
    mic = lambda: rng.randbytes(16)  # noqa: E731 - a stand-in MIC, not computed from a key
    return [
        (data(LAPTOP, AP, AP, ap_seq, eapol_key(0x008a, replay, anonce, b"\x00" * 16, b""), False, AP_DBM), "AP"),
        (data(AP, LAPTOP, AP, sta_seq, eapol_key(0x010a, replay, snonce, mic(), RSN), True, LAPTOP_DBM), "STA"),
        (data(LAPTOP, AP, AP, ap_seq + 1, eapol_key(0x13ca, replay + 1, anonce, mic(), rng.randbytes(56)), False, AP_DBM), "AP"),
        (data(AP, LAPTOP, AP, sta_seq + 1, eapol_key(0x030a, replay + 1, b"\x00" * 32, mic(), b""), True, LAPTOP_DBM), "STA"),
    ]


def join(rng, t, ap_seq, sta_seq, replay):
    """Authentication, association, 4-way handshake. Returns frames with times."""
    out = []
    auth_req = mgmt(11, AP, LAPTOP, AP, sta_seq, struct.pack("<HHH", 0, 1, 0), LAPTOP_DBM)
    auth_resp = mgmt(11, LAPTOP, AP, AP, ap_seq, struct.pack("<HHH", 0, 2, 0), AP_DBM)
    assoc_req = mgmt(0, AP, LAPTOP, AP, sta_seq + 1, struct.pack("<HH", 0x0411, 10) + ie(0, SSID) + RATES + RSN, LAPTOP_DBM)
    assoc_resp = mgmt(1, LAPTOP, AP, AP, ap_seq + 1, struct.pack("<HHH", 0x0411, 0, 0xc001) + RATES, AP_DBM)
    for f in (auth_req, auth_resp, assoc_req, assoc_resp):
        t += 0.0011
        out.append((t, f))
    for f, _ in handshake(rng, ap_seq + 2, sta_seq + 2, replay):
        t += 0.0043
        out.append((t, f))
    return out, t


def frames():
    rng = random.Random(SEED)
    out, t = [], 0.0
    ap_seq, sta_seq = 100, 2000
    for i in range(5):  # beacons
        out.append((t, beacon(ap_seq, int(t * 1e6)))); ap_seq += 1; t += 0.1024
    joined, t = join(rng, t, ap_seq, sta_seq, replay=1)
    out += joined; ap_seq += 4; sta_seq += 4
    for i in range(6):  # traffic (encrypted payload: random bytes)
        t += 0.031
        if i % 2:
            out.append((t, data(LAPTOP, AP, AP, ap_seq, rng.randbytes(96), False, AP_DBM))); ap_seq += 1
        else:
            out.append((t, data(AP, LAPTOP, AP, sta_seq, rng.randbytes(80), True, LAPTOP_DBM))); sta_seq += 1
    t += 0.0724
    out.append((t, beacon(ap_seq, int(t * 1e6)))); ap_seq += 1
    # The flood: forged "from the AP", weak signal, its own sequence counter.
    forged_seq = rng.randrange(3000, 3500)
    t += 0.2
    for k in range(64):
        t += 0.0021
        out.append((t, mgmt(12, LAPTOP, AP, AP, (forged_seq + k) % 4096, struct.pack("<H", 7), ATTACK_DBM)))
    t += 0.35
    out.append((t, beacon(ap_seq, int(t * 1e6)))); ap_seq += 1
    t += 1.2
    joined, t = join(rng, t, ap_seq, sta_seq, replay=3)
    out += joined
    return out


def pcap(fr):
    head = struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 127)
    recs = b""
    for t, f in fr:
        sec, usec = divmod(round(t * 1e6), 1_000_000)
        recs += struct.pack("<IIII", T0 + sec, usec, len(f), len(f)) + f
    return head + recs


def main(argv):
    check = "--check" in argv
    args = [a for a in argv if a != "--check"]
    out = Path(args[0]) if args else Path(__file__).with_name("office.pcap")
    data_ = pcap(frames())
    digest = hashlib.sha256(data_).hexdigest()
    recorded = Path(__file__).with_name("office.pcap.sha256")
    if check:
        want = recorded.read_text().split()[0]
        if digest != want:
            sys.exit(f"office.pcap: sha256 {digest} != recorded {want}")
    out.write_bytes(data_)
    print(f"{digest}  {out.name}  ({len(data_)} bytes, {len(frames())} frames)")


if __name__ == "__main__":
    main(sys.argv[1:])
