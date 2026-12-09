"""Validate private evidence before storing it with the complaint."""
import base64
import binascii
import struct
import zlib

from fastapi import HTTPException

LIMIT = 2 * 1024 * 1024
PNG = bytes.fromhex("89504e470d0a1a0a")


def valid_png(data):
    # Walk PNG records, checking their declared boundaries and checksums.
    if len(data) < 45 or data[12:16] != b"IHDR":
        return False
    width, height = struct.unpack(">II", data[16:24])
    if not (0 < width <= 8000 and 0 < height <= 8000 and width * height <= 24_000_000):
        return False
    cursor = 8
    image = False
    while cursor + 12 <= len(data):
        length = int.from_bytes(data[cursor:cursor + 4], "big")
        end = cursor + 8 + length
        if end + 4 > len(data):
            return False
        kind = data[cursor + 4:cursor + 8]
        if zlib.crc32(data[cursor + 4:end]) != int.from_bytes(data[end:end + 4], "big"):
            return False
        if kind == b"IDAT":
            image = True
        if kind == b"IEND":
            return image and length == 0 and end + 4 == len(data)
        cursor = end + 4
    return False


def valid_jpeg(data):
    # Require an actual JPEG frame and bounded dimensions before the scan.
    if not data.endswith(b"\xff\xd9"):
        return False
    cursor = 2
    frame = False
    while cursor + 4 <= len(data) and data[cursor] == 255:
        marker = data[cursor + 1]
        length = int.from_bytes(data[cursor + 2:cursor + 4], "big")
        end = cursor + 2 + length
        if length < 2 or end > len(data):
            return False
        if marker in {0xC0, 0xC1, 0xC2} and length >= 8:
            h, w = struct.unpack(">HH", data[cursor + 5:cursor + 9])
            frame = 0 < w <= 8000 and 0 < h <= 8000 and w * h <= 24_000_000
        if marker == 0xDA:
            return frame and end < len(data) - 2
        cursor = end
    return False


def decode_photo(value):
    if value is None:
        return None
    try:
        data = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as error:
        raise HTTPException(422, "The photo could not be decoded") from error
    if not data or len(data) > LIMIT:
        raise HTTPException(413, "Photos must be 2 MB or smaller")
    if data.startswith(PNG) and valid_png(data):
        return "image/png", data
    if data.startswith(b"\xff\xd8") and valid_jpeg(data):
        return "image/jpeg", data
    raise HTTPException(422, "Upload a valid PNG or JPEG photo")


def store_photo(conn, code, actor, kind, photo):
    if photo:
        conn.execute(
            "INSERT INTO case_files(code,uploader_id,kind,mime,contents) VALUES (?, ?, ?, ?, ?)",
            (code, actor, kind, *photo),
        )
