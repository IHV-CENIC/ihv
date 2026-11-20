#!/bin/sh
set -eu
# The StatefulSet supplies HOSTNAME.
# shellcheck disable=SC3028
ordinal="${HOSTNAME##*-}"
printf '%s\n' "$((ordinal + 1))" > /data/myid
exec zkServer.sh start-foreground /conf/zoo.cfg
