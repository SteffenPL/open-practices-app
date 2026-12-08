"""Store uploaded profile thumbnails separately from public profile and feed JSON."""
import base64
import binascii
import hashlib
import re
import struct


PNG_PREFIX = "data:image/png;base64,"
MAX_BYTES = 300_000
PICTURE_PATH = re.compile(r"/api/profile-pictures/([0-9a-f]{64})\.png")


def store_picture(conn, value):
    if not value.startswith(PNG_PREFIX) or len(value) > len(PNG_PREFIX) + 4 * ((MAX_BYTES + 2) // 3):
        raise ValueError("Choose a PNG thumbnail up to 256 pixels across.")
    try:
        image = base64.b64decode(value[len(PNG_PREFIX):], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("The profile picture could not be read.") from exc
    if (len(image) < 45 or image[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
            or not image.endswith(b"\x00\x00\x00\x00IEND\xae\x42\x60\x82")):
        raise ValueError("The profile picture must be a PNG image.")
    width, height = struct.unpack(">II", image[16:24])
    if not (0 < width <= 256 and 0 < height <= 256):
        raise ValueError("Profile pictures must fit within 256 by 256 pixels.")
    digest = hashlib.sha256(image).hexdigest()
    conn.execute("INSERT OR IGNORE INTO profile_pictures(digest, image) VALUES (?, ?)", (digest, image))
    return f"/api/profile-pictures/{digest}.png"


def serve_picture(handler, conn, digest):
    row = conn.execute("SELECT image FROM profile_pictures WHERE digest=?", (digest,)).fetchone()
    if not row:
        handler.send_error(404)
        return
    handler.send_response(200)
    handler.send_header("Content-Type", "image/png")
    handler.send_header("Content-Length", str(len(row[0])))
    handler.send_header("Cache-Control", "public, max-age=86400")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.end_headers()
    if handler.command == "GET":
        handler.wfile.write(row[0])
