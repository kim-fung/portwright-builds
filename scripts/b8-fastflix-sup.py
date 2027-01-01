# For tests only. Writes a Blu-ray subtitle file (PGS) with three lines of text, as input for the OCR.
import struct, sys
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
out = open(sys.argv[1], 'wb')

def segment(at, kind, data): out.write(b'PG' + struct.pack('>IIBH', int(at * 90000), 0, kind, len(data)) + data)

def rle(image):
    data = bytearray(); w, h = image.size; px = image.tobytes()
    for y in range(h):
        row = px[y * w:(y + 1) * w]; x = 0
        while x < w:
            n = 1
            while x + n < w and row[x + n] == row[x] and n < 16383: n += 1
            c = row[x]
            if c == 0: data += bytes([0, n]) if n < 64 else bytes([0, 0x40 | n >> 8, n & 255])
            elif n < 3: data += bytes([c]) * n
            else: data += bytes([0, 0x80 | n, c]) if n < 64 else bytes([0, 0xC0 | n >> 8, n & 255, c])
            x += n
        data += b'\0\0'
    return bytes(data)

font = ImageFont.truetype(r'C:\Windows\Fonts\arial.ttf', 64)
for i, text in enumerate(sys.argv[2:]):
    box = font.getbbox(text); w, h = box[2] + 40, box[3] + 40
    grey = Image.new('L', (w, h), 0); ImageDraw.Draw(grey).text((20, 20), text, font=font, fill=255)
    image = grey.point(lambda v: v * 15 // 255)  # 16 steps, 0 is transparent
    x, y, start, end = (W - w) // 2, H - h - 60, 1 + i * 3, 3 + i * 3
    window = struct.pack('>BBHHHH', 1, 0, x, y, w, h)
    segment(start, 0x16, struct.pack('>HHBHBBBB', W, H, 0x10, i * 2, 0x80, 0, 0, 1) + struct.pack('>HBBHH', 0, 0, 0, x, y))
    segment(start, 0x17, window)
    segment(start, 0x14, bytes([0, 0]) + b''.join(bytes([n, 16 + n * 219 // 15, 128, 128, 0 if n == 0 else 255]) for n in range(16)))
    data = rle(image); assert len(data) < 65000
    segment(start, 0x15, struct.pack('>HBB', 0, 0, 0xC0) + (len(data) + 4).to_bytes(3, 'big') + struct.pack('>HH', w, h) + data)
    segment(start, 0x80, b'')
    segment(end, 0x16, struct.pack('>HHBHBBBB', W, H, 0x10, i * 2 + 1, 0, 0, 0, 0))
    segment(end, 0x17, window)
    segment(end, 0x80, b'')
