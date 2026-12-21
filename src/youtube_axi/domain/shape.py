"""The shape of the metadata and of a ``json3`` track, before the domain reads them.

The domain functions read fields with ``dict.get`` and expect the types that
the downloader gives. Data from the cache or from a response becomes domain
data only after these checks. A field that is absent or null is valid; a
field with another type makes the document not valid.
"""

from collections.abc import Mapping

type Types = Mapping[str, tuple[type, ...]]

NUMBER: tuple[type, ...] = (int, float)
TEXT: tuple[type, ...] = (str,)
LIST: tuple[type, ...] = (list,)

# For each list of objects in the metadata: the fields with a fixed type.
INFO_LISTS: Mapping[str, Types] = {
    "chapters": {"start_time": NUMBER, "end_time": NUMBER, "title": TEXT},
    "heatmap": {"start_time": NUMBER, "end_time": NUMBER, "value": NUMBER},
    "formats": {
        "width": NUMBER,
        "height": NUMBER,
        "fps": NUMBER,
        "columns": NUMBER,
        "rows": NUMBER,
        "url": TEXT,
        "fragments": LIST,
    },
}
INFO_FIELDS: Types = {"duration": NUMBER, "description": TEXT, "title": TEXT}
TRACK_GROUPS = ("subtitles", "automatic_captions")
FRAGMENT: Types = {"url": TEXT, "duration": NUMBER}
EVENT: Types = {"tStartMs": NUMBER, "dDurationMs": NUMBER, "segs": LIST}
SEG: Types = {"utf8": TEXT, "tOffsetMs": NUMBER}


def _fields(item: object, types: Types) -> bool:
    """Tell whether an object has the given types where it has the fields.

    Args:
        item: The value to examine.
        types: The type of each field that the domain reads.

    Returns:
        True when the value is an object, and each present field that is not
        null has its type.
    """
    if not isinstance(item, dict):
        return False
    return all(
        item.get(key) is None or isinstance(item[key], kinds)
        for key, kinds in types.items()
    )


def _objects(value: object, types: Types) -> bool:
    """Tell whether a value is null or a list of objects with these types.

    Args:
        value: The value of a list field.
        types: The type of each field of an item.

    Returns:
        True for null, or for a list in which each item agrees.
    """
    if value is None:
        return True
    return isinstance(value, list) and all(_fields(item, types) for item in value)


def _tracks(value: object) -> bool:
    """Tell whether a caption group maps each language to a list of tracks.

    Args:
        value: The value of ``subtitles`` or ``automatic_captions``.

    Returns:
        True for null, or for an object of lists of objects with a text URL.
    """
    if value is None:
        return True
    return isinstance(value, dict) and all(
        _objects(entries, {"url": TEXT}) for entries in value.values()
    )


def valid_info(info: dict) -> bool:
    """Tell whether the metadata has the shape that the domain reads.

    Args:
        info: The decoded metadata.

    Returns:
        True when each list, caption group and scalar field has its type.
    """
    return (
        _fields(info, INFO_FIELDS)
        and all(_objects(info.get(key), types) for key, types in INFO_LISTS.items())
        and all(_tracks(info.get(group)) for group in TRACK_GROUPS)
        and all(
            _objects(item.get("fragments"), FRAGMENT)
            for item in info.get("formats") or []
        )
    )


def valid_captions(track: dict) -> bool:
    """Tell whether a decoded ``json3`` track has the shape of its events.

    Args:
        track: The decoded caption document.

    Returns:
        True when each event and each of its segments has its types.
    """
    events = track.get("events")
    return _objects(events, EVENT) and all(
        _objects(event.get("segs"), SEG) for event in events or []
    )
