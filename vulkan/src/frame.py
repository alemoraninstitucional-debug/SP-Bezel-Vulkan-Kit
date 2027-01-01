"""frame.py PNG OUT: a frame for libvkpost.so (see vkpost.c)"""
import gzip
import struct
import sys

from PIL import Image


def make(png):
    im = Image.open(png).convert("RGBA")
    x0, y0, x1, y1 = im.getchannel("A").point(lambda v: 255 if v < 8 else 0).getbbox()
    data = b"VKPF" + struct.pack("<6I", im.width, im.height, x0, y0, x1 - x0, y1 - y0) + im.tobytes()
    return gzip.compress(data, 9, mtime=0)


if __name__ == "__main__":
    with open(sys.argv[2], "wb") as f:
        f.write(make(sys.argv[1]))
