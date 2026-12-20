"""Start an MCP service from its read-only source and private dependency volume."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
from tempfile import TemporaryDirectory

VENV_PYTHON = "bin/python"


def fingerprint(requirements):
    digest = hashlib.sha256(requirements)
    digest.update(sys.version.encode())
    digest.update(sysconfig.get_platform().encode())
    # The slim image can change system libraries without changing Python's version.
    for path in (Path("/etc/os-release"), Path("/var/lib/dpkg/status")):
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def install(slot, requirements):
    # Keep large wheels off CLSP's size-limited /tmp. Rebuild only the inactive slot.
    with TemporaryDirectory(dir=slot.parent) as temp:
        env = dict(os.environ, TMPDIR=temp, PIP_DISABLE_PIP_VERSION_CHECK="1")
        snapshot = Path(temp) / "requirements.txt"
        snapshot.write_bytes(requirements)
        subprocess.run([sys.executable, "-I", "-m", "venv", "--clear", str(slot)],
                       check=True, env=env)
        pip = [str(slot / VENV_PYTHON), "-I", "-m", "pip"]
        subprocess.run([*pip, "install", "--no-cache-dir", "--only-binary=:all:",
                        "--no-compile", "-r", str(snapshot)], check=True, env=env)
        subprocess.run([*pip, "check"], check=True, env=env)


def select_slot(root, active, requirements):
    key = fingerprint(requirements)
    other = "b" if active == "a" else "a"
    for name in (active, other):
        if name is None:
            continue
        slot = root / name
        stamp = slot / ".ready"
        if (slot / VENV_PYTHON).is_file() and stamp.is_file() and stamp.read_text() == key:
            print("Reusing MCP dependencies", key[:12], flush=True)
            return name

    slot = root / other
    print("Installing MCP dependencies", key[:12], flush=True)
    install(slot, requirements)
    (slot / ".ready").write_text(key)
    return other


def prepare(root, requirements):
    root.mkdir(mode=0o700, exist_ok=True)
    current = root / "current"
    active = str(current.readlink()) if current.is_symlink() else None
    if active not in (None, "a", "b"):
        raise RuntimeError("Unexpected MCP environment link")
    selected = select_slot(root, active, requirements)

    # Virtual environments contain absolute paths. Switch the link, never move a venv.
    if selected != active:
        pending = root / ".next"
        pending.unlink(missing_ok=True)
        pending.symlink_to(selected, target_is_directory=True)
        pending.replace(current)
    return current / VENV_PYTHON


if __name__ == "__main__":
    python = prepare(Path("/var/tmp/mcp"), Path("requirements.txt").read_bytes())
    os.execv(python, [str(python), *sys.argv[1:]])
