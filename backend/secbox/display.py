"""Wayland/X11 für Apps in der Box verfügbar machen.

Die Box mountet feste Verweise unter $XDG_RUNTIME_DIR/secbox. Vor jedem Start
werden diese Verweise neu auf die aktuellen Sockets gesetzt. So überlebt die Box
neue Logins oder einen geänderten WAYLAND_DISPLAY-Namen, ohne neu angelegt zu werden.
Bewusst wird NICHT das ganze $XDG_RUNTIME_DIR gemountet (Session-D-Bus wäre ein Ausbruchsweg).
"""

import os
from pathlib import Path

from . import SecboxError, paths

BOX_RUNTIME_DIR = "/run/secbox"
X11_DIR = "/tmp/.X11-unix"
_LINKS = {
    "wayland": f"{BOX_RUNTIME_DIR}/wayland-0",
    "xauthority": f"{BOX_RUNTIME_DIR}/xauthority",
}


def _host_wayland_socket() -> str:
    name = os.environ.get("WAYLAND_DISPLAY", "")
    if not name:
        return ""
    if os.path.isabs(name):
        return name if os.path.exists(name) else ""
    path = os.path.join(os.environ.get("XDG_RUNTIME_DIR", ""), name)
    return path if os.path.exists(path) else ""


def _host_xauthority() -> str:
    path = os.environ.get("XAUTHORITY", "")
    return path if path and os.path.isfile(path) else ""


def _point_link(link: Path, target: str) -> None:
    # Ohne Ziel zeigt der Verweis auf /dev/null, damit der Bind-Mount trotzdem gelingt
    target = target or "/dev/null"
    try:
        if os.readlink(link) == target:
            return
    except OSError:
        pass
    tmp = link.with_name(link.name + ".tmp")
    try:
        tmp.unlink()
    except FileNotFoundError:
        pass
    os.symlink(target, tmp)
    os.replace(tmp, link)


def refresh_links() -> None:
    """Setzt die Socket-Verweise auf den aktuellen Stand der Sitzung."""
    base = paths.runtime_dir()
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = os.lstat(base)
    if os.path.islink(base) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise SecboxError(f"{base} gehört nicht dir oder ist für andere offen")
    _point_link(base / "wayland", _host_wayland_socket())
    _point_link(base / "xauthority", _host_xauthority())


def create_args(uid: int, gid: int) -> list[str]:
    """Mount-Argumente für `create`. Die Verweise müssen vorher existieren."""
    base = paths.runtime_dir()
    args = ["--tmpfs", f"{BOX_RUNTIME_DIR}:rw,mode=0700,uid={uid},gid={gid}"]
    for key, dst in _LINKS.items():
        args += ["--mount", f"type=bind,src={base / key},dst={dst}"]
    if os.path.isdir(X11_DIR):
        args += ["--mount", f"type=bind,src={X11_DIR},dst={X11_DIR},readonly"]
    return args


def gpu_args() -> list[str]:
    """Reicht /dev/dri durch (Intel/AMD über Mesa), samt Gruppen der Geräte."""
    if not os.path.isdir("/dev/dri"):
        return []
    args = ["--device", "/dev/dri"]
    gids = set()
    for node in Path("/dev/dri").iterdir():
        try:
            st = node.stat()
        except OSError:
            continue
        if node.is_char_device() and st.st_gid != 0:
            gids.add(st.st_gid)
    for gid in sorted(gids):
        args += ["--group-add", str(gid)]
    return args


def exec_env(user: str) -> dict[str, str]:
    """Umgebungsvariablen für jeden Prozess in der Box."""
    env = {
        "HOME": f"/home/{user}",
        "USER": user,
        "LOGNAME": user,
        "XDG_RUNTIME_DIR": BOX_RUNTIME_DIR,
        "LANG": "C.UTF-8",
        "TERM": os.environ.get("TERM", "xterm-256color"),
        # Toolkits bevorzugt nativ unter Wayland, sonst XWayland
        "QT_QPA_PLATFORM": "wayland;xcb",
        "GDK_BACKEND": "wayland,x11",
        "MOZ_ENABLE_WAYLAND": "1",
        "_JAVA_AWT_WM_NONREPARENTING": "1",  # Java-Apps (Burp, Zenmap …) unter Tiling-WMs
    }
    if _host_wayland_socket():
        env["WAYLAND_DISPLAY"] = "wayland-0"
    if os.environ.get("DISPLAY"):
        env["DISPLAY"] = os.environ["DISPLAY"]
    if _host_xauthority():
        env["XAUTHORITY"] = _LINKS["xauthority"]
    return env
