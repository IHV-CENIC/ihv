#!/bin/sh -e

# Make patroni process real-time if we have enough permissions
CHRT="chrt -Rr 99"
if ! $CHRT true 2> /dev/null; then
    CHRT=""
fi

CHPST="chpst -u postgres"
if ! $CHPST true 2> /dev/null; then
    CHPST=""
fi

# Exclude shared memory from coredump
if ! echo 0x31 > /proc/self/coredump_filter
then
    echo "Failed to enable coredump shared memory filter"
fi

# Enable core dumps with the Linux image shell, which supports ulimit -c.
# shellcheck disable=SC3045
if ! ulimit -c unlimited
then
   echo "Failed to set unlimited size for coredump"
fi

# Only small subset of environment variables is allowed. We don't want accidentally disclose sensitive information
SPILO_DROP_ENV_NAMES="$(python3 -c 'import os, re; keep = re.compile(r"^(KUBERNETES_(SERVICE|PORT|ROLE)[_=]|((POD_(IP|NAMESPACE))|HOSTNAME|PATH|PGHOME|LC_ALL|ENABLE_PG_MON|PATRONI_REPLICATION_(SSLMODE|SSLROOTCERT))=)"); print("\n".join(name for name in os.environ if not keep.match(name + "=")))')"
for E in $SPILO_DROP_ENV_NAMES; do
    unset "$E"
done
unset SPILO_DROP_ENV_NAMES

exec 2>&1
exec $CHRT $CHPST env HOME=/home/postgres patroni /home/postgres/postgres.yml
