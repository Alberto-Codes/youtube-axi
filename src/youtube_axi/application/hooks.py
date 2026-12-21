"""The use case of ``setup hooks``: merge the hook into the harness files.

Claude Code and Codex get one managed ``SessionStart`` hook in their
settings. OpenCode gets a plugin file. Only a harness whose configuration
directory exists gets a file. The hook command ends in ``--compact``;
``managed`` also finds the hook of earlier versions, without the flag.
The managed hook can use an absolute Windows launcher path.
``unhooks`` removes what this module writes.
"""

import copy
import dataclasses
import json
import shlex
from pathlib import PureWindowsPath

from youtube_axi.ports import ConfigFiles

MARKER = "youtube-axi"
# The hook runs the compact home view; a hook of earlier versions has no flag.
HOOK_FLAG = "--compact"
HOOK_TIMEOUT = 10
CLAUDE = ".claude/settings.json"
CODEX = ".codex/hooks.json"
OPENCODE = ".config/opencode/plugins/axi-youtube-axi.js"
# The configuration directory of each harness.
HARNESS_DIRECTORIES = {
    "claude": ".claude",
    "codex": ".codex",
    "opencode": ".config/opencode",
}
NOT_INSTALLED = "not installed"
# The statuses of a file that the command did not change as it must.
FAILED = frozenset({"symlink", "invalid", "foreign"})
PLUGIN_MANAGED = f"managed by `{MARKER} setup hooks`"
# The plugin source; ``opencode_plugin`` fills the fields in braces.
PLUGIN_SOURCE = """// {managed}
// Remove the line above before you edit this file.
import {{ spawn }} from "node:child_process";

const argv = {argv};
const header = "## AXI ambient context: {marker}";
const timeoutMs = {timeout_ms};

function homeView(cwd) {{
  return new Promise((resolve) => {{
    const child = spawn(argv[0], argv.slice(1), {{
      cwd: typeof cwd === "string" && cwd ? cwd : process.cwd(),
      env: process.env,
      shell: false,
      stdio: ["ignore", "pipe", "ignore"],
    }});
    let stdout = "";
    const timer = setTimeout(() => {{
      child.kill("SIGTERM");
      resolve("");
    }}, timeoutMs);
    child.stdout?.setEncoding("utf-8");
    child.stdout?.on("data", (chunk) => {{
      stdout += chunk;
    }});
    child.on("error", () => {{
      clearTimeout(timer);
      resolve("");
    }});
    child.on("close", () => {{
      clearTimeout(timer);
      resolve(stdout.trim());
    }});
  }});
}}

function ambient(directory) {{
  const cache = new Map();
  return async (sessionID) => {{
    const key = sessionID ?? "__global__";
    if (!cache.has(key)) cache.set(key, await homeView(directory));
    const text = cache.get(key);
    return text ? header + "\\n" + text : "";
  }};
}}

export default {{
  id: "axi-{marker}",
  async setup(ctx) {{
    const context = ambient(ctx.location.directory);
    await ctx.session.hook("context", async (event) => {{
      const text = await context(event.sessionID);
      if (text) event.system.push({{ type: "text", text }});
    }});
  }},
  async server({{ directory }}) {{
    const context = ambient(directory);
    return {{
      "experimental.chat.system.transform": async (input, output) => {{
        const text = await context(input.sessionID);
        if (text) output.system.push(text);
      }},
    }};
  }},
}};
"""


@dataclasses.dataclass(frozen=True)
class HookTarget:
    """The result of the setup for one harness file.

    Attributes:
        harness (str): ``claude``, ``codex`` or ``opencode``.
        path (str): The file, relative to the home directory.
        status (str): For the setup, ``installed``, ``repaired`` or
            ``unchanged``; for the removal, ``removed`` or ``absent``; for
            both, ``not installed``, ``symlink``, ``invalid`` or ``foreign``.
        manual (str): For ``symlink``, the text to add or remove by hand.
    """

    harness: str
    path: str
    status: str
    manual: str = ""

    @property
    def failed(self) -> bool:
        """Whether the command could not change the file as it must.

        Returns:
            True for ``symlink``, ``invalid`` and ``foreign``.
        """
        return self.status in FAILED


def managed(hook: object) -> bool:
    """Tell whether a hook is the managed hook of ``youtube-axi``.

    The command of the managed hook is exactly the binary and ``--compact``,
    or exactly the binary alone, the form of earlier versions. The binary is
    ``youtube-axi``, a path ending in ``/youtube-axi``, or an absolute Windows
    path to ``youtube-axi.exe``. A different
    command, for example ``echo youtube-axi`` or ``youtube-axi video x``, is a
    hook of the user.

    Args:
        hook: One entry of a ``hooks`` list.

    Returns:
        True for the managed hook.
    """
    command = hook.get("command") if isinstance(hook, dict) else None
    if not isinstance(command, str):
        return False
    try:
        words = shlex.split(command)
    except ValueError:
        return False
    if words[1:] not in ([], [HOOK_FLAG]):
        return False
    if not words:
        return False
    if words[0].rsplit("/", 1)[-1] == MARKER:
        return True
    path = PureWindowsPath(words[0])
    return path.is_absolute() and path.name.lower() == f"{MARKER}.exe"


def session_start_update(settings: dict, command: str) -> tuple[dict, str]:
    """Add or repair the one managed ``SessionStart`` hook in harness settings.

    ``managed`` finds the managed hook. Other settings and hooks do not
    change. A duplicate managed hook is removed.

    Args:
        settings: Decoded Claude Code or Codex settings.
        command: The hook command.

    Returns:
        The new settings and ``installed``, ``repaired`` or ``unchanged``.
        For ``unchanged``, the settings are the given object.
    """
    updated = copy.deepcopy(settings)
    hooks = updated.setdefault("hooks", {})
    groups = hooks.get("SessionStart")
    if not isinstance(groups, list):
        groups = []
    wanted = {"type": "command", "command": command, "timeout": HOOK_TIMEOUT}
    found, changed = False, False
    kept = []
    for group in groups:
        entries = group.get("hooks") if isinstance(group, dict) else None
        if not isinstance(entries, list):
            kept.append(group)
            continue
        remaining = []
        for hook in entries:
            if not managed(hook):
                remaining.append(hook)
            elif not found:
                found = True
                if any(hook.get(key) != value for key, value in wanted.items()):
                    hook.update(wanted)
                    changed = True
                remaining.append(hook)
        changed = changed or len(remaining) != len(entries)
        group["hooks"] = remaining
        if remaining or not entries:
            kept.append(group)
    if not found:
        kept.append({"matcher": "", "hooks": [wanted]})
        hooks["SessionStart"] = kept
        return updated, "installed"
    if not changed:
        return settings, "unchanged"
    hooks["SessionStart"] = kept
    return updated, "repaired"


def opencode_plugin(command: str) -> str:
    """Make the OpenCode plugin that adds the home view to the system context.

    The plugin runs the hook command once for each session. OpenCode 2 calls
    ``setup(ctx)``, and OpenCode 1 calls ``server(input)``. A failure of the
    command adds no text. The source is ``PLUGIN_SOURCE`` with its fields.

    Args:
        command: The hook command.

    Returns:
        The JavaScript source of the plugin.
    """
    return PLUGIN_SOURCE.format(
        managed=PLUGIN_MANAGED,
        argv=json.dumps(shlex.split(command)),
        marker=MARKER,
        timeout_ms=HOOK_TIMEOUT * 1000,
    )


def _settings_target(
    files: ConfigFiles, harness: str, path: str, command: str
) -> HookTarget:
    if not files.exists(HARNESS_DIRECTORIES[harness]):
        return HookTarget(harness, path, NOT_INSTALLED)
    if files.linked(path):
        manual = json.dumps(session_start_update({}, command)[0])
        return HookTarget(harness, path, "symlink", manual)
    try:
        text = files.read(path)
        current = json.loads(text) if text is not None else {}
    except ValueError:
        return HookTarget(harness, path, "invalid")
    if not isinstance(current, dict) or not isinstance(current.get("hooks", {}), dict):
        return HookTarget(harness, path, "invalid")
    updated, status = session_start_update(current, command)
    if status != "unchanged":
        files.write(path, json.dumps(updated, indent=2) + "\n")
    return HookTarget(harness, path, status)


def _plugin_target(files: ConfigFiles, command: str) -> HookTarget:
    source = opencode_plugin(command)
    if not files.exists(HARNESS_DIRECTORIES["opencode"]):
        return HookTarget("opencode", OPENCODE, NOT_INSTALLED)
    if files.linked(OPENCODE):
        return HookTarget("opencode", OPENCODE, "symlink", source)
    current = files.read(OPENCODE)
    if current is not None and PLUGIN_MANAGED not in current:
        return HookTarget("opencode", OPENCODE, "foreign")
    if current == source:
        return HookTarget("opencode", OPENCODE, "unchanged")
    files.write(OPENCODE, source)
    status = "installed" if current is None else "repaired"
    return HookTarget("opencode", OPENCODE, status)


def install_hooks(files: ConfigFiles, command: str) -> list[HookTarget]:
    """Install or repair the session hook of Claude Code, Codex and OpenCode.

    A harness without its configuration directory gets no file. A linked
    file, an invalid file and a foreign plugin do not change.

    Args:
        files: The harness files below the home directory.
        command: The hook command.

    Returns:
        One result for each harness file, in a fixed order.
    """
    return [
        _settings_target(files, "claude", CLAUDE, command),
        _settings_target(files, "codex", CODEX, command),
        _plugin_target(files, command),
    ]
