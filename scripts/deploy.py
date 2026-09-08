"""Copy one Matrix Portal app onto the CIRCUITPY drive."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS_DIR))

from device import find_circuitpy, is_protected, should_keep_on_clean

REPO_ROOT = SCRIPTS_DIR.parent
APPS_DIR = REPO_ROOT / "apps"
SHARED_DIR = REPO_ROOT / "shared"
MANIFEST_NAME = ".deployed-app.json"
SKIP_COPY_NAMES = {
    MANIFEST_NAME,
    "README.md",
    "requirements.txt",
}
PROTECTED_COPY_BLOCKLIST = {
    "settings.toml",
    "secrets.py",
}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Deploy a Matrix Portal app to the connected CIRCUITPY drive."
    )
    parser.add_argument(
        "app",
        nargs="?",
        help="App folder name under apps/. Omit with --list.",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="List available apps and exit.",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Watch serial after deploy until VERIFY OK or a traceback.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="Serial verify timeout in seconds. Default: 20.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Remove leftover sample files from CIRCUITPY. Keeps settings.toml, lib/, and OS metadata.",
    )
    parser.add_argument(
        "--install-libs",
        action="store_true",
        help="Replace CIRCUITPY/lib with the latest circup packages from the app requirements.txt.",
    )
    args = parser.parse_args(argv)

    if args.list or not args.app:
        names = list_apps()
        if not names:
            print("No apps found in %s" % APPS_DIR)
            return 1
        print("Available apps:")
        for name in names:
            print("  %s" % name)
        if not args.app:
            if args.list:
                return 0
            parser.print_help()
            return 1
        return 0

    app_dir = APPS_DIR / args.app
    if not app_dir.is_dir():
        print("Unknown app %r. Available: %s" % (args.app, ", ".join(list_apps())))
        return 1
    if not (app_dir / "code.py").is_file():
        print("App %s is missing code.py" % args.app)
        return 1

    dest = find_circuitpy()
    print("CIRCUITPY: %s" % dest)

    settings_path = dest / "settings.toml"
    settings_before = _file_digest(settings_path)

    if args.clean:
        removed = _clean_board(dest)
        print("Removed %d leftover item(s)" % len(removed))
        for name in removed:
            print("  %s" % name)

    if args.install_libs:
        requirements = app_dir / "requirements.txt"
        if not requirements.is_file():
            print("App %s has no requirements.txt; skipping library install." % args.app)
        else:
            _install_libs(dest, requirements)

    copied = _deploy_app(args.app, app_dir, dest)

    settings_after = _file_digest(settings_path)
    if settings_before != settings_after:
        print("ERROR: settings.toml changed during deploy. Credentials may be at risk.")
        return 1
    if settings_path.exists():
        print("settings.toml: unchanged")

    print("Copied %d file(s) for app %s:" % (len(copied), args.app))
    for relative in copied:
        print("  %s" % relative)

    if args.verify:
        from serial_watch import watch_serial

        print("Waiting for CircuitPython reload...")
        time.sleep(2)
        return watch_serial(timeout=args.timeout)

    return 0


def list_apps() -> list[str]:
    if not APPS_DIR.is_dir():
        return []
    names = []
    for path in sorted(APPS_DIR.iterdir()):
        if path.is_dir() and (path / "code.py").is_file():
            names.append(path.name)
    return names


def _deploy_app(app_name: str, app_dir: Path, dest: Path) -> list[str]:
    items = _deploy_items(app_dir)
    new_files = [relative for _source, relative in items]
    previous = _read_manifest(dest)
    stale = [name for name in previous.get("files", []) if name not in new_files]
    for name in stale:
        relative = Path(name)
        if is_protected(relative):
            continue
        target = dest / relative
        _remove_path(target)

    copied = []
    delayed = []
    for source, name in items:
        if Path(name).name in PROTECTED_COPY_BLOCKLIST:
            print("Skipping %s; shared credentials stay on the board." % name)
            continue
        target = dest / name
        if Path(name).name == "code.py":
            delayed.append((source, target, name))
            continue
        _copy_file(source, target)
        copied.append(name)

    for source, target, name in delayed:
        _copy_file(source, target)
        copied.append(name)

    _write_manifest(dest, app_name, copied)
    return copied


def _deploy_items(app_dir: Path) -> list[tuple[Path, str]]:
    items = _files_from_dir(app_dir)
    items.extend(_files_from_dir(SHARED_DIR))
    items.sort(key=lambda item: (item[1] == "code.py", item[1]))
    return items


def _files_from_dir(root: Path) -> list[tuple[Path, str]]:
    if not root.is_dir():
        return []
    files = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        if relative.name in SKIP_COPY_NAMES:
            continue
        files.append((path, relative.as_posix()))
    return files


def _copy_file(source: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    data = source.read_bytes()
    last_error = None
    for attempt in range(3):
        try:
            target.write_bytes(data)
            return
        except OSError as error:
            last_error = error
            time.sleep(1)
    raise RuntimeError("Failed to copy %s to %s: %s" % (source, target, last_error))


def _remove_path(path: Path) -> None:
    if not path.exists():
        return
    if path.is_dir():
        for child in list(path.iterdir()):
            _remove_path(child)
        try:
            path.rmdir()
        except OSError:
            pass
        return
    try:
        path.chmod(stat.S_IWRITE)
    except OSError:
        pass
    try:
        path.unlink()
    except OSError:
        pass


def _clean_board(dest: Path) -> list[str]:
    removed = []
    for child in list(dest.iterdir()):
        if should_keep_on_clean(child.name):
            continue
        print("Removing leftover %s" % child.name)
        _remove_path(child)
        if child.exists():
            print("WARNING: could not fully remove %s" % child)
            continue
        removed.append(child.name)
    return removed


def _install_libs(dest: Path, requirements: Path) -> None:
    lib = dest / "lib"
    if lib.is_dir():
        print("Clearing %s" % lib)
        for child in list(lib.iterdir()):
            _remove_path(child)
    else:
        lib.mkdir(parents=True, exist_ok=True)

    command = _circup_command() + [
        "--path",
        str(dest),
        "install",
        "-r",
        str(requirements),
    ]
    print("Running:", " ".join(command))
    subprocess.check_call(command)

    update = _circup_command() + ["--path", str(dest), "update", "--all"]
    print("Running:", " ".join(update))
    subprocess.check_call(update)


def _circup_command() -> list[str]:
    found = shutil.which("circup")
    if found:
        return [found]
    import site

    candidates = []
    for packages in [site.getusersitepackages(), *site.getsitepackages()]:
        candidates.append(Path(packages).parent / "Scripts" / "circup.exe")
        candidates.append(Path(packages).parent / "Scripts" / "circup")
    for candidate in candidates:
        if candidate.is_file():
            return [str(candidate)]
    raise RuntimeError(
        "circup is not installed. Install it with: python -m pip install circup"
    )


def _read_manifest(dest: Path) -> dict:
    path = dest / MANIFEST_NAME
    if not path.is_file():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _write_manifest(dest: Path, app_name: str, files: list[str]) -> None:
    payload = {
        "app": app_name,
        "files": files,
    }
    (dest / MANIFEST_NAME).write_text(
        json.dumps(payload, indent=2) + "\n",
        encoding="utf-8",
    )


def _file_digest(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


if __name__ == "__main__":
    sys.exit(main())
