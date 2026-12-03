"""Tests für den Kern ohne echte Container-Runtime (läuft mit `python -m unittest`)."""

import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from secbox import SecboxError, bins, box, cli, config, desktop, paths, pkgmanager, terminal, textout, theme, tools, updater  # noqa: E402
from secbox.runtime import Runtime  # noqa: E402


class TempHome(unittest.TestCase):
    """Leitet alle XDG-Pfade in ein temporäres Verzeichnis um."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = self.tmp.name
        self.env = mock.patch.dict(os.environ, {
            "XDG_DATA_HOME": f"{root}/data", "XDG_CONFIG_HOME": f"{root}/config",
            "XDG_BIN_HOME": f"{root}/bin", "XDG_RUNTIME_DIR": root, "XDG_CACHE_HOME": f"{root}/cache",
            "PATH": f"{root}/bin:/usr/bin:/bin",
        })
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class NameTests(unittest.TestCase):
    def test_valid_names(self):
        for name in ("kali", "fedora-41", "a"):
            self.assertEqual(box.validate_name(name), name)

    def test_invalid_names(self):
        for name in ("", "Kali", "-x", "a b", "../x", "x" * 40):
            with self.assertRaises(SecboxError):
                box.validate_name(name)


class PkgManagerTests(unittest.TestCase):
    def test_install_quotes_packages(self):
        cmd = pkgmanager.install_command("apt", ["nmap", "wireshark"])
        self.assertIn("apt-get install -y nmap wireshark", cmd)
        self.assertIn("DEBIAN_FRONTEND=noninteractive", cmd)

    def test_rejects_shell_injection(self):
        for bad in ("nmap;rm", "$(id)", "a b", "-x"):
            with self.assertRaises(SecboxError):
                pkgmanager.install_command("dnf", [bad])

    def test_all_managers_have_commands(self):
        for manager in pkgmanager.MANAGERS:
            self.assertTrue(pkgmanager.upgrade_command(manager))
            self.assertIn("sudo", pkgmanager.setup_script(manager))

    def test_from_binary(self):
        self.assertEqual(pkgmanager.from_binary("apt-get\n"), "apt")
        with self.assertRaises(SecboxError):
            pkgmanager.from_binary("emerge")


class DesktopTests(TempHome):
    SAMPLE = (
        "[Desktop Entry]\nType=Application\nName=Wireshark\nName[de]=Wireshark DE\n"
        "Exec=wireshark %f\nIcon=org.wireshark.Wireshark\nTerminal=false\n"
        "[Desktop Action new]\nName=Other\nExec=other\n"
    )

    def test_parse_ignores_locales_and_actions(self):
        entry = desktop.parse(self.SAMPLE)
        self.assertEqual(entry["Name"], "Wireshark")
        self.assertEqual(entry["Exec"], "wireshark %f")
        self.assertTrue(desktop.is_launchable(entry))

    def test_hidden_not_launchable(self):
        self.assertFalse(desktop.is_launchable({"Type": "Application", "Exec": "x", "NoDisplay": "true"}))

    def test_exec_argv_quotes(self):
        self.assertEqual(desktop.exec_argv('sh -c "nmap -h;\\${SHELL:-bash}" %U'),
                         ["sh", "-c", "nmap -h;${SHELL:-bash}"])
        self.assertEqual(desktop.exec_argv("echo 100%% 'a b'"), ["echo", "100%", "a b"])

    def test_export_roundtrip(self):
        entry = {"Name": "Nmap", "Exec": 'sh -c "nmap -h; exec \\$SHELL"', "Terminal": "true"}
        text = desktop.render_export("kali", "kali-nmap", entry, "/opt/secbox core", "")
        path = desktop.exported_path("kali", "kali-nmap")
        path.parent.mkdir(parents=True)
        path.write_text(text)
        [item] = desktop.list_exported("kali")
        self.assertEqual(item["command"],
                         ["/opt/secbox core", "run", "kali", "--terminal", "--", "sh", "-c",
                          "nmap -h; exec $SHELL"])
        self.assertEqual(desktop.remove_exported("kali"), 1)
        self.assertEqual(desktop.list_exported(), [])

    def test_no_line_injection(self):
        evil = {"Name": "X", "Exec": "foo", "Categories": "A;\nExec=evil",
                "Comment": "c\u2028[Desktop Action x]"}
        text = desktop.render_export("b", "app", evil, "/c", "")
        lines = text.split("\n")
        self.assertEqual(len(lines), 11)
        self.assertEqual([ln for ln in lines if ln.startswith("[")], ["[Desktop Entry]"])
        self.assertEqual(sum(1 for ln in text.split("\n") if ln.startswith("Exec=")), 1)
        self.assertNotIn("[Desktop Action", text.replace("Comment=c [Desktop Action x]", ""))

    def test_newline_in_exec_arg_roundtrip(self):
        # echter Zeilenumbruch in einem Argument muss als \\n in der Datei landen
        entry = {"Name": "X", "Exec": 'sh -c "echo a\nb"'}
        text = desktop.render_export("b", "app", entry, "/c", "")
        exec_lines = [ln for ln in text.split("\n") if ln.startswith("Exec=")]
        self.assertEqual(len(exec_lines), 1)
        self.assertEqual(desktop.exec_argv(desktop.unescape_value(exec_lines[0][5:])),
                         ["/c", "run", "b", "--", "sh", "-c", "echo a\nb"])

    def test_export_names_do_not_collide(self):
        self.assertNotEqual(desktop.exported_path("a", "b-c"), desktop.exported_path("a-b", "c"))

    def test_pick_icon_prefers_svg_then_size(self):
        self.assertEqual(desktop.pick_icon(["/a/48x48/x.png", "/a/256x256/x.png"]), "/a/256x256/x.png")
        self.assertEqual(desktop.pick_icon(["/a/256x256/x.png", "/s/x.svg"]), "/s/x.svg")
        self.assertEqual(desktop.pick_icon([]), "")


class BinsTests(TempHome):
    def test_write_list_remove(self):
        info = bins.write_wrapper("/opt/secbox-core", "kali", "sbxtool")
        script = Path(info["file"]).read_text()
        self.assertIn("run kali -- sbxtool \"$@\"", script)
        self.assertTrue(os.access(info["file"], os.X_OK))
        self.assertEqual(bins.list_wrappers(), [{"box": "kali", "cmd": "sbxtool", "run": "sbxtool", "file": info["file"]}])
        self.assertEqual(bins.remove_wrappers("kali"), 1)

    def test_refuses_foreign_file(self):
        target = bins.bin_dir() / "sbxtool"
        target.parent.mkdir(parents=True)
        target.write_text("#!/bin/sh\necho mine\n")
        with self.assertRaises(SecboxError):
            bins.write_wrapper("/opt/secbox-core", "kali", "sbxtool")

    def test_refuses_other_box(self):
        bins.write_wrapper("/c", "kali", "sbxtool")
        with self.assertRaises(SecboxError):
            bins.write_wrapper("/c", "parrot", "sbxtool")

    def test_refuses_host_command(self):
        with self.assertRaises(SecboxError):
            bins.write_wrapper("/c", "kali", "sh")
        self.assertTrue(bins.write_wrapper("/c", "kali", "sh", force=True)["host_also_has"])

    def test_auto_name_for_host_command(self):
        # "sh" gibt es auf jedem System: automatisch kali-sh, Wrapper startet trotzdem sh in der Box
        info = bins.write_wrapper("/c", "kali", "sh", auto_name=True)
        self.assertEqual((info["cmd"], info["run"], info["renamed"]), ("kali-sh", "sh", True))
        self.assertIn("run kali -- sh \"$@\"", Path(info["file"]).read_text())
        self.assertEqual(bins.list_wrappers()[0]["run"], "sh")
        with self.assertRaisesRegex(SecboxError, "kali-sh"):        # Fehlermeldung schlägt den Namen vor
            bins.write_wrapper("/c", "kali", "sh")

    def test_own_name(self):
        # Ausdrücklicher Name wird nie still umbenannt, auch mit auto_name
        with self.assertRaises(SecboxError):
            bins.write_wrapper("/c", "kali", "sh", name="sh", auto_name=True)
        info = bins.write_wrapper("/c", "kali", "sbxtool", name="mytool")
        self.assertEqual((info["cmd"], info["run"]), ("mytool", "sbxtool"))
        with self.assertRaises(SecboxError):
            bins.write_wrapper("/c", "kali", "sbxtool", name="../x")

    def test_old_wrapper_without_run(self):
        target = bins.bin_dir() / "oldtool"
        target.parent.mkdir(parents=True)
        target.write_text("#!/bin/sh\n# secbox-export box=kali cmd=oldtool\nexec x\n")
        self.assertEqual(bins.list_wrappers()[0]["run"], "oldtool")

    def test_invalid_command(self):
        for bad in ("../x", "a b", "", "-rf"):
            with self.assertRaises(SecboxError):
                bins.validate_command(bad)


class CreateArgsTests(TempHome):
    def build(self, rt, pentest):
        return box.build_create_args(rt, "kali", "kalilinux/kali-rolling", "apt", pentest,
                                     "user", 1000, 1000, Path("/h"))

    def test_pentest_uses_host_network(self):
        args = self.build(Runtime("docker", "/usr/bin/docker"), True)
        self.assertIn("host", args)
        self.assertIn("NET_RAW", args)
        self.assertNotIn("--hostname", args)
        self.assertEqual(args[-3:], ["kalilinux/kali-rolling", "-c", box.IDLE_SCRIPT])

    def test_default_isolated_and_podman_keep_id(self):
        args = self.build(Runtime("podman", "/usr/bin/podman"), False)
        self.assertNotIn("host", args)
        self.assertIn("--userns=keep-id", args)
        self.assertIn("secbox.pkgmgr=apt", args)

    def test_shared_folder_same_path_and_snapshot(self):
        rt = Runtime("docker", "/usr/bin/docker")
        args = box.build_create_args(rt, "kali", "kalilinux/kali-rolling", "apt", False, "user", 1000, 1000,
                                     Path("/h"), Path("/home/user/secbox/kali"), run_image="localhost/secbox-kali:snapshot")
        self.assertIn("type=bind,src=/home/user/secbox/kali,dst=/home/user/secbox/kali", args)
        self.assertIn("secbox.shared=/home/user/secbox/kali", args)
        self.assertIn("secbox.image=kalilinux/kali-rolling", args)          # Herkunft bleibt im Label
        self.assertEqual(args[-3], "localhost/secbox-kali:snapshot")         # gestartet wird die Sicherung
        self.assertNotIn("secbox.shared=", " ".join(self.build(rt, False)))  # ohne Ordner kein Mount

    def test_shared_dir(self):
        self.assertEqual(box.shared_dir("kali"), Path(os.path.realpath(Path.home() / "secbox" / "kali")))
        (paths.config_dir()).mkdir(parents=True, exist_ok=True)
        for bad in ("relativ/pfad", "/tmp/a,b"):
            (paths.config_dir() / "config.json").write_text(json.dumps({"shared_dir": bad}))
            with self.assertRaises(SecboxError, msg=bad):
                box.shared_dir("kali")
        with self.assertRaises(SecboxError):
            box.shared_dir("../x")
        # Nicht außerhalb des Homes, nicht in/über den secbox-Daten (dort löscht rm --purge)
        for bad in ("/etc", str(paths.data_dir()), str(paths.boxes_dir())):
            (paths.config_dir() / "config.json").write_text(json.dumps({"shared_dir": bad}))
            with self.assertRaises(SecboxError, msg=bad):
                box.shared_dir("kali")

    def test_recreate_rolls_back_on_interrupt(self):
        calls = []

        class FakeRt:
            name, is_podman = "docker", False
            def cmd(self, *a):
                return list(a)
            def run(self, *args, check=True, **kw):
                calls.append(args)
                if args[0] == "create":
                    raise KeyboardInterrupt          # Strg+C mitten im Neuaufbau
                rc = 1 if args[0] == "inspect" else 0  # keine alte Sicherung vorhanden
                return subprocess.CompletedProcess(args, rc, "", "")
            def stream(self, *args, on_line=None):
                calls.append(args)
                return 0
        fake = {"name": "kali", "user": "user", "shared": "", "pentest": False, "image": "img", "pkgmgr": "apt"}
        with mock.patch.object(box, "get_box", return_value=fake), \
                mock.patch.object(box.display, "refresh_links"), self.assertRaises(KeyboardInterrupt):
            box.recreate(FakeRt(), "kali", None, lambda *a, **k: None, 0)
        self.assertIn(("rename", "secbox-kali", "secbox-kali-alt"), calls)
        self.assertEqual(calls[-1], ("rename", "secbox-kali-alt", "secbox-kali"))   # zurückgeholt
        self.assertNotIn(("rm", "-f", "secbox-kali-alt"), calls)                    # Sicherung nie gelöscht

    def test_purge_never_deletes_shared_folder(self):
        """rm --purge löscht das Box-Home in der Box; der eingebundene gemeinsame Ordner bleibt."""
        calls = []

        class FakeRt:
            name, is_podman = "docker", False
            def run(self, *args, check=True, **kw):
                calls.append(args)
                return subprocess.CompletedProcess(args, 0, "", "")
        fake = {"name": "kali", "user": "user", "shared": "/home/user/secbox/kali", "running": True}
        with mock.patch.object(box, "get_box", return_value=fake), mock.patch.object(box, "start", return_value=fake):
            box.remove(FakeRt(), "kali", purge=True)
        find = next(c for c in calls if "find" in c)
        self.assertIn("/home/user/secbox/kali", find)
        self.assertIn("/home/user/secbox/kali/*", find)
        self.assertLess(find.index("/home/user/secbox/kali/*"), find.index("-delete"))
        # Und echt ausprobiert: find mit diesen Argumenten lässt den Ordner stehen
        root = Path(self.tmp.name) / "h"
        (root / "secbox/kali").mkdir(parents=True)
        (root / "secbox/kali/wichtig.txt").write_text("x")
        (root / "muell.txt").write_text("x")
        keep = [str(root / "secbox/kali"), str(root / "secbox/kali") + "/*"]
        subprocess.run(["find", str(root), "-mindepth", "1", "!", "-path", keep[0], "!", "-path", keep[1], "-delete"],
                       capture_output=True)
        self.assertTrue((root / "secbox/kali/wichtig.txt").exists())
        self.assertFalse((root / "muell.txt").exists())

    def test_workdir(self):
        b = {"user": "user", "shared": "/s/kali"}
        self.assertEqual(box.workdir_for(b, "/s/kali"), "/s/kali")
        self.assertEqual(box.workdir_for(b, "/s/kali/scans/web"), "/s/kali/scans/web")
        self.assertEqual(box.workdir_for(b, "/s/kali-old"), "/home/user")     # nur echte Unterordner
        self.assertEqual(box.workdir_for(b, "/home/user/Dokumente"), "/home/user")
        self.assertEqual(box.workdir_for({"user": "user", "shared": ""}, "/s/kali"), "/home/user")


class IdleTests(unittest.TestCase):
    def test_idle_only_init(self):
        out = ("PID ARGS\n1 /bin/sh -c : secbox-idle; trap 'exit 0' TERM INT; ...\n"
               "20 sleep 86400\n")
        self.assertTrue(box.is_idle(out))

    def test_empty_output_is_not_idle(self):
        self.assertFalse(box.is_idle(""))

    def test_zombies_ignored(self):
        out = "PID ARGS\n1 /bin/sh -c : secbox-idle\n20 sleep 86400\n40 [wireshark] <defunct>\n"
        self.assertTrue(box.is_idle(out))

    def test_busy_with_app(self):
        out = "PID ARGS\n1 /bin/sh -c : secbox-idle\n20 sleep 86400\n33 wireshark\n"
        self.assertFalse(box.is_idle(out))


class RunArgsTests(unittest.TestCase):
    def test_terminal_after_box(self):
        a = cli.split_run_args(["kali", "--terminal", "--", "nmap", "-h"])
        self.assertEqual((a.name, a.terminal, a.argv), ("kali", True, ["nmap", "-h"]))

    def test_without_separator_keeps_app_flags(self):
        a = cli.split_run_args(["kali", "nmap", "--terminal"])
        self.assertEqual((a.name, a.terminal, a.argv), ("kali", False, ["nmap", "--terminal"]))

    def test_terminal_before_box(self):
        a = cli.split_run_args(["--terminal", "kali", "--", "x"])
        self.assertEqual((a.name, a.terminal, a.argv), ("kali", True, ["x"]))


class ThemeTests(TempHome):
    @staticmethod
    def fake_matugen(mode="dark"):
        colors = {k: {"dark": {"color": "#112233"}, "light": {"color": "#ddeeff"}} for k in theme.KEYS}
        colors["source_color"] = {"default": {"color": "#9e4110"}}
        return {"colors": colors, "mode": mode}

    def test_from_matugen_json(self):
        p = theme.from_matugen_json(self.fake_matugen("light"))
        self.assertEqual(p["source"], "#9e4110")
        self.assertEqual(p["mode"], "light")
        self.assertEqual(set(p["dark"]), set(theme.KEYS))
        self.assertEqual(p["light"]["primary"], "#ddeeff")

    def test_from_matugen_json_missing_key(self):
        data = self.fake_matugen()
        del data["colors"]["primary"]
        with self.assertRaises(SecboxError):
            theme.from_matugen_json(data)

    def test_fallback_palette_complete(self):
        p = theme.fallback_palette("#3d5bd9")
        for mode in ("dark", "light"):
            self.assertEqual(set(p[mode]), set(theme.KEYS))
            for value in p[mode].values():
                self.assertRegex(value, r"^#[0-9a-f]{6}$")

    def test_generate_color_without_matugen(self):
        with mock.patch("shutil.which", return_value=None):
            info = theme.generate_from_color("#3D5BD9")
        self.assertEqual(info["source"], "#3d5bd9")
        self.assertTrue(theme.accent_file().is_file())

    def test_invalid_inputs(self):
        for bad in ("blue", "#12345", "#12345g", ""):
            with self.assertRaises(SecboxError):
                theme.validate_hex(bad)
        with self.assertRaises(SecboxError):
            theme.generate_from_image("/nicht/da.jpg")

    def test_register_template_once_with_backup(self):
        cfg = theme.matugen_config()
        cfg.parent.mkdir(parents=True)
        cfg.write_text("[config]\n\n[templates.kitty]\ninput_path = 'a'\noutput_path = 'b'\n")
        with mock.patch("shutil.which", return_value="/usr/bin/matugen"), \
             mock.patch.object(theme, "detect_wallpaper", return_value=""):
            first = theme.register_template()
            theme.register_template()
        text = cfg.read_text()
        self.assertEqual(text.count(theme.MARK_BEGIN), 1)
        self.assertIn("[templates.kitty]", text)
        self.assertTrue(Path(first["backup"]).is_file())
        self.assertTrue(theme.template_registered())

    def _register(self):
        with mock.patch("shutil.which", return_value="/usr/bin/matugen"), \
             mock.patch.object(theme, "detect_wallpaper", return_value=""):
            return theme.register_template()

    def test_adds_missing_config_section(self):
        cfg = theme.matugen_config()
        cfg.parent.mkdir(parents=True)
        cfg.write_text("[templates.kitty]\ninput_path = 'a'\noutput_path = 'b'\n")
        self._register()
        import tomllib
        data = tomllib.loads(cfg.read_text())
        self.assertIn("config", data)
        self.assertIn("secbox", data["templates"])
        self.assertIn("kitty", data["templates"])

    def test_refuses_foreign_entry_and_broken_toml(self):
        cfg = theme.matugen_config()
        cfg.parent.mkdir(parents=True)
        for content in ("[config]\n[templates.secbox]\ninput_path = '/x'\noutput_path = '/y'\n", "[config\nkaputt"):
            cfg.write_text(content)
            with self.assertRaises(SecboxError):
                self._register()
            self.assertEqual(cfg.read_text(), content)   # unverändert

    def test_keeps_symlink(self):
        real = Path(self.tmp.name) / "dotfiles" / "config.toml"
        real.parent.mkdir()
        real.write_text("[config]\n")
        cfg = theme.matugen_config()
        cfg.parent.mkdir(parents=True)
        cfg.symlink_to(real)
        self._register()
        self.assertTrue(cfg.is_symlink())
        self.assertIn("[templates.secbox]", real.read_text())

    def test_toml_string_escaping(self):
        import tomllib
        for value in ("/a/b c", "/it's/x", '/q"uote\\back', "/emoji/\U0001F600"):
            self.assertEqual(tomllib.loads("v = " + theme._toml_str(value))["v"], value)

    def test_auto_sources_newest_first(self):
        root = Path(self.tmp.name)
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": f"{root}/state", "XDG_CACHE_HOME": f"{root}/cache"}):
            pal = root / "state/serpantinum/matugen/palette.json"
            gtk = root / "cache/matugen/colors-gtk.css"
            for i, f in enumerate((pal, gtk)):
                f.parent.mkdir(parents=True)
                f.write_text("{}")
                os.utime(f, (1000 + i, 1000 + i))
            found = theme.auto_sources()
        self.assertEqual([s["label"] for s in found], ["GTK (colors-gtk.css)", "serpantinum"])
        self.assertEqual(found[1]["format"], "dump")

    def test_auto_sources_skips_empty_and_dirs(self):
        root = Path(self.tmp.name)
        with mock.patch.dict(os.environ, {"XDG_STATE_HOME": f"{root}/state", "XDG_CACHE_HOME": f"{root}/cache"}):
            (root / "state/serpantinum/matugen/palette.json").mkdir(parents=True)   # Ordner statt Datei
            gtk = root / "cache/matugen/colors-gtk.css"
            gtk.parent.mkdir(parents=True)
            gtk.write_text("")                                                      # leere Datei
            self.assertEqual(theme.auto_sources(), [])

    def test_from_matugen_json_bad_structure(self):
        for bad in ({}, {"colors": None}, {"colors": {"primary": None}}, {"colors": {"primary": {"dark": "x"}}}, []):
            with self.assertRaises(SecboxError):
                theme.from_matugen_json(bad)

    def test_template_keys_match(self):
        # Die matugen-Vorlage muss genau die Schlüssel liefern, die Backend und Oberfläche kennen
        text = (Path(__file__).resolve().parents[2] / "matugen/secbox-colors.json.template").read_text()
        for mode in ("dark", "light"):
            keys = set(re.findall(r"colors\.([a-z_]+)\." + mode + r"\.hex", text)) - {"source_color"}
            self.assertEqual(keys, set(theme.KEYS), mode)
        qml = (Path(__file__).resolve().parents[2] / "qml/core/Theme.qml").read_text()
        block = re.search(r"property var keys: \[(.*?)\]", qml, re.S).group(1)
        self.assertEqual(set(re.findall(r'"([a-z_]+)"', block)), set(theme.KEYS))

    def test_template_registered_needs_own_output(self):
        tpl = Path(self.tmp.name) / "t.json"
        tpl.write_text("{}")
        own = f"[templates.secbox]\ninput_path = '{tpl}'\noutput_path = '{theme.matugen_file()}'\n"
        other = f"[templates.secbox]\ninput_path = '{tpl}'\noutput_path = '/tmp/anders.json'\n"
        self.assertTrue(theme.template_registered(own))
        self.assertFalse(theme.template_registered(other))

    def test_swaybg_image_equals(self):
        fake = Path(self.tmp.name) / "proc/123"
        fake.mkdir(parents=True)
        (fake / "cmdline").write_bytes(b"/usr/bin/swaybg\0--image=/w/a.png\0-m\0fill\0")
        real_path = Path
        with mock.patch.object(theme, "Path", side_effect=lambda p, *a: real_path(self.tmp.name) / "proc" if p == "/proc" else real_path(p, *a)):
            self.assertEqual(theme._swaybg_images(), ["/w/a.png"])

    def test_wallpaper_parsers(self):
        self.assertEqual(theme.parse_awww_query("DP-1: 2560x1440, scale: 1, currently displaying: image: /w/a b.jpg\n"),
                         ["/w/a b.jpg"])
        self.assertEqual(theme.parse_hyprpaper("DP-1 = /w/x.png\neDP-1 = /w/y.png\n"), ["/w/x.png", "/w/y.png"])


class TerminalTests(unittest.TestCase):
    def test_styles(self):
        with mock.patch("shutil.which", side_effect=lambda n: f"/usr/bin/{n}"):
            self.assertEqual(terminal.command("kitty", ["a"]), ["/usr/bin/kitty", "a"])
            self.assertEqual(terminal.command("alacritty", ["a"]), ["/usr/bin/alacritty", "-e", "a"])
            self.assertEqual(terminal.command("wezterm", ["a"]), ["/usr/bin/wezterm", "start", "--", "a"])



class UpdaterTests(TempHome):
    """Echte Git-Repos im Temp-Ordner: "remote" (wie GitHub), "dev" (Entwickler), "clone" (installiert)."""

    def git(self, repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()

    def setUp(self):
        super().setUp()
        self.genv = mock.patch.dict(os.environ, {
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1"})
        self.genv.start()
        # Installierte Version fest auf 0.1.0, egal welche Version secbox gerade selbst hat
        self.vpatch = mock.patch.object(updater, "VERSION", "0.1.0")
        self.vpatch.start()
        self.addCleanup(self.vpatch.stop)
        root = Path(self.tmp.name)
        self.remote, self.dev, self.clone = root / "remote.git", root / "dev", root / "clone"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.dev)], check=True)
        self.commit("0.1.0", "Start")
        self.git(self.dev, "remote", "add", "origin", str(self.remote))
        self.git(self.dev, "push", "-q", "origin", "main")
        subprocess.run(["git", "clone", "-q", str(self.remote), str(self.clone)], check=True)
        self.write_source(self.git(self.clone, "rev-parse", "HEAD"))
        config.save("update_channel", self.channel)

    channel = "main"   # diese Klasse prüft den Entwicklungs-Kanal, ReleaseUpdaterTests die Releases

    def tearDown(self):
        self.genv.stop()
        super().tearDown()

    def commit(self, version, msg, repo=None, changelog=""):
        repo = repo or self.dev
        init = repo / "backend/secbox/__init__.py"
        init.parent.mkdir(parents=True, exist_ok=True)
        init.write_text(f'VERSION = "{version}"\n')
        if changelog:
            (repo / "CHANGELOG.md").write_text(changelog)
        (repo / "install.sh").write_text('echo installiert > "$(dirname "$0")/installed.txt"\n')
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-q", "-m", msg)

    def push_new(self, version="0.2.0", msg="Neue Funktion"):
        self.commit(version, msg)
        self.git(self.dev, "push", "-q", "origin", "main")

    def write_source(self, rev):
        updater.source_file().parent.mkdir(parents=True, exist_ok=True)
        updater.source_file().write_text(f"repo={self.clone}\nurl={self.remote}\nbranch=main\nrev={rev}\n")

    def test_unsupported_without_source(self):
        updater.source_file().unlink()
        self.assertEqual(updater.check(True)["state"], "unsupported")

    def test_current_then_available(self):
        self.assertEqual(updater.check(True)["state"], "current")
        self.push_new()
        cached = updater.check(False)
        self.assertEqual(cached["state"], "current")          # 15-min-Cache
        info = updater.check(True)
        self.assertEqual(info["state"], "available")
        self.assertEqual(info["latest_version"], "0.2.0")
        self.assertEqual(info["commits"], ["Neue Funktion"])

    def test_local_commits_ahead_count_as_current(self):
        self.commit("0.1.1", "Eigene Änderung", repo=self.clone)
        self.write_source(self.git(self.clone, "rev-parse", "HEAD"))
        self.assertEqual(updater.check(True)["state"], "current")

    def test_unreachable_remote_is_unknown(self):
        self.git(self.clone, "remote", "set-url", "origin", f"{self.tmp.name}/gibtsnicht.git")
        self.assertEqual(updater.check(True)["state"], "unknown")

    def test_option_injection_is_blocked(self):
        # Ein präparierter Zweig oder eine präparierte URL darf keine git-Option werden
        pwned = Path(self.tmp.name) / "pwned"
        rev = self.git(self.clone, "rev-parse", "HEAD")
        for branch in (f"--upload-pack=touch {pwned};", "-x", "HEAD", "a..b", "main\x1b[2J"):
            updater.source_file().write_text(f"repo={self.clone}\nurl=--upload-pack=touch {pwned};\nbranch={branch}\nrev={rev}\n")
            self.assertEqual(updater.check(True)["state"], "missing", branch)
            with self.assertRaises(SecboxError):
                updater.run_update(lambda *a, **k: None)
        # Auch eine präparierte URL in SOURCE wird nie benutzt (Gegenstelle ist immer origin)
        updater.source_file().write_text(f"repo={self.clone}\nurl=--upload-pack=touch {pwned};\nbranch=main\nrev={rev}\n")
        self.assertEqual(updater.check(True)["state"], "current")
        self.assertFalse(pwned.exists())

    def test_missing_or_foreign_repo(self):
        rev = self.git(self.clone, "rev-parse", "HEAD")
        for repo in ("relativ/pfad", f"{self.tmp.name}/weg"):
            updater.source_file().write_text(f"repo={repo}\nbranch=main\nrev={rev}\n")
            info = updater.check(True)
            self.assertEqual(info["state"], "missing")
            self.assertTrue(info["reason"])

    def test_unknown_is_cached_only_briefly(self):
        self.git(self.clone, "remote", "set-url", "origin", f"{self.tmp.name}/gibtsnicht.git")
        self.assertEqual(updater.check(True)["state"], "unknown")
        self.git(self.clone, "remote", "set-url", "origin", str(self.remote))
        data = json.loads(updater.cache_file().read_text())
        data["checked"] -= updater.UNKNOWN_INTERVAL + 1
        updater.cache_file().write_text(json.dumps(data))
        self.assertEqual(updater.check(False)["state"], "current")

    def test_clean_removes_control_chars(self):
        self.assertEqual(updater.clean("a\x1b[31mb\x1b[0m\x07c\td"), "abc\td")

    def test_run_update(self):
        self.push_new()
        events = []
        res = updater.run_update(lambda ev, **f: events.append((ev, f.get("text", ""))))
        self.assertTrue(res["changed"])
        self.assertEqual(res["version"], "0.2.0")
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), self.git(self.remote, "rev-parse", "main"))
        self.assertTrue((self.clone / "installed.txt").is_file())
        self.assertIn(("step", "Wird installiert …"), events)

    def test_run_update_refuses_local_changes(self):
        self.push_new()
        before = self.git(self.clone, "rev-parse", "HEAD")
        (self.clone / "install.sh").write_text("echo geändert\n")
        with self.assertRaises(SecboxError):
            updater.run_update(lambda *a, **k: None)
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), before)

    def test_text_output(self):
        out = io.StringIO()
        with mock.patch.object(cli, "_TEXT", True), mock.patch("sys.stdout", out):
            cli.emit("step", text="Lade")
            cli.emit("result", ok=False, error="kaputt")
        self.assertIn("Lade", out.getvalue())
        self.assertIn("kaputt", out.getvalue())
        self.assertNotIn("{", out.getvalue())



class ReleaseUpdaterTests(UpdaterTests):
    """Kanal "stable": nur Tags vX.Y.Z zählen. Erbt die Grundtests (Injection, fehlendes Repo …)."""

    channel = "stable"
    CHANGELOG = ("# Changelog\n\n## [0.2.0] - 2026-12-10\n- Release-Updater\n- Schnellere Boxen\n\n"
                 "## [0.1.0] - 2026-12-02\n- Erste Version\n")

    def release(self, version, changelog=CHANGELOG):
        self.commit(version, f"Version {version}", changelog=changelog)
        self.git(self.dev, "tag", "-a", f"v{version}", "-m", version)
        self.git(self.dev, "push", "-q", "origin", "main", "--tags")

    # Die Grundtests der Elternklasse, die den main-Kanal voraussetzen, hier passend ersetzen
    def test_current_then_available(self):
        info = updater.check(True)
        self.assertEqual((info["state"], info.get("reason")), ("current", "Noch kein Release veröffentlicht"))
        self.push_new()                                  # neuer Stand ohne Release: kein Update
        self.assertEqual(updater.check(True)["state"], "current")
        self.release("0.2.0")
        info = updater.check(True)
        self.assertEqual((info["state"], info["latest_version"]), ("available", "0.2.0"))
        self.assertEqual(info["notes"], ["Release-Updater", "Schnellere Boxen"])

    def test_local_commits_ahead_count_as_current(self):
        self.release("0.1.0")                            # Release = installierte Version
        self.assertEqual(updater.check(True)["state"], "current")

    def test_unknown_is_cached_only_briefly(self):
        self.git(self.clone, "remote", "set-url", "origin", f"{self.tmp.name}/gibtsnicht.git")
        self.assertEqual(updater.check(True)["state"], "unknown")

    def test_option_injection_is_blocked(self):
        super().test_option_injection_is_blocked()
        # Präparierte Tag-Namen auf der Gegenstelle werden ignoriert
        self.git(self.dev, "tag", "v9.9.9-evil")
        self.git(self.dev, "push", "-q", "origin", "--tags")
        self.assertIsNone(updater.latest_tag(self.git(self.clone, "ls-remote", "--tags", "--refs", "origin")))

    def test_run_update(self):
        self.release("0.2.0")
        self.push_new("0.3.0-dev", "Halb fertig")         # nach dem Release, darf nicht mitkommen
        tag_commit = self.git(self.dev, "rev-parse", "v0.2.0^{commit}")
        res = updater.run_update(lambda *a, **k: None)
        self.assertTrue(res["changed"])
        self.assertEqual(res["version"], "0.2.0")
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), tag_commit)
        self.assertTrue((self.clone / "installed.txt").is_file())

    def test_run_update_never_installs_unreleased_code(self):
        self.release("0.2.0")
        self.push_new("0.3.0-dev", "Halb fertig")
        self.git(self.clone, "pull", "-q", "origin", "main")   # Repo steht hinter dem Release auf Entwicklungsstand
        before = self.git(self.clone, "rev-parse", "HEAD")
        with self.assertRaisesRegex(SecboxError, "schon weiter als Release 0.2.0"):
            updater.run_update(lambda *a, **k: None)
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), before)
        self.assertFalse((self.clone / "installed.txt").exists())

    def test_local_tag_is_not_overwritten(self):
        self.release("0.2.0")
        self.git(self.clone, "tag", "v0.2.0")                    # lokaler, gleichnamiger Tag auf altem Stand
        mine = self.git(self.clone, "rev-parse", "v0.2.0")
        self.assertEqual(updater.check(True)["state"], "available")
        self.assertEqual(self.git(self.clone, "rev-parse", "v0.2.0"), mine)

    def test_strict_version_format(self):
        for bad in ("\u0663.0.0", "1.2.3\n", "01.2.3", "1.2", "1.2.3-rc1"):
            self.assertIsNone(updater.parse_version(bad), repr(bad))
        self.assertIsNone(updater.latest_tag("a" * 40 + "\trefs/tags/v\u0663.\u0660.\u0660\n"))

    def test_run_update_already_newest(self):
        self.release("0.1.0")
        res = updater.run_update(lambda *a, **k: None)
        self.assertFalse(res["changed"])
        self.assertFalse(res["installed"])
        self.assertFalse((self.clone / "installed.txt").exists())

    def test_run_update_refuses_local_changes(self):
        self.release("0.2.0")
        before = self.git(self.clone, "rev-parse", "HEAD")
        (self.clone / "install.sh").write_text("echo geändert\n")
        with self.assertRaises(SecboxError):
            updater.run_update(lambda *a, **k: None)
        self.assertEqual(self.git(self.clone, "rev-parse", "HEAD"), before)

    def test_channel_switch(self):
        self.push_new()
        self.assertEqual(updater.check(True)["state"], "current")
        updater.set_channel("main")
        self.assertEqual(config.load()["update_channel"], "main")
        self.assertEqual(updater.check(False)["state"], "available")     # Cache gilt nur je Kanal
        with self.assertRaises(SecboxError):
            updater.set_channel("--evil")

    def test_helpers(self):
        out = ("a" * 40 + "\trefs/tags/v0.10.0\n" + "b" * 40 + "\trefs/tags/v0.9.9\n"
               + "c" * 40 + "\trefs/tags/v1.0.0-rc1\n" + "d" * 40 + "\trefs/tags/nightly\n")
        self.assertEqual(updater.latest_tag(out), ("0.10.0", "a" * 40))
        self.assertEqual(updater.changelog_notes(self.CHANGELOG, "0.1.0", "0.2.0"), ["Release-Updater", "Schnellere Boxen"])
        self.assertEqual(updater.changelog_notes(self.CHANGELOG, "0.2.0", "0.2.0"), [])



class ToolsTests(unittest.TestCase):
    def test_expand(self):
        pkgs, wanted, expected = tools.expand(["nmap", "metasploit-framework", "@top10", "nmap=7.94"])
        self.assertEqual(pkgs, ["nmap", "metasploit-framework", "kali-tools-top10", "nmap=7.94"])
        self.assertIn("msfconsole", wanted)
        self.assertIn("wireshark", wanted)
        self.assertEqual(wanted.count("nmap"), 1)
        self.assertEqual(expected, ["msfconsole"])     # nur bekannte Zuordnungen melden fehlende Befehle
        with self.assertRaises(SecboxError):
            tools.expand(["@gibtsnicht"])
        with self.assertRaises(SecboxError):
            tools.expand(["nmap;rm -rf /"])

    def test_resolve_distro(self):
        self.assertEqual(tools.resolve_distro("kali", None, None), ("kalilinux/kali-rolling", True))
        self.assertEqual(tools.resolve_distro("kali", None, False), ("kalilinux/kali-rolling", False))
        self.assertEqual(tools.resolve_distro("fedora", None, None)[1], False)
        # Mit eigenem Image gilt nur der Schalter (die Oberfläche übergibt immer ein Image)
        self.assertEqual(tools.resolve_distro("kali", "my/image", None), ("my/image", False))
        with self.assertRaises(SecboxError):
            tools.resolve_distro("meinebox", None, None)

    def test_pentest_fixup_keeps_exit_code(self):
        script = pkgmanager.with_fixups("false", True)
        self.assertIn("setcap", script)
        # Nur den Ablauf prüfen: die Nacharbeit selbst gehört in die Box, nie auf den Host
        harmless = script.replace(pkgmanager.PENTEST_FIXUP, "true")
        self.assertNotIn("setcap", harmless)
        self.assertEqual(subprocess.run(["sh", "-c", harmless]).returncode, 1)
        plain = pkgmanager.with_fixups("true", False)
        self.assertIn("secbox-hint", plain)
        self.assertNotIn("setcap", plain)
        # Der Hinweis-Befehl lässt sich echt anlegen (Pfad umgebogen, nie /usr/local/bin des Hosts)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name) / "bin"
        hint = pkgmanager.BOX_HINT.replace("/usr/local/bin", str(target))
        self.assertEqual(subprocess.run(["sh", "-c", hint]).returncode, 0)
        res = subprocess.run([str(target / "secbox")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 1)
        self.assertIn("normalen Terminal", res.stderr)

    def test_text_summary(self):
        tr = lambda s: s  # noqa: E731
        head, lines = textout.summary("setup", {"name": "kali", "commands": [
            {"cmd": "nmap", "run": "nmap", "renamed": False},
            {"cmd": "kali-wireshark", "run": "wireshark", "renamed": True}],
            "apps": ["Wireshark"], "missing": ["metasploit-framework"], "skipped": [], "bin_dir_in_path": False}, tr)
        self.assertEqual(head, "Fertig: 2 Befehle und 1 Apps eingerichtet")
        text = "\n".join(lines)
        for part in ("kali-wireshark", "Wireshark", "secbox cmd kali", "nicht in deinem PATH"):
            self.assertIn(part, text)
        self.assertEqual(textout.summary("list", [], tr)[0], "")
        self.assertEqual(textout.summary("setup", {"linked": False}, tr), ("Installiert.", []))

    def test_cli_text_presets(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"SECBOX_LANG": "en"}), mock.patch("sys.stdout", out):
            self.assertEqual(cli.main(["--text", "presets"]), 0)
        text = out.getvalue()
        self.assertIn("kalilinux/kali-rolling", text)
        self.assertIn("Collections for secbox add", text)
        self.assertNotIn("\033[", text)                     # keine Farbcodes, wenn kein Terminal


class I18nTests(TempHome):
    """Sprachumstellung: Backend-Vorlagen und das Wörterbuch der Oberfläche."""

    ROOT = Path(__file__).resolve().parents[2]

    def test_backend_templates(self):
        from secbox import i18n
        t = lambda s: i18n.translate(s, "en")
        self.assertEqual(t("Box 'kali' gibt es nicht"), "Box 'kali' does not exist")
        self.assertEqual(t("Update nicht möglich: Repo nicht mehr gefunden unter /x. Bitte secbox neu klonen und ./install.sh ausführen."),
                         "Update not possible: Repo no longer found at /x. Please clone secbox again and run ./install.sh.")
        self.assertEqual(t("Update nicht möglich: ungültiger Zweig „dev“ in /s"), "Update not possible: invalid branch “dev” in /s")
        self.assertEqual(t("etwas Unbekanntes"), "etwas Unbekanntes")
        self.assertEqual(t("'wireshark' gibt es schon auf deinem System (/usr/bin/wireshark). "
                           "Exportiere ihn unter einem anderen Namen, z. B. kali-wireshark"),
                         "'wireshark' already exists on your system (/usr/bin/wireshark). "
                         "Export it under another name, e.g. kali-wireshark")
        self.assertEqual(i18n.translate("Box 'kali' gibt es nicht", "de"), "Box 'kali' gibt es nicht")
        for de, en in i18n.EN.items():   # gleiche Platzhalter auf beiden Seiten
            self.assertEqual(set(re.findall(r"\{(\w+)\}", de)), set(re.findall(r"\{(\w+)\}", en)), de)

    def test_language_choice(self):
        from secbox import i18n
        for env, want in (({"SECBOX_LANG": "en"}, "en"), ({"SECBOX_LANG": "", "LC_ALL": "", "LC_MESSAGES": "", "LANG": "de_AT.UTF-8"}, "de"),
                          ({"SECBOX_LANG": "", "LC_ALL": "", "LC_MESSAGES": "", "LANG": "en_US.UTF-8"}, "en")):
            with mock.patch.dict(os.environ, env):
                self.assertEqual(i18n.language(), want, env)
        i18n.paths.config_dir().mkdir(parents=True, exist_ok=True)
        (i18n.paths.config_dir() / "settings.json").write_text('{"language": "en"}')
        with mock.patch.dict(os.environ, {"SECBOX_LANG": "", "LC_ALL": "", "LC_MESSAGES": "", "LANG": "de_DE.UTF-8"}):
            self.assertEqual(i18n.language(), "en")

    def test_cli_translates_errors(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"SECBOX_LANG": "en"}), mock.patch("sys.stdout", out):
            self.assertEqual(cli.main(["self-update"]), 1)
        result = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertEqual(result["error"], "Update not possible: not installed from a git clone. "
                                          "Please clone secbox again and run ./install.sh.")

    def test_ui_strings_complete(self):
        """Jeder Text in I18n.tr("…") hat eine englische Übersetzung mit denselben Platzhaltern."""
        js = (self.ROOT / "qml/core/Strings.js").read_text(encoding="utf-8")
        table = json.loads("{" + js.split("var en = {", 1)[1].rsplit("}", 1)[0].rstrip().rstrip(",") + "}")
        used = set()
        for qml in (self.ROOT / "qml").rglob("*.qml"):
            if qml.name == "I18n.qml":   # nur Beispiel im Kommentar
                continue
            for lit in re.findall(r'I18n\.tr\(("(?:[^"\\]|\\.)*")\)', qml.read_text(encoding="utf-8")):
                used.add(json.loads(lit))
        self.assertTrue(used)
        self.assertEqual(sorted(used - set(table)), [], "Übersetzung fehlt")
        for de, en in table.items():
            self.assertEqual(sorted(re.findall(r"%\d", de)), sorted(re.findall(r"%\d", en)), de)


if __name__ == "__main__":
    unittest.main()
