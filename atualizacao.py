"""Atualização manual pelos releases estáveis do AltS2/Fisch."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

VERSION = "2026.12.21.2"
API = "https://api.github.com/repos/AltS2/Fisch/releases/latest"
BASE = "https://github.com/AltS2/Fisch/releases/download/"
WINDOWS = sys.platform == "win32"
PORTABLE = WINDOWS and getattr(sys, "frozen", False)
ASSET = ("Fisch.exe" if PORTABLE else
         "Fisch-Windows-fonte.zip" if WINDOWS else "Fisch-Linux-KDE-Wayland.zip")
FILES = ("ajuda.py", "fisica.py", "hotbar.py", "idioma.py", "lancamento.py",
         "skins.py", "simulador.py", "simulador_visual.py", "hud.py", "fisch.svg", "fisch.py", "atualizacao.py")
if WINDOWS and not PORTABLE:
    FILES += ("win32io.py", "padrao.json")


def version(tag):
    if not re.fullmatch(r"v?[0-9]+(?:[.][0-9]+){2,3}", tag):
        raise ValueError("Tag GitHub inválida")
    return tuple(map(int, tag.lstrip("v").split(".")))


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Fisch/" + VERSION})
    response = urllib.request.urlopen(req, timeout=20)
    if not response.geturl().startswith("https://"):
        response.close()
        raise ValueError("HTTPS")
    return response


def check():
    with fetch(API) as stream:
        data = json.loads(stream.read(2_000_000))
    tag = data["tag_name"]
    if data.get("draft") or data.get("prerelease") or version(tag) <= version(VERSION):
        return None
    for asset in data["assets"]:
        if asset["name"] == ASSET:
            digest = asset.get("digest") or ""
            if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
                raise ValueError("SHA-256")
            if not 0 < asset["size"] <= 256*1024**2:
                raise ValueError("Tamanho inválido")
            return tag, asset["size"], digest[7:]
    raise ValueError(ASSET)


def verify(path, digest):
    checksum = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(256*1024):
            checksum.update(chunk)
    if checksum.hexdigest() != digest:
        raise ValueError("SHA-256")


def unpack(archive, stage):
    # Nunca extraia ajustes, perfis, atalhos ou caminhos fornecidos pelo ZIP.
    with zipfile.ZipFile(archive) as package:
        for name in FILES:
            member = package.getinfo(name if WINDOWS else "Fisch-Linux/" + name)
            if not 0 < member.file_size <= 4_000_000:
                raise ValueError(name)
            data = package.read(member)
            if name.endswith(".py"):
                compile(data, name, "exec")
            (stage / name).write_bytes(data)


def download(root, release):
    tag, size, digest = release
    if version(tag) <= version(VERSION):
        raise ValueError(tag)
    stage = Path(tempfile.mkdtemp(dir=root, prefix=".fisch-update-"))
    try:
        path = stage / ASSET
        with fetch(BASE + tag + "/" + ASSET) as stream, path.open("xb") as out:
            deadline = time.monotonic() + 300
            while chunk := stream.read(256*1024):
                if time.monotonic() > deadline:
                    raise TimeoutError(ASSET)
                if out.tell() + len(chunk) > size:
                    raise ValueError(ASSET)
                out.write(chunk)
            if out.tell() != size:
                raise ValueError(ASSET)
        verify(path, digest)
        if not PORTABLE:
            unpack(path, stage)
        return stage, digest
    except Exception:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def launch(command):
    env = os.environ.copy()
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    subprocess.Popen(command, cwd=Path(command[0]).parent if PORTABLE else None, env=env)


def install_source(stage):
    root = stage.parent
    backup = stage / "backup"
    backup.mkdir()
    changed = []
    try:
        for name in FILES:
            target = root / name
            if target.exists():
                shutil.copy2(target, backup / name)
                shutil.copymode(target, stage / name)
            os.replace(stage / name, target)
            changed.append(name)
        launch([sys.executable, str(root / "fisch.py")])
    except Exception:
        for name in reversed(changed):
            if (backup / name).exists():
                os.replace(backup / name, root / name)
            else:
                (root / name).unlink()
        raise
    shutil.rmtree(stage, ignore_errors=True)


def restart(pending):
    stage, digest = pending
    verify(stage / ASSET, digest)
    if PORTABLE:
        # O executável em uso pode estar bloqueado pelo bootloader do PyInstaller.
        launch([str(stage / ASSET), "--finish-update", Path(sys.executable).name])
    else:
        unpack(stage / ASSET, stage)
        install_source(stage)


def finish_windows(exe, name):
    stage = exe.parent
    if (not stage.name.startswith(".fisch-update-") or Path(name).name != name
            or not name.lower().endswith(".exe") or ":" in name):
        raise ValueError(name)
    target = stage.parent / name
    if not target.is_file() or target.is_symlink():
        raise ValueError(name)
    new, old = stage / "new.exe", stage / "backup.exe"
    shutil.copyfile(exe, new)
    shutil.copyfile(target, old)
    for attempt in range(100):
        try:
            os.replace(new, target)
            break
        except PermissionError:
            if attempt == 99:
                raise
            time.sleep(.1)
    try:
        launch([str(target), "--clean-update", stage.name])
    except Exception:
        os.replace(old, target)
        raise


def cleanup_windows(root, name):
    if not re.fullmatch(r"[.]fisch-update-[a-z0-9_]{8}", name):
        return
    stage = root / name
    if stage.is_symlink() or not stage.is_dir() or stage.resolve().parent != root.resolve():
        return
    for filename in ("Fisch.exe", "backup.exe"):
        (stage / filename).unlink(missing_ok=True)
    stage.rmdir()
