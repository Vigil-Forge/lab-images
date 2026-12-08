#!/bin/sh
# Runs after the target tree is assembled.
set -e
TARGET="$1"

# MariaDB image: keep Buildroot's init script, but don't run it on every guest
# at boot; S40vflab starts it only for db01 (through vf-mariadb).
if [ -f "$TARGET/etc/init.d/S97mysqld" ]; then
	mkdir -p "$TARGET/usr/libexec/vf"
	mv "$TARGET/etc/init.d/S97mysqld" "$TARGET/usr/libexec/vf/mysqld.init"
fi

# ── Trimming (every MB here is RAM in each guest: the rootfs is an initrd) ──
# Python: ufw is the only user. Drop what ufw never imports.
PY=$(ls -d "$TARGET"/usr/lib/python3.* 2>/dev/null | head -1)
if [ -n "$PY" ]; then
	for d in test unittest/test idlelib tkinter turtledemo lib2to3 ensurepip pydoc_data \
	         sqlite3/test ctypes/test distutils/tests config-*; do
		rm -rf "$PY"/$d
	done
	rm -f "$PY"/pydoc.py* "$PY"/turtle.py*
	# Encodings: keep only what a UTF-8/ASCII system and ufw need.
	if [ -d "$PY/encodings" ]; then
		find "$PY/encodings" -maxdepth 1 -type f \
			! -name '__init__.*' ! -name 'aliases.*' ! -name 'ascii.*' ! -name 'latin_1.*' \
			! -name 'utf_8.*' ! -name 'utf_8_sig.*' ! -name 'idna.*' ! -name 'punycode.*' \
			! -name 'raw_unicode_escape.*' ! -name 'unicode_escape.*' ! -name 'charmap.*' \
			-delete
	fi
fi
# nmap: the mission runs port scans only; no NSE scripts, no OS detection.
rm -rf "$TARGET/usr/share/nmap/scripts" "$TARGET/usr/share/nmap/nmap-os-db" \
       "$TARGET/usr/share/nmap/scripts.db"
