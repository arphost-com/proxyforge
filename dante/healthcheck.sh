#!/usr/bin/env bash
# Healthy iff danted is listening on its SOCKS port.
# We can't speak SOCKS handshake from a shell easily, but a TCP connect is
# enough to confirm the daemon is up and accepting.
exec nc -z 127.0.0.1 1080
