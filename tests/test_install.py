import os
import shutil
import subprocess
import sys
from pathlib import Path

from youtube_axi._version import VERSION

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "scripts/install"
# A version that no release has; the test edits the copied checkout to it.
EDITED = "999.0.0"


def run_install(script: Path, prefix: Path, *extra: str, env=None, cwd=None):
    return subprocess.run(
        [sys.executable, str(script), "--prefix", str(prefix), *extra],
        env=env,
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def test_install_noop_update_uninstall_leave_home_unchanged(tmp_path):
    source = tmp_path / "checkout"
    source.mkdir()
    shutil.copytree(
        ROOT / "src", source / "src", ignore=shutil.ignore_patterns("__pycache__")
    )
    (source / "scripts").mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE", "scripts/install"):
        shutil.copy2(ROOT / name, source / name)
    script = source / "scripts/install"
    prefix = tmp_path / "user prefix"
    home = tmp_path / "home"
    home.mkdir()
    uv = shutil.which("uv")
    assert uv
    python_dir = subprocess.check_output([uv, "python", "dir"], text=True).strip()
    cache_dir = subprocess.check_output([uv, "cache", "dir"], text=True).strip()
    env = dict(
        os.environ,
        HOME=str(home),
        XDG_CONFIG_HOME=str(home / ".config"),
        XDG_DATA_HOME=str(home / ".local/share"),
        UV_PYTHON_INSTALL_DIR=python_dir,
        UV_CACHE_DIR=cache_dir,
        PYTHONDONTWRITEBYTECODE="1",
    )
    # Coverage of the copied checkout is not coverage of this source tree.
    for name in [key for key in env if key.startswith("COVERAGE")]:
        del env[name]

    def install(*extra: str):
        return run_install(script, prefix, *extra, env=env, cwd=tmp_path)

    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "status: installed" in result.stdout
    binary = prefix / "bin/youtube-axi"
    assert (
        subprocess.check_output([str(binary), "--version"], text=True) == f"{VERSION}\n"
    )

    result = install()
    assert result.returncode == 0, result.stdout + result.stderr
    assert "already installed (no-op)" in result.stdout

    # The installed wheel does not follow later source edits.
    # A version change edits pyproject.toml and the constant of the fast path.
    for name in ("pyproject.toml", "src/youtube_axi/_version.py"):
        path = source / name
        path.write_text(path.read_text().replace(f'"{VERSION}"', f'"{EDITED}"', 1))
    assert (
        subprocess.check_output([str(binary), "--version"], text=True) == f"{VERSION}\n"
    )
    result = install()
    assert "status: installed" in result.stdout, result.stdout + result.stderr
    assert (
        subprocess.check_output([str(binary), "--version"], text=True) == f"{EDITED}\n"
    )

    assert install("--uninstall").returncode == 0
    assert not binary.exists()
    assert install("--uninstall").returncode == 0
    assert list(home.iterdir()) == []


def test_install_refuses_foreign_launcher(tmp_path):
    binary = tmp_path / "bin/youtube-axi"
    binary.parent.mkdir()
    binary.write_text("unrelated")
    result = run_install(INSTALL, tmp_path)
    assert result.returncode == 1
    assert "not owned" in result.stdout
    assert binary.read_text() == "unrelated"


def test_install_rejects_relative_prefix(tmp_path):
    result = run_install(INSTALL, Path("relative"), cwd=tmp_path)
    assert result.returncode == 2 and "absolute" in result.stdout


def test_install_rejects_unknown_flag(tmp_path):
    result = run_install(INSTALL, tmp_path, "--force")
    assert result.returncode == 2
    assert "valid flags" in result.stdout
