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
