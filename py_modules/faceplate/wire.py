"""Panel wire format.

Every frame, both ways:  'D' 'Y' | type | cmd | length (2 bytes, big endian) | payload | CRC-16/KERMIT (2 bytes, big endian)
The CRC covers everything before it. The panel answers each frame with the same type and cmd; the first
payload byte of the answer is a status (1 = done, 2 = picture already stored, so nothing was written).
"""

import zlib

MAGIC = b"DY"
CONTROL = 0x01
DATA = 0x02

POWER = 0x01
BRIGHTNESS = 0x02
PICTURE_START = 0x04
PICTURE_PART = 0x02  # sent with DATA
PICTURE_DONE = 0x0B

PART_SIZE = 498
WIDTH, HEIGHT = 64, 54

DONE = 0x01
ALREADY_STORED = 0x02


def kermit(data):
    crc = 0
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0x8408 if crc & 1 else crc >> 1
    return crc


def pack(kind, cmd, payload=b""):
    head = MAGIC + bytes((kind, cmd)) + len(payload).to_bytes(2, "big") + payload
    return head + kermit(head).to_bytes(2, "big")


def power(on):
    return pack(CONTROL, POWER, b"\x01" if on else b"\x00")


def brightness(level):
    return pack(CONTROL, BRIGHTNESS, bytes((max(0, min(100, int(level))),)))


def picture(gif):
    """All frames needed to send one GIF, in order."""
    start = pack(CONTROL, PICTURE_START,
                 len(gif).to_bytes(4, "big") + (zlib.crc32(gif) & 0xFFFFFFFF).to_bytes(4, "big"))
    parts = [pack(DATA, PICTURE_PART, n.to_bytes(2, "big") + gif[o:o + PART_SIZE])
             for n, o in enumerate(range(0, len(gif), PART_SIZE))]
    return start, parts, pack(CONTROL, PICTURE_DONE, b"\x01")


def unpack(buf):
    """Take every complete, valid frame off the front of buf (a bytearray). Returns [(type, cmd, payload)]."""
    out = []
    while True:
        i = buf.find(MAGIC)
        if i < 0:
            del buf[:max(0, len(buf) - 1)]
            return out
        del buf[:i]
        if len(buf) < 6:
            return out
        n = int.from_bytes(buf[4:6], "big")
        if len(buf) < 8 + n:
            return out
        body, crc = bytes(buf[:6 + n]), int.from_bytes(buf[6 + n:8 + n], "big")
        if kermit(body) != crc:
            del buf[:1]
            continue
        out.append((body[2], body[3], body[6:]))
        del buf[:8 + n]
