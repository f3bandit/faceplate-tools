"""Serial link to the panel's CH340 at 1 Mbaud, 8N1, no flow control."""

import fcntl
import glob
import os
import select
import struct
import threading
import time

from . import wire

CH340 = ("1a86", "7523")
BAUD = 1000000

try:
    import termios
except ImportError:  # some Decky Python builds leave termios out
    termios = None


class PanelError(Exception):
    pass


class PanelBusy(PanelError):
    pass


def find_port():
    """The ttyUSB whose USB device is the CH340 (it has no serial number, so match the IDs)."""
    for tty in sorted(glob.glob("/sys/class/tty/ttyUSB*")):
        node = os.path.realpath(os.path.join(tty, "device"))
        for _ in range(5):
            node = os.path.dirname(node)
            try:
                with open(os.path.join(node, "idVendor")) as v, open(os.path.join(node, "idProduct")) as p:
                    if (v.read().strip(), p.read().strip()) == CH340:
                        return "/dev/" + os.path.basename(tty)
                break
            except OSError:
                continue
    return None


# termios2 by hand, for a Python without the termios module (x86-64 Linux values).
_TCGETS2, _TCSETS2, _TCFLSH = 0x802C542A, 0x402C542B, 0x540B
_BOTHER, _CBAUD, _CS8, _CREAD, _CLOCAL = 0o010000, 0o010017, 0o60, 0o200, 0o4000
_T2 = "IIIIB19sII"


def _raw_1mbaud(fd):
    if termios is not None:
        a = termios.tcgetattr(fd)
        cc = a[6]
        cc[termios.VMIN] = 0
        cc[termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW,
                          [0, 0, termios.CS8 | termios.CREAD | termios.CLOCAL, 0,
                           termios.B1000000, termios.B1000000, cc])
        termios.tcflush(fd, termios.TCIOFLUSH)
        return
    raw = bytearray(struct.calcsize(_T2))
    fcntl.ioctl(fd, _TCGETS2, raw)
    _, _, _, _, line, cc, _, _ = struct.unpack(_T2, raw)
    cflag = _BOTHER | _CS8 | _CREAD | _CLOCAL
    fcntl.ioctl(fd, _TCSETS2, struct.pack(_T2, 0, 0, cflag, 0, line, bytes(19), BAUD, BAUD))
    fcntl.ioctl(fd, _TCFLSH, 2)


def _node_id(path):
    try:
        st = os.stat(path)
        return (st.st_rdev, st.st_ino)
    except OSError:
        return None


class Panel:
    """One open connection. All calls are serialised by a lock, so the poll loop and UI calls can share it."""

    def __init__(self, log=None):
        self.log = log or (lambda *_: None)
        self.fd = None
        self.port = None
        self.rx = bytearray()
        self.lock = threading.Lock()
        self.ident = None        # (rdev, inode) of the tty node we opened
        self.last_done_ms = None  # how long the last picture took to be confirmed

    @property
    def connected(self):
        return self.fd is not None

    def open(self):
        if self.fd is not None:
            return True
        port = find_port()
        if not port:
            return False
        fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            # Two programs writing at once garble each other's frames; other faceplate apps take this lock too.
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            raise PanelBusy("another app is using the faceplate")
        try:
            _raw_1mbaud(fd)
        except Exception:
            os.close(fd)
            raise
        self.fd, self.port = fd, port
        self.ident = _node_id(port)
        self.rx.clear()
        self.log("faceplate opened on %s" % port)
        return True

    def stale(self):
        """True when the panel we hold was unplugged or came back as a different tty node."""
        if self.fd is None:
            return False
        return find_port() != self.port or _node_id(self.port) != self.ident

    def close(self):
        if self.fd is not None:
            try:
                os.close(self.fd)
            except OSError:
                pass
        self.fd = None

    def _write(self, data):
        view = memoryview(data)
        end = time.monotonic() + 2.0
        while view:
            _, ok, _ = select.select([], [self.fd], [], 0.5)
            if not ok:
                if time.monotonic() > end:
                    raise PanelError("write timed out")
                continue
            view = view[os.write(self.fd, view):]

    def _answer(self, kind, cmd, timeout):
        end = time.monotonic() + timeout
        while True:
            for k, c, payload in wire.unpack(self.rx):
                if (k, c) == (kind, cmd):
                    return payload[0] if payload else None
            left = end - time.monotonic()
            if left <= 0:
                return None
            ok, _, _ = select.select([self.fd], [], [], left)
            if ok:
                chunk = os.read(self.fd, 4096)
                if not chunk:
                    raise PanelError("port closed")
                self.rx += chunk

    def _send(self, frame, timeout=1.0, tries=3):
        kind, cmd = frame[2], frame[3]
        for _ in range(tries):
            self._write(frame)
            status = self._answer(kind, cmd, timeout)
            if status is not None:
                return status
        raise PanelError("no answer to %02X/%02X" % (kind, cmd))

    def _guard(self, fn):
        with self.lock:
            if not self.open():
                raise PanelError("faceplate not found")
            try:
                return fn()
            except (OSError, PanelError):
                self.close()
                raise

    def power(self, on):
        return self._guard(lambda: self._send(wire.power(on)))

    def brightness(self, level):
        """The panel doesn't answer brightness, so send it once and don't wait on a reply."""
        def go():
            self._write(wire.brightness(level))
            self._answer(wire.CONTROL, wire.BRIGHTNESS, 0.3)
        return self._guard(go)

    def new_firmware(self):
        """V1.2 firmware answers command 0x0A (with 'rejected'); V1.1 ignores it. Writes nothing."""
        def go():
            self._write(wire.pack(wire.CONTROL, 0x0A))
            return self._answer(wire.CONTROL, 0x0A, 0.4) is not None
        return self._guard(go)

    def picture(self, gif):
        """Send a GIF. True if the panel stored it, False if it already had that exact picture."""
        def go():
            start, parts, done = wire.picture(gif)
            s = self._send(start)
            if s == wire.ALREADY_STORED:
                return False
            if s != wire.DONE:
                raise PanelError("picture refused (%s)" % s)
            for p in parts:
                if self._send(p) != wire.DONE:
                    raise PanelError("picture part refused")
            t0 = time.monotonic()
            if self._send(done, timeout=2.5, tries=1) != wire.DONE:
                raise PanelError("picture not finished")
            self.last_done_ms = (time.monotonic() - t0) * 1000
            return True
        return self._guard(go)
