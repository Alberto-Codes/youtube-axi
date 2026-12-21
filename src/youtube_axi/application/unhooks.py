"""The use case of ``setup hooks --uninstall``: remove the managed hook.

The removal changes only what ``hooks`` writes: the managed ``SessionStart``
hook of Claude Code and Codex, and the OpenCode plugin file. When the setup
was the only change, the settings are the same as before the setup.
"""

import copy
import json

from youtube_axi.application.hooks import (
    CLAUDE,
    CODEX,
    HARNESS_DIRECTORIES,
    NOT_INSTALLED,
    OPENCODE,
    PLUGIN_MANAGED,
    HookTarget,
    managed,
)
from youtube_axi.ports import ConfigFiles

WHOLE_FILE = "the whole file"


def session_start_removal(settings: dict) -> tuple[dict, list]:
    """Remove each managed ``SessionStart`` hook from harness settings.

    A group, the ``SessionStart`` list and the ``hooks`` object that the
    removal makes empty are also removed. Other settings and hooks do not
    change.

    Args:
        settings: Decoded Claude Code or Codex settings.

    Returns:
        The new settings and the removed hooks. With no removed hook, the
        settings are the given object.
    """
    hooks = settings.get("hooks")
    groups = hooks.get("SessionStart") if isinstance(hooks, dict) else None
    if not isinstance(groups, list):
        return settings, []
    updated = copy.deepcopy(settings)
    kept, removed = [], []
    for group in updated["hooks"]["SessionStart"]:
        entries = group.get("hooks") if isinstance(group, dict) else None
        if not isinstance(entries, list) or not any(map(managed, entries)):
            kept.append(group)
            continue
        removed.extend(hook for hook in entries if managed(hook))
        group["hooks"] = [hook for hook in entries if not managed(hook)]
        if group["hooks"]:
            kept.append(group)
    if not removed:
        return settings, []
    updated["hooks"]["SessionStart"] = kept
    if not kept:
        del updated["hooks"]["SessionStart"]
        if not updated["hooks"]:
            del updated["hooks"]
    return updated, removed


def _settings_removal(files: ConfigFiles, harness: str, path: str) -> HookTarget:
    if not files.exists(HARNESS_DIRECTORIES[harness]):
        return HookTarget(harness, path, NOT_INSTALLED)
    try:
        text = files.read(path)
        current = json.loads(text) if text is not None else {}
    except ValueError:
        return HookTarget(harness, path, "invalid")
    if not isinstance(current, dict) or not isinstance(current.get("hooks", {}), dict):
        return HookTarget(harness, path, "invalid")
    updated, removed = session_start_removal(current)
    if not removed:
        return HookTarget(harness, path, "absent")
    if files.linked(path):
        return HookTarget(harness, path, "symlink", json.dumps(removed))
    if updated:
        files.write(path, json.dumps(updated, indent=2) + "\n")
    else:
        files.remove(path)
    return HookTarget(harness, path, "removed")


def _plugin_removal(files: ConfigFiles) -> HookTarget:
    if not files.exists(HARNESS_DIRECTORIES["opencode"]):
        return HookTarget("opencode", OPENCODE, NOT_INSTALLED)
    current = files.read(OPENCODE)
    if current is None:
        return HookTarget("opencode", OPENCODE, "absent")
    if PLUGIN_MANAGED not in current:
        return HookTarget("opencode", OPENCODE, "foreign")
    if files.linked(OPENCODE):
        return HookTarget("opencode", OPENCODE, "symlink", WHOLE_FILE)
    files.remove(OPENCODE)
    return HookTarget("opencode", OPENCODE, "removed")


def remove_hooks(files: ConfigFiles) -> list[HookTarget]:
    """Remove the session hook of Claude Code, Codex and OpenCode.

    A settings file without other content after the removal is deleted. A
    harness without its configuration directory, a linked file, an invalid
    file and a foreign plugin do not change. The removal reads a linked file
    to tell whether it has the managed hook.

    Args:
        files: The harness files below the home directory.

    Returns:
        One result for each harness file, in the order of ``install_hooks``.
    """
    return [
        _settings_removal(files, "claude", CLAUDE),
        _settings_removal(files, "codex", CODEX),
        _plugin_removal(files),
    ]
