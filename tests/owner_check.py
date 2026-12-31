# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
"""owner.held_by(): is a loopback connection held by a given process. In this process, with real sockets: the
connection's own end is told apart from the process's other sockets; a process that holds nothing of it is refused;
a pid that does not exist is refused; and when /proc cannot be read the answer is no."""
import os
import socket
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "service"))
import _lib as L  # noqa: E402
import owner  # noqa: E402


class Writer:
    """Only what held_by() asks of a stream writer: the two ends of its connection."""

    def __init__(self, sock):
        self.ends = {"peername": sock.getpeername(), "sockname": sock.getsockname()}

    def get_extra_info(self, name):
        return self.ends.get(name)


listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
listener.bind(("127.0.0.1", 0))
listener.listen(4)
port = listener.getsockname()[1]
mine_client = socket.create_connection(("127.0.0.1", port))
mine_accepted, _ = listener.accept()
mine = Writer(mine_accepted)
L.check("a connection whose end is this process's socket is held by this process",
        owner.held_by(os.getpid(), mine) is True, "own pid")

child = subprocess.Popen([sys.executable, "-I", "-c",
                          "import socket,sys,time;s=socket.create_connection(('127.0.0.1',int(sys.argv[1])));time.sleep(30)",
                          str(port)])
theirs_accepted, _ = listener.accept()
theirs = Writer(theirs_accepted)
try:
    L.check("the other end of this connection is the child's socket: the child holds it",
            owner.held_by(child.pid, theirs) is True, "child pid")
    L.check("the child's connection is not held by this process, though this process has other sockets open",
            owner.held_by(os.getpid(), theirs) is False, "our sockets")
    L.check("a process that holds nothing of the connection does not hold it",
            owner.held_by(child.pid, mine) is False, "child on our connection")
finally:
    child.kill()
    child.wait()

gone = subprocess.Popen([sys.executable, "-I", "-c", "pass"])
gone.wait()
L.check("a pid that does not exist holds nothing", owner.held_by(gone.pid, mine) is False, gone.pid)

owner.open = lambda *a, **k: (_ for _ in ()).throw(OSError("made up: /proc unreadable"))
try:
    L.check("when /proc/net/tcp cannot be read, the answer is no (not yes)",
            owner.held_by(os.getpid(), mine) is False, "unreadable")
finally:
    del owner.open
for s in (mine_client, mine_accepted, listener, theirs_accepted):
    s.close()
L.finish()
