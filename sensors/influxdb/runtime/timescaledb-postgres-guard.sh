#!/bin/sh
# Repair an invalid PGDATA mode, then run the real PostgreSQL binary.
#
# The image installs this file as bin/postgres of each PostgreSQL version and moves the real
# binary to ihv-real-bin/postgres. A kubelet fsGroup pass can give PGDATA mode 2770 while the
# container runs. Spilo /launch.sh repairs the mode only at container start, but Patroni
# restarts PostgreSQL inside the container, and PostgreSQL refuses a data directory with group
# write or any other access. That stopped the West writer on October 16 and December 15.
#
# Patroni accepts a postmaster only when its start time is within 3 seconds of the fork, so
# this guard does one check, changes one directory, and replaces itself with the real binary.
# The process ID, process name, and arguments stay the same. A failed repair never stops the
# start: PostgreSQL then reports the mode itself.

real="$(dirname "$(readlink -f "$0")")/../ihv-real-bin/postgres"

data=${PGDATA-}
previous=
for argument in "$@"; do
    if [ "$previous" = "-D" ]; then
        data=$argument
    fi
    case $argument in
        -D?*) data=${argument#-D} ;;
    esac
    previous=$argument
done

before=
if [ -n "$data" ]; then
    # Only the mode field of one named path is read, and find -perm differs between systems.
    # shellcheck disable=SC2012
    before=$(ls -ld -- "$data" 2>/dev/null | cut -c1-10)
fi
# PostgreSQL rejects a data directory mode that has any bit of 027: group write (character 6
# of the ls mode) or other read, write, or execute (characters 8 to 10, where t is x+sticky).
case $before in
    d????w* | d??????r* | d???????w* | d????????[xt]*)
        # Spilo sets 0700 at container start. A setgid bit on the directory stays.
        if chmod 0700 "$data"; then
            echo "ihv-pgdata-guard: changed $data from $before to 0700 before PostgreSQL start" >&2
        else
            echo "ihv-pgdata-guard: could not change $data from $before" >&2
        fi
        ;;
esac

if [ ! -x "$real" ]; then
    echo "ihv-pgdata-guard: the real PostgreSQL binary $real is missing" >&2
    exit 127
fi
exec "$real" "$@"
