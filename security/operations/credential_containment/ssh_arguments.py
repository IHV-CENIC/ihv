"""Own the fixed SSH connection arguments used by containment operations.

The tuple fixes the local bind address, identity file, batch mode, connection timeout,
and remote host. Callers copy it into a list before adding their remote commands;
process timeouts and command quoting remain with each caller.
"""

SSH_ARGUMENTS = (
    "ssh",
    "-b",
    "192.168.2.6",
    "-i",
    "/Users/josephording/.ssh/id_ed25519_ihv_backup",
    "-o",
    "BatchMode=yes",
    "-o",
    "ConnectTimeout=10",
    "ihv@ihv-mac-studio",
)
