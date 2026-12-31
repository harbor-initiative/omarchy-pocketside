# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""Is a loopback connection held by a given process? Linux only: /proc/net/tcp names the connection and the process's
descriptors say whether one of them is its socket."""
import contextlib
import os


def held_by(pid, writer):
    """True when the other end of this loopback connection is a socket of process `pid`."""
    peer, me = writer.get_extra_info("peername"), writer.get_extra_info("sockname")
    if not (peer and me):
        return False
    want = (f"0100007F:{peer[1]:04X}", f"0100007F:{me[1]:04X}")
    try:
        with open("/proc/net/tcp") as f:
            inode = next((x.split()[9] for x in f if tuple(x.split()[1:3]) == want), None)
        fds = f"/proc/{pid}/fd"
        for x in (os.listdir(fds) if inode else []):
            with contextlib.suppress(OSError):          # a descriptor that closed during the scan is skipped
                if os.readlink(os.path.join(fds, x)) == f"socket:[{inode}]":
                    return True
    except OSError:
        pass
    return False
