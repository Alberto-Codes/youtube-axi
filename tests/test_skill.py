"""The generated skill: its content, and the stale check of the generator."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

from youtube_axi import cli
from youtube_axi.skill import IMAGES, skill

ROOT = Path(__file__).resolve().parents[1]
GENERATOR = ROOT / "scripts/generate-skill"
COMMITTED = ROOT / "skills/youtube-axi/SKILL.md"


def generate(checkout: Path, *args: str) -> subprocess.CompletedProcess:
    script = checkout / "scripts/generate-skill"
    script.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(GENERATOR, script)
    return subprocess.run(
        [sys.executable, str(script), *args],
        text=True,
        capture_output=True,
        check=False,
    )


def test_committed_skill_is_current():
    assert COMMITTED.read_text() == skill()


def test_frontmatter_names_the_skill_and_its_triggers():
    text = skill()
    head, _, _ = text.removeprefix("---\n").partition("\n---\n")
    fields = dict(line.split(": ", 1) for line in head.splitlines())
    assert fields["name"] == "youtube-axi"
    for trigger in ("YouTube URL", "video ID", "summarize", "comments", "who made"):
        assert trigger in fields["description"]
    assert ": " not in fields["description"]  # a plain YAML scalar


def test_skill_repeats_the_help_of_each_command():
    text = skill()
    for name in cli.NAMES:
        command = cli.COMMANDS[name]
        assert command.usage in text
        assert command.description in text
        for flag, detail in command.flags:
            assert f"| `{flag}` | {detail} |" in text
        for example in command.examples:
            assert example in text
    for hint in cli.HOME_HELP:
        assert hint in text


def test_skill_names_only_commands_that_operate():
    text = skill()
    named = set(re.findall(r"youtube-axi ([a-z]+)", text))
    words = {word for name in cli.NAMES for word in name.split()}
    assert named <= words
    assert "planned" not in IMAGES
    assert "If you can read images" in IMAGES


def test_check_passes_for_a_current_skill(tmp_path):
    (tmp_path / "skills/youtube-axi").mkdir(parents=True)
    (tmp_path / "skills/youtube-axi/SKILL.md").write_text(skill())
    result = generate(tmp_path, "--check")
    assert result.returncode == 0, result.stderr


def test_check_fails_for_a_stale_or_absent_skill(tmp_path):
    result = generate(tmp_path, "--check")
    assert result.returncode == 1
    assert "the skill is stale" in result.stderr
    (tmp_path / "skills/youtube-axi").mkdir(parents=True)
    (tmp_path / "skills/youtube-axi/SKILL.md").write_text(skill() + "edit\n")
    result = generate(tmp_path, "--check")
    assert result.returncode == 1
    assert "the skill is stale" in result.stderr


def test_generator_writes_the_skill_and_rejects_other_arguments(tmp_path):
    assert generate(tmp_path).returncode == 0
    assert (tmp_path / "skills/youtube-axi/SKILL.md").read_text() == skill()
    result = generate(tmp_path, "--bogus")
    assert result.returncode == 1
    assert "usage: scripts/generate-skill [--check]" in result.stderr


def test_skill_gives_the_guidance_for_the_caption_limit():
    # 107: the limit of the host, the shared limit, few new videos, no repeat.
    text = skill()
    for words in (
        "YouTube limits the caption requests of each host",
        "All agents and sessions\n  on this machine share that limit",
        "a limit can stay for a day or more",
        "Open a small number of new videos",
        "Select with `search` and `video` before\n  you run `transcript`",
        "Do not give the same list of new videos to parallel\n  sub agents",
        "Do not repeat a refused command",
        "A cached video costs no request",
    ):
        assert words in text
