"""
Slate Client - Minecraft launcher with built-in performance mods.

pip install customtkinter pillow minecraft-launcher-lib requests
python slate_launcher.py

What it does:
  * Installs Minecraft + Fabric for the chosen version (Java is downloaded
    automatically by minecraft-launcher-lib, players don't install it).
  * Downloads the selected performance mods from Modrinth into a private
    "Slate" instance folder, so it never touches the player's other installs.
  * Launches with optimized JVM flags.
"""
import json
import subprocess
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import customtkinter as ctk
import minecraft_launcher_lib as mll
import requests
from PIL import Image

# ------------------------------------------------------------------ config
APP_NAME = "Slate Client"
CLIENT_ID = "PASTE-YOUR-AZURE-CLIENT-ID-HERE"   # see setup notes
REDIRECT_URI = "http://localhost:3000/login"

BG, PANEL, PANEL2 = "#05070B", "#0B111A", "#111B28"
ACCENT, ACCENT_DK, TEXT, MUTED = "#19B5FF", "#0A6FA8", "#E6F4FF", "#6F8AA3"

# slug on Modrinth -> (display name, description, enabled by default)
MODS = {
    "fabric-api":     ("Fabric API",     "Required by most mods", True),
    "sodium":         ("Sodium",         "Big FPS boost: new rendering engine", True),
    "lithium":        ("Lithium",        "Faster game logic & chunk ticking", True),
    "ferrite-core":   ("FerriteCore",    "Lower memory usage", True),
    "entityculling":  ("Entity Culling", "Skips rendering hidden entities", True),
    "immediatelyfast":("ImmediatelyFast","Faster HUD / text / GUI rendering", True),
    "modernfix":      ("ModernFix",      "Faster startup, less RAM", True),
    "krypton":        ("Krypton",        "Optimized networking", True),
    "dynamic-fps":    ("Dynamic FPS",    "Reduces FPS when window unfocused", True),
    "sodium-extra":   ("Sodium Extra",   "Extra video settings for Sodium", False),
    "iris":           ("Iris Shaders",   "Shader pack support", False),
}

JVM_FLAGS = [
    "-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200",
    "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC",
    "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40",
    "-XX:G1HeapRegionSize=8M", "-XX:G1ReservePercent=20",
    "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
    "-XX:InitiatingHeapOccupancyPercent=15", "-XX:SurvivorRatio=32",
    "-XX:+PerfDisableSharedMem", "-XX:MaxTenuringThreshold=1",
]

FABRIC_API_ID = "P7dR8mSH"  # Modrinth project id of Fabric API

HEADERS = {"User-Agent": "SlateClient/1.0 (slate-client launcher)"}
ROOT = Path(mll.utils.get_minecraft_directory()).parent / "slate-client"
ROOT.mkdir(parents=True, exist_ok=True)
CFG = ROOT / "config.json"
SESSION = ROOT / "session.json"


def res(rel):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return str(base / rel)


def load_cfg():
    try:
        return json.loads(CFG.read_text())
    except Exception:
        return {}


# ------------------------------------------------------------------ app
class Slate(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(APP_NAME)
        self.geometry("900x560")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        try:
            self.iconbitmap(res("assets/logo.ico"))
        except Exception:
            pass

        self.cfg = load_cfg()
        self.session = None
        self.busy = False

        self.build_sidebar()
        self.pages = {"play": self.build_play(), "mods": self.build_mods(),
                      "browse": self.build_browse(),
                      "settings": self.build_settings()}
        self.show("play")
        threading.Thread(target=self.load_versions, daemon=True).start()
        self.restore_session()

    # ---------- layout
    def build_sidebar(self):
        sb = ctk.CTkFrame(self, width=220, fg_color=PANEL, corner_radius=0)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        logo = ctk.CTkImage(Image.open(res("assets/logo.png")), size=(110, 110))
        ctk.CTkLabel(sb, image=logo, text="").pack(pady=(28, 4))
        ctk.CTkLabel(sb, text="SLATE", font=("Segoe UI", 26, "bold"),
                     text_color=ACCENT).pack()
        ctk.CTkLabel(sb, text="C L I E N T", font=("Segoe UI", 11),
                     text_color=MUTED).pack(pady=(0, 24))
        self.nav = {}
        for key, label in (("play", "▶  Play"), ("mods", "⚙  Mods"),
                           ("browse", "⬇  Browse"), ("settings", "☰  Settings")):
            b = ctk.CTkButton(sb, text=label, anchor="w", height=40, corner_radius=8,
                              fg_color="transparent", hover_color=PANEL2,
                              text_color=TEXT, font=("Segoe UI", 14),
                              command=lambda k=key: self.show(k))
            b.pack(fill="x", padx=16, pady=3)
            self.nav[key] = b
        self.account = ctk.CTkLabel(sb, text="Demo mode", text_color=MUTED,
                                    font=("Segoe UI", 12))
        self.account.pack(side="bottom", pady=(0, 18))
        ctk.CTkButton(sb, text="Microsoft Login", height=34, fg_color=ACCENT_DK,
                      hover_color=ACCENT, command=self.login
                      ).pack(side="bottom", padx=16, pady=6, fill="x")
        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.pack(side="right", fill="both", expand=True)

    def page(self, title):
        f = ctk.CTkFrame(self.main, fg_color=BG)
        ctk.CTkLabel(f, text=title, font=("Segoe UI", 24, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=32, pady=(28, 12))
        return f

    def show(self, key):
        for k, p in self.pages.items():
            p.pack_forget()
            self.nav[k].configure(fg_color=PANEL2 if k == key else "transparent")
        self.pages[key].pack(fill="both", expand=True)

    def card(self, parent):
        c = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=12,
                         border_width=1, border_color=PANEL2)
        c.pack(fill="x", padx=32, pady=8)
        return c

    # ---------- play page
    def build_play(self):
        f = self.page("Play")
        c = self.card(f)
        ctk.CTkLabel(c, text="Minecraft version", text_color=MUTED).grid(
            row=0, column=0, padx=20, pady=(16, 4), sticky="w")
        self.version = ctk.CTkOptionMenu(
            c, values=["loading..."], width=220, fg_color=PANEL2,
            button_color=ACCENT_DK, button_hover_color=ACCENT)
        self.version.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="w")
        ctk.CTkLabel(c, text="Memory (GB)", text_color=MUTED).grid(
            row=0, column=1, padx=20, pady=(16, 4), sticky="w")
        self.ram_lbl = ctk.CTkLabel(c, text="", text_color=ACCENT)
        self.ram_lbl.grid(row=0, column=2, sticky="e")
        self.ram = ctk.CTkSlider(c, from_=2, to=16, number_of_steps=14, width=240,
                                 progress_color=ACCENT, button_color=ACCENT,
                                 button_hover_color=TEXT, command=self.on_ram)
        self.ram.set(self.cfg.get("ram", 4))
        self.on_ram(self.ram.get())
        self.ram.grid(row=1, column=1, columnspan=2, padx=20, pady=(0, 16))

        self.status = ctk.CTkLabel(f, text="Ready", text_color=MUTED)
        self.status.pack(anchor="w", padx=34, pady=(24, 4))
        self.bar = ctk.CTkProgressBar(f, progress_color=ACCENT, fg_color=PANEL2,
                                      height=10)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=32)
        self.play_btn = ctk.CTkButton(
            f, text="PLAY", height=56, width=260, corner_radius=10,
            font=("Segoe UI", 20, "bold"), fg_color=ACCENT, hover_color="#5FD0FF",
            text_color="#021018", command=self.play)
        self.play_btn.pack(pady=28)
        return f

    def on_ram(self, v):
        self.ram_lbl.configure(text=f"{int(v)} GB")

    # ---------- mods page
    def build_mods(self):
        f = self.page("Slate Mods")
        sc = ctk.CTkScrollableFrame(f, fg_color=BG, height=400)
        sc.pack(fill="both", expand=True, padx=24)
        saved = self.cfg.get("mods", {})
        self.mod_vars = {}
        for slug, (name, desc, default) in MODS.items():
            row = ctk.CTkFrame(sc, fg_color=PANEL, corner_radius=10)
            row.pack(fill="x", pady=4, padx=8)
            var = ctk.BooleanVar(value=saved.get(slug, default))
            self.mod_vars[slug] = var
            ctk.CTkSwitch(row, text="", variable=var, width=46,
                          progress_color=ACCENT).pack(side="left", padx=14, pady=12)
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.pack(side="left")
            ctk.CTkLabel(box, text=name, text_color=TEXT,
                         font=("Segoe UI", 14, "bold")).pack(anchor="w")
            ctk.CTkLabel(box, text=desc, text_color=MUTED,
                         font=("Segoe UI", 11)).pack(anchor="w")
        return f

    # ---------- settings page
    def build_settings(self):
        f = self.page("Settings")
        c = self.card(f)
        self.opt_flags = ctk.BooleanVar(value=self.cfg.get("flags", True))
        ctk.CTkSwitch(c, text="  Optimized JVM flags (smoother frametimes)",
                      variable=self.opt_flags, progress_color=ACCENT,
                      text_color=TEXT).pack(anchor="w", padx=20, pady=16)
        self.opt_snap = ctk.BooleanVar(value=self.cfg.get("snap", False))
        ctk.CTkLabel(f, text=f"Game files: {ROOT}", text_color=MUTED,
                     font=("Segoe UI", 11)).pack(anchor="w", padx=34, pady=12)
        return f

    # ---------- browse (mods / resource packs from Modrinth)
    def build_browse(self):
        f = self.page("Browse")
        top = ctk.CTkFrame(f, fg_color="transparent")
        top.pack(fill="x", padx=32)
        self.kind = ctk.CTkSegmentedButton(
            top, values=["Mods", "Resource Packs"], selected_color=ACCENT_DK,
            selected_hover_color=ACCENT, unselected_color=PANEL,
            command=lambda _: self.search())
        self.kind.set("Mods")
        self.kind.pack(side="left")
        self.q = ctk.CTkEntry(top, placeholder_text="Search Modrinth...", width=240,
                              fg_color=PANEL, border_color=PANEL2)
        self.q.pack(side="left", padx=10)
        self.q.bind("<Return>", lambda e: self.search())
        ctk.CTkButton(top, text="Search", width=80, fg_color=ACCENT_DK,
                      hover_color=ACCENT, command=self.search).pack(side="left")
        ctk.CTkLabel(f, text="Installs for the version selected on the Play page.",
                     text_color=MUTED, font=("Segoe UI", 11)).pack(anchor="w", padx=34)
        self.results = ctk.CTkScrollableFrame(f, fg_color=BG, height=360)
        self.results.pack(fill="both", expand=True, padx=24, pady=8)
        return f

    def search(self):
        threading.Thread(target=self.do_search, daemon=True).start()

    def do_search(self):
        mc = self.version.get()
        ptype = "mod" if self.kind.get() == "Mods" else "resourcepack"
        facets = [[f"project_type:{ptype}"], [f"versions:{mc}"]]
        if ptype == "mod":
            facets.append(["categories:fabric"])
        try:
            r = requests.get("https://api.modrinth.com/v2/search", headers=HEADERS,
                             timeout=20, params={"query": self.q.get(),
                                                 "facets": json.dumps(facets),
                                                 "limit": 20})
            hits = r.json()["hits"]
        except Exception as e:
            self.say(f"Search failed: {e}")
            return
        self.after(0, lambda: self.render_hits(hits, ptype))

    def render_hits(self, hits, ptype):
        for w in self.results.winfo_children():
            w.destroy()
        for h in hits:
            row = ctk.CTkFrame(self.results, fg_color=PANEL, corner_radius=10)
            row.pack(fill="x", pady=4, padx=8)
            box = ctk.CTkFrame(row, fg_color="transparent")
            box.pack(side="left", padx=14, pady=10)
            ctk.CTkLabel(box, text=h["title"], text_color=TEXT,
                         font=("Segoe UI", 14, "bold")).pack(anchor="w")
            ctk.CTkLabel(box, text=h["description"][:80], text_color=MUTED,
                         font=("Segoe UI", 11)).pack(anchor="w")
            btn = ctk.CTkButton(row, text="Install", width=90, fg_color=ACCENT_DK,
                                hover_color=ACCENT)
            btn.configure(command=lambda b=btn, s=h["slug"]: self.install(s, ptype, b))
            btn.pack(side="right", padx=14)

    def install(self, slug, ptype, btn):
        btn.configure(state="disabled", text="...")

        def work():
            mc = self.version.get()
            folder = ROOT / "instances" / f"slate-{mc}" / (
                "mods" if ptype == "mod" else "resourcepacks")
            folder.mkdir(parents=True, exist_ok=True)
            try:
                ok = self.fetch_file(slug, mc, folder, loader=(ptype == "mod"))
            except Exception:
                ok = False
            self.after(0, lambda: btn.configure(
                text="Installed ✓" if ok else "Unavailable"))
        threading.Thread(target=work, daemon=True).start()

    def fetch_file(self, project, mc, dest, loader=True, seen=None):
        """Download newest compatible file (+ required dependencies for mods)."""
        seen = seen if seen is not None else set()
        if project in seen:
            return True
        seen.add(project)
        params = {"game_versions": json.dumps([mc])}
        if loader:
            params["loaders"] = '["fabric"]'
        versions = requests.get(
            f"https://api.modrinth.com/v2/project/{project}/version",
            params=params, headers=HEADERS, timeout=20).json()
        if not versions:
            return False
        v = versions[0]
        f = next((x for x in v["files"] if x.get("primary")), v["files"][0])
        (dest / f["filename"]).write_bytes(
            requests.get(f["url"], headers=HEADERS, timeout=60).content)
        if loader:
            for d in v.get("dependencies", []):
                pid = d.get("project_id")
                # Fabric API is already managed by Slate; skip to avoid duplicates
                if d.get("dependency_type") == "required" and pid and pid != FABRIC_API_ID:
                    self.fetch_file(pid, mc, dest, loader, seen)
        return True

    # ---------- versions
    def load_versions(self):
        try:
            vs = mll.fabric.get_stable_minecraft_versions()
        except Exception as e:
            self.after(0, lambda: self.status.configure(text=f"Version list failed: {e}"))
            return
        def apply():
            self.version.configure(values=vs)
            self.version.set(self.cfg.get("version", vs[0]) if vs else "")
        self.after(0, apply)

    # ---------- login
    def restore_session(self):
        if not SESSION.exists() or CLIENT_ID.startswith("PASTE"):
            return
        def work():
            try:
                old = json.loads(SESSION.read_text())
                new = mll.microsoft_account.complete_refresh(
                    CLIENT_ID, None, REDIRECT_URI, old["refresh_token"])
                self.after(0, lambda: self.set_session(new))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def set_session(self, s):
        self.session = s
        SESSION.write_text(json.dumps(s))
        self.account.configure(text=f"● {s['name']}", text_color=ACCENT)

    def login(self):
        if CLIENT_ID.startswith("PASTE"):
            self.status.configure(text="Set CLIENT_ID in the script to enable login")
            return
        url, state, verifier = mll.microsoft_account.get_secure_login_data(
            CLIENT_ID, REDIRECT_URI)
        threading.Thread(target=self.login_flow, args=(url, state, verifier),
                         daemon=True).start()

    def login_flow(self, url, state, verifier):
        """Opens the browser, catches the redirect on localhost automatically."""
        got = {}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(h):
                got["url"] = f"http://localhost:3000{h.path}"
                h.send_response(200)
                h.send_header("Content-Type", "text/html; charset=utf-8")
                h.end_headers()
                h.wfile.write(
                    b"<body style='background:#05070B;color:#19B5FF;font-family:"
                    b"sans-serif;text-align:center;padding-top:20vh'><h1>Slate Client"
                    b"</h1><p style='color:#E6F4FF'>Logged in! You can close this tab "
                    b"and go back to the launcher.</p></body>")

            def log_message(h, *a):
                pass

        try:
            srv = HTTPServer(("localhost", 3000), Handler)
        except OSError:
            self.say("Login failed: port 3000 is busy")
            return
        srv.timeout = 180
        webbrowser.open(url)
        self.say("Waiting for Microsoft sign-in in your browser...")
        srv.handle_request()
        srv.server_close()
        if "url" not in got:
            self.say("Login timed out")
            return
        try:
            code = mll.microsoft_account.parse_auth_code_url(got["url"], state)
            s = mll.microsoft_account.complete_login(
                CLIENT_ID, None, REDIRECT_URI, code, verifier)
            self.after(0, lambda: self.set_session(s))
            self.say("Logged in")
        except Exception as e:
            self.say(f"Login failed: {e}")

    # ---------- play
    def say(self, text):
        self.after(0, lambda: self.status.configure(text=text))

    def play(self):
        if self.busy or self.version.get() == "loading...":
            return
        self.busy = True
        self.play_btn.configure(state="disabled", text="WORKING...")
        self.cfg = {"ram": int(self.ram.get()), "version": self.version.get(),
                    "flags": self.opt_flags.get(),
                    "mods": {k: v.get() for k, v in self.mod_vars.items()}}
        CFG.write_text(json.dumps(self.cfg))
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        mc = self.cfg["version"]
        game_dir = ROOT / "instances" / f"slate-{mc}"
        mods_dir = game_dir / "mods"
        mods_dir.mkdir(parents=True, exist_ok=True)
        cb = {"setStatus": self.say,
              "setMax": lambda m: setattr(self, "_max", max(m, 1)),
              "setProgress": lambda p: self.after(
                  0, lambda: self.bar.set(p / getattr(self, "_max", 1)))}
        try:
            self.say(f"Installing Minecraft {mc} + Fabric...")
            mll.fabric.install_fabric(mc, str(ROOT), callback=cb)
            loader = mll.fabric.get_latest_loader_version()
            vid = f"fabric-loader-{loader}-{mc}"

            self.sync_mods(mc, mods_dir)

            jvm = [f"-Xmx{self.cfg['ram']}G", "-Xms1G"]
            if self.cfg["flags"]:
                jvm += JVM_FLAGS
            opts = {"jvmArguments": jvm, "gameDirectory": str(game_dir),
                    "launcherName": APP_NAME, "launcherVersion": "1.0"}
            if self.session:
                opts.update(username=self.session["name"], uuid=self.session["id"],
                            token=self.session["access_token"])
            else:
                opts.update(username="Player", uuid="", token="", demo=True)
            cmd = mll.command.get_minecraft_command(vid, str(ROOT), opts)
            self.say("Launching...")
            self.after(0, lambda: self.bar.set(1))
            subprocess.Popen(cmd, cwd=str(game_dir))
        except Exception as e:
            self.say(f"Error: {e}")
        finally:
            self.busy = False
            self.after(0, lambda: self.play_btn.configure(state="normal", text="PLAY"))

    def sync_mods(self, mc, mods_dir):
        wanted = [s for s, v in self.cfg["mods"].items() if v]
        # remove Slate-managed mods that were switched off
        for slug in MODS:
            if slug not in wanted:
                for p in mods_dir.glob(f"slate-{slug}--*.jar"):
                    p.unlink()
        for i, slug in enumerate(wanted, 1):
            name = MODS[slug][0]
            self.say(f"Mods {i}/{len(wanted)}: {name}")
            if list(mods_dir.glob(f"slate-{slug}--*.jar")):
                continue
            try:
                r = requests.get(
                    f"https://api.modrinth.com/v2/project/{slug}/version",
                    params={"loaders": '["fabric"]', "game_versions": json.dumps([mc])},
                    headers=HEADERS, timeout=20)
                versions = r.json()
                if not versions:
                    self.say(f"{name}: not available for {mc}, skipped")
                    continue
                files = versions[0]["files"]
                f = next((x for x in files if x.get("primary")), files[0])
                data = requests.get(f["url"], headers=HEADERS, timeout=60).content
                (mods_dir / f"slate-{slug}--{f['filename']}").write_bytes(data)
            except Exception as e:
                self.say(f"{name} failed: {e}")


if __name__ == "__main__":
    Slate().mainloop()
