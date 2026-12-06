# Build a QCDT v3 dt.img reusing the stock header entries, replacing the blob.
import struct, sys
stock, dtb, out = sys.argv[1:4]
s = open(stock, 'rb').read()
magic, ver, n = struct.unpack('<4sII', s[:12])
assert magic == b'QCDT' and ver == 3
blob = open(dtb, 'rb').read()
page = 2048
hdr_len = 12 + n * 40 + 4
off = (hdr_len + page - 1) // page * page
size = (len(blob) + page - 1) // page * page
hdr = bytearray(s[:12])
for i in range(n):
    e = list(struct.unpack('<10I', s[12 + i*40:12 + i*40 + 40]))
    e[8], e[9] = off, size
    hdr += struct.pack('<10I', *e)
hdr += b'\0' * 4
img = bytes(hdr) + b'\0' * (off - len(hdr)) + blob + b'\0' * (size - len(blob))
open(out, 'wb').write(img)
print('entries', n, 'offset', off, 'size', size, 'total', len(img))
