"""Implementations of the ports, and the TOON output boundary.

Attributes:
    toon: The only module that writes command output to stdout.
    hooks: The harness files for ``setup hooks``, and the hook command.
    downloader: The ``Downloader`` port on the external downloader.
    cache: The ``Cache`` port below the XDG cache directory.
"""
