import struct, zlib, math

S = 128
BG = (59, 130, 246, 255)      # #3b82f6
FG = (255, 255, 255, 255)
RAD = 28

def inside(x, y):
    # rounded rect mask
    cx = max(RAD, min(x, S - 1 - RAD))
    cy = max(RAD, min(y, S - 1 - RAD))
    return (x - cx) ** 2 + (y - cy) ** 2 <= RAD * RAD

def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(4))

rows = []
for y in range(S):
    row = bytearray([0])  # filter 0
    for x in range(S):
        if not inside(x, y):
            row += bytes((0, 0, 0, 0))
            continue
        px = BG
        # stem: vertical bar
        if 40 <= x <= 50 and 34 <= y <= 86:
            px = FG
        # note head: circle
        if (x - 40) ** 2 + (y - 86) ** 2 <= 12 * 12:
            px = FG
        # flag curve
        if 46 <= x <= 92 and 30 <= y <= 62:
            if abs((y - 34) - (-(x - 46) * 0.45)) <= 5:
                px = FG
        row += bytes(px)
    rows.append(bytes(row))

raw = b"".join(rows)
def chunk(tag, data):
    c = struct.pack(">I", len(data)) + tag + data
    return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

png = b"\x89PNG\r\n\x1a\n"
png += chunk(b"IHDR", struct.pack(">IIBBBBB", S, S, 8, 6, 0, 0, 0))
png += chunk(b"IDAT", zlib.compress(raw, 9))
png += chunk(b"IEND", b"")
open('band/src/common/icon/logo.png', 'wb').write(png)
print('logo.png written:', len(png), 'bytes')
