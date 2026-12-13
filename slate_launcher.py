"""
Slate Client - Minecraft launcher with built-in performance mods.
Requires a Microsoft account that owns Minecraft Java Edition.
"""
import io
import json
import math
import os
import random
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
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

# ------------------------------------------------------------------ config
APP_NAME = "Slate Client"
CLIENT_ID = "db114934-5b66-4fdc-b20c-f363a2a26ce8"   # Azure app id (Microsoft login)
REDIRECT_URI = "http://localhost:3000/login"
DISCORD_URL = ""        # put your Discord invite link here to show a Join card
FABRIC_API_ID = "P7dR8mSH"

BG, SIDE, HERO_BG = "#070A10", "#05070B", "#080E18"
PANEL, PANEL2 = "#0D141F", "#16233A"
ACCENT, ACCENT_DK, ACCENT_HI = "#19B5FF", "#0B6FA6", "#5FD0FF"
TEXT, MUTED, DANGER = "#E6F4FF", "#6F8AA3", "#8A2433"

# slug -> (name, description, enabled by default, group)
MODS = {
    "fabric-api":     ("Fabric API",      "Required by most mods", True, "Performance"),
    "sodium":         ("Sodium",          "Big FPS boost: new rendering engine", True, "Performance"),
    "lithium":        ("Lithium",         "Faster game logic & chunk ticking", True, "Performance"),
    "ferrite-core":   ("FerriteCore",     "Lower memory usage", True, "Performance"),
    "entityculling":  ("Entity Culling",  "Skips rendering hidden entities", True, "Performance"),
    "immediatelyfast":("ImmediatelyFast", "Faster HUD / text / GUI rendering", True, "Performance"),
    "modernfix":      ("ModernFix",       "Faster startup, less RAM", True, "Performance"),
    "krypton":        ("Krypton",         "Optimized networking", True, "Performance"),
    "dynamic-fps":    ("Dynamic FPS",     "Lower FPS when window unfocused", True, "Performance"),
    "sodium-extra":   ("Sodium Extra",    "Extra video settings for Sodium", False, "Visuals"),
    "reeses-sodium-options": ("Reese's Sodium Options", "Nicer Sodium settings screen", False, "Visuals"),
    "iris":           ("Iris Shaders",    "Shader pack support", False, "Visuals"),
    "continuity":     ("Continuity",      "Connected textures for resource packs", False, "Visuals"),
    "lambdynamiclights": ("LambDynamicLights", "Held torches light up the world", False, "Visuals"),
    "modmenu":        ("Mod Menu",        "See and configure your mods in-game", False, "Quality of life"),
    "appleskin":      ("AppleSkin",       "Shows food & saturation values", False, "Quality of life"),
    "xaeros-minimap": ("Xaero's Minimap", "Minimap with waypoints", False, "Quality of life"),
    "xaeros-world-map": ("Xaero's World Map", "Full-screen world map", False, "Quality of life"),
    "jade":           ("Jade",            "Shows what block / mob you're looking at", False, "Quality of life"),
    "mouse-tweaks":   ("Mouse Tweaks",    "Faster inventory moving", False, "Quality of life"),
    "zoomify":        ("Zoomify",         "Smooth, configurable zoom", False, "Quality of life"),
    "no-chat-reports":("No Chat Reports", "Disables chat signing", False, "Quality of life"),
}

SORTS = {"Relevance": "relevance", "Most downloaded": "downloads", "Newest": "newest",
         "Recently updated": "updated", "Most followed": "follows"}
KINDS = {"Mods": "mod", "Resource Packs": "resourcepack", "Shaders": "shader"}
CATS = {
    "mod": ["optimization", "utility", "adventure", "decoration", "equipment", "food",
            "game-mechanics", "library", "magic", "management", "mobs", "social",
            "storage", "technology", "transportation", "worldgen", "cursed", "economy"],
    "resourcepack": ["16x", "32x", "64x", "128x", "256x", "vanilla-like", "realistic",
                     "simplistic", "themed", "tweaks", "utility", "combat", "decoration",
                     "cursed", "modded"],
    "shader": ["vanilla-like", "realistic", "semi-realistic", "fantasy", "cartoon",
               "cursed", "potato", "low", "medium", "high"],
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

HEADERS = {"User-Agent": "SlateClient/1.3 (slate-client launcher)"}
ROOT = Path(mll.utils.get_minecraft_directory()).parent / "slate-client"
ROOT.mkdir(parents=True, exist_ok=True)
CFG, SESSION, ACCTS = ROOT / "config.json", ROOT / "session.json", ROOT / "accounts.json"
GAME_LOG, APP_LOG = ROOT / "game.log", ROOT / "launcher.log"
FOLDERS = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks"}
HW, HH = 660, 600       # hero size
API = "https://api.modrinth.com/v2"


def res(rel):
    return str(Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / rel)


def load_cfg():
    try:
        return json.loads(CFG.read_text())
    except Exception:
        return {}


def load_accts():
    d = {"active": None, "accounts": {}}
    try:
        d.update(json.loads(ACCTS.read_text()))
    except Exception:
        pass
    if not d["accounts"] and SESSION.exists():      # migrate the old single login
        try:
            s = json.loads(SESSION.read_text())
            d["accounts"][s["id"]] = s
            d["active"] = s["id"]
        except Exception:
            pass
    return d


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


def safe(widget, **kw):
    try:
        widget.configure(**kw)
    except Exception:
        pass


def load_font(size):
    for name in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            pass
    return ImageFont.load_default()


# ------------------------------------------------------------------ hero scene
def make_base(w, h, skin=None):
    """Static layer: dark stage, glow, slate slabs, perspective floor, wordmark, skin."""
    cx, feet = w / 2, int(h * 0.66)
    g = Image.linear_gradient("L").resize((w, h))
    img = ImageOps.colorize(g, black=(6, 11, 20), white=(8, 16, 30)).convert("RGBA")

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((cx - 175, h * 0.46 - 215, cx + 175, h * 0.46 + 215),
                                 fill=(20, 125, 195, 155))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(90)))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for i in range(3):                                   # slate slabs on both sides
        y = 70 + i * 115
        d.polygon([(-40, y + 70), (150, y), (260, y), (70, y + 70)],
                  fill=(25, 181, 255, 16), outline=(25, 181, 255, 90))
        y2 = y + 40
        d.polygon([(w + 40, y2 + 70), (w - 150, y2), (w - 260, y2), (w - 70, y2 + 70)],
                  fill=(25, 181, 255, 16), outline=(25, 181, 255, 90))
    for i in range(-14, 15):                             # perspective floor grid
        d.line((cx + i * 14, feet + 6, cx + i * 95, h), fill=(25, 181, 255, 34), width=1)
    for j in range(1, 9):
        y = feet + 6 + (j ** 1.9) * 3.6
        if y < h:
            d.line((0, y, w, y), fill=(25, 181, 255, 26), width=1)
    img.alpha_composite(ov)

    floor = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(floor).ellipse((cx - 150, feet - 4, cx + 150, feet + 26), fill=(25, 181, 255, 80))
    img.alpha_composite(floor.filter(ImageFilter.GaussianBlur(14)))

    t = ImageDraw.Draw(img)                              # wordmark top-left
    t.text((26, 22), "SLATE", font=load_font(24), fill=(236, 248, 255, 255))
    t.text((28, 52), "CLIENT", font=load_font(11), fill=(25, 181, 255, 255))

    if skin is not None:
        sh = 330
        sw = max(1, int(skin.width * sh / skin.height))
        img.alpha_composite(skin.resize((sw, sh), Image.NEAREST), (int(cx - sw / 2), feet - sh))
    return img


def make_frames(base, n=14):
    """Looping frames: twinkling, drifting particles and a pulsing floor ring."""
    w, h = base.size
    cx, feet = w / 2, int(h * 0.66)
    rnd = random.Random(5)
    sparks = [(rnd.randint(10, w - 10), rnd.randint(10, h - 10), rnd.choice((1, 1, 2, 2, 3)),
               rnd.random() * 6.283) for _ in range(46)]
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=18, fill=255)
    frames = []
    for i in range(n):
        ph = 2 * math.pi * i / n
        fr = base.copy()
        d = ImageDraw.Draw(fr, "RGBA")
        ring = int(55 + 55 * (1 + math.sin(ph)) / 2)
        d.ellipse((cx - 135, feet - 2, cx + 135, feet + 24), outline=(25, 181, 255, ring), width=2)
        for x, y, r, p in sparks:
            a = max(15, int(75 + 85 * math.sin(ph + p)))
            xx, yy = x + 5 * math.sin(ph + p * 1.7), y + 5 * math.cos(ph + p)
            d.ellipse((xx - r, yy - r, xx + r, yy + r), fill=(130, 220, 255, a))
        fr.putalpha(mask)
        frames.append(fr)
    return frames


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
        self.accts = load_accts()
        self.busy = False
        self.login_lock = threading.Lock()
        self.frames, self.fi, self.page = [], 0, "home"
        self._browsed, self._max = False, 1
        self.page_no, self.total = 0, 0

        self.build_sidebar()
        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.pack(side="right", fill="both", expand=True)
        self.pages = {"home": self.build_home(), "mods": self.build_mods(),
                      "browse": self.build_browse(), "settings": self.build_settings()}
        self.show("home")
        self.refresh_acct_ui(first=True)
        threading.Thread(target=self.load_versions, daemon=True).start()
        self.tick()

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
        self.page = key
        for k, p in self.pages.items():
            p.pack_forget()
            self.nav[k].configure(fg_color=PANEL2 if k == key else "transparent",
                                  text_color=ACCENT if k == key else MUTED)
        self.pages[key].pack(fill="both", expand=True)
        if key == "browse" and not self._browsed:
            self._browsed = True
            self.search(True)

    def new_page(self):
        return ctk.CTkFrame(self.main, fg_color=BG)

    def heading(self, parent, title, sub=None):
        ctk.CTkLabel(parent, text=title, font=("Segoe UI", 26, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=28, pady=(24, 0 if sub else 10))
        if sub:
            ctk.CTkLabel(parent, text=sub, font=("Segoe UI", 12), text_color=MUTED
                         ).pack(anchor="w", padx=28, pady=(0, 10))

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

        self.acct_menu = ctk.CTkOptionMenu(
            hero, values=["＋ Sign in"], width=236, height=38, corner_radius=10,
            fg_color="#0A1424", button_color=ACCENT_DK, button_hover_color=ACCENT,
            dropdown_fg_color=PANEL, dropdown_hover_color=PANEL2, text_color=TEXT,
            font=("Segoe UI", 14, "bold"), dynamic_resizing=False, command=self.on_acct_pick)
        self.acct_menu.place(relx=0.5, y=30, anchor="n")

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
        row = ctk.CTkFrame(acc, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(10, 16))
        row.grid_columnconfigure(0, weight=1)
        ctk.CTkButton(row, text="＋ Add account", height=34, corner_radius=10,
                      fg_color=ACCENT_DK, hover_color=ACCENT, font=("Segoe UI", 12, "bold"),
                      command=self.add_account_click).grid(row=0, column=0, sticky="ew")
        ctk.CTkButton(row, text="Remove", width=76, height=34, corner_radius=10,
                      fg_color=PANEL2, hover_color=DANGER, font=("Segoe UI", 12),
                      command=self.remove_account).grid(row=0, column=1, padx=(8, 0))

        dis = self.box(right)
        dis.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(dis, text="DISCOVER", font=("Segoe UI", 10, "bold"), text_color=ACCENT
                     ).pack(anchor="w", padx=18, pady=(14, 6))
        self.pop_kind = ctk.CTkSegmentedButton(
            dis, values=["Mods", "Packs", "Shaders"], fg_color=PANEL2, selected_color=ACCENT_DK,
            selected_hover_color=ACCENT, unselected_color=PANEL2, unselected_hover_color=PANEL,
            command=lambda _: self.load_popular())
        self.pop_kind.set("Mods")
        self.pop_kind.pack(fill="x", padx=14)
        self.pop_box = ctk.CTkFrame(dis, fg_color="transparent")
        self.pop_box.pack(fill="x", padx=10, pady=(6, 0))
        ctk.CTkButton(dis, text="See everything  →", height=30, fg_color="transparent",
                      hover_color=PANEL2, text_color=ACCENT, font=("Segoe UI", 12),
                      command=lambda: self.show("browse")).pack(fill="x", padx=14, pady=(2, 10))

        if DISCORD_URL:
            dc = self.box(right)
            dc.pack(fill="x", pady=(0, 12))
            ctk.CTkLabel(dc, text="Join our Discord", font=("Segoe UI", 15, "bold"),
                         text_color=TEXT).pack(anchor="w", padx=18, pady=(14, 0))
            ctk.CTkButton(dc, text="Join", height=32, corner_radius=10, fg_color="#5865F2",
                          hover_color="#7983F5", command=lambda: webbrowser.open(DISCORD_URL)
                          ).pack(fill="x", padx=18, pady=(8, 14))

        qa = ctk.CTkFrame(right, fg_color="transparent")
        qa.pack(fill="x")
        qa.grid_columnconfigure((0, 1), weight=1)
        ctk.CTkButton(qa, text="▦  Core mods", height=36, corner_radius=10, fg_color=PANEL,
                      hover_color=PANEL2, border_width=1, border_color=PANEL2,
                      command=lambda: self.show("mods")).grid(row=0, column=0, sticky="ew", padx=(0, 6))
        ctk.CTkButton(qa, text="📁  Folder", height=36, corner_radius=10, fg_color=PANEL,
                      hover_color=PANEL2, border_width=1, border_color=PANEL2,
                      command=lambda: open_path(ROOT)).grid(row=0, column=1, sticky="ew", padx=(6, 0))
        return f

    # ---------- animated scene
    def build_scene(self, skin):
        frames = make_frames(make_base(HW, HH, skin))
        self.after(0, lambda: self.install_frames(frames))

    def install_frames(self, frames):
        self.frames = [ctk.CTkImage(fr, size=(HW, HH)) for fr in frames]
        self.fi = 0
        self.scene_lbl.configure(image=self.frames[0])

    def tick(self):
        try:
            if self.frames and self.page == "home" and self.anim_var.get():
                self.fi = (self.fi + 1) % len(self.frames)
                self.scene_lbl.configure(image=self.frames[self.fi])
        except Exception:
            pass
        self.after(120, self.tick)

    def fetch_skin(self, name):
        skin = None
        try:
            r = requests.get(f"https://minotar.net/armor/body/{name}/300.png",
                             headers=HEADERS, timeout=10)
            skin = Image.open(io.BytesIO(r.content)).convert("RGBA")
        except Exception:
            pass
        self.build_scene(skin)

    # ---------- accounts
    def active(self):
        return self.accts["accounts"].get(self.accts.get("active"))

    def save_accts(self):
        ACCTS.write_text(json.dumps(self.accts))

    def store(self, s, make_active=True):
        self.accts["accounts"][s["id"]] = s
        if make_active:
            self.accts["active"] = s["id"]
        self.save_accts()

    def refresh_acct_ui(self, first=False):
        accts = list(self.accts["accounts"].values())
        a = self.active()
        names = [x["name"] for x in accts]
        self.acct_menu.configure(values=names + ["＋ Add account"])
        self.acct_menu.set(a["name"] if a else "Not signed in")
        self.acc_name.configure(text=a["name"] if a else "Not signed in")
        n = len(accts)
        self.acc_sub.configure(text=(f"{n} account{'s' if n != 1 else ''} saved  •  switch from the menu"
                                     if a else "Sign in to play Minecraft"))
        threading.Thread(target=self.fetch_skin, args=(a["name"] if a else "Steve",),
                         daemon=True).start()

    def on_acct_pick(self, choice):
        if choice.startswith("＋"):
            a = self.active()
            self.acct_menu.set(a["name"] if a else "Not signed in")
            self.add_account_click()
            return
        for aid, a in self.accts["accounts"].items():
            if a["name"] == choice and aid != self.accts.get("active"):
                self.accts["active"] = aid
                self.save_accts()
                self.refresh_acct_ui()
                self.say(f"Switched to {choice}")
                return

    def add_account_click(self):
        if self.busy or self.login_lock.locked():
            return

        def work():
            s = self.login_blocking()
            if s:
                self.after(0, lambda: (self.store(s), self.refresh_acct_ui()))
        threading.Thread(target=work, daemon=True).start()

    def remove_account(self):
        a = self.active()
        if not a or self.busy:
            return
        if not messagebox.askyesno(
                "Remove account",
                f"Remove {a['name']} from Slate?\nThis only signs it out of the launcher."):
            return
        self.accts["accounts"].pop(a["id"], None)
        self.accts["active"] = next(iter(self.accts["accounts"]), None)
        self.save_accts()
        self.refresh_acct_ui()

    def popup(self, kind, text):
        fn = messagebox.showerror if kind == "error" else messagebox.showinfo
        self.after(0, lambda: fn("Slate Client", text))

    def login_blocking(self):
        """Opens the Microsoft page (asking WHICH account) and waits for the sign-in.
        Returns the session dict, or None if it failed."""
        if CLIENT_ID.startswith("PASTE"):
            self.popup("info", "This build has no Microsoft app ID (CLIENT_ID) yet.")
            return None
        if not self.login_lock.acquire(blocking=False):
            return None
        try:
            url, state, verifier = mll.microsoft_account.get_secure_login_data(
                CLIENT_ID, REDIRECT_URI)
            url += "&prompt=select_account"          # always let you pick the account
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
                    msg = ("This Microsoft account doesn't own Minecraft Java Edition.\n\n"
                           "Choose \"Add account\" and pick the account that has the game.")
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
        """Refresh the active account's saved login (no browser needed), or sign in."""
        a = self.active()
        if a:
            try:
                s = mll.microsoft_account.complete_refresh(
                    CLIENT_ID, None, REDIRECT_URI, a["refresh_token"])
                self.after(0, lambda: self.store(s))
                return s
            except Exception:
                pass
        s = self.login_blocking()
        if s:
            self.after(0, lambda: (self.store(s), self.refresh_acct_ui()))
        return s

    def bring_to_front(self):
        self.deiconify()
        self.lift()
        self.attributes("-topmost", True)
        self.after(300, lambda: self.attributes("-topmost", False))
        self.focus_force()

    def say(self, text):
        self.after(0, lambda: self.status.configure(text=text))

    def on_ram(self, v):
        self.ram_lbl.configure(text=f"{int(v)} GB")

    # ---------- discover card (home)
    def load_popular(self):
        ptype = {"Mods": "mod", "Packs": "resourcepack", "Shaders": "shader"}[self.pop_kind.get()]

        def work():
            try:
                hits, _ = self.modrinth(ptype, "", "downloads", None, 0, 3, ptype == "mod")
            except Exception:
                hits = []
            self.after(0, lambda: self.render_popular(hits, ptype))
        threading.Thread(target=work, daemon=True).start()

    def render_popular(self, hits, ptype):
        for w in self.pop_box.winfo_children():
            w.destroy()
        icons = []
        if not hits:
            ctk.CTkLabel(self.pop_box, text="Nothing found for this version yet",
                         text_color=MUTED, font=("Segoe UI", 11)).pack(pady=14)
        for h in hits:
            row = ctk.CTkFrame(self.pop_box, fg_color="transparent")
            row.pack(fill="x", pady=3)
            ic = ctk.CTkLabel(row, text="", width=36, height=36, fg_color=PANEL2, corner_radius=8)
            ic.pack(side="left", padx=(4, 8))
            icons.append((ic, h.get("icon_url"), 36))
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(col, text=h["title"][:22], text_color=TEXT,
                         font=("Segoe UI", 12, "bold")).pack(anchor="w")
            ctk.CTkLabel(col, text=f"⬇ {short(h.get('downloads', 0))}", text_color=MUTED,
                         font=("Segoe UI", 10)).pack(anchor="w")
            btn = ctk.CTkButton(row, text="Install", width=64, height=28, fg_color=ACCENT_DK,
                                hover_color=ACCENT, font=("Segoe UI", 11))
            btn.configure(command=lambda b=btn, s=h["slug"]: self.install(s, ptype, b))
            btn.pack(side="right", padx=4)
        threading.Thread(target=self.load_icons, args=(icons,), daemon=True).start()

    # ---------- core mods page
    def build_mods(self):
        f = self.new_page()
        self.heading(f, "Core Mods", "Installed automatically with every launch when switched on")
        sc = ctk.CTkScrollableFrame(f, fg_color=BG)
        sc.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        saved = self.cfg.get("mods", {})
        self.mod_vars = {}
        group = None
        for slug, (name, desc, default, grp) in MODS.items():
            if grp != group:
                group = grp
                ctk.CTkLabel(sc, text=grp.upper(), font=("Segoe UI", 11, "bold"),
                             text_color=ACCENT).pack(anchor="w", padx=14, pady=(12, 2))
            row = self.box(sc)
            row.pack(fill="x", pady=3, padx=8)
            var = ctk.BooleanVar(value=saved.get(slug, default))
            self.mod_vars[slug] = var
            ctk.CTkSwitch(row, text="", variable=var, width=46, progress_color=ACCENT
                          ).pack(side="left", padx=16, pady=12)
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
        self.heading(f, "Browse", "All of Modrinth: mods, resource packs and shaders, one click to install")
        top = ctk.CTkFrame(f, fg_color="transparent")
        top.pack(fill="x", padx=28)
        self.kind = ctk.CTkSegmentedButton(
            top, values=["Mods", "Resource Packs", "Shaders", "Installed"], fg_color=PANEL,
            selected_color=ACCENT_DK, selected_hover_color=ACCENT, unselected_color=PANEL,
            unselected_hover_color=PANEL2, command=self.on_kind)
        self.kind.set("Mods")
        self.kind.pack(side="left")
        ctk.CTkButton(top, text="Search", width=90, height=30, fg_color=ACCENT_DK,
                      hover_color=ACCENT, command=lambda: self.search(True)).pack(side="right")
        self.q = ctk.CTkEntry(top, placeholder_text="Search...", width=250, height=30,
                              fg_color=PANEL, border_color=PANEL2)
        self.q.pack(side="right", padx=10)
        self.q.bind("<Return>", lambda e: self.search(True))

        r2 = ctk.CTkFrame(f, fg_color="transparent")
        r2.pack(fill="x", padx=28, pady=(8, 0))
        self.sort_menu = ctk.CTkOptionMenu(r2, values=list(SORTS), width=150, height=28,
                                           fg_color=PANEL2, button_color=ACCENT_DK,
                                           dropdown_fg_color=PANEL,
                                           command=lambda _: self.search(True))
        self.sort_menu.set("Most downloaded")
        self.sort_menu.pack(side="left")
        self.cat_map = {}
        self.cat_menu = ctk.CTkOptionMenu(r2, values=["All categories"], width=170, height=28,
                                          fg_color=PANEL2, button_color=ACCENT_DK,
                                          dropdown_fg_color=PANEL,
                                          command=lambda _: self.search(True))
        self.cat_menu.pack(side="left", padx=8)
        self.match_var = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(r2, text="Match my game version", variable=self.match_var,
                      progress_color=ACCENT, text_color=MUTED, font=("Segoe UI", 11),
                      command=lambda: self.search(True)).pack(side="left", padx=10)
        self.results = ctk.CTkScrollableFrame(f, fg_color=BG)
        self.results.pack(fill="both", expand=True, padx=20, pady=8)
        pg = ctk.CTkFrame(f, fg_color="transparent")
        pg.pack(fill="x", padx=28, pady=(0, 12))
        self.prev_btn = ctk.CTkButton(pg, text="◀", width=40, height=28, fg_color=PANEL2,
                                      hover_color=ACCENT_DK, command=lambda: self.page_move(-1))
        self.prev_btn.pack(side="left")
        self.page_lbl = ctk.CTkLabel(pg, text="", text_color=MUTED, font=("Segoe UI", 11))
        self.page_lbl.pack(side="left", padx=12)
        self.next_btn = ctk.CTkButton(pg, text="▶", width=40, height=28, fg_color=PANEL2,
                                      hover_color=ACCENT_DK, command=lambda: self.page_move(1))
        self.next_btn.pack(side="left")
        self.on_kind("Mods", search=False)
        return f

    def on_kind(self, value, search=True):
        ptype = KINDS.get(value)
        if ptype:
            self.cat_map = {"All categories": None}
            for c in CATS[ptype]:
                self.cat_map[c.replace("-", " ").title()] = c
            self.cat_menu.configure(values=list(self.cat_map))
            self.cat_menu.set("All categories")
            self.match_var.set(ptype == "mod")   # packs & shaders usually work across versions
        if search:
            self.search(True)

    def page_move(self, d):
        self.page_no = max(0, self.page_no + d)
        self.search(False)

    def search(self, reset=True):
        if reset:
            self.page_no = 0
        threading.Thread(target=self.do_search, daemon=True).start()

    def modrinth(self, ptype, query, sort, cat, offset, limit, match):
        facets = [[f"project_type:{ptype}"]]
        if ptype == "mod":
            facets.append(["categories:fabric"])
        v = self.version.get()
        if match and v != "loading...":
            facets.append([f"versions:{v}"])
        if cat:
            facets.append([f"categories:{cat}"])
        r = requests.get(f"{API}/search", headers=HEADERS, timeout=20,
                         params={"query": query, "facets": json.dumps(facets), "index": sort,
                                 "offset": offset, "limit": limit}).json()
        return r.get("hits", []), r.get("total_hits", 0)

    def do_search(self):
        value = self.kind.get()
        if value == "Installed":
            self.after(0, self.render_installed)
            return
        ptype = KINDS[value]
        try:
            hits, total = self.modrinth(
                ptype, self.q.get(), SORTS[self.sort_menu.get()],
                self.cat_map.get(self.cat_menu.get()), self.page_no * 20, 20,
                self.match_var.get())
        except Exception as e:
            self.after(0, lambda: self.show_msg(f"Search failed: {e}"))
            return
        self.total = total
        self.after(0, lambda: self.render_hits(hits, ptype))

    def show_msg(self, text):
        for w in self.results.winfo_children():
            w.destroy()
        ctk.CTkLabel(self.results, text=text, text_color=MUTED,
                     font=("Segoe UI", 13)).pack(pady=40)
        self.page_lbl.configure(text="")
        safe(self.prev_btn, state="disabled")
        safe(self.next_btn, state="disabled")

    def render_hits(self, hits, ptype):
        for w in self.results.winfo_children():
            w.destroy()
        pages = max(1, math.ceil(self.total / 20))
        self.page_lbl.configure(text=f"Page {self.page_no + 1} of {pages}   •   {self.total:,} results")
        self.prev_btn.configure(state="normal" if self.page_no > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.page_no + 1 < pages else "disabled")
        if not hits:
            ctk.CTkLabel(self.results, text="No results. Try turning off \"Match my game version\" "
                                            "or another category.", text_color=MUTED,
                         font=("Segoe UI", 13)).pack(pady=40)
            return
        if ptype == "shader":
            ctk.CTkLabel(self.results, text="Shaders need the Iris mod. Slate turns it on for you "
                                            "when you install one.", text_color=ACCENT,
                         font=("Segoe UI", 11)).pack(anchor="w", padx=12, pady=(0, 4))
        icons = []
        for h in hits:
            row = self.box(self.results)
            row.pack(fill="x", pady=4, padx=8)
            ic = ctk.CTkLabel(row, text="", width=52, height=52, fg_color=PANEL2, corner_radius=10)
            ic.pack(side="left", padx=12, pady=12)
            icons.append((ic, h.get("icon_url"), 52))
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(col, text=h["title"], text_color=TEXT,
                         font=("Segoe UI", 14, "bold")).pack(anchor="w")
            cats = ", ".join(h.get("display_categories", [])[:2]).replace("-", " ")
            ctk.CTkLabel(col, text=f"by {h.get('author', '?')}  •  ⬇ {short(h.get('downloads', 0))}"
                                   + (f"  •  {cats}" if cats else ""),
                         text_color=ACCENT, font=("Segoe UI", 10)).pack(anchor="w")
            ctk.CTkLabel(col, text=h["description"][:90], text_color=MUTED,
                         font=("Segoe UI", 11)).pack(anchor="w")
            btn = ctk.CTkButton(row, text="Install", width=96, height=34, fg_color=ACCENT_DK,
                                hover_color=ACCENT)
            btn.configure(command=lambda b=btn, s=h["slug"]: self.install(s, ptype, b))
            btn.pack(side="right", padx=14)
        threading.Thread(target=self.load_icons, args=(icons,), daemon=True).start()

    def load_icons(self, icons):
        for lbl, url, size in icons:
            if not url:
                continue
            try:
                img = Image.open(io.BytesIO(requests.get(url, headers=HEADERS, timeout=10).content))
                ci = ctk.CTkImage(img.convert("RGBA").resize((size, size)), size=(size, size))
                self.after(0, lambda l=lbl, c=ci: safe(l, image=c))
            except Exception:
                pass

    def render_installed(self):
        for w in self.results.winfo_children():
            w.destroy()
        self.page_lbl.configure(text="")
        safe(self.prev_btn, state="disabled")
        safe(self.next_btn, state="disabled")
        mc = self.version.get()
        base = ROOT / "instances" / f"slate-{mc}"
        found = False
        for label, folder in (("MODS", "mods"), ("RESOURCE PACKS", "resourcepacks"),
                              ("SHADERS", "shaderpacks")):
            d = base / folder
            files = sorted(p for p in d.glob("*") if not p.name.startswith(".")) if d.exists() else []
            if not files:
                continue
            found = True
            ctk.CTkLabel(self.results, text=label, font=("Segoe UI", 11, "bold"),
                         text_color=ACCENT).pack(anchor="w", padx=14, pady=(10, 2))
            for p in files:
                row = self.box(self.results)
                row.pack(fill="x", pady=3, padx=8)
                managed = p.name.startswith("slate-")
                size = p.stat().st_size / 1e6 if p.is_file() else 0
                name = p.name.split("--", 1)[-1] if managed else p.name
                ctk.CTkLabel(row, text=name[:60], text_color=TEXT,
                             font=("Segoe UI", 12, "bold")).pack(side="left", padx=14, pady=12)
                ctk.CTkLabel(row, text=f"{size:.1f} MB" if size else "", text_color=MUTED,
                             font=("Segoe UI", 10)).pack(side="left")
                if managed:
                    ctk.CTkLabel(row, text="core mod  •  manage in Core Mods", text_color=MUTED,
                                 font=("Segoe UI", 10)).pack(side="right", padx=14)
                else:
                    ctk.CTkButton(row, text="Delete", width=70, height=28, fg_color=PANEL2,
                                  hover_color=DANGER,
                                  command=lambda p=p, r=row: self.delete_file(p, r)
                                  ).pack(side="right", padx=14)
        if not found:
            ctk.CTkLabel(self.results, text=f"Nothing installed yet for {mc}.", text_color=MUTED,
                         font=("Segoe UI", 13)).pack(pady=40)

    def delete_file(self, p, row):
        try:
            shutil.rmtree(p) if p.is_dir() else p.unlink()
            row.destroy()
        except Exception as e:
            self.say(f"Could not delete: {e}")

    def install(self, slug, ptype, btn):
        safe(btn, state="disabled", text="...")

        def work():
            mc = self.version.get()
            folder = ROOT / "instances" / f"slate-{mc}" / FOLDERS[ptype]
            folder.mkdir(parents=True, exist_ok=True)
            try:
                ok = self.fetch_file(slug, mc, folder, loader=(ptype == "mod"),
                                     strict=(ptype == "mod"))
            except Exception:
                ok = False
            if ok and ptype == "shader":
                self.after(0, self.need_iris)
            self.after(0, lambda: safe(btn, text="Installed ✓" if ok else "Unavailable",
                                       state="disabled" if ok else "normal"))
        threading.Thread(target=work, daemon=True).start()

    def need_iris(self):
        for slug in ("iris", "sodium"):
            if slug in self.mod_vars:
                self.mod_vars[slug].set(True)
        self.say("Shader installed. Iris is switched on in Core Mods.")

    def fetch_file(self, project, mc, dest, loader=True, strict=True, seen=None):
        """Download the newest compatible file (+ required dependencies for mods)."""
        seen = seen if seen is not None else set()
        if project in seen:
            return True
        seen.add(project)

        def get(params):
            r = requests.get(f"{API}/project/{project}/version", params=params,
                             headers=HEADERS, timeout=20).json()
            return r if isinstance(r, list) else []
        params = {"game_versions": json.dumps([mc])}
        if loader:
            params["loaders"] = '["fabric"]'
        versions = get(params)
        if not versions and not strict:
            versions = get({})                # packs / shaders mostly work on any version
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
                    self.fetch_file(pid, mc, dest, loader, strict, seen)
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
                      ).pack(anchor="w", padx=20, pady=(0, 10))
        self.anim_var = ctk.BooleanVar(value=self.cfg.get("anim", True))
        ctk.CTkSwitch(c, text="  Animated home screen (turn off on slow PCs)",
                      variable=self.anim_var, progress_color=ACCENT, text_color=TEXT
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
            self.load_popular()
        self.after(0, apply)

    # ---------- launch
    def set_busy(self, busy):
        self.busy = busy
        self.launch_btn.configure(state="disabled" if busy else "normal",
                                  text="WORKING..." if busy else "LAUNCH GAME")

    def play(self):
        if self.busy or self.version.get() == "loading...":
            return
        self.set_busy(True)
        self.cfg = {"ram": int(self.ram.get()), "version": self.version.get(),
                    "flags": self.opt_flags.get(), "anim": self.anim_var.get(),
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
                "launcherVersion": "1.3", "username": s["name"], "uuid": s["id"],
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
                    f"{API}/project/{slug}/version",
                    params={"loaders": '["fabric"]', "game_versions": json.dumps([mc])},
                    headers=HEADERS, timeout=20).json()
                if not isinstance(versions, list) or not versions:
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
