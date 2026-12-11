#!/bin/sh
# Runs after the target tree is assembled.
set -e
TARGET="$1"

# gpasswd and groupadd keep group passwords in /etc/gshadow (shadowgrp), and
# Buildroot's skeleton has none: one line per group, as grpconv would write.
if [ ! -f "$TARGET/etc/gshadow" ]; then
	awk -F: '{ printf "%s:!::%s\n", $1, $4 }' "$TARGET/etc/group" > "$TARGET/etc/gshadow"
fi
chmod 0640 "$TARGET/etc/gshadow"
chmod 0640 "$TARGET/etc/shadow"

# useradd -m copies /etc/skel into the new home directory.
mkdir -p "$TARGET/etc/skel" "$TARGET/home"

# Boot only what the lab needs. These init scripts come with Buildroot or
# BusyBox; in this guest they have nothing to do (no kernel modules, nothing
# to log to, no cron jobs, a random seed file on a filesystem that is never
# saved) and cost seconds of emulated boot.
for s in S01seedrng S01syslogd S02klogd S11modules S50crond; do
	rm -f "$TARGET/etc/init.d/$s"
done
