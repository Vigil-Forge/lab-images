#!/bin/sh
# Network guest, after ../v86/post-build.sh (same target tree).
set -e
TARGET="$1"
here="$(cd "$(dirname "$0")" && pwd)"

# iproute2 tools no lesson uses (hardware, RDMA, TIPC, DPLL... and the
# statistics helpers): about 1 MB, which kept the download over 8 MB.
# Kept: ip, tc, ss, bridge. BusyBox applets with the same names stay.
for t in devlink rdma dcb tipc dpll vdpa netshaper genl ifstat nstat rtacct rtmon routel lnstat ctstat rtstat; do
	f="$TARGET/sbin/$t"
	[ -e "$f" ] || [ -L "$f" ] || continue
	case "$(readlink "$f" 2>/dev/null)" in *busybox*) continue ;; esac
	rm -f "$f"
done

# The Wi-Fi capture for lesson 3, generated (deterministic) and checked
# against its recorded SHA-256.
mkdir -p "$TARGET/usr/share/vflab"
python3 "$here/make-office-pcap.py" --check "$TARGET/usr/share/vflab/office.pcap"
