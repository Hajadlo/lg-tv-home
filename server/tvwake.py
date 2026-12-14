"""One local notification from the web server to the Home button watcher."""
import asyncio
from contextlib import contextmanager
import os
from pathlib import Path
import socket


def address():
    return Path(os.environ["XDG_RUNTIME_DIR"]) / "tv-home.sock"


def notify():
    if not os.environ.get("XDG_RUNTIME_DIR"):
        return
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            sock.setblocking(False)
            sock.sendto(b"1", str(address()))
    except OSError:
        pass  # The remote watcher is optional. Serve Home even if it is down.


@contextmanager
def listen():
    loop = asyncio.get_running_loop()
    path = address()
    wake = asyncio.Event()
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
        if path.is_socket():
            path.unlink()
        sock.bind(str(path))
        sock.setblocking(False)

        def received():
            sock.recv(1)
            wake.set()

        loop.add_reader(sock, received)
        try:
            yield wake
        finally:
            loop.remove_reader(sock)
            path.unlink(missing_ok=True)
