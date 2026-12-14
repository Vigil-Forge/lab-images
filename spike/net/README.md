# Spike: networking lab guest (not released, not pinned)

Design note approved 2026-12-14: Networking lessons 3, 5, 9 and 10 run in one
v86 guest where each machine is a network namespace, joined by veth cables
and bridges. This branch measures that before anything goes into v1.2.0.
Nothing here is released: the net images are built with `mode=test` only
(the workflow refuses anything else for them), and their files are named
`vflab-net-*` / `vflab-netfrr-*`.

## What's here

- `br2-external/configs/vigilforge_labnet_defconfig`: the base guest plus
  iproute2, nftables, tcpdump, netcat-openbsd, wireguard-tools and BIRD 2
  (OSPF, static, birdc). `vigilforge_labnet_frr_defconfig` adds FRRouting,
  for a size and memory comparison only.
- `br2-external/board/v86-net/`: the kernel (`linux-net.config` merged on
  top of `../v86/linux-tiny.config`; `make-linux-net-defconfig.sh` makes
  `linux.defconfig` at HZ=100 and `linux-hz250/1000.defconfig`), no network
  card driver (the script fails if one is enabled), BusyBox `unshare` and
  `nsenter`, and the lab tools `vf-net` and `vf-enter` in `/usr/local/bin`
  (on PATH), with three topologies in `/usr/share/vflab/topo/`.
- `make-office-pcap.py`: writes the lesson 3 Wi-Fi capture, deterministic
  (fixed seed `20261214`, fixed timestamps, standard library only). Its
  SHA-256 is in `office.pcap.sha256`; the build regenerates it with
  `--check` and ships it at `/usr/share/vflab/office.pcap`.
- `web/` and `measure.py`: the browser measurement (boot, download size, tab
  memory, netem accuracy at HZ 100/250/1000, WireGuard handshake, BIRD
  convergence, the IPv6 lesson's mechanics).

## Pass marks (design note)

Download (gzip) at most 8 MB; ready in at most 15 s with the CPU 4x slower;
peak tab memory at most 700 MB with the largest topology.
