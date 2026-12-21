"""Exercise Windows branches with a stand-in for the Windows runtime."""

import errno
import runpy
import sys
from unittest.mock import Mock

import pytest

from youtube_axi.adapters import cache
from youtube_axi.application.label_font import label_font


def test_windows_font_escapes_the_drive(monkeypatch):
    monkeypatch.setenv("WINDIR", r"D:\Windows")
    assert label_font("win32") == r"fontfile='D\:/Windows/Fonts/arial.ttf':"


def test_windows_lock_retries_only_contention(monkeypatch):
    runtime = Mock()
    busy = PermissionError(errno.EACCES, "locked")
    failure = OSError(errno.EBADF, "bad descriptor")
    runtime.locking.side_effect = [busy, busy, None, failure]
    with monkeypatch.context() as patch:
        patch.setitem(sys.modules, "msvcrt", runtime)
        patch.setattr(sys, "platform", "win32")
        acquire = runpy.run_path(cache.__file__)["acquire"]

    handle = Mock()
    with pytest.raises(BlockingIOError):
        acquire(handle, block=False)
    acquire(handle, block=True)
    with pytest.raises(OSError, match="bad descriptor"):
        acquire(handle, block=True)
