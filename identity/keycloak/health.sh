#!/bin/bash
set -eu
case "${1:-}" in
  live|ready) ;;
  *) exit 2 ;;
esac
exec 3<>/dev/tcp/127.0.0.1/9000
printf 'GET /health/%s HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n' "$1" >&3
read -r protocol status remainder <&3
test "$status" = 200
