#!/bin/sh
set -eu
ordinal="${HOSTNAME##*-}"
printf '%s\n' "$((ordinal + 1))" > /data/myid
exec zkServer.sh start-foreground /conf/zoo.cfg
