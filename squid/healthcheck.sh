#!/usr/bin/env bash
# Healthy iff squid is listening on 3128 (TCP connect).
exec nc -z 127.0.0.1 3128
