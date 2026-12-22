"""Minimal still-image GIF89a writer (one frame, global palette, no extensions)."""


def _lzw(pixels, min_size):
    clear, stop = 1 << min_size, (1 << min_size) + 1
    out, acc, bits = bytearray(), 0, 0
    size = min_size + 1

    def put(code):
        nonlocal acc, bits
        acc |= code << bits
        bits += size
        while bits >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            bits -= 8

    table = {(i,): i for i in range(clear)}
    nxt = stop + 1
    put(clear)
    cur = (pixels[0],)
    for p in pixels[1:]:
        cand = cur + (p,)
        if cand in table:
            cur = cand
            continue
        put(table[cur])
        if nxt < 4096:
            table[cand] = nxt
            nxt += 1
            if nxt == (1 << size) + 1 and size < 12:
                size += 1
        else:
            put(clear)
            table = {(i,): i for i in range(clear)}
            nxt = stop + 1
            size = min_size + 1
        cur = (p,)
    put(table[cur])
    put(stop)
    if bits:
        out.append(acc & 0xFF)
    return bytes(out)


def encode(width, height, pixels, palette):
    """pixels: list of palette indexes, row by row. palette: list of (r, g, b)."""
    depth = 1
    while (1 << depth) < len(palette):
        depth += 1
    pal = list(palette) + [(0, 0, 0)] * ((1 << depth) - len(palette))
    min_size = max(2, depth)
    data = _lzw(pixels, min_size)
    blocks = bytearray()
    for i in range(0, len(data), 255):
        part = data[i:i + 255]
        blocks.append(len(part))
        blocks += part
    blocks.append(0)
    head = b"GIF89a" + width.to_bytes(2, "little") + height.to_bytes(2, "little") \
        + bytes((0x80 | (depth - 1), 0, 0)) + b"".join(bytes(c) for c in pal)
    image = b"," + bytes(4) + width.to_bytes(2, "little") + height.to_bytes(2, "little") + b"\x00"
    return head + image + bytes((min_size,)) + bytes(blocks) + b";"
