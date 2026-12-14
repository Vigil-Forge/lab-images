#!/usr/bin/env python3
"""Measurements for the network guest (vflab-net-*), in Chromium (Playwright).

    measure.py SITE_DIR OUT_JSON

SITE_DIR holds web/ (index.html, measure.js) with v86 (libv86.js, v86.wasm),
the release's BIOS renamed seabios.bin and vgabios.bin, and its net kernel
and root filesystem renamed vflab.bzImage and vflab.cpio. The image is used
as built: nothing is loaded into the guest by hand.

Measures: download size (gzip -9); boot to ready with the CPU 4x slower;
tc netem accuracy (20 and 80 ms delay; 10 % loss over 200 pings) at CPU 1x
and 4x; that the check channel finds the lab tools on its own PATH; no
interface but lo before a topology, and only lo plus the topology's own
interfaces after it; the IPv6 lesson (5); WireGuard (10); BIRD OSPF
convergence, a rogue neighbour and OSPF authentication (9); the Wi-Fi
capture (3); guest and tab memory; CSP violations.

Memory: the netem and lesson pass runs RUNS times in a new tab each time;
the pass mark is the HIGHEST tab peak of those runs, at most BUDGET_MB
(one run is not enough: two runs of v1.2.0 peaked at 712 and 629 MB). Each
run records the command during which its peak was seen. Exits 1 if the
highest peak is over budget.
"""
import functools
import gzip
import http.server
import json
import re
import sys
import threading
import time
from pathlib import Path

import psutil
from playwright.sync_api import sync_playwright

SITE, OUT = Path(sys.argv[1]), Path(sys.argv[2])
TOPO = Path(__file__).resolve().parents[2] / "br2-external/board/v86-net/rootfs-overlay/usr/share/vflab/topo"
R = {"files": {}, "kernels": {}}
RUNS = 3
BUDGET_MB = 700


def serve():
    class H(http.server.SimpleHTTPRequestHandler):
        def end_headers(self):
            # The lab page's CSP: v86 needs wasm and a blob: worker, nothing else.
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; "
                             "worker-src 'self' blob:; connect-src 'self'; style-src 'self'")
            super().end_headers()

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(SITE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}/web/index.html"


def sizes():
    for f in sorted(SITE.glob("vflab*")):
        raw = f.read_bytes()
        R["files"][f.name] = {"raw_mb": round(len(raw) / 1e6, 2), "gzip9_mb": round(len(gzip.compress(raw, 9)) / 1e6, 2)}


class Tab:
    def __init__(self, browser, url, kernel, cpu):
        self.ctx = browser.new_context()
        self.page = self.ctx.new_page()
        self.cdp = self.ctx.new_cdp_session(self.page)
        self.set_cpu(cpu)
        self.peak = 0
        self.peak_at = ""
        self.page.goto(f"{url}?k={kernel}")
        # Poll with evaluate (CDP, not subject to the page's CSP): Playwright's
        # wait_for_function builds its predicate with eval, which the CSP blocks.
        deadline = time.monotonic() + 240
        while not self.page.evaluate("!!(window.vf && (window.vf.bootMs !== null || window.vf.error))"):
            if time.monotonic() > deadline:
                raise TimeoutError("guest not ready in 240 s")
            time.sleep(0.1)
        err = self.page.evaluate("window.vf.error")
        if err:
            raise RuntimeError(err)
        self.boot_ms = self.page.evaluate("window.vf.bootMs")
        # The image itself must put the lab tools on the check channel's PATH.
        self.path = self.run("echo $PATH")["out"].strip()
        found = self.run("command -v vf-net vf-enter")
        assert found["code"] == 0, f"lab tools not on the check channel's PATH: {self.path}"

    def set_cpu(self, rate):
        self.cdp.send("Emulation.setCPUThrottlingRate", {"rate": rate})

    def run(self, cmd, timeout=180_000):
        # Trailing newline: a heredoc's terminator must end its own line.
        # (Each command runs in a ( ) subshell; the guest tty cuts lines at 4 KB.)
        cmd = cmd + "\n"
        r = self.page.evaluate("([c, t]) => window.vf.run(c, t)", [cmd, timeout])
        self.sample(cmd)
        return r

    def sample(self, cmd=""):
        rss = 0
        for p in psutil.process_iter(["cmdline", "memory_info"]):
            cl = " ".join(p.info["cmdline"] or [])
            if "--type=renderer" in cl and "ms-playwright" in cl:
                rss = max(rss, p.info["memory_info"].rss)
        if rss > self.peak:
            self.peak, self.peak_at = rss, cmd.strip()[:80]

    def close(self):
        self.ctx.close()


def ping_stats(out):
    m = re.search(r"(\d+)% packet loss", out)
    loss = int(m.group(1)) if m else None
    m = re.search(r"min/avg/max = ([\d.]+)/([\d.]+)/([\d.]+)", out)
    return {"loss_pct": loss, "min": float(m.group(1)), "avg": float(m.group(2)), "max": float(m.group(3))} if m else {"loss_pct": loss}


def netem(tab):
    res = {}
    t = tab.run("vf-net up /usr/share/vflab/topo/wan.topo && echo up")
    assert t["code"] == 0, t
    check_ifaces(tab, "wan.topo")
    for cpu in (1, 4):
        tab.set_cpu(cpu)
        row = {"baseline": ping_stats(tab.run("ip netns exec branch-a ping -c 20 -i 0.2 -q 198.51.100.2")["out"])}
        for d in (20, 80):
            tab.run(f"ip netns exec branch-a tc qdisc replace dev w1 root netem delay {d}ms")
            row[f"delay_{d}ms"] = ping_stats(tab.run("ip netns exec branch-a ping -c 20 -i 0.2 -q 198.51.100.2")["out"])
        tab.run("ip netns exec branch-a tc qdisc replace dev w1 root netem loss 10%")
        row["loss_10pct"] = ping_stats(tab.run("ip netns exec branch-a ping -c 200 -i 0.05 -q 198.51.100.2")["out"])
        tab.run("ip netns exec branch-a tc qdisc del dev w1 root")
        res[f"cpu{cpu}x"] = row
    tab.set_cpu(1)
    tab.run("vf-net down")
    return res


def allowed_ifaces(topo):
    """lo, the root-side cable ends (vfpN) and the switches in the root
    namespace; lo and the declared interfaces in each machine."""
    root, ns = {"lo"}, {}
    for line in (TOPO / topo).read_text().splitlines():
        w = line.split("#")[0].split()
        if not w:
            continue
        if w[0] == "machine":
            ns[w[1]] = {"lo"}
        elif w[0] == "switch":
            root.add(w[1])
        elif w[0] == "port":
            ns[w[1]].add(w[2])
        elif w[0] == "wire":
            ns[w[1]].add(w[2]); ns[w[3]].add(w[4])
    return root, ns


def check_ifaces(tab, topo):
    """Right after vf-net up: no interface the topology did not ask for."""
    root, ns = allowed_ifaces(topo)
    got_root = set(tab.run("ls /sys/class/net")["out"].split())
    extra = {i for i in got_root - root if not re.fullmatch(r"vfp\d+", i)}
    assert not extra, f"{topo}: unexpected interfaces in the guest: {sorted(extra)}"
    for m, want in ns.items():
        got = set(tab.run(f"ip netns exec {m} ls /sys/class/net")["out"].split())
        assert got == want, f"{topo}: {m} has {sorted(got)}, expected {sorted(want)}"
    return True


def lessons(tab):
    L = {}
    L["interfaces_in_guest"] = tab.run("ls /sys/class/net")["out"].split()
    assert L["interfaces_in_guest"] == ["lo"], f"before any topology the guest must have only lo: {L['interfaces_in_guest']}"
    L["kernel"] = tab.run("uname -r")["out"].strip()
    L["meminfo_before_kb"] = int(re.search(r"MemAvailable:\s+(\d+)", tab.run("cat /proc/meminfo")["out"]).group(1))

    # Lesson 5: IPv6 left open by an IPv4-only firewall, then fixed with one inet table.
    s = {}
    s["up"] = tab.run("vf-net up /usr/share/vflab/topo/ipv6.topo && sleep 1 && ip netns exec atlas-db01 ss -tlnH")
    s["only_topology_interfaces"] = check_ifaces(tab, "ipv6.topo")
    v4 = "ip netns exec atlas-scanner nc -zv -w2 192.0.2.10 3306"
    v6 = "ip netns exec atlas-scanner nc -6 -zv -w2 2001:db8:10::10 3306"
    ssh = "ip netns exec atlas-scanner nc -zv -w2 192.0.2.10 22"
    tab.run("ip netns exec atlas-db01 nft -f - <<'X'\ntable ip f {\n chain in { type filter hook input priority 0; policy accept; tcp dport 3306 drop; }\n}\nX")
    s["ipv4_only_rule"] = {"v4": tab.run(v4)["code"], "v6": tab.run(v6)["code"]}
    tab.run("ip netns exec atlas-db01 nft flush ruleset")
    tab.run("ip netns exec atlas-db01 nft -f - <<'X'\ntable inet f {\n chain in { type filter hook input priority 0; policy accept; tcp dport 3306 drop; }\n}\nX")
    s["inet_rule"] = {"v4": tab.run(v4)["code"], "v6": tab.run(v6)["code"], "ssh_v4": tab.run(ssh)["code"]}
    s["vf_enter_hostname"] = tab.run("echo 'hostname; exit' | vf-enter atlas-db01")["out"].strip()
    s["meminfo_kb"] = int(re.search(r"MemAvailable:\s+(\d+)", tab.run("cat /proc/meminfo")["out"]).group(1))
    tab.run("vf-net down")
    L["ipv6"] = s

    # Lesson 10: plaintext on the WAN, then a WireGuard tunnel.
    w = {}
    assert tab.run("vf-net up /usr/share/vflab/topo/wan.topo")["code"] == 0
    sniff = "timeout 6 tcpdump -nAi wan1 -c 20 2>/dev/null > /tmp/sniff & sleep 1; "
    w["plaintext_seen"] = "ATLAS-PAYROLL" in tab.run(
        "ip netns exec hq nc -l -p 9000 >/dev/null & " + sniff +
        "echo ATLAS-PAYROLL | ip netns exec branch-a nc -w1 198.51.100.2 9000; sleep 6; cat /tmp/sniff")["out"]
    keys = tab.run("for m in branch-a hq; do wg genkey > /tmp/$m.key; wg pubkey < /tmp/$m.key > /tmp/$m.pub; done; echo ok")
    w["genkey_ms"] = keys["ms"]
    tab.run("for m in branch-a hq; do ip -n $m link add wg0 type wireguard; done;"
            "ip netns exec branch-a wg set wg0 private-key /tmp/branch-a.key listen-port 51820 peer $(cat /tmp/hq.pub) endpoint 198.51.100.2:51820 allowed-ips 192.0.2.2/32;"
            "ip netns exec hq wg set wg0 private-key /tmp/hq.key listen-port 51820 peer $(cat /tmp/branch-a.pub) endpoint 198.51.100.1:51820 allowed-ips 192.0.2.1/32;"
            "ip -n branch-a addr add 192.0.2.1/32 dev wg0; ip -n hq addr add 192.0.2.2/32 dev wg0;"
            "ip -n branch-a link set wg0 up; ip -n hq link set wg0 up;"
            "ip -n branch-a route add 192.0.2.2/32 dev wg0; ip -n hq route add 192.0.2.1/32 dev wg0")
    hs = tab.run("ip netns exec branch-a ping -c 1 -W 10 192.0.2.2")
    w["first_ping_over_tunnel"] = {"code": hs["code"], "ms": hs["ms"]}
    w["tunnel_ping"] = ping_stats(tab.run("ip netns exec branch-a ping -c 10 -i 0.2 -q 192.0.2.2")["out"])
    out = tab.run("ip netns exec hq nc -l -p 9001 >/dev/null & " + sniff +
                  "echo ATLAS-PAYROLL | ip netns exec branch-a nc -w1 192.0.2.2 9001; sleep 6; cat /tmp/sniff")["out"]
    w["plaintext_seen_through_tunnel"] = "ATLAS-PAYROLL" in out
    w["udp_51820_seen"] = "51820" in out
    tab.run("vf-net down")
    L["wan"] = w

    # Lesson 9: OSPF with BIRD; convergence, a rogue neighbour, then authentication.
    o = {}
    assert tab.run("vf-net up /usr/share/vflab/topo/ospf.topo")["code"] == 0
    check_ifaces(tab, "ospf.topo")
    conf = ("router id {rid};\nprotocol device {{}}\nprotocol direct {{ ipv4; interface \"lo\"; }}\n"
            "protocol kernel {{ ipv4 {{ export all; }}; }}\n{extra}"
            "protocol ospf v2 {{ ipv4 {{ import all; export {export}; }}; area 0 {{ interface \"e*\" {{ hello 2; dead 8; {auth} }}; "
            "interface \"lo\" {{ stub yes; }}; }}; }}\n")
    def write(name, text):
        tab.run(f"mkdir -p /etc/vflab && cat > /etc/vflab/{name}.conf <<'X'\n{text}X")
    for n, rid in (("r1", "192.0.2.1"), ("r2", "192.0.2.2"), ("r3", "192.0.2.18")):
        write(n, conf.format(rid=rid, extra="", export="all", auth=""))
    t = time.time()
    tab.run("for r in r1 r2 r3; do ip netns exec $r bird -c /etc/vflab/$r.conf -s /run/bird-$r.ctl; done")
    conv = None
    for _ in range(90):
        if "198.51.100.3" in tab.run("ip -n r1 route")["out"]:
            conv = round(time.time() - t, 1)
            break
        time.sleep(1)
    o["convergence_s"] = conv
    o["rss_bird_kb"] = tab.run("for p in $(pidof bird); do grep VmRSS /proc/$p/status; done")["out"].split("\n")
    write("rogue", conf.format(rid="192.0.2.30", extra="protocol static { ipv4; route 0.0.0.0/0 blackhole; }\n",
                               export="all", auth=""))
    tab.run("ip netns exec rogue bird -c /etc/vflab/rogue.conf -s /run/bird-rogue.ctl")
    poisoned = None
    t = time.time()
    for _ in range(60):
        if "default" in tab.run("ip -n r1 route")["out"]:
            poisoned = round(time.time() - t, 1)
            break
        time.sleep(1)
    o["rogue_default_route_on_r1_after_s"] = poisoned
    auth = 'authentication cryptographic; password "atlas-ospf-key" { algorithm hmac sha256; };'
    for n, rid in (("r1", "192.0.2.1"), ("r2", "192.0.2.2"), ("r3", "192.0.2.18")):
        write(n, conf.format(rid=rid, extra="", export="all", auth=auth))
        tab.run(f"birdc -s /run/bird-{n}.ctl configure")
    cleared = None
    t = time.time()
    for _ in range(60):
        r = tab.run("ip -n r1 route")["out"]
        if "default" not in r and "198.51.100.3" in r:
            cleared = round(time.time() - t, 1)
            break
        time.sleep(1)
    o["rogue_route_gone_with_auth_after_s"] = cleared
    o["meminfo_kb"] = int(re.search(r"MemAvailable:\s+(\d+)", tab.run("cat /proc/meminfo")["out"]).group(1))
    o["birdc_show_route_r1"] = tab.run("birdc -s /run/bird-r1.ctl show route")["out"][-600:]
    tab.run("vf-net down")
    L["ospf"] = o

    # Lesson 3: the Wi-Fi capture.
    c = {}
    c["deauth_frames"] = tab.run("tcpdump -nn -r /usr/share/vflab/office.pcap 'wlan type mgt subtype deauth' 2>/dev/null | wc -l")["out"].strip()
    c["eapol_frames"] = tab.run("tcpdump -nn -r /usr/share/vflab/office.pcap 'ether proto 0x888e' 2>/dev/null | wc -l")["out"].strip()
    c["signals"] = tab.run("tcpdump -nn -e -r /usr/share/vflab/office.pcap 2>/dev/null | grep -o -- '-[0-9]*dBm' | sort | uniq -c")["out"]
    c["sha256"] = tab.run("sha256sum /usr/share/vflab/office.pcap")["out"].split()[0]
    L["wifi"] = c
    return L


def main():
    sizes()
    url = serve()
    with sync_playwright() as p:
        b = p.chromium.launch()
        for k in ("vflab.bzImage",):
            boots = []
            for _ in range(3):
                tab = Tab(b, url, k, cpu=4)
                boots.append(round(tab.boot_ms / 1000, 1))
                tab.close()
            entry = {"boot_s_cpu4x": boots}
            mem = []
            for i in range(RUNS):
                tab = Tab(b, url, k, cpu=1)
                net, les = netem(tab), lessons(tab)
                if i == 0:
                    entry.update(boot_s_cpu1x=round(tab.boot_ms / 1000, 1), check_channel_path=tab.path, netem=net, lessons=les)
                    entry["csp_violations"] = tab.page.evaluate("window.vf.csp")
                else:
                    entry["csp_violations"] += tab.page.evaluate("window.vf.csp")
                mem.append({"peak_tab_rss_mb": round(tab.peak / 1e6), "at": tab.peak_at})
                tab.close()
            peak = max(m["peak_tab_rss_mb"] for m in mem)
            entry["memory_runs"] = mem
            entry["peak_tab_rss_mb"] = peak  # the pass mark: highest of the runs
            entry["memory_budget_mb"] = BUDGET_MB
            entry["memory_ok"] = peak <= BUDGET_MB
            R["kernels"][k] = entry
            OUT.write_text(json.dumps(R, indent=1))
        b.close()
    OUT.write_text(json.dumps(R, indent=1))
    print(json.dumps(R, indent=1)[:6000])
    over = [k for k, e in R["kernels"].items() if not e["memory_ok"]]
    if over:
        print(f"FAIL: highest tab peak of {RUNS} runs is over {BUDGET_MB} MB for {over}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
