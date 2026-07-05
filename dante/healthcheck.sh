#!/usr/bin/env bash
# Healthy iff danted has written a pidfile and that pid is still alive.
#
# The previous check used `nc -z 127.0.0.1 1080`, which opened a TCP
# connection with zero payload and closed it — dante logs each of those as
# `error after reading 0 bytes ... eof from local client`, once per health
# probe (every 30s). Using the pidfile is quieter and just as accurate:
# the pidfile is written after danted has bound its listeners, and it is
# removed on shutdown.
set -eu

PIDFILE=/etc/dante/danted.pid
[ -s "$PIDFILE" ] || exit 1

pid=$(cat "$PIDFILE")
# `kill -0` returns 0 iff the process exists and we can signal it. Under the
# shared PID namespace this reaches the real danted process.
kill -0 "$pid" 2>/dev/null
