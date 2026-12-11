#!/bin/sh
# Regenerates linux.defconfig from `make tinyconfig` + linux-tiny.config.
# Usage: make-linux-defconfig.sh <clean linux source tree, same version as the
#        pinned Buildroot's latest kernel>
# Needs flex and bison (Buildroot's output/host/bin has them).
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
src="$1"
cd "$src"
make -s ARCH=i386 tinyconfig
./scripts/kconfig/merge_config.sh -m -O . .config "$here/linux-tiny.config"
make -s ARCH=i386 olddefconfig
make -s ARCH=i386 savedefconfig
{
	head -4 "$here/linux.defconfig"
	cat defconfig
} > "$here/linux.defconfig.new"
mv "$here/linux.defconfig.new" "$here/linux.defconfig"
# Every option asked for in linux-tiny.config must have survived.
grep -E '^(CONFIG_[A-Z0-9_]+=.*|# CONFIG_[A-Z0-9_]+ is not set)$' "$here/linux-tiny.config" | while read -r line; do
	grep -qxF "$line" .config || { echo "not in the final config: $line" >&2; exit 1; }
done
echo "linux.defconfig regenerated"
