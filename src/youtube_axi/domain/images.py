"""The shape of a storyboard fragment image, before the frame cutter reads it.

A fragment is a WebP or a JPEG file. A file that is empty, cut short or of
another kind is not valid: a response is not kept, and a cached file is
absent, so that the command gets it again one time. The check reads only the
container: the RIFF size of a WebP file, and the start and end markers of a
JPEG file.
"""

RIFF = b"RIFF"
WEBP = b"WEBP"
RIFF_HEADER = 8
JPEG_START = b"\xff\xd8\xff"
JPEG_END = b"\xff\xd9"
# A JPEG writer can add a few padding bytes after the end marker.
JPEG_TAIL = 16


def valid_fragment(data: bytes) -> bool:
    """Tell whether a fragment is a complete WebP or JPEG file.

    Args:
        data: The fragment, from a response or from the cache.

    Returns:
        True for a WebP file with all bytes of its RIFF size, or for a JPEG
        file with its start marker and an end marker in its last bytes.
    """
    if data[:4] == RIFF and data[8:12] == WEBP:
        size = int.from_bytes(data[4:8], "little")
        return len(data) >= size + RIFF_HEADER
    return data.startswith(JPEG_START) and JPEG_END in data[-JPEG_TAIL:]
