"""
Slate Client - Minecraft launcher with built-in performance mods.
Requires a Microsoft account that owns Minecraft Java Edition.
"""
import io
import json
import random
import os
import shutil
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk
import minecraft_launcher_lib as mll
import requests
from PIL import Image, ImageDraw, ImageFilter, ImageOps

# ------------------------------------------------------------------ config
APP_NAME = "Slate Client"
CLIENT_ID = "db114934-5b66-4fdc-b20c-f363a2a26ce8"   # Azure app id (Microsoft login)
REDIRECT_URI = "http://localhost:3000/login"
DISCORD_URL = ""        # put your Discord invite link here to show a Join card
FABRIC_API_ID = "P7dR8mSH"

BG, SIDE, HERO_BG = "#070A10", "#05070B", "#080E18"
PANEL, PANEL2 = "#0D141F", "#16233A"
ACCENT, ACCENT_DK, ACCENT_HI = "#19B5FF", "#0B6FA6", "#5FD0FF"
TEXT, MUTED = "#E6F4FF", "#6F8AA3"

MODS = {
    "fabric-api":     ("Fabric API",      "Required by most mods", True),
    "sodium":         ("Sodium",          "Big FPS boost: new rendering engine", True),
    "lithium":        ("Lithium",         "Faster game logic & chunk ticking", True),
    "ferrite-core":   ("FerriteCore",     "Lower memory usage", True),
    "entityculling":  ("Entity Culling",  "Skips rendering hidden entities", True),
    "immediatelyfast":("ImmediatelyFast", "Faster HUD / text / GUI rendering", True),
    "modernfix":      ("ModernFix",       "Faster startup, less RAM", True),
    "krypton":        ("Krypton",         "Optimized networking", True),
    "dynamic-fps":    ("Dynamic FPS",     "Lower FPS when window unfocused", True),
    "sodium-extra":   ("Sodium Extra",    "Extra video settings for Sodium", False),
    "iris":           ("Iris Shaders",    "Shader pack support", False),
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

HEADERS = {"User-Agent": "SlateClient/1.2 (slate-client launcher)"}
ROOT = Path(mll.utils.get_minecraft_directory()).parent / "slate-client"
ROOT.mkdir(parents=True, exist_ok=True)
CFG, SESSION = ROOT / "config.json", ROOT / "session.json"
GAME_LOG, APP_LOG = ROOT / "game.log", ROOT / "launcher.log"
FOLDERS = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks"}
HW, HH = 660, 600       # hero size


def res(rel):
    return str(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / rel)


def load_cfg():
    try:
        return json.loads(CFG.read_text())
    except Exception:
        return {}


def short(n):
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            return f"{n / div:.1f}{suf}"
    return str(n)


def open_path(p):
    p = Path(p)
    if p.suffix == "":
        p.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        os.startfile(str(p))
    else:
        webbrowser.open(p.as_uri())


def make_scene(w, h, skin=None):
    """Dark blue stage with glow, slate slabs, sparkles and the player skin."""
    g = Image.linear_gradient("L").resize((w, h))
    img = ImageOps.colorize(g, black=(6, 11, 20), white=(8, 16, 30)).convert("RGBA")
    cx, cy = w / 2, h * 0.46
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((cx - 170, cy - 210, cx + 170, cy + 210),
                                 fill=(20, 125, 195, 150))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for i in range(3):
        y = 60 + i * 120
        d.polygon([(-40, y + 70), (150, y), (260, y), (70, y + 70)],
                  fill=(25, 181, 255, 16), outline=(25, 181, 255, 85))
        y2 = y + 40
        d.polygon([(w + 40, y2 + 70), (w - 150, y2), (w - 260, y2), (w - 70, y2 + 70)],
                  fill=(25, 181, 255, 16), outline=(25, 181, 255, 85))
    feet = int(h * 0.66)
    d.ellipse((cx - 120, feet - 6, cx + 120, feet + 22), fill=(25, 181, 255, 90))
    img.alpha_composite(ov.filter(ImageFilter.GaussianBlur(1)))
    floor = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(floor).ellipse((cx - 150, feet - 4, cx + 150, feet + 26),
                                  fill=(25, 181, 255, 70))
    img.alpha_composite(floor.filter(ImageFilter.GaussianBlur(14)))

    random.seed(5)
    sp = ImageDraw.Draw(img)
    for _ in range(45):
        x, y, r = random.randint(0, w), random.randint(0, h), random.randint(1, 2)
        sp.ellipse((x - r, y - r, x + r, y + r), fill=(120, 215, 255, random.randint(50, 150)))

    if skin is not None:
        sh = 330
        sw = max(1, int(skin.width * sh / skin.height))
        s2 = skin.resize((sw, sh), Image.NEAREST)
        img.alpha_composite(s2, (int(cx - sw / 2), feet - sh))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=18, fill=255)
    img.putalpha(mask)
    return img


# ------------------------------------------------------------------ app
class Slate(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(APP_NAME)
        self.geometry("1100x680")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        try:
            self.iconbitmap(res("assets/logo.ico"))
        except Exception:
            pass
        self.cfg = load_cfg()
        self.session = None
        self.busy = False
        self.login_lock = threading.Lock()
        self._browsed = False
        self._max = 1

        self.build_sidebar()
        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.pack(side="right", fill="both", expand=True)
        self.pages = {"home": self.build_home(), "mods": self.build_mods(),
                      "browse": self.build_browse(), "settings": self.build_settings()}
        self.update_perf()
        self.show("home")
        threading.Thread(target=self.load_versions, daemon=True).start()
        threading.Thread(target=self.fetch_skin, args=("Steve",), daemon=True).start()
        self.restore_session()

    # ---------- shell
    def build_sidebar(self):
        sb = ctk.CTkFrame(self, width=76, fg_color=SIDE, corner_radius=0)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        logo = ctk.CTkImage(Image.open(res("assets/logo.png")), size=(46, 46))
        ctk.CTkLabel(sb, image=logo, text="").pack(pady=(18, 20))
        self.nav = {}
        for key, glyph, side in (("home", "⌂", "top"), ("mods", "▦", "top"),
                                 ("browse", "⬇", "top"), ("settings", "⚙", "bottom")):
            b = ctk.CTkButton(sb, text=glyph, width=52, height=52, corner_radius=14,
                              font=("Segoe UI Symbol", 22), fg_color="transparent",
                              hover_color=PANEL2, text_color=MUTED,
                              command=lambda k=key: self.show(k))
            b.pack(side=side, pady=4 if side == "top" else 16)
            self.nav[key] = b

    def show(self, key):
        for k, p in self.pages.items():
            p.pack_forget()
            self.nav[k].configure(fg_color=PANEL2 if k == key else "transparent",
                                  text_color=ACCENT if k == key else MUTED)
        self.pages[key].pack(fill="both", expand=True)
        if key == "browse" and not self._browsed:
            self._browsed = True
            self.search()

    def new_page(self):
        return ctk.CTkFrame(self.main, fg_color=BG)

    def heading(self, parent, title, sub=None):
        ctk.CTkLabel(parent, text=title, font=("Segoe UI", 26, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=28, pady=(26, 0 if sub else 12))
        if sub:
            ctk.CTkLabel(parent, text=sub, font=("Segoe UI", 12), text_color=MUTED
                         ).pack(anchor="w", padx=28, pady=(0, 12))

    def box(self, parent):
        return ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=14,
                            border_width=1, border_color=PANEL2)

    # ---------- home
    def build_home(self):
        f = self.new_page()
        f.grid_columnconfigure(1, weight=1)
        hero = ctk.CTkFrame(f, fg_color=HERO_BG, corner_radius=18, width=HW, height=HH,
                            border_width=1, border_color=PANEL2)
        hero.grid(row=0, column=0, padx=(24, 12), pady=24, sticky="n")
        hero.grid_propagate(False)
        hero.pack_propagate(False)
        self.scene_lbl = ctk.CTkLabel(hero, text="", fg_color="transparent")
        self.scene_lbl.place(x=0, y=0)
        self.set_scene(None)

        self.tag = ctk.CTkLabel(hero, text="Not signed in", width=190, height=34,
                                corner_radius=9, fg_color="#0A1424", text_color=TEXT,
                                font=("Segoe UI", 15, "bold"))
        self.tag.place(relx=0.5, y=34, anchor="n")

        self.launch_btn = ctk.CTkButton(
            hero, text="LAUNCH GAME", width=282, height=58, corner_radius=12,
            font=("Segoe UI", 19, "bold"), fg_color=ACCENT, hover_color=ACCENT_HI,
            text_color="#021018", command=self.play)
        self.launch_btn.place(x=(HW - 382) // 2, y=478)
        self.version = ctk.CTkOptionMenu(
            hero, values=["loading..."], width=94, height=58, corner_radius=12,
            fg_color=ACCENT_DK, button_color=ACCENT_DK, button_hover_color=ACCENT,
            dropdown_fg_color=PANEL, font=("Segoe UI", 12, "bold"), dynamic_resizing=False)
        self.version.place(x=(HW - 382) // 2 + 288, y=478)
        self.status = ctk.CTkLabel(hero, text="Fabric  •  performance mods", text_color=MUTED,
                                   font=("Segoe UI", 11), wraplength=560, fg_color="transparent")
        self.status.place(relx=0.5, y=548, anchor="n")
        self.bar = ctk.CTkProgressBar(hero, progress_color=ACCENT, fg_color=PANEL2,
                                      height=6, width=420)
        self.bar.set(0)
        self.bar.place(relx=0.5, y=580, anchor="n")

        right = ctk.CTkFrame(f, fg_color="transparent")
        right.grid(row=0, column=1, padx=(0, 24), pady=24, sticky="new")

        acc = self.box(right)
        acc.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(acc, text="ACCOUNT", font=("Segoe UI", 10, "bold"), text_color=ACCENT
                     ).pack(anchor="w", padx=18, pady=(14, 0))
        self.acc_name = ctk.CTkLabel(acc, text="Not signed in", font=("Segoe UI", 18, "bold"),
                                     text_color=TEXT)
        self.acc_name.pack(anchor="w", padx=18)
        self.acc_sub = ctk.CTkLabel(acc, text="Sign in to play Minecraft", font=("Segoe UI", 11),
                                    text_color=MUTED)
        self.acc_sub.pack(anchor="w", padx=18)
        self.acc_btn = ctk.CTkButton(acc, text="Sign in with Microsoft", height=38,
                                     corner_radius=10, fg_color=ACCENT_DK, hover_color=ACCENT,
                                     font=("Segoe UI", 13, "bold"), command=self.sign_in_click)
        self.acc_btn.pack(fill="x", padx=18, pady=(10, 16))

        perf = self.box(right)
        perf.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(perf, text="PERFORMANCE", font=("Segoe UI", 10, "bold"),
                     text_color=ACCENT).pack(anchor="w", padx=18, pady=(14, 0))
        self.perf_lbl = ctk.CTkLabel(perf, text="", font=("Segoe UI", 16, "bold"),
                                     text_color=TEXT)
        self.perf_lbl.pack(anchor="w", padx=18)
        ctk.CTkLabel(perf, text="Sodium, Lithium and more, installed for you.",
                     font=("Segoe UI", 11), text_color=MUTED, wraplength=240, justify="left"
                     ).pack(anchor="w", padx=18)
        ctk.CTkButton(perf, text="Manage core mods", height=34, corner_radius=10,
                      fg_color=PANEL2, hover_color=ACCENT_DK, command=lambda: self.show("mods")
                      ).pack(fill="x", padx=18, pady=(10, 16))

        if DISCORD_URL:
            dc = self.box(right)
            dc.pack(fill="x", pady=(0, 12))
            ctk.CTkLabel(dc, text="COMMUNITY", font=("Segoe UI", 10, "bold"),
                         text_color=ACCENT).pack(anchor="w", padx=18, pady=(14, 0))
            ctk.CTkLabel(dc, text="Join our Discord", font=("Segoe UI", 16, "bold"),
                         text_color=TEXT).pack(anchor="w", padx=18)
            ctk.CTkButton(dc, text="Join", height=34, corner_radius=10, fg_color="#5865F2",
                          hover_color="#7983F5", command=lambda: webbrowser.open(DISCORD_URL)
                          ).pack(fill="x", padx=18, pady=(10, 16))

        qa = self.box(right)
        qa.pack(fill="x")
        for text, cmd in (("⬇   Browse mods & packs", lambda: self.show("browse")),
                          ("📁   Open game folder", lambda: open_path(ROOT))):
            ctk.CTkButton(qa, text=text, height=38, anchor="w", corner_radius=10,
                          fg_color="transparent", hover_color=PANEL2, text_color=TEXT,
                          font=("Segoe UI", 13), command=cmd).pack(fill="x", padx=10, pady=4)
        self.update_perf()
        return f

    def set_scene(self, skin):
        img = make_scene(HW, HH, skin)
        self.scene_lbl.configure(image=ctk.CTkImage(img, size=(HW, HH)))

    def update_perf(self):
        n = sum(1 for v in getattr(self, "mod_vars", {}).values() if v.get()) \
            or sum(1 for m in MODS.values() if m[2])
        self.perf_lbl.configure(text=f"{n} core mods active")

    def on_ram(self, v):
        self.ram_lbl.configure(text=f"{int(v)} GB")

    def fetch_skin(self, name):
        try:
            r = requests.get(f"https://minotar.net/armor/body/{name}/300.png",
                             headers=HEADERS, timeout=10)
            im = Image.open(io.BytesIO(r.content)).convert("RGBA")
            self.after(0, lambda: self.set_scene(im))
        except Exception:
            pass

    # ---------- core mods page
    def build_mods(self):
        f = self.new_page()
        self.heading(f, "Core Mods", "Built-in performance mods installed with every launch")
        sc = ctk.CTkScrollableFrame(f, fg_color=BG)
        sc.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        saved = self.cfg.get("mods", {})
        self.mod_vars = {}
        for slug, (name, desc, default) in MODS.items():
            row = self.box(sc)
            row.pack(fill="x", pady=4, padx=8)
            var = ctk.BooleanVar(value=saved.get(slug, default))
            self.mod_vars[slug] = var
            var.trace_add("write", lambda *a: self.update_perf())
            ctk.CTkSwitch(row, text="", variable=var, width=46, progress_color=ACCENT
                          ).pack(side="left", padx=16, pady=14)
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left")
            ctk.CTkLabel(col, text=name, text_color=TEXT,
                         font=("Segoe UI", 14, "bold")).pack(anchor="w")
            ctk.CTkLabel(col, text=desc, text_color=MUTED,
                         font=("Segoe UI", 11)).pack(anchor="w")
        return f

    # ---------- browse page
    def build_browse(self):
        f = self.new_page()
        self.heading(f, "Browse", "Search Modrinth. Installs into the version chosen on Home.")
        top = ctk.CTkFrame(f, fg_color="transparent")
        top.pack(fill="x", padx=28)
        self.kind = ctk.CTkSegmentedButton(
            top, values=["Mods", "Resource Packs", "Shader Packs"], fg_color=PANEL,
            selected_color=ACCENT_DK, selected_hover_color=ACCENT,
            unselected_color=PANEL, unselected_hover_color=PANEL2,
            command=lambda _: self.search())
        self.kind.set("Mods")
        self.kind.pack(side="left")
        ctk.CTkButton(top, text="Search", width=90, height=30, fg_color=ACCENT_DK,
                      hover_color=ACCENT, command=self.search).pack(side="right")
        self.q = ctk.CTkEntry(top, placeholder_text="Search...", width=260, height=30,
                              fg_color=PANEL, border_color=PANEL2)
        self.q.pack(side="right", padx=10)
        self.q.bind("<Return>", lambda e: self.search())
        self.results = ctk.CTkScrollableFrame(f, fg_color=BG)
        self.results.pack(fill="both", expand=True, padx=20, pady=12)
        return f

    def search(self):
        threading.Thread(target=self.do_search, daemon=True).start()

    def do_search(self):
        mc = self.version.get()
        if mc == "loading...":
            self.say("Versions are still loading...")
            return
        ptype = {"Mods": "mod", "Resource Packs": "resourcepack",
                 "Shader Packs": "shader"}[self.kind.get()]
        facets = [[f"project_type:{ptype}"], [f"versions:{mc}"]]
        if ptype == "mod":
            facets.append(["categories:fabric"])
        try:
            r = requests.get("https://api.modrinth.com/v2/search", headers=HEADERS,
                             timeout=20, params={"query": self.q.get(),
                                                 "facets": json.dumps(facets), "limit": 20})
            hits = r.json()["hits"]
        except Exception as e:
            self.say(f"Search failed: {e}")
            return
        self.after(0, lambda: self.render_hits(hits, ptype))

    def render_hits(self, hits, ptype):
        for w in self.results.winfo_children():
            w.destroy()
        icons = []
        for h in hits:
            row = self.box(self.results)
            row.pack(fill="x", pady=4, padx=8)
            ic = ctk.CTkLabel(row, text="", width=52, height=52, fg_color=PANEL2,
                              corner_radius=10)
            ic.pack(side="left", padx=12, pady=12)
            icons.append((ic, h.get("icon_url")))
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(col, text=f"{h['title']}  ", text_color=TEXT,
                         font=("Segoe UI", 14, "bold")).pack(anchor="w")
            ctk.CTkLabel(col, text=f"by {h.get('author', '?')}  •  ⬇ {short(h.get('downloads', 0))}",
                         text_color=ACCENT, font=("Segoe UI", 10)).pack(anchor="w")
            ctk.CTkLabel(col, text=h["description"][:85], text_color=MUTED,
                         font=("Segoe UI", 11)).pack(anchor="w")
            btn = ctk.CTkButton(row, text="Install", width=96, height=34, fg_color=ACCENT_DK,
                                hover_color=ACCENT)
            btn.configure(command=lambda b=btn, s=h["slug"]: self.install(s, ptype, b))
            btn.pack(side="right", padx=14)
        threading.Thread(target=self.load_icons, args=(icons,), daemon=True).start()

    def load_icons(self, icons):
        for lbl, url in icons:
            if not url:
                continue
            try:
                img = Image.open(io.BytesIO(requests.get(url, headers=HEADERS, timeout=10).content))
                img = img.convert("RGBA").resize((52, 52))
                ci = ctk.CTkImage(img, size=(52, 52))
                self.after(0, lambda l=lbl, c=ci: l.winfo_exists() and l.configure(image=c))
            except Exception:
                pass

    def install(self, slug, ptype, btn):
        btn.configure(state="disabled", text="...")

        def work():
            mc = self.version.get()
            folder = ROOT / "instances" / f"slate-{mc}" / FOLDERS[ptype]
            folder.mkdir(parents=True, exist_ok=True)
            try:
                ok = self.fetch_file(slug, mc, folder, loader=(ptype == "mod"))
            except Exception:
                ok = False
            self.after(0, lambda: btn.configure(
                text="Installed ✓" if ok else "Unavailable",
                state="normal" if not ok else "disabled"))
        threading.Thread(target=work, daemon=True).start()

    def fetch_file(self, project, mc, dest, loader=True, seen=None):
        seen = seen if seen is not None else set()
        if project in seen:
            return True
        seen.add(project)
        params = {"game_versions": json.dumps([mc])}
        if loader:
            params["loaders"] = '["fabric"]'
        versions = requests.get(f"https://api.modrinth.com/v2/project/{project}/version",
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
                if d.get("dependency_type") == "required" and pid and pid != FABRIC_API_ID:
                    self.fetch_file(pid, mc, dest, loader, seen)
        return True

    # ---------- settings page
    def build_settings(self):
        f = self.new_page()
        self.heading(f, "Settings")
        c = self.box(f)
        c.pack(fill="x", padx=28, pady=6)
        top = ctk.CTkFrame(c, fg_color="transparent")
        top.pack(fill="x", padx=20, pady=(16, 4))
        ctk.CTkLabel(top, text="Memory", text_color=TEXT, font=("Segoe UI", 14, "bold")
                     ).pack(side="left")
        self.ram_lbl = ctk.CTkLabel(top, text="", text_color=ACCENT, font=("Segoe UI", 13))
        self.ram_lbl.pack(side="right")
        self.ram = ctk.CTkSlider(c, from_=2, to=16, number_of_steps=14, progress_color=ACCENT,
                                 button_color=ACCENT, button_hover_color=TEXT,
                                 command=self.on_ram)
        self.ram.set(self.cfg.get("ram", 4))
        self.on_ram(self.ram.get())
        self.ram.pack(fill="x", padx=20, pady=(0, 14))
        self.opt_flags = ctk.BooleanVar(value=self.cfg.get("flags", True))
        ctk.CTkSwitch(c, text="  Optimized Java flags (smoother frametimes)",
                      variable=self.opt_flags, progress_color=ACCENT, text_color=TEXT
                      ).pack(anchor="w", padx=20, pady=(0, 16))
        c2 = self.box(f)
        c2.pack(fill="x", padx=28, pady=6)
        for text, p in (("Open game folder", ROOT), ("Open game log", GAME_LOG),
                        ("Open launcher log", APP_LOG)):
            ctk.CTkButton(c2, text=text, width=200, height=36, fg_color=PANEL2,
                          hover_color=ACCENT_DK,
                          command=lambda p=p: open_path(p) if Path(p).exists() or Path(p).suffix == "" else None
                          ).pack(anchor="w", padx=20, pady=6)
        ctk.CTkLabel(f, text=f"Files: {ROOT}", text_color=MUTED, font=("Segoe UI", 11)
                     ).pack(anchor="w", padx=30, pady=10)
        return f

    # ---------- versions
    def load_versions(self):
        try:
            vs = mll.fabric.get_stable_minecraft_versions()
        except Exception as e:
            self.say(f"Version list failed: {e}")
            return

        def apply():
            self.version.configure(values=vs)
            self.version.set(self.cfg.get("version", vs[0]) if vs else "")
        self.after(0, apply)

    # ---------- account
    def restore_session(self):
        if not SESSION.exists():
            return
        try:
            self.session = json.loads(SESSION.read_text())
            self.apply_session_ui(self.session)
        except Exception:
            self.session = None
            return

        def work():
            try:
                new = mll.microsoft_account.complete_refresh(
                    CLIENT_ID, None, REDIRECT_URI, self.session["refresh_token"])
                self.after(0, lambda: self.set_session(new))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def apply_session_ui(self, s):
        self.tag.configure(text=s["name"])
        self.acc_name.configure(text=s["name"])
        self.acc_sub.configure(text="Signed in with Microsoft")
        self.acc_btn.configure(text="Switch account")
        threading.Thread(target=self.fetch_skin, args=(s["name"],), daemon=True).start()

    def set_session(self, s):
        self.session = s
        SESSION.write_text(json.dumps(s))
        self.apply_session_ui(s)

    def sign_in_click(self):
        if self.busy:
            return

        def work():
            s = self.login_blocking()
            if s:
                self.after(0, lambda: self.set_session(s))
        threading.Thread(target=work, daemon=True).start()

    def popup(self, kind, text):
        fn = messagebox.showerror if kind == "error" else messagebox.showinfo
        self.after(0, lambda: fn("Slate Client", text))

    def login_blocking(self):
        """Opens the Microsoft page in the browser and waits for you to sign in.
        Returns the session dict, or None if it failed."""
        if CLIENT_ID.startswith("PASTE"):
            self.popup("info", "This build has no Microsoft app ID (CLIENT_ID) yet.")
            return None
        if not self.login_lock.acquire(blocking=False):
            return None
        try:
            url, state, verifier = mll.microsoft_account.get_secure_login_data(
                CLIENT_ID, REDIRECT_URI)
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
                        b"</h1><p style='color:#E6F4FF'>Signed in! You can close this tab "
                        b"and go back to the launcher.</p></body>")

                def log_message(h, *a):
                    pass
            try:
                srv = HTTPServer(("localhost", 3000), Handler)
            except OSError:
                self.popup("error", "Sign-in failed: port 3000 is busy. Close other "
                                    "programs using it and try again.")
                return None
            srv.timeout = 180
            webbrowser.open(url)
            self.say("Waiting for you to sign in with Microsoft in your browser...")
            srv.handle_request()
            srv.server_close()
            if "url" not in got:
                self.say("Sign-in timed out")
                return None
            self.say("Signing in...")
            try:
                code = mll.microsoft_account.parse_auth_code_url(got["url"], state)
                s = mll.microsoft_account.complete_login(
                    CLIENT_ID, None, REDIRECT_URI, code, verifier)
            except Exception as e:
                err = str(e)
                if ("Invalid app registration" in err or "403" in err
                        or "Permission to use the Minecraft API" in err
                        or "Azure App" in err):
                    msg = ("Microsoft accepted your login, but Mojang hasn't approved "
                           "this app ID yet.\n\nSubmit it at aka.ms/mce-reviewappid and "
                           "try again once it's approved.")
                elif "own" in err.lower() and "minecraft" in err.lower():
                    msg = "This Microsoft account doesn't own Minecraft Java Edition."
                else:
                    msg = f"Sign-in failed:\n{err}"
                self.say("Sign-in failed")
                self.popup("error", msg)
                return None
            self.after(0, self.bring_to_front)
            self.say("Signed in")
            return s
        finally:
            self.login_lock.release()

    def ensure_session(self):
        """Refresh the saved login, or open the Microsoft page if there isn't one."""
        if self.session:
            try:
                s = mll.microsoft_account.complete_refresh(
                    CLIENT_ID, None, REDIRECT_URI, self.session["refresh_token"])
                self.after(0, lambda: self.set_session(s))
                return s
            except Exception:
                pass
        s = self.login_blocking()
        if s:
            self.after(0, lambda: self.set_session(s))
        return s

    def bring_to_front(self):
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(300, lambda: self.attributes("-topmost", False))
        self.focus_force()

    # ---------- launch
    def say(self, text):
        self.after(0, lambda: self.status.configure(text=text))

    def set_busy(self, busy):
        self.busy = busy
        self.launch_btn.configure(state="disabled" if busy else "normal",
                                  text="WORKING..." if busy else "LAUNCH GAME")

    def play(self):
        if self.busy or self.version.get() == "loading...":
            return
        self.set_busy(True)
        self.cfg = {"ram": int(self.ram.get()), "version": self.version.get(),
                    "flags": self.opt_flags.get(),
                    "mods": {k: v.get() for k, v in self.mod_vars.items()}}
        CFG.write_text(json.dumps(self.cfg))
        self.bar.set(0)
        threading.Thread(target=self.launch_flow, daemon=True).start()

    def launch_flow(self):
        try:
            self.say("Checking your account...")
            s = self.ensure_session()      # opens the Microsoft page if not signed in
            if not s:
                self.say("Sign in to play")
                return
            self.run_game(s)
        except Exception as e:
            APP_LOG.write_text(traceback.format_exc())
            self.say(f"Error: {str(e)[:120]}")
            self.popup("error", str(e))
        finally:
            self.after(0, lambda: self.set_busy(False))

    def find_java(self, mc, cb):
        comp = None
        try:
            comp = json.loads((ROOT / "versions" / mc / f"{mc}.json").read_text()
                              )["javaVersion"]["component"]
        except Exception:
            pass
        if comp:
            p = mll.runtime.get_executable_path(comp, str(ROOT))
            if not p:
                self.say("Downloading Java...")
                mll.runtime.install_jvm_runtime(comp, str(ROOT), callback=cb)
                p = mll.runtime.get_executable_path(comp, str(ROOT))
            if p and Path(p).exists():
                return p
        for name in ("java.exe", "javaw.exe", "java"):
            found = sorted((ROOT / "runtime").rglob(name))
            if found:
                return str(found[0])
        p = shutil.which("java")
        if p:
            return p
        raise RuntimeError("Java could not be found or downloaded. "
                           "Check your internet connection and try again.")

    def run_game(self, s):
        mc = self.cfg["version"]
        game_dir = ROOT / "instances" / f"slate-{mc}"
        (game_dir / "mods").mkdir(parents=True, exist_ok=True)
        cb = {"setStatus": self.say,
              "setMax": lambda m: setattr(self, "_max", max(m, 1)),
              "setProgress": lambda p: self.after(
                  0, lambda: self.bar.set(min(p / self._max, 1)))}
        self.say(f"Installing Minecraft {mc}...")
        mll.install.install_minecraft_version(mc, str(ROOT), callback=cb)
        java = self.find_java(mc, cb)
        self.say("Installing Fabric...")
        mll.fabric.install_fabric(mc, str(ROOT), callback=cb, java=java)
        vid = f"fabric-loader-{mll.fabric.get_latest_loader_version()}-{mc}"
        self.sync_mods(mc, game_dir / "mods")

        jvm = [f"-Xmx{self.cfg['ram']}G", "-Xms1G"] + (JVM_FLAGS if self.cfg["flags"] else [])
        opts = {"executablePath": java, "jvmArguments": jvm,
                "gameDirectory": str(game_dir), "launcherName": APP_NAME,
                "launcherVersion": "1.2", "username": s["name"], "uuid": s["id"],
                "token": s["access_token"]}
        cmd = mll.command.get_minecraft_command(vid, str(ROOT), opts)

        self.say("Launching...")
        self.after(0, lambda: self.bar.set(1))
        log = open(GAME_LOG, "w", encoding="utf-8", errors="replace")
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        proc = subprocess.Popen(cmd, cwd=str(game_dir), stdout=log,
                                stderr=subprocess.STDOUT, creationflags=flags)
        for _ in range(15):                  # catch crashes at startup
            time.sleep(1)
            if proc.poll() is not None:
                break
        if proc.poll() not in (None, 0):
            tail = GAME_LOG.read_text(errors="replace")[-700:]
            raise RuntimeError(f"Minecraft closed right after starting.\n\n{tail}")
        self.say("Minecraft is running. Have fun!")

    def sync_mods(self, mc, mods_dir):
        wanted = [s for s, v in self.cfg["mods"].items() if v]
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
                versions = requests.get(
                    f"https://api.modrinth.com/v2/project/{slug}/version",
                    params={"loaders": '["fabric"]', "game_versions": json.dumps([mc])},
                    headers=HEADERS, timeout=20).json()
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
