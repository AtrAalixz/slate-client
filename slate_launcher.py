"""
Slate Client - Minecraft launcher with built-in performance mods.
Requires a Microsoft account that owns Minecraft Java Edition.
"""
import io
import json
import math
import os
import random
import shlex
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
import traceback
import uuid
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import minecraft_launcher_lib as mll
import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageTk

# ------------------------------------------------------------------ config
APP_NAME = "Slate Client"
APP_VERSION = "1.6"
CLIENT_ID = "db114934-5b66-4fdc-b20c-f363a2a26ce8"   # Azure app id (Microsoft login)
REDIRECT_URI = "http://localhost:3000/login"
DISCORD_URL = ""        # put your Discord invite link here to show a Join button
FABRIC_API_ID = "P7dR8mSH"

BG, SIDE = "#0B0E13", "#080A0E"
PANEL, PANEL2, LINE = "#11151C", "#1A212B", "#252E3B"
THEMES = {"Slate blue": ("#2BA6F5", "#5EBBF8", "#1B5C8A", "#6C63FF"),
          "Violet": ("#8B7BFF", "#A99CFF", "#4B3FA8", "#E05CFF"),
          "Emerald": ("#2FCB86", "#62DDA6", "#1B7F55", "#2BA6F5"),
          "Amber": ("#F5A524", "#F8BD5A", "#935F0F", "#F2557A"),
          "Rose": ("#F2557A", "#F77F9C", "#8E2C45", "#8B7BFF")}


def _theme_name():
    try:
        p = Path(mll.utils.get_minecraft_directory()).parent / "slate-client" / "config.json"
        return json.loads(p.read_text()).get("theme", "Slate blue")
    except Exception:
        return "Slate blue"


THEME = _theme_name()
ACCENT, ACCENT_HI, ACCENT_DK, ACCENT2 = THEMES.get(THEME, THEMES["Slate blue"])
TEXT, MUTED, DANGER = "#E8EDF3", "#7D8998", "#7A2430"
TOP_BG, BOT_BG = "#0E131B", "#0A0E15"       # hero colours behind floating widgets
HFONT = "Segoe UI Semibold"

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
PRESETS = [("Steve", "MHF_Steve"), ("Alex", "MHF_Alex"), ("Notch", "Notch"),
           ("jeb_", "jeb_"), ("Dinnerbone", "Dinnerbone"), ("Grumm", "Grumm")]

JVM_FLAGS = [
    "-XX:+UseG1GC", "-XX:+ParallelRefProcEnabled", "-XX:MaxGCPauseMillis=200",
    "-XX:+UnlockExperimentalVMOptions", "-XX:+DisableExplicitGC",
    "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40",
    "-XX:G1HeapRegionSize=8M", "-XX:G1ReservePercent=20",
    "-XX:G1HeapWastePercent=5", "-XX:G1MixedGCCountTarget=4",
    "-XX:InitiatingHeapOccupancyPercent=15", "-XX:SurvivorRatio=32",
    "-XX:+PerfDisableSharedMem", "-XX:MaxTenuringThreshold=1",
]

HEADERS = {"User-Agent": "SlateClient/1.4 (slate-client launcher)"}
ROOT = Path(mll.utils.get_minecraft_directory()).parent / "slate-client"
ROOT.mkdir(parents=True, exist_ok=True)
CFG, SESSION, ACCTS = ROOT / "config.json", ROOT / "session.json", ROOT / "accounts.json"
GAME_LOG, APP_LOG = ROOT / "game.log", ROOT / "launcher.log"
SKIN_DIR = ROOT / "skins"
(SKIN_DIR / "cache").mkdir(parents=True, exist_ok=True)
FOLDERS = {"mod": "mods", "resourcepack": "resourcepacks", "shader": "shaderpacks"}
API = "https://api.modrinth.com/v2"
PERSPECTIVE = getattr(getattr(Image, "Transform", Image), "PERSPECTIVE")


# ------------------------------------------------------------------ small helpers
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


def hex2rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def lerp_color(a, b, t):
    ra, rb = hex2rgb(a), hex2rgb(b)
    return "#%02x%02x%02x" % tuple(int(x + (y - x) * t) for x, y in zip(ra, rb))


def make_icon(name, color, size=26):
    """Simple line icons drawn at 4x and scaled down (no emoji, consistent stroke)."""
    S, w = 96, 8
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = hex2rgb(color) + (255,)
    if name == "home":
        d.line([(10, 50), (48, 16), (86, 50)], fill=c, width=w, joint="curve")
        d.line([(22, 44), (22, 84), (74, 84), (74, 44)], fill=c, width=w, joint="curve")
        d.rectangle((41, 60, 55, 84), fill=c)
    elif name == "mods":
        for x, y in ((12, 12), (54, 12), (12, 54), (54, 54)):
            d.rounded_rectangle((x, y, x + 30, y + 30), radius=7, outline=c, width=w)
    elif name == "browse":
        d.line([(48, 12), (48, 60)], fill=c, width=w)
        d.line([(28, 42), (48, 62), (68, 42)], fill=c, width=w, joint="curve")
        d.line([(16, 74), (16, 86), (80, 86), (80, 74)], fill=c, width=w, joint="curve")
    elif name == "settings":
        for y, x in ((24, 34), (48, 64), (72, 40)):
            d.line([(12, y), (84, y)], fill=c, width=w)
            d.ellipse((x - 11, y - 11, x + 11, y + 11), fill=c)
    elif name == "versions":
        d.rounded_rectangle((10, 16, 86, 80), radius=10, outline=c, width=w)
        d.polygon([(40, 34), (40, 62), (64, 48)], fill=c)
    elif name == "skins":
        d.line([(34, 12), (14, 26), (24, 44), (34, 38), (34, 84), (62, 84), (62, 38), (72, 44),
                (82, 26), (62, 12), (54, 22), (42, 22), (34, 12)], fill=c, width=w, joint="curve")
    elif name == "profiles":
        d.rounded_rectangle((12, 34, 66, 84), radius=9, outline=c, width=w)
        d.rounded_rectangle((30, 14, 84, 64), radius=9, outline=c, width=w)
    elif name == "full":
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            px, py = (14 if sx > 0 else 82), (14 if sy > 0 else 82)
            d.line([(px + sx * 28, py), (px, py), (px, py + sy * 28)], fill=c, width=w,
                   joint="curve")
    return im.resize((size, size), Image.LANCZOS)


# ------------------------------------------------------------------ skins
def default_skin():
    """Built-in fallback skin so the preview always works (even offline)."""
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    skin, hair = (198, 142, 107, 255), (66, 44, 28, 255)
    shirt, pants, shoe = (0, 150, 160, 255), (60, 52, 140, 255), (80, 80, 86, 255)
    d.rectangle((0, 0, 31, 15), fill=skin)
    d.rectangle((8, 0, 15, 7), fill=hair)
    d.rectangle((0, 8, 31, 10), fill=hair)
    d.rectangle((9, 12, 10, 12), fill=(250, 250, 250, 255))
    d.rectangle((14, 12, 15, 12), fill=(250, 250, 250, 255))
    d.rectangle((10, 12, 10, 12), fill=(70, 70, 200, 255))
    d.rectangle((14, 12, 14, 12), fill=(70, 70, 200, 255))
    d.rectangle((11, 14, 12, 14), fill=(120, 70, 50, 255))
    d.rectangle((16, 16, 39, 31), fill=shirt)
    for (u, v) in ((40, 16), (32, 48)):
        d.rectangle((u, v, u + 15, v + 15), fill=skin)
        d.rectangle((u, v + 4, u + 15, v + 7), fill=shirt)
    for (u, v) in ((0, 16), (16, 48)):
        d.rectangle((u, v, u + 15, v + 15), fill=pants)
        d.rectangle((u, v + 13, u + 15, v + 15), fill=shoe)
    return im


def normalize_skin(img):
    """Return a 64x64 RGBA skin (converts old 64x32 skins)."""
    img = img.convert("RGBA")
    if img.size == (64, 32):
        new = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        new.paste(img, (0, 0))

        def mirror(src, dst):
            sx, sy = src
            dx, dy = dst
            blk = lambda x, y, w, h: new.crop((x, y, x + w, y + h))
            new.paste(ImageOps.mirror(blk(sx + 4, sy, 4, 4)), (dx + 4, dy))
            new.paste(ImageOps.mirror(blk(sx + 8, sy, 4, 4)), (dx + 8, dy))
            new.paste(ImageOps.mirror(blk(sx + 8, sy + 4, 4, 12)), (dx, dy + 4))
            new.paste(ImageOps.mirror(blk(sx + 4, sy + 4, 4, 12)), (dx + 4, dy + 4))
            new.paste(ImageOps.mirror(blk(sx, sy + 4, 4, 12)), (dx + 8, dy + 4))
            new.paste(ImageOps.mirror(blk(sx + 12, sy + 4, 4, 12)), (dx + 12, dy + 4))
        mirror((40, 16), (32, 48))
        mirror((0, 16), (16, 48))
        return new
    if img.size != (64, 64):
        img = img.resize((64, 64), Image.NEAREST)
    return img


def is_slim(skin):
    return skin.getpixel((55, 25))[3] == 0


def head_icon(skin, size=40):
    face = skin.crop((8, 8, 16, 16)).copy()
    face.alpha_composite(skin.crop((40, 8, 48, 16)))
    return face.resize((size, size), Image.NEAREST)


def fetch_skin_png(name, uuid=None):
    urls = [f"https://minotar.net/skin/{name}"]
    if uuid:
        urls.append(f"https://crafatar.com/skins/{uuid}")
    for url in urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            if r.status_code == 200:
                return normalize_skin(Image.open(io.BytesIO(r.content)))
        except Exception:
            pass
    return None


def get_preset(name):
    path = SKIN_DIR / "cache" / f"{name}.png"
    try:
        if path.exists():
            return normalize_skin(Image.open(path))
    except Exception:
        pass
    img = fetch_skin_png(name)
    if img is not None:
        try:
            img.save(path)
        except Exception:
            pass
    return img


# ------------------------------------------------------------------ 3D skin renderer
def _solve(A, b):
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i]))
        M[i], M[p] = M[p], M[i]
        if abs(M[i][i]) < 1e-12:
            return None
        for r in range(i + 1, n):
            f = M[r][i] / M[i][i]
            for c in range(i, n + 1):
                M[r][c] -= f * M[i][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][j] * x[j] for j in range(i + 1, n))) / M[i][i]
    return x


def _homography(dst, src):
    A, b = [], []
    for (X, Y), (x, y) in zip(dst, src):
        A.append([X, Y, 1, 0, 0, 0, -X * x, -Y * x])
        b.append(x)
        A.append([0, 0, 0, X, Y, 1, -X * y, -Y * y])
        b.append(y)
    return _solve(A, b)


# (name, centre, size(w,h,d), uv base, uv overlay, pivot, swing sign, overlay inflate)
def _parts(slim):
    aw = 3 if slim else 4
    ax = 4 + aw / 2
    return [
        ("head", (0, 28, 0), (8, 8, 8), (0, 0), (32, 0), None, 0, 0.5),
        ("body", (0, 18, 0), (8, 12, 4), (16, 16), (16, 32), None, 0, 0.25),
        ("rarm", (-ax, 18, 0), (aw, 12, 4), (40, 16), (40, 32), (-ax, 24, 0), 1, 0.25),
        ("larm", (ax, 18, 0), (aw, 12, 4), (32, 48), (48, 48), (ax, 24, 0), -1, 0.25),
        ("rleg", (-2, 6, 0), (4, 12, 4), (0, 16), (0, 32), (-2, 12, 0), -1, 0.25),
        ("lleg", (2, 6, 0), (4, 12, 4), (16, 48), (0, 48), (2, 12, 0), 1, 0.25),
    ]


def _face_corners(fname, hx, hy, hz):
    return {
        "front": [(-hx, hy, hz), (hx, hy, hz), (hx, -hy, hz), (-hx, -hy, hz)],
        "back": [(hx, hy, -hz), (-hx, hy, -hz), (-hx, -hy, -hz), (hx, -hy, -hz)],
        "right": [(-hx, hy, -hz), (-hx, hy, hz), (-hx, -hy, hz), (-hx, -hy, -hz)],
        "left": [(hx, hy, hz), (hx, hy, -hz), (hx, -hy, -hz), (hx, -hy, hz)],
        "top": [(-hx, hy, -hz), (hx, hy, -hz), (hx, hy, hz), (-hx, hy, hz)],
    }[fname]


_NORMALS = {"front": (0, 0, 1), "back": (0, 0, -1), "right": (-1, 0, 0),
            "left": (1, 0, 0), "top": (0, 1, 0)}


def render_skin(skin, S, K=72, swing=14.0, ss=2):
    """Pre-render K frames of the skin turning around, with a walking swing.
    S = pixels per skin pixel. Returns a list of RGBA frames (PW x PH)."""
    PW, PH = int(40 * S), int(38 * S)
    slim = is_slim(skin)
    prepared = []
    for name, c, (w, h, dd), uv0, uv1, pivot, sgn, infl in _parts(slim):
        for layer, (uv, g) in enumerate(((uv0, 0.0), (uv1, infl))):
            u, v = uv
            rects = {
                "right": (u, v + dd, u + dd, v + dd + h),
                "front": (u + dd, v + dd, u + dd + w, v + dd + h),
                "left": (u + dd + w, v + dd, u + 2 * dd + w, v + dd + h),
                "back": (u + 2 * dd + w, v + dd, u + 2 * dd + 2 * w, v + dd + h),
                "top": (u + dd, v, u + dd + w, v + dd),
            }
            hx, hy, hz = w / 2 + g, h / 2 + g, dd / 2 + g
            for fname, rect in rects.items():
                tex = skin.crop(rect)
                if tex.getextrema()[3][1] == 0:
                    continue
                corners = [(c[0] + ox, c[1] + oy, c[2] + oz)
                           for ox, oy, oz in _face_corners(fname, hx, hy, hz)]
                prepared.append((tex, corners, _NORMALS[fname], pivot, sgn, layer))

    D, pitch = 90.0, math.radians(11)
    cp, sp = math.cos(pitch), math.sin(pitch)
    light = (-0.35, 0.75, 0.55)
    ln = math.sqrt(sum(x * x for x in light))
    light = tuple(x / ln for x in light)
    cx0, cy0, sc = PW * ss / 2, PH * ss / 2, S * ss
    frames = []
    for k in range(K):
        phi = 2 * math.pi * k / K
        cphi, sphi = math.cos(phi), math.sin(phi)
        sw = math.sin(2 * math.pi * 3 * k / K)
        out = Image.new("RGBA", (PW * ss, PH * ss), (0, 0, 0, 0))
        queue = []
        for tex, corners, n, pivot, sgn, layer in prepared:
            theta = math.radians(swing * sw * sgn) if pivot else 0.0
            ct, st = math.cos(theta), math.sin(theta)
            nx, ny, nz = n
            ny, nz = ny * ct - nz * st, ny * st + nz * ct
            nx, nz = nx * cphi + nz * sphi, -nx * sphi + nz * cphi
            ny, nz = ny * cp - nz * sp, ny * sp + nz * cp
            pts = []
            for x, y, z in corners:
                if pivot:
                    py, pz = pivot[1], pivot[2]
                    y0, z0 = y - py, z - pz
                    y, z = py + y0 * ct - z0 * st, pz + y0 * st + z0 * ct
                y -= 16
                x, z = x * cphi + z * sphi, -x * sphi + z * cphi
                y, z = y * cp - z * sp, y * sp + z * cp
                pts.append((x, y, z))
            fx = sum(p[0] for p in pts) / 4
            fy = sum(p[1] for p in pts) / 4
            fz = sum(p[2] for p in pts) / 4
            if nx * -fx + ny * -fy + nz * (D - fz) <= 0:
                continue                                     # facing away from the camera
            lum = max(0.0, nx * light[0] + ny * light[1] + nz * light[2])
            queue.append((fz + layer * 0.05, tex, pts, int(255 * (0.52 + 0.48 * lum))))
        queue.sort(key=lambda q: q[0])
        for _, tex, pts, shade in queue:
            dst = []
            for x, y, z in pts:
                s = sc * D / (D - z)
                dst.append((cx0 + x * s, cy0 - y * s))
            xs, ys = [p[0] for p in dst], [p[1] for p in dst]
            minx, miny = int(math.floor(min(xs))), int(math.floor(min(ys)))
            bw, bh = int(math.ceil(max(xs))) - minx + 1, int(math.ceil(max(ys))) - miny + 1
            if bw <= 0 or bh <= 0 or bw > 4000 or bh > 4000:
                continue
            tw, th = tex.size
            co = _homography([(px - minx, py - miny) for px, py in dst],
                             [(0, 0), (tw, 0), (tw, th), (0, th)])
            if co is None:
                continue
            lit = ImageChops.multiply(tex, Image.new("RGBA", tex.size, (shade, shade, shade, 255)))
            patch = lit.transform((bw, bh), PERSPECTIVE, co, Image.NEAREST)
            out.paste(patch, (minx, miny), patch)
        frames.append(out.resize((PW, PH), Image.LANCZOS))
    return frames


def build_patches(frames, bg, w, S, feet):
    """Crop the frames to one shared box and bake them onto the static background, so Tk only
    has to blit small opaque pictures (far cheaper than blending big transparent ones)."""
    PW, PH = frames[0].size
    px, py = int(w / 2 - PW / 2), int(feet - 16.1 * S - PH / 2)
    box = None
    for fr in frames:
        b = fr.getchannel("A").getbbox()
        if b:
            box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]),
                                         max(box[2], b[2]), max(box[3], b[3]))
    if box is None:
        return [], (0, 0)
    x0, y0, x1, y1 = box[0] - 2, box[1] - 2, box[2] + 2, box[3] + 2
    X, Y = px + x0, py + y0
    base = bg.crop((X, Y, X + (x1 - x0), Y + (y1 - y0)))
    out = []
    for fr in frames:
        p = base.copy()
        p.alpha_composite(fr.crop((x0, y0, x1, y1)))
        out.append(p.convert("RGB"))
    return out, (X, Y)


def body_icon(skin, scale=5):
    """Flat front view of a skin (for the skin gallery)."""
    aw = 3 if is_slim(skin) else 4
    canvas = Image.new("RGBA", (16, 32), (0, 0, 0, 0))

    def part(box, pos, overlay):
        canvas.alpha_composite(skin.crop(box), pos)
        canvas.alpha_composite(skin.crop(overlay), pos)
    part((8, 8, 16, 16), (4, 0), (40, 8, 48, 16))
    part((20, 20, 28, 32), (4, 8), (20, 36, 28, 48))
    part((44, 20, 44 + aw, 32), (4 - aw, 8), (44, 36, 44 + aw, 48))
    part((36, 52, 36 + aw, 64), (12, 8), (52, 52, 52 + aw, 64))
    part((4, 20, 8, 32), (4, 20), (4, 36, 8, 48))
    part((20, 52, 24, 64), (8, 20), (4, 52, 8, 64))
    return canvas.resize((16 * scale, 32 * scale), Image.NEAREST)


NEWS_URL = "https://launchercontent.mojang.com/v2/javaPatchNotes.json"


def fetch_news():
    """Release / snapshot cards from Mojang's public launcher feed (cached for offline)."""
    cache = ROOT / "news.json"
    try:
        r = requests.get(NEWS_URL, headers=HEADERS, timeout=10)
        r.raise_for_status()
        data = r.json()
        cache.write_text(json.dumps(data))
    except Exception:
        try:
            data = json.loads(cache.read_text())
        except Exception:
            return []
    out = []
    for e in data.get("entries", []):
        img = (e.get("image") or {}).get("url") or ""
        out.append({"title": e.get("title", ""), "version": e.get("version", ""),
                    "type": e.get("type", ""),
                    "image": ("https://launchercontent.mojang.com" + img) if img.startswith("/") else img})
    return out


def cached_image(url, size):
    """Download once, keep on disk, return a square RGBA image (or None)."""
    import hashlib
    p = ROOT / "cache" / (hashlib.md5(url.encode()).hexdigest() + ".img")
    try:
        if p.exists():
            data = p.read_bytes()
        else:
            data = requests.get(url, headers=HEADERS, timeout=10).content
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(data)
        return Image.open(io.BytesIO(data)).convert("RGBA").resize((size, size), Image.LANCZOS)
    except Exception:
        return None


# ------------------------------------------------------------------ hero background
def scene_layout(w, h):
    """Pixels-per-unit for the character and the y of the platform."""
    S = max(4.0, min((h - 300) / 32.0, 15.0))
    feet = int(min(h - 185, h * 0.44 + 16 * S))
    return S, feet


def make_scene(w, h):
    """Dark stage with soft colour glows (aurora), faint slate slabs, grain and a glowing platform."""
    S, feet = scene_layout(w, h)
    cx = w / 2
    g = Image.linear_gradient("L").resize((w, h))
    base = ImageOps.colorize(g, black=(11, 15, 23), white=(8, 10, 16)).convert("RGBA")
    sw, sh = max(1, w // 4), max(1, h // 4)

    def blob(x, y, rx, ry, color, alpha, blur):
        lay = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        ImageDraw.Draw(lay).ellipse(((x - rx) / 4, (y - ry) / 4, (x + rx) / 4, (y + ry) / 4),
                                    fill=hex2rgb(color) + (alpha,))
        base.alpha_composite(lay.filter(ImageFilter.GaussianBlur(blur)).resize((w, h), Image.BILINEAR))
    blob(w * 0.14, h * 0.60, w * 0.30, h * 0.28, ACCENT, 74, 26)       # aurora glows
    blob(w * 0.88, h * 0.16, w * 0.30, h * 0.26, ACCENT2, 84, 26)
    blob(cx, h * 0.40, w * 0.20, h * 0.30, "#8FB4FF", 30, 24)         # spotlight
    blob(cx, feet + 1.0 * S, 15 * S, 3.2 * S, ACCENT, 150, 6)         # platform glow

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    sl = int(w * 0.30)
    d.polygon([(-20, h * 0.66), (sl, h * 0.42), (sl + w * 0.12, h * 0.42), (w * 0.12, h * 0.66)],
              fill=(255, 255, 255, 6), outline=(255, 255, 255, 16))
    d.polygon([(w + 20, h * 0.30), (w - sl, h * 0.54), (w - sl - w * 0.12, h * 0.54),
               (w - w * 0.12 + 20, h * 0.30)], fill=(255, 255, 255, 6), outline=(255, 255, 255, 16))
    d.ellipse((cx - 13 * S, feet - 1.6 * S, cx + 13 * S, feet + 2.2 * S),
              outline=hex2rgb(ACCENT) + (150,), width=2)
    d.ellipse((cx - 9 * S, feet - 1.0 * S, cx + 9 * S, feet + 1.5 * S),
              outline=(255, 255, 255, 54), width=1)
    base.alpha_composite(ov)

    noise = Image.effect_noise((w, h), 26)                             # film grain
    base.alpha_composite(Image.merge("RGBA", (noise, noise, noise, Image.new("L", (w, h), 9))))
    rnd = random.Random(7)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    for _ in range(22):
        x, y, r = rnd.randint(24, w - 24), rnd.randint(24, h - 24), rnd.choice((1, 1, 2))
        dr.ellipse((x - r, y - r, x + r, y + r), fill=(210, 225, 245, rnd.randint(18, 70)))
    base.alpha_composite(layer)
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=22, fill=255)
    base.putalpha(mask)
    ImageDraw.Draw(base).rounded_rectangle((0, 0, w - 1, h - 1), radius=22,
                                           outline=hex2rgb(LINE) + (255,), width=1)
    return base


# ------------------------------------------------------------------ animated widgets
def add_hover(frame, base=LINE, hi=ACCENT_DK):
    """Card border lights up while the pointer is over it."""
    def enter(e):
        safe(frame, border_color=hi)

    def leave(e):
        try:
            x, y = frame.winfo_pointerxy()
            w = frame.winfo_containing(x, y)
            while w is not None and w is not frame:
                w = w.master
            if w is frame:
                return
        except Exception:
            pass
        safe(frame, border_color=base)
    frame.bind("<Enter>", enter, add="+")
    frame.bind("<Leave>", leave, add="+")



# ------------------------------------------------------------------ UI kit: drawing (PIL, anti-aliased)
_FONTS = {}
_FONT_FILES = {
    "regular": ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"),
    "semibold": ("seguisb.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"),
    "bold": ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"),
}


def ui_font(size, weight="regular"):
    key = (int(size), weight)
    if key not in _FONTS:
        f = None
        for n in _FONT_FILES[weight]:
            try:
                f = ImageFont.truetype(n, int(size))
                break
            except Exception:
                pass
        _FONTS[key] = f or ImageFont.load_default()
    return _FONTS[key]


def text_w(text, size, weight="semibold"):
    try:
        return ui_font(size * 1.3, weight).getlength(text) / 1.0
    except Exception:
        return len(text) * size * 0.62


def hgrad(w, h, c1, c2):
    """Left-to-right gradient between two hex colours."""
    g = Image.linear_gradient("L").rotate(90).resize((max(1, w), max(1, h)))
    a = Image.new("RGBA", g.size, hex2rgb(c1) + (255,))
    b = Image.new("RGBA", g.size, hex2rgb(c2) + (255,))
    return Image.composite(b, a, g)


def valpha(w, h, a0, a1):
    """Vertical alpha ramp (L image) from a0 at the top to a1 at the bottom."""
    return Image.linear_gradient("L").resize((max(1, w), max(1, h))).point(
        lambda p: int(a0 + (a1 - a0) * p / 255))


def rr(w, h, r, box=None, fill=255):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle(box or (0, 0, w - 1, h - 1), radius=r, fill=fill)
    return m


def luminance(c):
    r, g, b = hex2rgb(c)
    return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255


def cover(img, w, h, vbias=0.3):
    iw, ih = img.size
    s = max(w / iw, h / ih)
    nw, nh = int(iw * s) + 1, int(ih * s) + 1
    im = img.resize((nw, nh), Image.LANCZOS)
    x, y = (nw - w) // 2, int((nh - h) * vbias)
    return im.crop((x, y, x + w, y + h))


def wrap_text(text, font, maxw, lines=2):
    words, out, cur = text.split(), [], ""
    for wd in words:
        t = (cur + " " + wd).strip()
        if font.getlength(t) <= maxw or not cur:
            cur = t
        else:
            out.append(cur)
            cur = wd
    if cur:
        out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = out[-1][:max(1, len(out[-1]) - 2)] + "..."
    return out


def draw_button(text, w, h, style="primary", hover=0.0, pressed=False, disabled=False, pad=0,
                progress=None, shine=None, radius=None, fs=14, align="center", chevron=False,
                icon=None, tint=None, selected=False, custom=None, tcolor=None):
    """Return an RGBA picture of a button. style: primary | custom | danger | accent | glass |
    select | ghost | chip | nav."""
    S = 3
    W, H = (w + 2 * pad) * S, (h + 2 * pad) * S
    bw, bh, ox, oy = w * S, h * S, pad * S, pad * S
    pill = style in ("primary", "custom", "danger")
    r = int((radius if radius is not None else (h / 2 if pill else (14 if style == "nav" else 12))) * S)
    r = max(2, min(r, bh // 2))
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle((ox, oy, ox + bw - 1, oy + bh - 1), radius=r, fill=255)
    grad_style = pill or (style == "nav" and selected)
    if style == "danger":
        c1, c2 = "#E5484D", "#A82B3C"
    elif style == "custom":
        c1, c2 = custom
    else:
        c1, c2 = ACCENT, ACCENT2
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    if grad_style and pad > 0 and not disabled:                       # soft coloured glow
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(g).rounded_rectangle((ox, oy + 2 * S, ox + bw - 1, oy + bh - 1 + 2 * S),
                                            radius=r, fill=hex2rgb(c1) + (int(70 + 90 * hover),))
        out.alpha_composite(g.filter(ImageFilter.GaussianBlur(max(2, pad * S / 3.4))))

    body = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    border = None
    if grad_style:
        grad = hgrad(bw, bh, c1, c2)
        k = 0.12 * hover - (0.14 if pressed else 0.0)
        if k:
            grad = Image.blend(grad, Image.new("RGBA", grad.size, (255, 255, 255, 255) if k > 0
                                               else (0, 0, 0, 255)), abs(k))
        if progress is not None:
            dim = Image.blend(grad, Image.new("RGBA", grad.size, (8, 10, 16, 255)), 0.58)
            px = int(bw * max(0.0, min(1.0, progress)))
            if px > 0:
                dim.paste(grad.crop((0, 0, px, bh)), (0, 0))
            grad = dim
        body.paste(grad, (ox, oy))
        hl_h = int(bh * 0.55)
        hl = Image.new("RGBA", (bw, bh), (255, 255, 255, 0))
        hl.paste(Image.new("RGBA", (bw, hl_h), (255, 255, 255, 255)), (0, 0), valpha(bw, hl_h, 62, 0))
        body.alpha_composite(hl, (ox, oy))
        border = (255, 255, 255, 46)
    elif style == "accent":
        a = hex2rgb(ACCENT)
        body.paste(Image.new("RGBA", (bw, bh), a + (int(40 + 40 * hover),)), (ox, oy))
        border = a + (int(110 + 80 * hover),)
    elif style in ("glass", "select", "chip", "nav", "ghost"):
        base_a = {"glass": 12, "select": 16, "chip": 14, "nav": 0, "ghost": 0}[style]
        fill_a = int(base_a + (16 if style != "chip" else 0) * hover + (8 if pressed else 0))
        if fill_a:
            body.paste(Image.new("RGBA", (bw, bh), (255, 255, 255, fill_a)), (ox, oy))
        if style != "ghost" and style != "nav":
            t = hex2rgb(tint or ACCENT)
            wb = (255, 255, 255, 34)
            border = tuple(int(wb[i] + ((t + (170,))[i] - wb[i]) * hover) for i in range(4))
        if selected and style != "nav":
            border = hex2rgb(ACCENT) + (230,)
            body.paste(Image.new("RGBA", (bw, bh), hex2rgb(ACCENT) + (30,)), (ox, oy))
    body.putalpha(ImageChops.multiply(body.getchannel("A"), mask))
    out.alpha_composite(body)
    if border:
        bd = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(bd).rounded_rectangle((ox, oy, ox + bw - 1, oy + bh - 1), radius=r,
                                             outline=border, width=S if not selected else 2 * S)
        out.alpha_composite(bd)
    if shine is not None and grad_style:                                # busy shimmer
        sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        x0 = ox + int((shine * 1.5 - 0.25) * bw)
        ImageDraw.Draw(sh).polygon([(x0, oy), (x0 + int(bw * .2), oy), (x0 + int(bw * .2) - bh // 2, oy + bh),
                                    (x0 - bh // 2, oy + bh)], fill=(255, 255, 255, 56))
        sh.putalpha(ImageChops.multiply(sh.getchannel("A"), mask))
        out.alpha_composite(sh)

    tl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(tl)
    col = hex2rgb(tcolor) if tcolor else (hex2rgb(TEXT) if not grad_style else (255, 255, 255))
    alpha = 110 if disabled else 255
    if icon is not None:
        ic = icon[1] if (selected and isinstance(icon, tuple)) else (icon[0] if isinstance(icon, tuple) else icon)
        ic = ic.resize((ic.width, ic.height), Image.LANCZOS)
        tl.alpha_composite(ic, (ox + (bw - ic.width) // 2, oy + (bh - ic.height) // 2))
    if text:
        f = ui_font(int(fs * S), "semibold")
        maxw = bw - (62 * S if chevron else 28 * S)
        t = text
        while f.getlength(t) > maxw and len(t) > 3:
            t = t[:-2].rstrip() + "…"
        tb = td.textbbox((0, 0), t, font=f)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        tx = ox + (bw - tw) // 2 - tb[0] if align == "center" else ox + 16 * S - tb[0]
        ty = oy + (bh - th) // 2 - tb[1] - S // 2
        if grad_style:
            td.text((tx, ty + S), t, font=f, fill=(0, 0, 0, 60))
        td.text((tx, ty), t, font=f, fill=col + (alpha,))
    if chevron:
        cx, cy = ox + bw - 22 * S, oy + bh // 2
        td.line([(cx - 5 * S, cy - 2 * S), (cx, cy + 3 * S), (cx + 5 * S, cy - 2 * S)],
                fill=hex2rgb(MUTED if not hover else TEXT) + (alpha,), width=2 * S, joint="curve")
    out.alpha_composite(tl)
    return out.resize((w + 2 * pad, h + 2 * pad), Image.LANCZOS)


def draw_toggle(t, w=46, h=26):
    """Pill switch, t = 0 (off) .. 1 (on)."""
    S = 4
    W, H = w * S, h * S
    track = Image.new("RGBA", (W, H), (255, 255, 255, 30))
    on = hgrad(W, H, ACCENT, ACCENT2)
    track = Image.blend(track, on, t) if t > 0 else track
    track.putalpha(ImageChops.multiply(Image.blend(Image.new("L", (W, H), 34), Image.new("L", (W, H), 255), t),
                                       rr(W, H, H // 2)))
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.alpha_composite(track)
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=H // 2, outline=(255, 255, 255, 54), width=S)
    r = H // 2 - 4 * S
    kx = int(4 * S + r + t * (W - 2 * r - 8 * S))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse((kx - r, H // 2 - r + S, kx + r, H // 2 + r + S), fill=(0, 0, 0, 110))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(S)))
    ImageDraw.Draw(out).ellipse((kx - r, H // 2 - r, kx + r, H // 2 + r), fill=(255, 255, 255, 255))
    return out.resize((w, h), Image.LANCZOS)


def draw_segment(values, widths, pos, h=36):
    """Tab strip with a highlight pill at fractional index `pos`."""
    S = 3
    total = sum(widths)
    W, H = total * S, h * S
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(Image.new("RGBA", (W, H), (255, 255, 255, 14)), (0, 0), rr(W, H, 14 * S))
    d = ImageDraw.Draw(out)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=14 * S, outline=(255, 255, 255, 30), width=S)
    i0 = int(pos)
    frac = pos - i0
    xs = [0]
    for wd in widths:
        xs.append(xs[-1] + wd)
    x_a = xs[i0] + (xs[min(i0 + 1, len(widths))] - xs[i0]) * frac
    w_a = widths[i0] + ((widths[min(i0 + 1, len(widths) - 1)] - widths[i0]) * frac)
    hx0, hx1 = int(x_a * S) + 4 * S, int((x_a + w_a) * S) - 4 * S
    hi = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(hi).rounded_rectangle((hx0, 4 * S, hx1, H - 4 * S), radius=11 * S,
                                         fill=hex2rgb(ACCENT) + (46,), outline=hex2rgb(ACCENT) + (190,), width=S)
    out.alpha_composite(hi)
    f = ui_font(int(13 * 1.3 * S), "semibold")
    for i, (v, wd) in enumerate(zip(values, widths)):
        near = max(0.0, 1 - abs(pos - i))
        col = tuple(int(a + (b - a) * near) for a, b in zip(hex2rgb(MUTED), (255, 255, 255)))
        tb = d.textbbox((0, 0), v, font=f)
        d.text(((xs[i] + wd / 2) * S - (tb[2] - tb[0]) / 2 - tb[0], H / 2 - (tb[3] - tb[1]) / 2 - tb[1] - S // 2),
               v, font=f, fill=col + (255,))
    return out.resize((total, h), Image.LANCZOS)


def card_image(w, h, r=18, m=24, fill=(16, 21, 29, 255), border=(255, 255, 255, 34)):
    """Floating card with soft shadow (used by popups, dialogs and toasts)."""
    S = 2
    W, H = (w + 2 * m) * S, (h + 2 * m) * S
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((m * S, (m + 8) * S, (m + w) * S, (m + h + 8) * S),
                                         radius=r * S, fill=(0, 0, 0, 170))
    out.alpha_composite(sh.filter(ImageFilter.GaussianBlur(m * S * 0.45)))
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(card).rounded_rectangle((m * S, m * S, (m + w) * S - 1, (m + h) * S - 1),
                                           radius=r * S, fill=fill, outline=border, width=S)
    out.alpha_composite(card)
    return out.resize((w + 2 * m, h + 2 * m), Image.LANCZOS)


def draw_news_card(w, h, img, title, tag, hover=False):
    """Wide artwork card with the title over a dark fade, like the other clients."""
    S = 2
    W, H = w * S, h * S
    if img is not None:
        card = cover(img.convert("RGBA"), W, H, 0.25)
    else:
        card = hgrad(W, H, "#141B26", "#0E131B")
        blob = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(blob).ellipse((W * .55, -H * .4, W * 1.2, H * .9), fill=hex2rgb(ACCENT2) + (90,))
        card.alpha_composite(blob.filter(ImageFilter.GaussianBlur(40)))
    if hover:
        card = Image.blend(card, Image.new("RGBA", card.size, (255, 255, 255, 255)), 0.07)
    fade = Image.new("RGBA", (W, H), (6, 8, 12, 255))
    fade.putalpha(Image.linear_gradient("L").resize((W, H)).point(lambda p: int(max(0, p - 70) / 185 * 232)))
    card.alpha_composite(fade)
    d = ImageDraw.Draw(card)
    f = ui_font(int(15 * S * 1.2), "semibold")
    lines = wrap_text(title, f, W - 32 * S, 2)
    y = H - 16 * S - len(lines) * int(21 * S)
    for ln in lines:
        d.text((16 * S, y + S), ln, font=f, fill=(0, 0, 0, 140))
        d.text((16 * S, y), ln, font=f, fill=(255, 255, 255, 255))
        y += int(21 * S)
    tf = ui_font(int(9.5 * S * 1.3), "bold")
    tw = d.textlength(tag, font=tf)
    px0, py0, px1, py1 = 14 * S, 14 * S, 14 * S + int(tw) + 20 * S, 14 * S + 22 * S
    if tag == "RELEASE":
        card.paste(hgrad(px1 - px0, py1 - py0, ACCENT, ACCENT2), (px0, py0), rr(px1 - px0, py1 - py0, 11 * S))
    else:
        card.paste(Image.new("RGBA", (px1 - px0, py1 - py0), (12, 16, 22, 210)), (px0, py0),
                   rr(px1 - px0, py1 - py0, 11 * S))
    d.text((px0 + 10 * S, py0 + 11 * S), tag, font=tf, fill=(255, 255, 255, 255), anchor="lm")
    mask = rr(W, H, 16 * S)
    card.putalpha(ImageChops.multiply(card.getchannel("A"), mask))
    bd = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(bd).rounded_rectangle((0, 0, W - 1, H - 1), radius=16 * S,
                                         outline=hex2rgb(ACCENT) + (230,) if hover else (255, 255, 255, 30),
                                         width=2 * S if hover else S)
    card.alpha_composite(bd)
    return card.resize((w, h), Image.LANCZOS)


def draw_version_tile(w, h, img, title, state, hover=False):
    """state: normal | selected | locked."""
    S = 2
    W, H = w * S, h * S
    card = Image.new("RGBA", (W, H), (15, 20, 28, 255))
    ih = int(W * 0.92)
    art = cover(img.convert("RGBA"), W, ih, 0.2) if img is not None else hgrad(W, ih, "#18202C", "#10151D")
    if img is None:
        blob = Image.new("RGBA", (W, ih), (0, 0, 0, 0))
        ImageDraw.Draw(blob).ellipse((W * .2, ih * .1, W * .9, ih * 1.0), fill=hex2rgb(ACCENT) + (70,))
        art.alpha_composite(blob.filter(ImageFilter.GaussianBlur(36)))
    if state == "locked":
        art = Image.blend(art, Image.new("RGBA", art.size, (8, 10, 14, 255)), 0.6)
    elif hover:
        art = Image.blend(art, Image.new("RGBA", art.size, (255, 255, 255, 255)), 0.06)
    card.paste(art, (0, 0))
    fade = Image.new("RGBA", (W, 70 * S), (15, 20, 28, 255))
    fade.putalpha(valpha(W, 70 * S, 0, 255))
    card.alpha_composite(fade, (0, ih - 70 * S))
    d = ImageDraw.Draw(card)
    f = ui_font(int(14.5 * S * 1.2), "semibold")
    lines = wrap_text(title, f, W - 28 * S, 2)
    y = ih + 6 * S
    for ln in lines:
        d.text((14 * S, y), ln, font=f, fill=(232, 237, 243, 255))
        y += int(20 * S)
    label = {"selected": "SELECTED", "locked": "NO FABRIC YET", "normal": "SELECT"}[state]
    pf = ui_font(int(10 * S * 1.3), "bold")
    pw = int(d.textlength(label, font=pf)) + 24 * S
    px0, py0 = 14 * S, H - 16 * S - 24 * S
    if state == "selected":
        card.paste(hgrad(pw, 24 * S, ACCENT, ACCENT2), (px0, py0), rr(pw, 24 * S, 12 * S))
        tc = (255, 255, 255, 255)
    else:
        card.paste(Image.new("RGBA", (pw, 24 * S), (255, 255, 255, 26 if hover else 14)), (px0, py0),
                   rr(pw, 24 * S, 12 * S))
        tc = (150, 162, 176, 255) if state == "locked" else (232, 237, 243, 255)
    d.text((px0 + pw // 2, py0 + 12 * S), label, font=pf, fill=tc, anchor="mm")
    card.putalpha(ImageChops.multiply(card.getchannel("A"), rr(W, H, 16 * S)))
    bd = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ring = hex2rgb(ACCENT) + (255,) if state == "selected" else (hex2rgb(ACCENT) + (160,) if hover else (255, 255, 255, 30))
    ImageDraw.Draw(bd).rounded_rectangle((0, 0, W - 1, H - 1), radius=16 * S, outline=ring,
                                         width=2 * S if state == "selected" or hover else S)
    card.alpha_composite(bd)
    return card.resize((w, h), Image.LANCZOS)


def draw_skin_tile(w, h, body, label, selected, hover=False):
    S = 2
    W, H = w * S, h * S
    card = hgrad(W, H, "#121823", "#0D1219")
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((W * .1, H * .12, W * .9, H * .75), fill=hex2rgb(ACCENT) + (80 if selected or hover else 44,))
    card.alpha_composite(glow.filter(ImageFilter.GaussianBlur(34)))
    if body is not None:
        fh = int(H * 0.62)
        fw = fh // 2
        fig = body.resize((fw, fh), Image.NEAREST)
        shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).ellipse((W / 2 - fw * .6, H * .13 + fh - 8 * S, W / 2 + fw * .6, H * .13 + fh + 10 * S),
                                       fill=(0, 0, 0, 150))
        card.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(6 * S)))
        card.alpha_composite(fig, (W // 2 - fw // 2, int(H * .13)))
    d = ImageDraw.Draw(card)
    f = ui_font(int(13.5 * S * 1.2), "semibold")
    d.text((W / 2, H - 20 * S), label, font=f, fill=(255, 255, 255, 255) if selected else (190, 200, 212, 255), anchor="mm")
    card.putalpha(ImageChops.multiply(card.getchannel("A"), rr(W, H, 16 * S)))
    bd = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ring = hex2rgb(ACCENT) + (255,) if selected else (hex2rgb(ACCENT) + (150,) if hover else (255, 255, 255, 30))
    ImageDraw.Draw(bd).rounded_rectangle((0, 0, W - 1, H - 1), radius=16 * S, outline=ring,
                                         width=2 * S if selected or hover else S)
    card.alpha_composite(bd)
    return card.resize((w, h), Image.LANCZOS)



def draw_import_tile(w, h, hover=False, label="Import .png"):
    S = 2
    W, H = w * S, h * S
    card = hgrad(W, H, "#10151D", "#0D1219")
    d = ImageDraw.Draw(card)
    c = (hex2rgb(ACCENT) if hover else (120, 134, 150)) + (255,)
    cx, cy = W // 2, H // 2 - 14 * S
    d.line([(cx - 14 * S, cy), (cx + 14 * S, cy)], fill=c, width=3 * S)
    d.line([(cx, cy - 14 * S), (cx, cy + 14 * S)], fill=c, width=3 * S)
    d.text((W / 2, cy + 40 * S), label, font=ui_font(int(13 * S * 1.2), "semibold"),
           fill=(190, 200, 212, 255), anchor="mm")
    card.putalpha(ImageChops.multiply(card.getchannel("A"), rr(W, H, 16 * S)))
    bd = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(bd).rounded_rectangle((0, 0, W - 1, H - 1), radius=16 * S,
                                         outline=hex2rgb(ACCENT) + (200,) if hover else (255, 255, 255, 30), width=S)
    card.alpha_composite(bd)
    return card.resize((w, h), Image.LANCZOS)


QUALITY = {"Performance": (36, 2), "Balanced": (72, 2), "Quality": (96, 3)}


def mod_id(path):
    """The Fabric mod id inside a .jar (None if it isn't a Fabric mod)."""
    try:
        with zipfile.ZipFile(path) as z:
            return json.loads(z.read("fabric.mod.json").decode("utf-8", "replace")).get("id")
    except Exception:
        return None


def total_ram_mb():
    """Installed RAM in MB (falls back to 16 GB if it can't be read)."""
    try:
        if os.name == "nt":
            import ctypes

            class MEMSTAT(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
            m = MEMSTAT()
            m.dwLength = ctypes.sizeof(MEMSTAT)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return int(m.ullTotalPhys / 1048576)
        return int(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1048576)
    except Exception:
        return 16384


def set_autostart(on):
    """Start Slate with Windows (per-user registry entry). Returns False if unsupported."""
    if os.name != "nt":
        return False
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run",
                             0, winreg.KEY_SET_VALUE)
        if on:
            cmd = f'"{sys.executable}"' if getattr(sys, "frozen", False) \
                else f'"{sys.executable}" "{os.path.abspath(sys.argv[0])}"'
            winreg.SetValueEx(key, "SlateClient", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(key, "SlateClient")
            except FileNotFoundError:
                pass
        winreg.CloseKey(key)
        return True
    except Exception:
        return False


def draw_swatch(w, h, name, selected, hover=False):
    """Theme colour chip: a gradient dot with the theme's own two colours."""
    S = 3
    W, H = w * S, h * S
    a, _hi, _dk, b = THEMES[name]
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=16 * S, fill=(255, 255, 255, 22 if hover else 12))
    ring = hex2rgb(a) + (255,) if selected else (255, 255, 255, 34)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=16 * S, outline=ring, width=2 * S if selected else S)
    r, cx, cy = 22 * S, W // 2, int(H * 0.40)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((cx - r - 4 * S, cy - r, cx + r + 4 * S, cy + r + 8 * S), fill=hex2rgb(a) + (110,))
    card.alpha_composite(glow.filter(ImageFilter.GaussianBlur(9 * S)))
    dot = hgrad(2 * r, 2 * r, a, b)
    m = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(m).ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
    card.paste(dot, (cx - r, cy - r), m)
    d.text((W / 2, H - 20 * S), name, font=ui_font(int(11.5 * S * 1.2), "semibold"),
           fill=(255, 255, 255, 255) if selected else (176, 188, 202, 255), anchor="mm")
    card.putalpha(ImageChops.multiply(card.getchannel("A"), rr(W, H, 16 * S)))
    return card.resize((w, h), Image.LANCZOS)


PROFILE_PALETTES = [("#2BA6F5", "#6C63FF"), ("#2FCB86", "#2BA6F5"), ("#F5A524", "#F2557A"),
                    ("#8B7BFF", "#E05CFF"), ("#F2557A", "#8B7BFF"), ("#22D3EE", "#2FCB86")]


def draw_profile_banner(w, h, name, active):
    """Coloured header for a profile card: a gradient picked from the name, with its initial."""
    S = 2
    W, H = w * S, h * S
    a, b = PROFILE_PALETTES[sum(map(ord, name)) % len(PROFILE_PALETTES)]
    card = hgrad(W, H, a, b)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((W * .55, -H * .6, W * 1.3, H * .9), fill=(255, 255, 255, 70))
    card.alpha_composite(glow.filter(ImageFilter.GaussianBlur(26)))
    fade = Image.new("RGBA", (W, H), (6, 8, 12, 255))
    fade.putalpha(valpha(W, H, 0, 120))
    card.alpha_composite(fade)
    d = ImageDraw.Draw(card)
    d.text((22 * S, H // 2), (name[:1] or "?").upper(), font=ui_font(int(46 * S), "bold"),
           fill=(255, 255, 255, 235), anchor="lm")
    if active:
        pf = ui_font(int(10 * S * 1.3), "bold")
        pw = int(d.textlength("ACTIVE", font=pf)) + 22 * S
        px, py = W - pw - 12 * S, 12 * S
        d.rounded_rectangle((px, py, px + pw, py + 24 * S), radius=12 * S, fill=(8, 10, 14, 200))
        d.text((px + pw // 2, py + 12 * S), "ACTIVE", font=pf, fill=(255, 255, 255, 255), anchor="mm")
    card.putalpha(ImageChops.multiply(card.getchannel("A"), rr(W, H, 14 * S)))
    return card.resize((w, h), Image.LANCZOS)


# ------------------------------------------------------------------ UI kit: widgets
_NEUTRAL = {"#11151C", "#1A212B", "#252E3B", "#0B0E13", "#080A0E"}


def detect_bg(w):
    """Best-effort colour of whatever is behind a widget (so drawn corners blend in)."""
    while w is not None:
        for key in ("fg_color", "bg"):
            try:
                v = w.cget(key)
            except Exception:
                continue
            if isinstance(v, (tuple, list)):
                v = v[-1] if len(v) > 1 else v[0]
            if isinstance(v, str) and v.startswith("#") and len(v) == 7:
                return v
        w = getattr(w, "master", None)
    return BG


def SFrame(master, **kw):
    """Scrollable frame with slim, themed scrollbars."""
    styled = dict(kw)
    styled.setdefault("scrollbar_button_color", LINE)
    styled.setdefault("scrollbar_button_hover_color", ACCENT_DK)
    try:
        return ctk.CTkScrollableFrame(master, **styled)
    except TypeError:
        return ctk.CTkScrollableFrame(master, **kw)


_BD = [0]


class CvText:
    """Text drawn straight onto the hero canvas, so it has no box behind it."""

    def __init__(self, cv, text, font, fill, anchor="nw", width=None, justify="left"):
        self.cv = cv
        opts = dict(text=text, font=font, fill=fill, anchor=anchor, justify=justify)
        if width:
            opts["width"] = width
        self.id = cv.create_text(0, 0, **opts)

    def configure(self, **kw):
        if "text" in kw:
            self.cv.itemconfigure(self.id, text=kw["text"])

    def move(self, x, y):
        self.cv.coords(self.id, x, y)


class FxButton(tk.Canvas):
    """Custom-drawn button: gradient + glow, glass, accent, chip or nav. The colour arguments
    are only used to pick a style, so existing call sites keep working."""
    _cache = {}
    REDUCE = False

    def __init__(self, master, base=None, hover=None, text="", width=120, height=36,
                 corner_radius=None, command=None, state="normal", font=None, style=None,
                 bg=None, bg_color=None, anchor="center", border_color=None, icon=None,
                 chevron=False, tcolor=None, pad=None, **kw):
        self.tcolor = tcolor
        self._backdrop, self._bd_token = None, 0
        self.style = style or ("primary" if base == ACCENT else "accent" if base == ACCENT_DK
                               else "custom" if base == "#4752C4" else "glass")
        self.custom = (base, hover) if self.style == "custom" else None
        self.tint = hover if (hover and hover not in _NEUTRAL and hover != ACCENT) else None
        default_pad = 12 if self.style in ("primary", "custom", "danger") else (8 if self.style == "nav" else 0)
        self.pad = default_pad if pad is None else pad
        self.w, self.h = int(width), int(height)
        self.text, self.state, self.command = text, state, command
        size = font[1] if isinstance(font, (tuple, list)) and len(font) > 1 else 13
        self.fs = max(10, int(size * 1.08))
        self.radius, self.chevron, self.icon = corner_radius, chevron, icon
        self.align = "left" if anchor == "w" else "center"
        self._selected = border_color == ACCENT
        self._t, self._dir, self._job = 0.0, 0, None
        self._pressed, self._progress, self._shine, self.busy = False, None, None, False
        super().__init__(master, width=self.w + 2 * self.pad, height=self.h + 2 * self.pad,
                         bg=bg or bg_color or detect_bg(master), highlightthickness=0, bd=0,
                         cursor="hand2")
        self._item = self.create_image(0, 0, anchor="nw")
        self.bind("<Enter>", self._enter)
        self.bind("<Leave>", self._leave)
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self._render()

    # --- drawing
    def _render(self):
        disabled = self.state == "disabled"
        prog = None if self._progress is None else int(self._progress * 50) / 50
        shine = None if self._shine is None else int(self._shine * 12) / 12
        t = round(self._t * 4) / 4
        key = (self.text, self.style, self.w, self.h, t, self._pressed, disabled, prog, shine,
               self._selected, self.align, self.chevron, self.fs, self.tint,
               id(self.icon) if self.icon is not None else 0, self.radius, self.custom, ACCENT, self.tcolor,
               self._bd_token)
        ph = FxButton._cache.get(key)
        if ph is None:
            img = draw_button(self.text, self.w, self.h, self.style, t, self._pressed, disabled,
                              self.pad, prog, shine, self.radius, self.fs, self.align, self.chevron,
                              self.icon, self.tint, self._selected, self.custom, self.tcolor)
            if self._backdrop is not None and self._backdrop.size == img.size:
                base = self._backdrop.copy()
                base.alpha_composite(img)
                img = base.convert("RGB")
            ph = ImageTk.PhotoImage(img)
            if len(FxButton._cache) > 900:
                FxButton._cache.clear()
            FxButton._cache[key] = ph
        self._ph = ph
        self.itemconfigure(self._item, image=ph)

    def set_backdrop(self, img):
        """Bake the picture that sits behind this button into it (seamless soft edges)."""
        _BD[0] += 1
        self._backdrop, self._bd_token = img, _BD[0]
        self._render()

    def configure(self, cnf=None, **kw):
        changed = False
        for k in list(kw):
            if k == "text":
                self.text = kw.pop(k)
                changed = True
            elif k == "state":
                self.state = kw.pop(k)
                changed = True
                tk.Canvas.configure(self, cursor="arrow" if self.state == "disabled" else "hand2")
            elif k == "command":
                self.command = kw.pop(k)
            elif k == "progress":
                self._progress = kw.pop(k)
                changed = True
            elif k == "selected":
                self._selected = bool(kw.pop(k))
                changed = True
            elif k == "busy":
                self.busy = bool(kw.pop(k))
                if self.busy:
                    self._shine_tick()
                else:
                    self._shine = None
                changed = True
            elif k in ("fg_color", "text_color", "text_color_disabled", "font", "corner_radius",
                       "border_color", "hover_color", "width", "height", "image", "compound",
                       "anchor", "border_width", "hover"):
                kw.pop(k)
        if kw or cnf:
            tk.Canvas.configure(self, cnf, **kw)
        if changed:
            self._render()

    config = configure

    # --- interaction
    def _enter(self, e):
        if self.state != "disabled" and self.style != "chip":
            self._dir = 1
            self._anim()

    def _leave(self, e):
        self._dir, self._pressed = 0, False
        self._anim()

    def _press(self, e):
        if self.state != "disabled" and self.style != "chip":
            self._pressed = True
            self._render()

    def _release(self, e):
        was = self._pressed
        self._pressed = False
        self._render()
        inside = 0 <= e.x < self.w + 2 * self.pad and 0 <= e.y < self.h + 2 * self.pad
        if was and inside and self.state != "disabled" and self.command:
            self.command()

    def _anim(self):
        if self._job is None:
            self._job = self.after(1, self._step)

    def _step(self):
        self._job = None
        try:
            if FxButton.REDUCE:
                self._t = 1.0 if self._dir else 0.0
            else:
                self._t = min(1.0, self._t + 0.25) if self._dir else max(0.0, self._t - 0.25)
            self._render()
        except Exception:
            return
        if (self._dir and self._t < 1) or (not self._dir and self._t > 0):
            self._job = self.after(18, self._step)

    def _shine_tick(self):
        if not self.busy:
            return
        self._shine = ((self._shine or 0.0) + 0.07) % 1.2
        try:
            self._render()
            self.after(90, self._shine_tick)
        except Exception:
            pass


class NavButton(FxButton):
    def __init__(self, master, icons, command, bg=None):
        super().__init__(master, text="", width=48, height=48, style="nav", bg=bg, command=command,
                         icon=icons)

    def set_active(self, on):
        FxButton.configure(self, selected=on)


class GSelect(FxButton):
    """Dropdown with our own popup list (no native menu)."""

    def __init__(self, master, values=None, width=160, height=36, command=None, font=None,
                 bg=None, bg_color=None, **kw):
        self.values = list(values or [])
        self._cmd = command
        self._value = self.values[0] if self.values else ""
        super().__init__(master, text=self._value, width=width, height=height, style="select",
                         bg=bg or bg_color, font=font, chevron=True, anchor="w",
                         command=self._open)

    def get(self):
        return self._value

    def set(self, v):
        self._value = v
        FxButton.configure(self, text=str(v))

    def configure(self, cnf=None, **kw):
        if "values" in kw:
            self.values = list(kw.pop("values"))
        if "command" in kw:
            self._cmd = kw.pop("command")
        FxButton.configure(self, cnf, **kw)

    config = configure

    def _open(self):
        open_popup(self, self.values, self._value, self._pick)

    def _pick(self, v):
        self.set(v)
        if self._cmd:
            self._cmd(v)


class GSwitch(tk.Canvas):
    def __init__(self, master, text="", variable=None, command=None, bg=None, bg_color=None, **kw):
        self.var = variable if variable is not None else tk.BooleanVar(value=False)
        self.command = command
        tw = int(text_w(text, 11, "regular")) + 14 if text else 0
        super().__init__(master, width=46 + tw, height=28, bg=bg or bg_color or detect_bg(master),
                         highlightthickness=0, bd=0, cursor="hand2")
        self._item = self.create_image(0, 1, anchor="nw")
        if text:
            self.create_text(58, 14, anchor="w", text=text.strip(), fill=TEXT, font=("Segoe UI", 11))
        self._t = 1.0 if self.var.get() else 0.0
        self._job = None
        self._cache = {}
        self.var.trace_add("write", lambda *a: self._sync())
        self.bind("<Button-1>", self._click)
        self._render()

    def _render(self):
        k = round(self._t * 5)
        if k not in self._cache:
            self._cache[k] = ImageTk.PhotoImage(draw_toggle(k / 5))
        self._ph = self._cache[k]
        self.itemconfigure(self._item, image=self._ph)

    def _click(self, e):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def _sync(self):
        if self._job is None:
            self._job = self.after(1, self._step)

    def _step(self):
        self._job = None
        goal = 1.0 if self.var.get() else 0.0
        try:
            self._t += 0.2 if goal > self._t else -0.2
            if abs(goal - self._t) < 0.1:
                self._t = goal
            self._render()
        except Exception:
            return
        if self._t != goal:
            self._job = self.after(16, self._step)


class GSegment(tk.Canvas):
    """Tab strip with a sliding highlight."""

    def __init__(self, master, values=None, command=None, bg=None, bg_color=None, **kw):
        self.values, self.command = list(values or []), command
        self.widths = [int(text_w(v, 13) + 42) for v in self.values] or [80]
        super().__init__(master, width=sum(self.widths), height=36, bg=bg or bg_color or detect_bg(master),
                         highlightthickness=0, bd=0, cursor="hand2")
        self._item = self.create_image(0, 0, anchor="nw")
        self._idx, self._pos, self._job = 0, 0.0, None
        self.bind("<Button-1>", self._click)
        self._render()

    def get(self):
        return self.values[self._idx] if self.values else ""

    def set(self, v):
        if v in self.values:
            self._go(self.values.index(v))

    def _click(self, e):
        x = 0
        for i, wd in enumerate(self.widths):
            if x <= e.x < x + wd:
                if i != self._idx:
                    self._go(i)
                    if self.command:
                        self.command(self.values[i])
                return
            x += wd

    def _go(self, i):
        self._idx = i
        if self._job is None:
            self._anim()

    def _anim(self):
        d = self._idx - self._pos
        self._pos = float(self._idx) if abs(d) < 0.06 else self._pos + d * 0.45
        try:
            self._render()
        except Exception:
            return
        self._job = self.after(16, self._anim) if self._pos != self._idx else None

    def _render(self):
        if not self.values:
            return
        self._ph = ImageTk.PhotoImage(draw_segment(self.values, self.widths, self._pos))
        self.itemconfigure(self._item, image=self._ph)


class ImageTile(tk.Canvas):
    """A clickable picture card; render(hover) -> PIL image."""

    def __init__(self, master, w, h, render, command=None, bg=None):
        super().__init__(master, width=w, height=h, bg=bg or detect_bg(master), highlightthickness=0,
                         bd=0, cursor="hand2" if command else "")
        self.render_fn, self.command = render, command
        self._item = self.create_image(0, 0, anchor="nw")
        self._ph, self._hover = {}, False
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", lambda e: self.command() if self.command else None)
        self._show()

    def _set_hover(self, v):
        self._hover = v
        self._show()

    def refresh(self):
        self._ph = {}
        self._show()

    def _show(self):
        if self._hover not in self._ph:
            self._ph[self._hover] = ImageTk.PhotoImage(self.render_fn(self._hover))
        self.itemconfigure(self._item, image=self._ph[self._hover])


class ProgressProxy:
    """Lets the old `self.bar.set(x)` calls fill the LAUNCH button instead."""

    def __init__(self, btn):
        self.btn = btn

    def set(self, v):
        v = max(0.0, min(1.0, float(v)))
        self.btn.configure(progress=v if v > 0 else None)


# --- floating dropdown list
_POP = {"tl": None}


def close_popup(*_):
    tl = _POP.get("tl")
    _POP["tl"] = None
    if tl is not None:
        for fn in (tl.grab_release, tl.destroy):
            try:
                fn()
            except Exception:
                pass


def open_popup(widget, values, current, on_pick, max_rows=8):
    close_popup()
    if not values:
        return
    root = widget.winfo_toplevel()
    ROW, M = 34, 16
    n = len(values)
    rows = min(n, max_rows)
    W, H = max(widget.winfo_width(), 200), rows * ROW + 16
    tl = tk.Toplevel(root)
    tl.overrideredirect(True)
    tl.transient(root)
    KEY = "#010101"
    tl.configure(bg=KEY)
    try:
        tl.attributes("-transparentcolor", KEY)
    except Exception:
        pass
    x = widget.winfo_rootx() - M
    y = widget.winfo_rooty() + widget.winfo_height() + 4 - M
    if y + H + 2 * M > tl.winfo_screenheight() - 40:
        y = widget.winfo_rooty() - H - M - 4
    tl.geometry(f"{W + 2 * M}x{H + 2 * M}+{x}+{y}")
    cv = tk.Canvas(tl, width=W + 2 * M, height=H + 2 * M, bg=KEY, highlightthickness=0, bd=0)
    cv.pack()
    cv._ph = ImageTk.PhotoImage(card_image(W, H, 14, M))
    cv.create_image(0, 0, anchor="nw", image=cv._ph)
    start = values.index(current) if current in values else 0
    st = {"off": max(0, min(n - rows, start - rows // 2)), "hov": -1}

    def redraw():
        cv.delete("row")
        for i in range(rows):
            v = values[st["off"] + i]
            y0 = M + 8 + i * ROW
            if i == st["hov"]:
                cv.create_rectangle(M + 8, y0, M + W - 8, y0 + ROW - 2, fill="#1E2735", outline="", tags="row")
            cv.create_text(M + 22, y0 + ROW // 2 - 1, anchor="w", text=str(v), tags="row",
                           font=("Segoe UI Semibold" if v == current else "Segoe UI", 11),
                           fill=ACCENT if v == current else TEXT)

    def row_at(ev):
        yy = ev.y_root - tl.winfo_rooty() - M - 8
        xx = ev.x_root - tl.winfo_rootx()
        i = yy // ROW
        return int(i) if (0 <= i < rows and M <= xx <= M + W) else -1

    def motion(ev):
        i = row_at(ev)
        if i != st["hov"]:
            st["hov"] = i
            redraw()

    def click(ev):
        i = row_at(ev)
        if i >= 0:
            v = values[st["off"] + i]
            close_popup()
            on_pick(v)
        elif not (tl.winfo_rootx() <= ev.x_root < tl.winfo_rootx() + W + 2 * M
                  and tl.winfo_rooty() <= ev.y_root < tl.winfo_rooty() + H + 2 * M):
            close_popup()

    def wheel(ev):
        st["off"] = max(0, min(n - rows, st["off"] + (-1 if ev.delta > 0 else 1)))
        redraw()
    tl.bind("<Motion>", motion)
    tl.bind("<Button-1>", click)
    tl.bind("<MouseWheel>", wheel)
    tl.bind("<Escape>", close_popup)
    redraw()
    _POP["tl"] = tl
    try:
        tl.grab_set()
    except Exception:
        pass
    tl.focus_force()




# ------------------------------------------------------------------ app
class Slate(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(APP_NAME)
        self.geometry("1280x800")
        self.minsize(1120, 720)
        self.configure(fg_color=BG)
        try:
            self.iconbitmap(res("assets/logo.ico"))
        except Exception:
            pass
        self.cfg = load_cfg()
        self.accts = load_accts()
        self._switching = False
        self.init_profiles()
        self.busy = False
        self.login_lock = threading.Lock()
        self.fullscreen = False
        self.page = "home"
        self.tick_ms = 30
        self._browsed, self._max = False, 1
        self.page_no, self.total = 0, 0
        self.news, self.fabric_versions = [], []
        # hero / skin state
        self.skin_sel = self.cfg.get("skin", {"kind": "account"})
        self.custom_skins = [p for p in self.cfg.get("custom_skins", []) if Path(p).exists()]
        self.skin_img = default_skin()
        self.thumbs, self.bodies = {}, {}
        self.bg_pil, self.bg_photo, self.sk_photos = None, None, []
        self.scene_gen = self.skin_gen = 0
        self.cv_w = self.cv_h = 0
        self._rs_job = None
        self.kf, self.last_idx, self._last_t = 0.0, -1, time.perf_counter()
        self.dragging, self.resume_at, self.drag_x, self.drag_k0 = False, 0.0, 0, 0.0

        self.build_sidebar()
        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.pack(side="right", fill="both", expand=True)
        self.pages = {"home": self.build_home(), "profiles": self.build_profiles(),
                      "versions": self.build_versions(),
                      "skins": self.build_skins(), "mods": self.build_mods(),
                      "browse": self.build_browse(), "settings": self.build_settings()}
        self.show("home", animate=False)
        self.bind("<F11>", self.toggle_full)
        self.bind("<Escape>", self.exit_full)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.refresh_acct_ui()
        self.update_chips()
        self.apply_runtime()
        threading.Thread(target=self.load_versions, daemon=True).start()
        threading.Thread(target=self.load_news, daemon=True).start()
        threading.Thread(target=self.load_thumbs, daemon=True).start()
        self.tick()
        self.after(300, self.style_titlebar)

    def style_titlebar(self):
        """Windows 11: colour the title bar to match the app (harmless elsewhere)."""
        if os.name != "nt":
            return
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())

            def rgb(h):
                r, g, b = hex2rgb(h)
                return r | (g << 8) | (b << 16)
            for attr, val in ((20, 1), (35, rgb(BG)), (34, rgb(LINE)), (36, rgb(TEXT))):
                v = ctypes.c_int(val)
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
        except Exception:
            pass

    # ---------- shell
    def build_sidebar(self):
        wrap = ctk.CTkFrame(self, width=92, fg_color=BG, corner_radius=0)
        wrap.pack(side="left", fill="y")
        wrap.pack_propagate(False)
        dock = ctk.CTkFrame(wrap, fg_color=PANEL, corner_radius=28, border_width=1, border_color=LINE)
        dock.pack(fill="both", expand=True, padx=(16, 0), pady=16)
        self.sb = dock
        logo = ctk.CTkImage(Image.open(res("assets/logo.png")), size=(40, 40))
        ctk.CTkLabel(dock, image=logo, text="").pack(pady=(20, 14))
        self.icons = {n: (make_icon(n, MUTED, 78), make_icon(n, "#FFFFFF", 78))
                      for n in ("home", "profiles", "versions", "skins", "mods", "browse", "settings", "full")}
        self.nav = {}
        for key in ("home", "profiles", "versions", "skins", "mods", "browse"):
            b = NavButton(dock, self.icons[key], lambda k=key: self.show(k), bg=PANEL)
            b.pack(pady=1)
            self.nav[key] = b
        b = NavButton(dock, self.icons["settings"], lambda: self.show("settings"), bg=PANEL)
        b.pack(side="bottom", pady=(1, 14))
        self.nav["settings"] = b
        self.full_btn = NavButton(dock, self.icons["full"], self.toggle_full, bg=PANEL)
        self.full_btn.pack(side="bottom", pady=1)

    def show(self, key, animate=True):
        close_popup()
        old, self.page = self.page, key
        for k, b in self.nav.items():
            b.set_active(k == key)
        for k, p in self.pages.items():
            if k != key:
                p.place_forget()
        page = self.pages[key]
        moving = animate and key != old and not self.cfg.get("reduce_motion", False)
        page.place(x=40 if moving else 0, y=0, relwidth=1, relheight=1)
        if moving:
            self.slide(page, 40.0)
        if key == "browse" and not self._browsed:
            self._browsed = True
            self.search(True)
        elif key == "versions":
            self.render_versions()
        elif key == "profiles":
            self.render_profiles()
        elif key == "skins":
            self.render_skin_tiles()

    def new_page(self):
        return ctk.CTkFrame(self.main, fg_color=BG)

    def heading(self, parent, title, sub=None):
        ctk.CTkLabel(parent, text=title, font=(HFONT, 28), text_color=TEXT
                     ).pack(anchor="w", padx=30, pady=(26, 0 if sub else 12))
        if sub:
            ctk.CTkLabel(parent, text=sub, font=("Segoe UI", 12), text_color=MUTED
                         ).pack(anchor="w", padx=31, pady=(2, 12))

    def box(self, parent):
        return ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=16,
                            border_width=1, border_color=LINE)

    # ---------- dialogs & toasts (our own, no native message boxes)
    def dialog(self, title, text, buttons, kind="info"):
        close_popup()
        KEY = "#010101"
        scrim = tk.Toplevel(self)
        scrim.overrideredirect(True)
        scrim.configure(bg="#000000")
        try:
            scrim.attributes("-alpha", 0.55)
        except Exception:
            pass
        scrim.geometry(f"{self.winfo_width()}x{self.winfo_height()}+{self.winfo_rootx()}+{self.winfo_rooty()}")
        scrim.transient(self)
        dlg = tk.Toplevel(self)
        dlg.overrideredirect(True)
        dlg.transient(self)
        dlg.configure(bg=KEY)
        try:
            dlg.attributes("-transparentcolor", KEY)
        except Exception:
            pass
        M, W, pad = 24, 440, 28
        cv = tk.Canvas(dlg, bg=KEY, highlightthickness=0, bd=0, width=W + 2 * M, height=300)
        cv.pack()
        accent = "#E5484D" if kind == "error" else ACCENT
        cv.create_text(M + pad + 36, M + pad + 1, anchor="nw", text=title, fill=TEXT,
                       font=("Segoe UI Semibold", 15))
        body = cv.create_text(M + pad, M + pad + 54, anchor="nw", width=W - 2 * pad, text=text,
                              fill="#B6C2D0", font=("Segoe UI", 11))
        cv.update_idletasks()
        bb = cv.bbox(body)
        th = (bb[3] - bb[1]) if bb else 20
        H = pad + 54 + th + 28 + 38 + pad
        cv.configure(height=H + 2 * M)
        cv._ph = ImageTk.PhotoImage(card_image(W, H, 22, M))
        cv.tag_lower(cv.create_image(0, 0, anchor="nw", image=cv._ph))
        cv.create_oval(M + pad, M + pad + 2, M + pad + 26, M + pad + 28, fill=accent, outline="")
        cv.create_text(M + pad + 13, M + pad + 15, text="!" if kind == "error" else "i", fill="white",
                       font=("Segoe UI Semibold", 12))
        result = {"v": None}

        def close(v=None):
            result["v"] = v
            for fn in (dlg.grab_release, dlg.destroy, scrim.destroy):
                try:
                    fn()
                except Exception:
                    pass
        bx = M + W - pad
        for label, val, style in reversed(buttons):
            bw = max(96, int(text_w(label, 13) + 44))
            prim = style == "primary"
            b = FxButton(cv, ACCENT if prim else PANEL2, ACCENT_HI if prim else LINE, text=label,
                         width=bw, height=38, bg="#10151D", font=(HFONT, 13),
                         command=lambda v=val: close(v))
            cv.create_window(bx - bw - b.pad, M + H - pad - 38 - b.pad, anchor="nw", window=b)
            bx -= bw + 10
        dlg.geometry(f"{W + 2 * M}x{H + 2 * M}+"
                     f"{self.winfo_rootx() + (self.winfo_width() - W - 2 * M) // 2}+"
                     f"{self.winfo_rooty() + (self.winfo_height() - H - 2 * M) // 2}")
        dlg.bind("<Escape>", lambda e: close(None))
        dlg.bind("<Return>", lambda e: close(buttons[-1][1]))
        try:
            dlg.grab_set()
        except Exception:
            pass
        dlg.focus_force()
        self.wait_window(dlg)
        return result["v"]

    def notify(self, kind, text):
        return self.dialog("Something went wrong" if kind == "error" else "Slate Client", text,
                           [("OK", True, "primary")], kind)

    def confirm(self, title, text, yes="Confirm"):
        return bool(self.dialog(title, text, [("Cancel", False, "glass"), (yes, True, "primary")]))

    def toast(self, text):
        try:
            KEY, M, h = "#010101", 20, 46
            w = int(ui_font(15, "semibold").getlength(text)) + 70
            tl = tk.Toplevel(self)
            tl.overrideredirect(True)
            tl.transient(self)
            tl.configure(bg=KEY)
            try:
                tl.attributes("-transparentcolor", KEY)
            except Exception:
                pass
            cv = tk.Canvas(tl, width=w + 2 * M, height=h + 2 * M, bg=KEY, highlightthickness=0, bd=0)
            cv.pack()
            cv._ph = ImageTk.PhotoImage(card_image(w, h, 16, M, fill=(18, 24, 33, 255),
                                                   border=hex2rgb(ACCENT) + (130,)))
            cv.create_image(0, 0, anchor="nw", image=cv._ph)
            cv.create_oval(M + 18, M + h // 2 - 4, M + 26, M + h // 2 + 4, fill=ACCENT, outline="")
            cv.create_text(M + 38, M + h // 2, anchor="w", text=text, fill=TEXT, font=("Segoe UI", 11))
            x = self.winfo_rootx() + self.winfo_width() - w - 2 * M - 10
            y = self.winfo_rooty() + self.winfo_height() - h - 2 * M - 10
            tl.geometry(f"{w + 2 * M}x{h + 2 * M}+{x}+{y}")

            def gone():
                try:
                    tl.destroy()
                except Exception:
                    pass
            self.after(2800, gone)
        except Exception:
            pass

    def popup(self, kind, text):
        self.after(0, lambda: self.notify(kind, text))

    # ---------- home
    def build_home(self):
        f = self.new_page()
        f.grid_columnconfigure(0, weight=1)
        f.grid_rowconfigure(0, weight=1)
        self.cv = tk.Canvas(f, bg=BG, highlightthickness=0, bd=0)
        self.cv.grid(row=0, column=0, padx=(10, 12), pady=18, sticky="nsew")
        self.cv_bg = self.cv.create_image(0, 0, anchor="nw")
        self.cv_skin = self.cv.create_image(0, 0, anchor="nw")
        self.cv.bind("<Configure>", self.on_cv_resize)
        self.cv.bind("<ButtonPress-1>", self.drag_start)
        self.cv.bind("<B1-Motion>", self.drag_move)
        self.cv.bind("<ButtonRelease-1>", self.drag_end)

        self.greet = CvText(self.cv, "Welcome", ("Segoe UI Semibold", 19), TEXT, "nw")
        self.chips = []
        widths = (86, 78, 96)
        for i, wd in enumerate(widths):
            c = FxButton(self.cv, PANEL, PANEL2, text="", width=wd, height=28, style="chip",
                         font=("Segoe UI", 10), bg=TOP_BG)
            c.place(x=28 + sum(widths[:i]) + 8 * i, y=66)
            self.chips.append(c)
        self.acct_menu = GSelect(self.cv, values=["Sign in with Microsoft"], width=230, height=40,
                                 font=(HFONT, 13), bg=TOP_BG, command=self.on_acct_pick)
        self.acct_menu.place(relx=1.0, x=-22, y=18, anchor="ne")
        self.hint = CvText(self.cv, "Drag the character to rotate", ("Segoe UI", 10), MUTED, "sw")

        self.launch_btn = FxButton(self.cv, ACCENT, ACCENT_HI, text="LAUNCH", width=270, height=58,
                                   pad=22, font=(HFONT, 19), bg=BOT_BG, command=self.play)
        self.launch_btn.place(relx=0.5, x=-99, rely=1.0, y=-36, anchor="s")
        # the Minecraft version now belongs to the active profile; this select only holds it
        self.version = GSelect(self.cv, values=["loading..."], width=140, height=58,
                               font=(HFONT, 15), bg=BOT_BG, command=self.on_version)
        self.profile_menu = GSelect(self.cv, values=["Main"], width=190, height=58,
                                    font=(HFONT, 14), bg=BOT_BG, command=self.on_profile_pick)
        self.profile_menu.place(relx=0.5, x=147, rely=1.0, y=-58, anchor="s")
        self.status = CvText(self.cv, "Fabric  +  performance mods", ("Segoe UI", 10), MUTED, "s",
                             width=520, justify="center")
        self.bar = ProgressProxy(self.launch_btn)
        self.hero_widgets = [*self.chips, self.acct_menu, self.launch_btn, self.profile_menu]

        right = ctk.CTkFrame(f, fg_color="transparent", width=360)
        right.grid(row=0, column=1, padx=(0, 18), pady=18, sticky="ns")
        right.pack_propagate(False)
        qa = ctk.CTkFrame(right, fg_color="transparent")
        qa.pack(side="bottom", fill="x", pady=(10, 0))
        qa.grid_columnconfigure((0, 1), weight=1)
        FxButton(qa, PANEL, PANEL2, text="Core mods", width=168, height=40, font=("Segoe UI Semibold", 12),
                 command=lambda: self.show("mods")).grid(row=0, column=0, sticky="w")
        FxButton(qa, PANEL, PANEL2, text="Game folder", width=168, height=40, font=("Segoe UI Semibold", 12),
                 command=lambda: open_path(ROOT)).grid(row=0, column=1, sticky="e")
        self.qa = qa
        self.discord_btn = FxButton(right, "#4752C4", "#5865F2", text="Join our Discord", width=300,
                                    height=42, font=(HFONT, 13), command=self.open_discord)
        self.refresh_discord()
        self.signin_card = self.box(right)
        self.signin_card.pack(fill="x", pady=(0, 14))
        ctk.CTkLabel(self.signin_card, text="Sign in to play", font=(HFONT, 17), text_color=TEXT
                     ).pack(anchor="w", padx=20, pady=(18, 0))
        ctk.CTkLabel(self.signin_card, text="Use the Microsoft account that owns Minecraft Java "
                     "Edition.", text_color=MUTED, font=("Segoe UI", 11), wraplength=290,
                     justify="left").pack(anchor="w", padx=20, pady=(2, 0))
        FxButton(self.signin_card, ACCENT, ACCENT_HI, text="Sign in with Microsoft", width=280,
                 height=44, font=(HFONT, 14), command=self.add_account_click
                 ).pack(pady=(10, 10))
        self.news_hdr = ctk.CTkLabel(right, text="What's new in Minecraft", font=(HFONT, 17),
                                     text_color=TEXT)
        self.news_hdr.pack(anchor="w", padx=6, pady=(0, 6))
        self.news_box = SFrame(right, fg_color="transparent")
        self.news_box.pack(fill="both", expand=True)
        return f

    def after_scene(self):
        """Bake the scene behind every floating hero widget so their soft edges blend in."""
        if self.bg_pil is None:
            return
        try:
            self.update_idletasks()
        except Exception:
            pass
        for wdg in self.hero_widgets:
            try:
                x, y, w_, h_ = wdg.winfo_x(), wdg.winfo_y(), wdg.winfo_width(), wdg.winfo_height()
                if w_ > 4 and h_ > 4:
                    wdg.set_backdrop(self.bg_pil.crop((x, y, x + w_, y + h_)).convert("RGBA"))
            except Exception:
                pass

    def layout_hero(self, w, h):
        self.greet.move(28, 22)
        self.hint.move(28, h - 22)
        self.status.move(w / 2, h - 18)

    def on_version(self, v):
        self.update_chips()
        self.sync_cfg()

    def update_chips(self):
        n = sum(1 for v in getattr(self, "mod_vars", {}).values() if v.get()) \
            or sum(1 for m in MODS.values() if m[2])
        ver = self.version.get()
        vals = ["Fabric", ver if ver != "loading..." else "...", f"{n} mods"]
        for c, t in zip(self.chips, vals):
            c.configure(text=t)
        if not self.busy:
            self.status.configure(text=f"{self.profile()['name']}  -  Fabric {'' if ver == 'loading...' else ver}".rstrip())

    def refresh_acct_ui(self):
        accts = list(self.accts["accounts"].values())
        if accts and not self.active():
            self.accts["active"] = accts[0]["id"]
        a = self.active()
        h = time.localtime().tm_hour
        part = "morning" if h < 12 else "afternoon" if h < 18 else "evening"
        if accts:
            self.acct_menu.configure(values=[x["name"] for x in accts]
                                     + ["Add account...", "Remove this account..."])
            self.acct_menu.set(a["name"])
            self.greet.configure(text=f"Good {part}, {a['name']}")
            self.signin_card.pack_forget()                 # no login card once you're signed in
        else:
            self.acct_menu.configure(values=["Sign in with Microsoft"])
            self.acct_menu.set("Not signed in")
            self.greet.configure(text=f"Good {part}")
            self.signin_card.pack(fill="x", pady=(0, 14), before=self.news_hdr)
        if self.skin_sel.get("kind") == "account":
            self.load_selected_skin()
        if a:
            threading.Thread(target=lambda: (self.load_my_thumb(),
                                             self.after(0, self.render_skin_tiles)),
                             daemon=True).start()

    # ---------- news cards (Mojang's public launcher feed)
    def load_news(self):
        self.news = fetch_news()
        self.after(0, self.render_news)
        self.after(0, self.render_versions)

    def load_tile_images(self, pending, size):
        for tile, st, url in pending:
            img = cached_image(url, size)
            if img is not None:
                st["img"] = img
                self.after(0, tile.refresh)

    def render_news(self):
        for w in self.news_box.winfo_children():
            w.destroy()
        if not self.news:
            ctk.CTkLabel(self.news_box, text="News unavailable right now.", text_color=MUTED,
                         font=("Segoe UI", 12)).pack(pady=20)
            return
        pending = []
        for it in self.news[:8]:
            st = {"img": None}
            release = it["type"] == "release"
            tag = "RELEASE" if release else "SNAPSHOT"
            title = it["title"].replace("Minecraft: Java Edition", "Minecraft")
            tile = ImageTile(self.news_box, 322, 130,
                             lambda hv, st=st, t=title, g=tag: draw_news_card(322, 130, st["img"], t, g, hv),
                             command=(lambda v=it["version"]: self.pick_version(v, go_home=False)) if release else None,
                             bg=BG)
            tile.pack(pady=6, padx=(0, 6))
            if it["image"]:
                pending.append((tile, st, it["image"]))
        threading.Thread(target=self.load_tile_images, args=(pending, 380), daemon=True).start()

    # ---------- versions page
    def build_versions(self):
        f = self.new_page()
        self.heading(f, "Versions", "Pick what to play. Fabric and your mods are set up for you.")
        self.ver_box = SFrame(f, fg_color=BG)
        self.ver_box.pack(fill="both", expand=True, padx=22, pady=(0, 16))
        return f

    def render_versions(self):
        for w in self.ver_box.winfo_children():
            w.destroy()
        cur = self.version.get()
        tiles = [n for n in self.news if n["type"] == "release"][:12]
        if not tiles and self.fabric_versions:
            tiles = [{"title": f"Minecraft {v}", "version": v, "image": None}
                     for v in self.fabric_versions[:12]]
        if not tiles:
            ctk.CTkLabel(self.ver_box, text="Loading versions...", text_color=MUTED).pack(pady=30)
            return
        pending = []
        for i, it in enumerate(tiles):
            v, st = it["version"], {"img": None}
            ok = (not self.fabric_versions) or v in self.fabric_versions
            state = "selected" if v == cur else ("normal" if ok else "locked")
            title = it["title"].replace("Minecraft: Java Edition", "Minecraft")
            tile = ImageTile(self.ver_box, 196, 252,
                             lambda hv, st=st, t=title, s=state: draw_version_tile(196, 252, st["img"], t, s, hv),
                             command=(lambda v=v: self.pick_version(v)) if state == "normal" else None, bg=BG)
            tile.grid(row=i // 4, column=i % 4, padx=8, pady=8)
            if it.get("image"):
                pending.append((tile, st, it["image"]))
        threading.Thread(target=self.load_tile_images, args=(pending, 380), daemon=True).start()

    # ---------- skins page
    def build_skins(self):
        f = self.new_page()
        self.heading(f, "Skins", "Your selection shows on the Home screen. Drag the character to look around.")
        bar = ctk.CTkFrame(f, fg_color="transparent")
        bar.pack(fill="x", padx=28, pady=(0, 6))
        FxButton(bar, ACCENT, ACCENT_HI, text="Import .png", width=130, height=38,
                 font=(HFONT, 13), command=self.import_skin).pack(side="left")
        FxButton(bar, PANEL2, LINE, text="Apply to my account", width=180, height=38,
                 font=(HFONT, 13), command=self.apply_skin_account).pack(side="left", padx=4)
        FxButton(bar, PANEL2, "#E5484D", text="Remove custom skin", width=170, height=38,
                 font=(HFONT, 13), command=self.remove_custom_skin).pack(side="left")
        ctk.CTkLabel(f, text="Selecting a skin is a preview. \"Apply to my account\" makes other "
                     "players see it too.", text_color=MUTED, font=("Segoe UI", 11)
                     ).pack(anchor="w", padx=31)
        self.skin_box = SFrame(f, fg_color=BG)
        self.skin_box.pack(fill="both", expand=True, padx=22, pady=(8, 16))
        return f

    def render_skin_tiles(self):
        for w in self.skin_box.winfo_children():
            w.destroy()
        tiles = []
        if self.active():
            tiles.append(({"kind": "account"}, "My skin", "__me__"))
        for label, name in PRESETS:
            tiles.append(({"kind": "preset", "name": name}, label, name))
        for i, p in enumerate(self.custom_skins):
            tiles.append(({"kind": "file", "path": p}, f"Custom {i + 1}", p))
        for i, (sel, label, key) in enumerate(tiles):
            body, selected = self.bodies.get(key), sel == self.skin_sel
            ImageTile(self.skin_box, 150, 230,
                      lambda hv, b=body, l=label, s=selected: draw_skin_tile(150, 230, b, l, s, hv),
                      command=lambda s=sel: self.choose_skin(s), bg=BG
                      ).grid(row=i // 5, column=i % 5, padx=8, pady=8)
        n = len(tiles)
        ImageTile(self.skin_box, 150, 230, lambda hv: draw_import_tile(150, 230, hv),
                  command=self.import_skin, bg=BG).grid(row=n // 5, column=n % 5, padx=8, pady=8)

    # ---------- launch button state
    def set_busy(self, busy):
        self.busy = busy
        self.launch_btn.configure(text="WORKING..." if busy else "LAUNCH", busy=busy)
        if not busy:
            self.launch_btn.configure(progress=None)



    def slide(self, page, off):
        if self.pages.get(self.page) is not page:
            return
        off *= 0.55
        if off < 1:
            page.place(x=0, y=0, relwidth=1, relheight=1)
            return
        page.place(x=int(off), y=0, relwidth=1, relheight=1)
        self.after(16, lambda: self.slide(page, off))

    def toggle_full(self, e=None):
        self.fullscreen = not self.fullscreen
        self.attributes("-fullscreen", self.fullscreen)

    def exit_full(self, e=None):
        if self.fullscreen:
            self.fullscreen = False
            self.attributes("-fullscreen", False)


    def click_all(self, widget, cb):
        widget.bind("<Button-1>", lambda e: cb(), add="+")
        for c in widget.winfo_children():
            self.click_all(c, cb)

    def on_cv_resize(self, e):
        w, h = e.width, e.height
        if w >= 200 and h >= 200:
            self.layout_hero(w, h)
        if w < 400 or h < 400 or (w, h) == (self.cv_w, self.cv_h):
            return
        self.cv_w, self.cv_h = w, h
        if self._rs_job:
            self.after_cancel(self._rs_job)
        self._rs_job = self.after(250, lambda: self.build_scene(True))

    def build_skin_frames(self):
        self.build_scene(False)

    def build_scene(self, new_bg):
        self._rs_job = None
        w, h = self.cv_w, self.cv_h
        if h < 400:
            return
        self.scene_gen += 1
        gen = self.scene_gen
        skin = self.skin_img.copy()
        S, feet = scene_layout(w, h)
        old_bg = self.bg_pil if (not new_bg and self.bg_pil is not None
                                 and self.bg_pil.size == (w, h)) else None

        def work():
            try:
                bg = old_bg if old_bg is not None else make_scene(w, h)
                K, ss = QUALITY.get(self.cfg.get("quality", "Balanced"), (72, 2))
                patches, pos = build_patches(render_skin(skin, S, K=K, ss=ss), bg, w, S, feet)
            except Exception:
                APP_LOG.write_text(traceback.format_exc())
                return
            self.after(0, lambda: self.install_scene(bg, patches, pos, gen, old_bg is None))
        threading.Thread(target=work, daemon=True).start()

    def install_scene(self, bg, patches, pos, gen, bg_changed):
        if gen != self.scene_gen or not patches:
            return
        if bg_changed:
            self.bg_pil = bg
            self.bg_photo = ImageTk.PhotoImage(bg)
            self.cv.itemconfigure(self.cv_bg, image=self.bg_photo)
            self.after_scene()
        self.sk_photos = [ImageTk.PhotoImage(p) for p in patches]
        self.cv.coords(self.cv_skin, pos[0], pos[1])
        self.last_idx = -1
        self.cv.itemconfigure(self.cv_skin, image=self.sk_photos[int(self.kf) % len(self.sk_photos)])

    def drag_start(self, e):
        self.dragging, self.drag_x, self.drag_k0 = True, e.x, self.kf

    def drag_move(self, e):
        if self.dragging and self.sk_photos:
            self.kf = (self.drag_k0 + (e.x - self.drag_x) / 4.0) % len(self.sk_photos)

    def drag_end(self, e):
        self.dragging = False
        self.resume_at = time.time() + 1.5

    def tick(self):
        now = time.perf_counter()
        dt = min(now - self._last_t, 0.1)
        self._last_t = now
        try:
            n = len(self.sk_photos)
            if self.page == "home" and n:
                if not self.dragging and time.time() >= self.resume_at and self.anim_var.get():
                    self.kf = (self.kf + dt * n / 8.0) % n          # one full turn every 8 s
                idx = int(self.kf) % n
                if idx != self.last_idx:
                    self.last_idx = idx
                    self.cv.itemconfigure(self.cv_skin, image=self.sk_photos[idx])
        except Exception:
            pass
        self.after(self.tick_ms, self.tick)

    def pick_version(self, v, go_home=True):
        if self.fabric_versions and v not in self.fabric_versions:
            self.toast(f"Minecraft {v} isn't available for Fabric yet")
            return
        self.version.set(v)
        self.profile()["version"] = v
        self.save_cfg()
        self.refresh_profile_menu()
        self._browsed = False
        self.update_chips()
        self.sync_cfg()
        self.toast(f"{self.profile()['name']} now uses Minecraft {v}")
        if go_home:
            self.show("home")

    def save_cfg(self):
        try:
            CFG.write_text(json.dumps(self.cfg))
        except Exception:
            pass

    def load_thumbs(self):
        for label, name in PRESETS:
            img = get_preset(name)
            if img is not None:
                self.bodies[name] = body_icon(img)
        for p in self.custom_skins:
            try:
                self.bodies[p] = body_icon(normalize_skin(Image.open(p)))
            except Exception:
                pass
        self.load_my_thumb()
        self.after(0, self.render_skin_tiles)

    def load_my_thumb(self):
        a = self.active()
        if a:
            img = fetch_skin_png(a["name"], a["id"])
            if img is not None:
                self.bodies["__me__"] = body_icon(img)

    def choose_skin(self, sel):
        self.skin_sel = sel
        self.cfg["skin"] = sel
        self.save_cfg()
        self.render_skin_tiles()
        self.load_selected_skin()

    def load_selected_skin(self):
        sel = dict(self.skin_sel)

        def work():
            img = None
            try:
                if sel.get("kind") == "account":
                    a = self.active()
                    if a:
                        img = fetch_skin_png(a["name"], a["id"])
                        if img is not None:
                            self.bodies["__me__"] = body_icon(img)
                elif sel.get("kind") == "preset":
                    img = get_preset(sel["name"])
                elif sel.get("kind") == "file":
                    img = normalize_skin(Image.open(sel["path"]))
            except Exception:
                img = None
            self.after(0, lambda: self.set_skin(img if img is not None else default_skin()))
        threading.Thread(target=work, daemon=True).start()

    def set_skin(self, img):
        self.skin_img = img
        self.build_skin_frames()

    def import_skin(self):
        path = filedialog.askopenfilename(title="Choose a skin (.png)",
                                          filetypes=[("PNG skin", "*.png")])
        if not path:
            return
        try:
            im = Image.open(path)
            if im.width != 64 or im.height not in (32, 64):
                raise ValueError("A Minecraft skin must be a 64x64 (or 64x32) pixel PNG.")
            dest = SKIN_DIR / f"custom_{int(time.time())}.png"
            im.convert("RGBA").save(dest)
        except Exception as e:
            self.notify("error", str(e))
            return
        key = str(dest)
        self.custom_skins.append(key)
        self.cfg["custom_skins"] = self.custom_skins
        self.bodies[key] = body_icon(normalize_skin(Image.open(dest)))
        self.choose_skin({"kind": "file", "path": key})

    def remove_custom_skin(self):
        if self.skin_sel.get("kind") != "file":
            self.notify("info", "Select one of your custom skins first.")
            return
        p = self.skin_sel["path"]
        if p in self.custom_skins:
            self.custom_skins.remove(p)
            self.cfg["custom_skins"] = self.custom_skins
        try:
            Path(p).unlink()
        except Exception:
            pass
        self.choose_skin({"kind": "account"} if self.active() else {"kind": "preset", "name": "MHF_Steve"})

    def apply_skin_account(self):
        if not self.active():
            self.notify("info", "Sign in first, then you can apply a skin.")
            return
        if self.skin_sel.get("kind") == "account":
            self.notify("info", "That already is your account's skin. "
                                "Pick another one first.")
            return
        img, slim = self.skin_img.copy(), is_slim(self.skin_img)

        def work():
            try:
                s = self.ensure_session()
                if not s:
                    return
                buf = io.BytesIO()
                img.save(buf, "PNG")
                r = requests.post("https://api.minecraftservices.com/minecraft/profile/skins",
                                  headers={"Authorization": f"Bearer {s['access_token']}"},
                                  data={"variant": "slim" if slim else "classic"},
                                  files={"file": ("skin.png", buf.getvalue(), "image/png")},
                                  timeout=30)
                if r.status_code == 200:
                    self.popup("info", "Skin updated! It shows in-game after your next launch "
                                       "(it can take a minute to appear for others).")
                    self.after(0, lambda: self.choose_skin({"kind": "account"}))
                else:
                    self.popup("error", f"Could not change the skin ({r.status_code}).\n{r.text[:200]}")
            except Exception as e:
                self.popup("error", f"Could not change the skin:\n{e}")
        threading.Thread(target=work, daemon=True).start()

    def active(self):
        return self.accts["accounts"].get(self.accts.get("active"))

    def save_accts(self):
        ACCTS.write_text(json.dumps(self.accts))

    def store(self, s, make_active=True):
        self.accts["accounts"][s["id"]] = s
        if make_active:
            self.accts["active"] = s["id"]
        self.save_accts()

    def on_acct_pick(self, choice):
        a = self.active()
        self.acct_menu.set(a["name"] if a else "Not signed in")
        if choice in ("Add account...", "Sign in with Microsoft"):
            self.add_account_click()
        elif choice == "Remove this account...":
            self.remove_account()
        else:
            for aid, acc in self.accts["accounts"].items():
                if acc["name"] == choice and aid != self.accts.get("active"):
                    self.accts["active"] = aid
                    self.save_accts()
                    self.refresh_acct_ui()
                    self.toast(f"Switched to {choice}")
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
        if not self.confirm(
                "Remove account",
                f"Remove {a['name']} from Slate?\nThis only signs it out of the launcher."):
            return
        self.accts["accounts"].pop(a["id"], None)
        self.accts["active"] = next(iter(self.accts["accounts"]), None)
        self.save_accts()
        self.refresh_acct_ui()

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
                        b"<body style='background:#0B0E13;color:#2BA6F5;font-family:"
                        b"sans-serif;text-align:center;padding-top:20vh'><h1>Slate Client"
                        b"</h1><p style='color:#E8EDF3'>Signed in! You can close this tab "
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


    def build_mods(self):
        f = self.new_page()
        self.heading(f, "Core mods", "Installed automatically on every launch while switched on")
        sc = SFrame(f, fg_color=BG)
        sc.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        saved = self.profile().get("mods", {})
        self.mod_vars = {}
        group = None
        for slug, (name, desc, default, grp) in MODS.items():
            if grp != group:
                group = grp
                ctk.CTkLabel(sc, text=grp.upper(), font=("Segoe UI Semibold", 11),
                             text_color=MUTED).pack(anchor="w", padx=14, pady=(14, 2))
            row = self.box(sc)
            row.pack(fill="x", pady=3, padx=8)
            add_hover(row)
            var = ctk.BooleanVar(value=saved.get(slug, default))
            self.mod_vars[slug] = var
            var.trace_add("write", lambda *a: (self.update_chips(), self.save_profile_mods()))
            GSwitch(row, text="", variable=var, width=46, progress_color=ACCENT
                          ).pack(side="left", padx=16, pady=12)
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left")
            ctk.CTkLabel(col, text=name, text_color=TEXT, font=(HFONT, 14)).pack(anchor="w")
            ctk.CTkLabel(col, text=desc, text_color=MUTED, font=("Segoe UI", 11)).pack(anchor="w")
        return f

    def build_browse(self):
        f = self.new_page()
        self.heading(f, "Browse", "Everything on Modrinth: mods, resource packs and shaders")
        top = ctk.CTkFrame(f, fg_color="transparent")
        top.pack(fill="x", padx=28)
        self.kind = GSegment(
            top, values=["Mods", "Resource Packs", "Shaders", "Installed"], fg_color=PANEL,
            selected_color=LINE, selected_hover_color=LINE, unselected_color=PANEL,
            unselected_hover_color=PANEL2, text_color=TEXT, command=self.on_kind)
        self.kind.set("Mods")
        self.kind.pack(side="left")
        FxButton(top, ACCENT, ACCENT_HI, text="Add files", width=116, height=32, pad=8,
                 font=("Segoe UI Semibold", 12), command=self.add_from_files).pack(side="right", padx=(10, 0))
        FxButton(top, ACCENT_DK, ACCENT, text="Search", width=90, height=30, corner_radius=8,
                 text_color=TEXT, command=lambda: self.search(True)).pack(side="right")
        self.q = ctk.CTkEntry(top, placeholder_text="Search...", width=250, height=30,
                              corner_radius=8, fg_color=PANEL, border_color=LINE)
        self.q.pack(side="right", padx=10)
        self.q.bind("<Return>", lambda e: self.search(True))

        r2 = ctk.CTkFrame(f, fg_color="transparent")
        r2.pack(fill="x", padx=28, pady=(8, 0))
        menu = dict(height=34, corner_radius=8, fg_color=PANEL2, button_color=LINE,
                    button_hover_color=ACCENT_DK, dropdown_fg_color=PANEL,
                    dropdown_hover_color=PANEL2, text_color=TEXT)
        self.sort_menu = GSelect(r2, values=list(SORTS), width=150,
                                           command=lambda _: self.search(True), **menu)
        self.sort_menu.set("Most downloaded")
        self.sort_menu.pack(side="left")
        self.cat_map = {}
        self.cat_menu = GSelect(r2, values=["All categories"], width=170,
                                          command=lambda _: self.search(True), **menu)
        self.cat_menu.pack(side="left", padx=8)
        self.match_var = ctk.BooleanVar(value=True)
        GSwitch(r2, text="Match my game version", variable=self.match_var,
                      progress_color=ACCENT, text_color=MUTED, font=("Segoe UI", 11),
                      command=lambda: self.search(True)).pack(side="left", padx=10)

        ctk.CTkLabel(r2, text="Add your own .jar mods and .zip packs with Add files. Only add files you trust.",
                     text_color=MUTED, font=("Segoe UI", 11)).pack(side="right")
        self.trend_hdr = ctk.CTkLabel(f, text="Trending", font=(HFONT, 15), text_color=TEXT)
        self.trend = SFrame(f, orientation="horizontal", height=178,
                                            fg_color="transparent")
        self.trend_hdr.pack(anchor="w", padx=30, pady=(10, 0))
        self.trend.pack(fill="x", padx=20)
        self.results = SFrame(f, fg_color=BG)
        self.results.pack(fill="both", expand=True, padx=20, pady=8)
        pg = ctk.CTkFrame(f, fg_color="transparent")
        pg.pack(fill="x", padx=28, pady=(0, 12))
        self.prev_btn = FxButton(pg, PANEL2, LINE, text="<", width=40, height=28, corner_radius=8,
                                 text_color=TEXT, command=lambda: self.page_move(-1))
        self.prev_btn.pack(side="left")
        self.page_lbl = ctk.CTkLabel(pg, text="", text_color=MUTED, font=("Segoe UI", 11))
        self.page_lbl.pack(side="left", padx=12)
        self.next_btn = FxButton(pg, PANEL2, LINE, text=">", width=40, height=28, corner_radius=8,
                                 text_color=TEXT, command=lambda: self.page_move(1))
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
        ptype, cat = KINDS.get(value, "mod"), self.cat_map.get(self.cat_menu.get())
        query, match = self.q.get(), self.match_var.get()
        try:
            hits, total = self.modrinth(ptype, query, SORTS.get(self.sort_menu.get(), "downloads"), cat,
                                        self.page_no * 20, 20, match)
        except Exception as e:
            self.after(0, lambda: self.show_msg(f"Search failed: {e}"))
            return
        self.total = total
        self.after(0, lambda: self.render_hits(hits, ptype))
        if self.page_no == 0 and not query:
            try:
                th, _ = self.modrinth(ptype, "", "follows", cat, 0, 10, match)
            except Exception:
                th = []
            self.after(0, lambda: self.render_trending(th, ptype))
        else:
            self.after(0, lambda: self.set_trending_visible(False))

    def set_trending_visible(self, show):
        if show:
            self.trend_hdr.pack(anchor="w", padx=30, pady=(10, 0), before=self.results)
            self.trend.pack(fill="x", padx=20, before=self.results)
        else:
            self.trend_hdr.pack_forget()
            self.trend.pack_forget()

    def render_trending(self, hits, ptype):
        for w in self.trend.winfo_children():
            w.destroy()
        self.set_trending_visible(bool(hits))
        icons = []
        for h in hits:
            card = self.box(self.trend)
            card.pack(side="left", padx=6, pady=4)
            add_hover(card)
            ic = ctk.CTkLabel(card, text="", width=56, height=56, fg_color=PANEL2, corner_radius=8)
            ic.pack(padx=14, pady=(12, 4))
            icons.append((ic, h.get("icon_url"), 56))
            ctk.CTkLabel(card, text=h["title"][:20], text_color=TEXT, font=(HFONT, 12),
                         width=140).pack()
            ctk.CTkLabel(card, text=f"{short(h.get('downloads', 0))} downloads", text_color=MUTED,
                         font=("Segoe UI", 10)).pack()
            btn = FxButton(card, ACCENT_DK, ACCENT, text="Install", width=110, height=28,
                           corner_radius=8, text_color=TEXT, font=("Segoe UI", 12))
            btn.configure(command=lambda b=btn, s=h["slug"]: self.install(s, ptype, b))
            btn.pack(pady=(6, 12))
        threading.Thread(target=self.load_icons, args=(icons,), daemon=True).start()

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
        self.page_lbl.configure(text=f"Page {self.page_no + 1} of {pages}   -   {self.total:,} results")
        self.prev_btn.configure(state="normal" if self.page_no > 0 else "disabled")
        self.next_btn.configure(state="normal" if self.page_no + 1 < pages else "disabled")
        if not hits:
            ctk.CTkLabel(self.results, text="No results. Try turning off \"Match my game version\" "
                                            "or pick another category.", text_color=MUTED,
                         font=("Segoe UI", 13)).pack(pady=40)
            return
        if ptype == "shader":
            ctk.CTkLabel(self.results, text="Shaders need the Iris mod. Slate switches it on for "
                                            "you when you install one.", text_color=MUTED,
                         font=("Segoe UI", 11)).pack(anchor="w", padx=12, pady=(0, 4))
        icons = []
        for h in hits:
            row = self.box(self.results)
            row.pack(fill="x", pady=4, padx=8)
            add_hover(row)
            ic = ctk.CTkLabel(row, text="", width=52, height=52, fg_color=PANEL2, corner_radius=8)
            ic.pack(side="left", padx=12, pady=12)
            icons.append((ic, h.get("icon_url"), 52))
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(col, text=h["title"], text_color=TEXT, font=(HFONT, 14)).pack(anchor="w")
            cats = ", ".join(h.get("display_categories", [])[:2]).replace("-", " ")
            ctk.CTkLabel(col, text=f"by {h.get('author', '?')}   {short(h.get('downloads', 0))} downloads"
                                   + (f"   {cats}" if cats else ""),
                         text_color=ACCENT, font=("Segoe UI", 10)).pack(anchor="w")
            ctk.CTkLabel(col, text=h["description"][:90], text_color=MUTED,
                         font=("Segoe UI", 11)).pack(anchor="w")
            btn = FxButton(row, ACCENT_DK, ACCENT, text="Install", width=96, height=34,
                           corner_radius=8, text_color=TEXT)
            btn.configure(command=lambda b=btn, s=h["slug"]: self.install(s, ptype, b))
            btn.pack(side="right", padx=14)
        threading.Thread(target=self.load_icons, args=(icons,), daemon=True).start()

    def load_icons(self, icons):
        for lbl, url, size in icons:
            if not url:
                continue
            img = cached_image(url, size)
            if img is None:
                continue
            ci = ctk.CTkImage(img, size=(size, size))
            self.after(0, lambda l=lbl, c=ci: safe(l, image=c))

    def render_installed(self):
        self.set_trending_visible(False)
        for w in self.results.winfo_children():
            w.destroy()
        self.page_lbl.configure(text="")
        safe(self.prev_btn, state="disabled")
        safe(self.next_btn, state="disabled")
        mc = self.profile()["name"]
        base = self.game_dir()
        found = False
        for label, folder in (("MODS", "mods"), ("RESOURCE PACKS", "resourcepacks"),
                              ("SHADERS", "shaderpacks")):
            d = base / folder
            files = sorted(p for p in d.glob("*") if not p.name.startswith(".")) if d.exists() else []
            if not files:
                continue
            found = True
            ctk.CTkLabel(self.results, text=label, font=("Segoe UI Semibold", 11),
                         text_color=MUTED).pack(anchor="w", padx=14, pady=(10, 2))
            for p in files:
                row = self.box(self.results)
                row.pack(fill="x", pady=3, padx=8)
                add_hover(row)
                managed = p.name.startswith("slate-")
                size = p.stat().st_size / 1e6 if p.is_file() else 0
                name = p.name.split("--", 1)[-1] if managed else p.name
                ctk.CTkLabel(row, text=name[:60], text_color=TEXT,
                             font=(HFONT, 12)).pack(side="left", padx=14, pady=12)
                ctk.CTkLabel(row, text=f"{size:.1f} MB" if size else "", text_color=MUTED,
                             font=("Segoe UI", 10)).pack(side="left")
                if managed:
                    ctk.CTkLabel(row, text="core mod, manage it in Core mods", text_color=MUTED,
                                 font=("Segoe UI", 10)).pack(side="right", padx=14)
                else:
                    FxButton(row, PANEL2, DANGER, text="Delete", width=70, height=28,
                             corner_radius=8, text_color=TEXT,
                             command=lambda p=p, r=row: self.delete_file(p, r)
                             ).pack(side="right", padx=14)
        if not found:
            ctk.CTkLabel(self.results, text=f"Nothing installed yet in {mc}.", text_color=MUTED,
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
            folder = self.game_dir() / FOLDERS[ptype]
            folder.mkdir(parents=True, exist_ok=True)
            try:
                ok = self.fetch_file(slug, mc, folder, loader=(ptype == "mod"),
                                     strict=(ptype == "mod"))
            except Exception:
                ok = False
            if ok and ptype == "shader":
                self.after(0, self.need_iris)
            self.after(0, lambda: safe(btn, text="Installed" if ok else "Unavailable",
                                       state="disabled" if ok else "normal"))
        threading.Thread(target=work, daemon=True).start()

    def need_iris(self):
        for slug in ("iris", "sodium"):
            if slug in self.mod_vars:
                self.mod_vars[slug].set(True)
        self.toast("Shader installed. Iris is switched on in Core mods.")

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



    def load_versions(self):
        try:
            vs = mll.fabric.get_stable_minecraft_versions()
        except Exception as e:
            self.say(f"Version list failed: {e}")
            return
        self.fabric_versions = list(vs)

        def apply():
            self.version.configure(values=vs)
            p = self.profile()
            if not p.get("version"):
                p["version"] = self.cfg.get("version") or (vs[0] if vs else "")
                self.save_cfg()
            self.version.set(p["version"] or (vs[0] if vs else ""))
            self.cfg["version"] = self.version.get()
            self.refresh_profile_menu()
            self.render_versions()
            self.update_chips()
        self.after(0, apply)


    def play(self):
        if self.busy or self.version.get() == "loading...":
            return
        self.set_busy(True)
        self.sync_cfg()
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
            self.after(0, self.on_game_started)
        except Exception as e:
            APP_LOG.write_text(traceback.format_exc())
            self.say(f"Error: {str(e)[:120]}")
            self.popup("error", str(e))
        finally:
            self.after(0, lambda: self.set_busy(False))

    def on_game_started(self):
        mode = self.cfg.get("close", "Keep launcher open")
        if mode == "Minimize launcher":
            self.iconify()
        elif mode == "Close launcher":
            self.quit_app()

    def find_java(self, mc, cb):
        custom = (self.cfg.get("java_path") or "").strip()
        if self.cfg.get("java_custom") and custom:
            if Path(custom).exists():
                return custom
            raise RuntimeError(f"The Java you chose can't be found:\n{custom}\n\n"
                               "Fix it in Settings > Java & Memory or turn off \"Use my own Java\".")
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
        prof = self.profile()
        mc = prof["version"]
        game_dir = self.game_dir()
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

        ram_mb = int(self.cfg.get("ram_mb") or int(self.cfg.get("ram", 4)) * 1024)
        jvm = [f"-Xmx{ram_mb}M", f"-Xms{min(1024, ram_mb)}M"] + (JVM_FLAGS if self.cfg.get("flags", True) else [])
        extra = (self.cfg.get("jvm_args") or "").strip()
        if extra:
            jvm += shlex.split(extra, posix=(os.name != "nt"))
        opts = {"executablePath": java, "jvmArguments": jvm,
                "gameDirectory": str(game_dir), "launcherName": APP_NAME,
                "launcherVersion": APP_VERSION, "username": s["name"], "uuid": s["id"],
                "token": s["access_token"]}
        size = self.cfg.get("size", "Default")
        rw = rh = ""
        if size == "Custom":
            rw, rh = str(self.cfg.get("res_w", "")).strip(), str(self.cfg.get("res_h", "")).strip()
        elif "x" in size:
            rw, rh = size.split("x")
        if rw.isdigit() and rh.isdigit():
            opts.update(customResolution=True, resolutionWidth=rw, resolutionHeight=rh)
        srv = (self.cfg.get("server") or "").strip()
        if srv:
            host, _, port = srv.partition(":")
            opts["server"] = host
            if port.isdigit():
                opts["port"] = port
        cmd = mll.command.get_minecraft_command(vid, str(ROOT), opts)
        if self.cfg.get("fullscreen"):
            cmd.append("--fullscreen")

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
        prof["last_played"] = time.time()
        self.save_cfg()
        self.say("Minecraft is running. Have fun!")

    def sync_mods(self, mc, mods_dir):
        pm = self.profile().get("mods", {})
        wanted = [s for s in MODS if pm.get(s, MODS[s][2])]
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

    # ---------- settings: sectioned like the other clients
    SECTIONS = (("LAUNCHER", ("General", "Appearance", "Performance")),
                ("GAME", ("Java & Memory", "Game Window")),
                ("INFORMATION", ("About Slate", "Legal & Data")),
                ("ADVANCED", ("Danger Zone",)))
    SUBTITLES = {
        "General": "Startup, the close button and what happens when a game starts.",
        "Appearance": "Motion and your accent colour.",
        "Performance": "How the launcher draws and how hard it works.",
        "Java & Memory": "Memory, the Java runtime and launch arguments.",
        "Game Window": "How Minecraft opens and which server to join.",
        "About Slate": "Versions, support tools and logs.",
        "Legal & Data": "Licenses and exactly what Slate stores.",
        "Danger Zone": "Actions that reset things. Each one asks first.",
    }

    def build_settings(self):
        f = self.new_page()
        self.heading(f, "Settings")
        body = ctk.CTkFrame(f, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=28, pady=(0, 18))
        nav = self.box(body)
        nav.configure(width=252)
        nav.pack(side="left", fill="y", padx=(0, 16))
        nav.pack_propagate(False)
        self.set_search = ctk.CTkEntry(nav, placeholder_text="Search settings", height=40,
                                       corner_radius=12, fg_color="#0B0E13", border_color=LINE,
                                       text_color=TEXT)
        self.set_search.pack(fill="x", padx=14, pady=(16, 4))
        self.set_search.bind("<KeyRelease>", self.on_setting_search)
        self.set_btns, self.set_pages, self.set_text = {}, {}, {}
        for group, names in self.SECTIONS:
            ctk.CTkLabel(nav, text=group, font=("Segoe UI Semibold", 10), text_color=MUTED
                         ).pack(anchor="w", padx=20, pady=(12, 2))
            for name in names:
                danger = name == "Danger Zone"
                b = FxButton(nav, PANEL, "#E5484D" if danger else PANEL2, text=name, anchor="w",
                             width=224, height=36, font=("Segoe UI Semibold", 12),
                             tcolor="#F07178" if danger else None,
                             command=lambda n=name: self.show_setting(n))
                b.pack(padx=14, pady=2)
                self.set_btns[name] = b
        foot = ctk.CTkFrame(nav, fg_color="transparent")
        foot.pack(side="bottom", fill="x", pady=(0, 14))
        ctk.CTkLabel(foot, text=f"Slate Client {APP_VERSION}", font=("Segoe UI", 11),
                     text_color=MUTED).pack(anchor="w", padx=20, pady=(0, 6))
        FxButton(foot, PANEL2, LINE, text="Changelog", width=224, height=36,
                 font=("Segoe UI Semibold", 12), command=self.show_changelog).pack(padx=14, pady=2)
        FxButton(foot, ACCENT, ACCENT_HI, text="Export debug", width=200, height=36,
                 font=("Segoe UI Semibold", 12), command=self.export_debug).pack(pady=2)

        right = ctk.CTkFrame(body, fg_color="transparent")
        right.pack(side="left", fill="both", expand=True)
        self.set_title = ctk.CTkLabel(right, text="", font=(HFONT, 24), text_color=TEXT)
        self.set_title.pack(anchor="w", padx=6)
        self.set_sub = ctk.CTkLabel(right, text="", font=("Segoe UI", 12), text_color=MUTED)
        self.set_sub.pack(anchor="w", padx=7, pady=(0, 4))
        self.set_scroll = SFrame(right, fg_color="transparent")
        self.set_scroll.pack(fill="both", expand=True)
        builders = {"General": self.sec_general, "Appearance": self.sec_appearance,
                    "Performance": self.sec_performance, "Java & Memory": self.sec_java,
                    "Game Window": self.sec_window, "About Slate": self.sec_about,
                    "Legal & Data": self.sec_legal, "Danger Zone": self.sec_danger}
        for name, build in builders.items():
            fr = ctk.CTkFrame(self.set_scroll, fg_color="transparent")
            self.set_pages[name] = fr
            self.set_text[name] = name.lower()
            build(fr, name)
        self.show_setting("General")
        return f

    def show_setting(self, name):
        close_popup()
        for n, fr in self.set_pages.items():
            fr.pack_forget()
            self.set_btns[n].configure(selected=(n == name))
        self.set_pages[name].pack(fill="both", expand=True)
        self.set_title.configure(text=name)
        self.set_sub.configure(text=self.SUBTITLES.get(name, ""))
        try:
            self.set_scroll._parent_canvas.yview_moveto(0)
        except Exception:
            pass

    def on_setting_search(self, e=None):
        q = self.set_search.get().strip().lower()
        if len(q) < 2:
            return
        for name in self.set_pages:
            if q in self.set_text.get(name, ""):
                self.show_setting(name)
                return

    # --- building blocks
    def sgroup(self, sec, name, title):
        ctk.CTkLabel(sec, text=title, font=("Segoe UI Semibold", 10), text_color=MUTED
                     ).pack(anchor="w", padx=6, pady=(14, 2))
        ctk.CTkFrame(sec, height=1, fg_color=LINE).pack(fill="x", padx=6, pady=(0, 4))
        g = ctk.CTkFrame(sec, fg_color="transparent")
        g.pack(fill="x")
        g.grid_columnconfigure((0, 1), weight=1, uniform="c")
        g._row, g._col, g._name = 0, 0, name
        return g

    def scard(self, g, title, desc="", inline=False, wide=False, danger=False):
        if wide and g._col != 0:
            g._row, g._col = g._row + 1, 0
        card = ctk.CTkFrame(g, fg_color="#150F12" if danger else PANEL, corner_radius=14,
                            border_width=1, border_color="#3A2226" if danger else LINE)
        card.grid(row=g._row, column=g._col, columnspan=2 if wide else 1, sticky="nsew", padx=6, pady=6)
        if wide:
            g._row, g._col = g._row + 1, 0
        else:
            g._col += 1
            if g._col == 2:
                g._row, g._col = g._row + 1, 0
        self.set_text[g._name] += f" {title} {desc}".lower()
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(14, 14 if inline else 0))
        left = ctk.CTkFrame(head, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(left, text=title, font=(HFONT, 14), anchor="w",
                     text_color="#F07178" if danger else TEXT).pack(anchor="w")
        if desc:
            ctk.CTkLabel(left, text=desc, font=("Segoe UI", 11), text_color=MUTED, anchor="w",
                         wraplength=560 if wide else 270, justify="left").pack(anchor="w")
        if inline:
            ctrl = ctk.CTkFrame(head, fg_color="transparent")
            ctrl.pack(side="right", padx=(10, 0))
            return ctrl
        ctrl = ctk.CTkFrame(card, fg_color="transparent")
        ctrl.pack(fill="x", padx=16, pady=(10, 16))
        return ctrl

    def sw(self, ctrl, key, default=False, after=None):
        var = ctk.BooleanVar(value=bool(self.cfg.get(key, default)))

        def changed():
            self.setopt(key, var.get())
            if after:
                after(var.get())
        GSwitch(ctrl, text="", variable=var, command=changed).pack()
        return var

    def sel(self, ctrl, key, values, default, wide=False):
        s = GSelect(ctrl, values=values, width=570 if wide else 270, height=38,
                    font=("Segoe UI", 12), command=lambda v: self.setopt(key, v))
        s.set(self.cfg.get(key, default))
        s.pack(anchor="w")
        return s

    def entry(self, ctrl, key, placeholder="", width=270, parent_side=None):
        e = ctk.CTkEntry(ctrl, width=width, height=38, corner_radius=10, fg_color="#0B0E13",
                         border_color=LINE, text_color=TEXT, placeholder_text=placeholder)
        if self.cfg.get(key):
            e.insert(0, str(self.cfg[key]))
        e.bind("<KeyRelease>", lambda ev: self.setopt(key, e.get().strip()))
        if parent_side:
            e.pack(side=parent_side)
        else:
            e.pack(anchor="w")
        return e

    def setopt(self, key, value):
        """Every setting saves the moment it changes."""
        self.cfg[key] = value
        self.save_cfg()
        if key in ("fps", "reduce_motion"):
            self.apply_runtime()
        elif key == "quality":
            self.build_scene(False)
        elif key == "discord_url":
            self.refresh_discord()
        elif key == "autostart":
            if not set_autostart(bool(value)):
                self.toast("Open on startup only works on Windows")

    def apply_runtime(self):
        self.tick_ms = {"24 FPS": 41, "30 FPS": 33, "60 FPS": 16}.get(self.cfg.get("fps", "30 FPS"), 33)
        FxButton.REDUCE = bool(self.cfg.get("reduce_motion", False))

    def copy_text(self, text):
        self.clipboard_clear()
        self.clipboard_append(str(text))
        self.toast("Copied")

    # --- sections
    def sec_general(self, fr, name):
        g = self.sgroup(fr, name, "STARTUP")
        c = self.scard(g, "Open on startup", "Start Slate when you sign in to Windows.", inline=True)
        self.sw(c, "autostart", False)
        c = self.scard(g, "Close button", "What the window's X button does.")
        self.sel(c, "close_btn", ["Exit Slate", "Minimize to taskbar"], "Exit Slate")
        g = self.sgroup(fr, name, "WHILE YOU PLAY")
        c = self.scard(g, "When a game starts", "What the launcher does after Minecraft opens.", wide=True)
        self.sel(c, "close", ["Keep launcher open", "Minimize launcher", "Close launcher"],
                 "Keep launcher open", wide=True)
        g = self.sgroup(fr, name, "COMMUNITY")
        c = self.scard(g, "Discord server", "Paste your invite link. A Join button appears on Home once it is set.",
                       wide=True)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(anchor="w")
        self.entry(row, "discord_url", "https://discord.gg/yourinvite", width=450, parent_side="left")
        FxButton(row, ACCENT_DK, ACCENT, text="Test", width=90, height=38,
                 font=("Segoe UI Semibold", 12), command=self.open_discord).pack(side="left", padx=(10, 0))
        g = self.sgroup(fr, name, "PRIVACY")
        c = self.scard(g, "Tracking", "Slate has no analytics, no ads and no servers of its own.",
                       inline=True, wide=True)
        FxButton(c, PANEL2, LINE, text="What Slate stores", width=160, height=34,
                 font=("Segoe UI Semibold", 12), command=self.show_data_info).pack()

    def sec_appearance(self, fr, name):
        g = self.sgroup(fr, name, "MOTION")
        c = self.scard(g, "Rotating character", "The character turns slowly on Home.", inline=True)
        self.anim_var = self.sw(c, "anim", True)
        c = self.scard(g, "Reduce motion", "No page slides or button fades.", inline=True)
        self.sw(c, "reduce_motion", False)
        g = self.sgroup(fr, name, "THEME")
        c = self.scard(g, "Colour theme", "Pick an accent. Restart Slate to apply it.", wide=True)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(anchor="w")
        self.swatches = []
        for nm in THEMES:
            t = ImageTile(row, 92, 98,
                          lambda hv, nm=nm: draw_swatch(92, 98, nm, nm == self.cfg.get("theme", THEME), hv),
                          command=lambda nm=nm: self.pick_theme(nm), bg=PANEL)
            t.pack(side="left", padx=(0, 8))
            self.swatches.append(t)
        FxButton(c, ACCENT, ACCENT_HI, text="Restart now", width=150, height=40,
                 font=(HFONT, 13), command=self.restart_app).pack(anchor="w", pady=(8, 0))

    def pick_theme(self, nm):
        self.setopt("theme", nm)
        for t in self.swatches:
            t.refresh()
        self.toast("Restart Slate to apply the new colours")

    def sec_performance(self, fr, name):
        g = self.sgroup(fr, name, "LAUNCHER RENDERING")
        c = self.scard(g, "Character quality", "Smoother turning uses more CPU.")
        self.sel(c, "quality", list(QUALITY), "Balanced")
        c = self.scard(g, "Animation FPS", "How often the Home screen redraws.")
        self.sel(c, "fps", ["24 FPS", "30 FPS", "60 FPS"], "30 FPS")
        g = self.sgroup(fr, name, "GAME")
        c = self.scard(g, "Optimized Java flags", "Tuned garbage collection for smoother frametimes.",
                       inline=True, wide=True)
        self.opt_flags = self.sw(c, "flags", True)

    def sec_java(self, fr, name):
        total = total_ram_mb()
        self.max_ram = max(4096, (total // 256) * 256)
        g = self.sgroup(fr, name, "MEMORY")
        c = self.scard(g, "Memory allocation",
                       f"Your PC has {total:,} MB. Staying under 75% of it avoids stutter.", wide=True)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(fill="x")
        self.ram_entry = ctk.CTkEntry(row, width=104, height=38, corner_radius=10, fg_color="#0B0E13",
                                      border_color=LINE, text_color=TEXT)
        self.ram_entry.pack(side="left")
        self.ram = ctk.CTkSlider(row, from_=1024, to=self.max_ram,
                                 number_of_steps=max(1, (self.max_ram - 1024) // 256),
                                 progress_color=ACCENT, button_color=ACCENT,
                                 button_hover_color=ACCENT_HI, command=self.on_ram)
        self.ram.pack(side="left", fill="x", expand=True, padx=(16, 4))
        self.ram_warn = ctk.CTkLabel(c, text="", text_color="#F07178", font=("Segoe UI", 11))
        self.ram_warn.pack(anchor="w", pady=(6, 0))
        start = int(self.cfg.get("ram_mb") or int(self.cfg.get("ram", 4)) * 1024)
        self.ram.set(max(1024, min(self.max_ram, start)))
        self.on_ram(self.ram.get(), save=False)
        self.ram_entry.bind("<Return>", self.on_ram_entry)
        self.ram_entry.bind("<FocusOut>", self.on_ram_entry)
        g = self.sgroup(fr, name, "JAVA RUNTIME")
        c = self.scard(g, "Use my own Java", "Slate downloads the right Java for you. Turn this on to pick one yourself.",
                       inline=True, wide=True)
        self.sw(c, "java_custom", False)
        c = self.scard(g, "Java path", "Path to java.exe or javaw.exe", wide=True)
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(anchor="w")
        self.java_entry = self.entry(row, "java_path", "C:\\Program Files\\Java\\bin\\javaw.exe",
                                     width=450, parent_side="left")
        FxButton(row, ACCENT_DK, ACCENT, text="Browse", width=100, height=38,
                 font=("Segoe UI Semibold", 12), command=self.browse_java).pack(side="left", padx=(10, 0))
        g = self.sgroup(fr, name, "LAUNCH COMMANDS")
        c = self.scard(g, "Extra JVM arguments", "Advanced. Added after Slate's own flags.", wide=True)
        self.entry(c, "jvm_args", "-Dexample=1", width=570)

    def on_ram(self, v, save=True):
        mb = max(1024, min(self.max_ram, int(round(float(v) / 256.0) * 256)))
        self.ram_entry.delete(0, "end")
        self.ram_entry.insert(0, str(mb))
        over = mb > 0.75 * total_ram_mb()
        self.ram_warn.configure(text="That is over 75% of your RAM and can cause stutters." if over else "")
        if save:
            self.setopt("ram_mb", mb)

    def on_ram_entry(self, e=None):
        try:
            mb = int(self.ram_entry.get().strip())
        except ValueError:
            mb = int(self.cfg.get("ram_mb") or 4096)
        mb = max(1024, min(self.max_ram, mb))
        self.ram.set(mb)
        self.on_ram(mb)

    def browse_java(self):
        p = filedialog.askopenfilename(title="Choose java.exe or javaw.exe",
                                       filetypes=[("Java", "java.exe javaw.exe java"), ("All files", "*.*")])
        if p:
            self.java_entry.delete(0, "end")
            self.java_entry.insert(0, p)
            self.setopt("java_path", p)

    def sec_window(self, fr, name):
        g = self.sgroup(fr, name, "GAME WINDOW")
        c = self.scard(g, "Fullscreen", "Open Minecraft in fullscreen.", inline=True)
        self.sw(c, "fullscreen", False)
        c = self.scard(g, "Resolution", "Window size when it isn't fullscreen.")
        self.sel(c, "size", ["Default", "1280x720", "1600x900", "1920x1080", "Custom"], "Default")
        row = ctk.CTkFrame(c, fg_color="transparent")
        row.pack(anchor="w", pady=(8, 0))
        for key, ph in (("res_w", "Width"), ("res_h", "Height")):
            self.entry(row, key, ph, width=110, parent_side="left")
            if key == "res_w":
                ctk.CTkLabel(row, text="x", text_color=MUTED).pack(side="left", padx=8)
        g = self.sgroup(fr, name, "CONNECTING")
        c = self.scard(g, "Join a server on launch", "Optional. Example: play.example.com or play.example.com:25565",
                       wide=True)
        self.entry(c, "server", "server address", width=570)

    def sec_about(self, fr, name):
        import platform
        g = self.sgroup(fr, name, "VERSION")
        for title, value in (("Slate Client", APP_VERSION), ("Operating system", platform.platform()),
                             ("Data folder", str(ROOT))):
            c = self.scard(g, title, "", inline=True, wide=True)
            ctk.CTkLabel(c, text=str(value)[:58], text_color=MUTED, font=("Segoe UI", 12)
                         ).pack(side="left", padx=(0, 10))
            FxButton(c, PANEL2, LINE, text="Copy", width=70, height=30, font=("Segoe UI", 11),
                     command=lambda v=value: self.copy_text(v)).pack(side="left")
        g = self.sgroup(fr, name, "SUPPORT")
        c = self.scard(g, "Changelog", "What changed in each version.", inline=True)
        FxButton(c, PANEL2, LINE, text="Open", width=84, height=32, font=("Segoe UI Semibold", 12),
                 command=self.show_changelog).pack()
        c = self.scard(g, "Export debug", "A report for bug reports. Tokens and your name are removed.",
                       inline=True)
        FxButton(c, PANEL2, LINE, text="Export", width=84, height=32, font=("Segoe UI Semibold", 12),
                 command=self.export_debug).pack()
        c = self.scard(g, "Contact support", "Open the project page or the Discord.", inline=True)
        FxButton(c, ACCENT_DK, ACCENT, text="Get help", width=96, height=32,
                 font=("Segoe UI Semibold", 12), command=self.get_help).pack()
        c = self.scard(g, "Log files", "Game and launcher logs.", inline=True)
        FxButton(c, PANEL2, LINE, text="Game", width=64, height=32, font=("Segoe UI", 11),
                 command=lambda: open_path(GAME_LOG) if GAME_LOG.exists() else self.toast("No game log yet")
                 ).pack(side="left", padx=(0, 6))
        FxButton(c, PANEL2, LINE, text="Launcher", width=84, height=32, font=("Segoe UI", 11),
                 command=lambda: open_path(APP_LOG) if APP_LOG.exists() else self.toast("No launcher log yet")
                 ).pack(side="left")

    def sec_legal(self, fr, name):
        g = self.sgroup(fr, name, "DISCLOSURES")
        c = self.scard(g, "Licenses", "Open-source software Slate is built on.", inline=True)
        FxButton(c, PANEL2, LINE, text="Open", width=84, height=32, font=("Segoe UI Semibold", 12),
                 command=self.show_licenses).pack()
        c = self.scard(g, "What Slate stores", "Files and network connections.", inline=True)
        FxButton(c, PANEL2, LINE, text="Open", width=84, height=32, font=("Segoe UI Semibold", 12),
                 command=self.show_data_info).pack()
        g = self.sgroup(fr, name, "NOTICE")
        c = self.scard(g, "Not an official product",
                       "Slate Client is not an official Minecraft product and is not approved by or "
                       "associated with Mojang or Microsoft. Minecraft is a trademark of Mojang AB.",
                       wide=True)
        c.pack_forget()

    def sec_danger(self, fr, name):
        g = self.sgroup(fr, name, "DATA")
        c = self.scard(g, "Launcher data folder", str(ROOT), inline=True, wide=True, danger=True)
        FxButton(c, PANEL2, LINE, text="Open", width=84, height=32, font=("Segoe UI Semibold", 12),
                 command=lambda: open_path(ROOT)).pack()
        g = self.sgroup(fr, name, "RESET")
        items = (("Clear cache", "Artwork, news and skin previews download again.", "Clear", self.clear_cache),
                 ("Reset core mods", "Removes the mods Slate installed. They return on the next launch.",
                  "Reset", self.reset_core_mods),
                 ("Sign out of all accounts", "Removes every saved login from this PC.", "Sign out",
                  self.sign_out_all),
                 ("Reset all settings", "Back to defaults. Slate restarts.", "Reset", self.reset_settings))
        for title, desc, label, fn in items:
            c = self.scard(g, title, desc, inline=True, danger=True)
            FxButton(c, None, None, style="danger", text=label, width=96, height=32,
                     font=("Segoe UI Semibold", 12), command=fn).pack()

    # --- actions
    def clear_cache(self):
        if not self.confirm("Clear cache", "Artwork, news and skin previews will be downloaded again.", "Clear"):
            return
        for d in (ROOT / "cache", SKIN_DIR / "cache"):
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True, exist_ok=True)
        try:
            (ROOT / "news.json").unlink()
        except Exception:
            pass
        self.toast("Cache cleared")

    def reset_core_mods(self):
        if not self.confirm("Reset core mods", "Mods Slate installed are removed. Your worlds and "
                            "mods you added yourself are not touched.", "Reset"):
            return
        n = 0
        for p in (ROOT / "instances").glob("*/mods/slate-*.jar"):
            try:
                p.unlink()
                n += 1
            except Exception:
                pass
        self.toast(f"Removed {n} mod file{'s' if n != 1 else ''}")

    def sign_out_all(self):
        if not self.confirm("Sign out everywhere", "Every saved Microsoft login is removed from this PC. "
                            "You'll sign in again next time you launch.", "Sign out"):
            return
        self.accts = {"active": None, "accounts": {}}
        self.save_accts()
        try:
            SESSION.unlink()
        except Exception:
            pass
        self.refresh_acct_ui()
        self.toast("Signed out of all accounts")

    def reset_settings(self):
        if not self.confirm("Reset all settings", "Every setting goes back to its default and Slate "
                            "restarts. Profiles, accounts and game files stay.", "Reset"):
            return
        self.cfg = {k: self.cfg[k] for k in ("profiles", "active_profile") if k in self.cfg}
        self.save_cfg()
        self.restart_app()

    def restart_app(self):
        try:
            self.sync_cfg()
        except Exception:
            pass
        try:
            args = [sys.executable] if getattr(sys, "frozen", False) \
                else [sys.executable, os.path.abspath(sys.argv[0])]
            subprocess.Popen(args, env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))
        except Exception as e:
            self.notify("error", f"Could not restart: {e}")
            return
        self.destroy()

    def get_help(self):
        webbrowser.open(self.discord_link() or "https://github.com/AtrAalixz/slate-client/issues")

    def show_changelog(self):
        self.dialog("Changelog", (
            f"{APP_VERSION}  Settings overhaul: sections, search, memory in MB, custom Java, fullscreen, "
            "server join, debug export.\n\n"
            "1.5  New look: custom buttons, dropdowns, dialogs, news and version tiles.\n\n"
            "1.4  3D rotating skins, skin gallery, multiple accounts.\n\n"
            "1.3  Mod, resource pack and shader browser with trending and installed views."),
            [("Close", True, "primary")])

    def show_licenses(self):
        self.dialog("Licenses", (
            "Slate is built with these open-source projects. See each project for its exact terms.\n\n"
            "CustomTkinter (MIT)\nPillow (HPND)\nRequests (Apache-2.0)\nminecraft-launcher-lib (BSD)\n"
            "Fabric loader and Fabric API (Apache-2.0 / MIT)\n\n"
            "Mods, resource packs and shaders come from Modrinth and keep their own licenses."),
            [("Close", True, "primary")])

    def show_data_info(self):
        self.dialog("What Slate stores", (
            f"On this PC only, in {ROOT}:\n"
            "sign-in tokens for your accounts, your settings, skins, cached artwork and the game files.\n\n"
            "Slate connects to Microsoft, Xbox and Minecraft services to sign you in, to Modrinth for "
            "mods, to Mojang's launcher feed for news and versions, to Fabric for the mod loader, and to "
            "minotar for skin previews.\n\n"
            "There is no analytics, no advertising and no server run by Slate."),
            [("Close", True, "primary")])

    def export_debug(self):
        import platform
        import re
        path = filedialog.asksaveasfilename(
            title="Save debug report", defaultextension=".txt",
            initialfile=f"slate-debug-{time.strftime('%Y%m%d-%H%M')}.txt",
            filetypes=[("Text file", "*.txt")])
        if not path:
            return

        def tail(p, n=150):
            try:
                return "\n".join(Path(p).read_text(errors="replace").splitlines()[-n:])
            except Exception:
                return "(none)"
        cfg = {k: v for k, v in self.cfg.items() if k not in ("custom_skins", "skin")}
        text = (f"Slate Client {APP_VERSION}\nOS: {platform.platform()}\nPython: {platform.python_version()}\n"
                f"RAM: {total_ram_mb()} MB\n\nSettings:\n{json.dumps(cfg, indent=2)}\n\n"
                f"--- launcher.log ---\n{tail(APP_LOG)}\n\n--- game.log ---\n{tail(GAME_LOG)}\n")
        text = re.sub(r"(--(?:accessToken|uuid|username|xuid|clientId)\s+)\S+", r"\1[hidden]", text)
        text = re.sub(r"eyJ[A-Za-z0-9_\-\.]{20,}", "[token hidden]", text)
        text = text.replace(str(Path.home()), "~")
        try:
            Path(path).write_text(text, encoding="utf-8")
            self.toast("Debug report saved")
        except Exception as e:
            self.notify("error", f"Could not save the report:\n{e}")

    def quit_app(self):
        try:
            self.sync_cfg()
        except Exception:
            pass
        self.destroy()

    def on_close(self):
        if self.cfg.get("close_btn") == "Minimize to taskbar":
            self.iconify()
            return
        self.quit_app()

    def sync_cfg(self):
        self.cfg.update({"skin": self.skin_sel, "custom_skins": self.custom_skins})
        self.save_profile_mods(save=False)
        if self.version.get() != "loading...":
            self.cfg["version"] = self.version.get()
            self.profile()["version"] = self.version.get()
        self.save_cfg()


    # ---------- add your own files
    def classify_file(self, p):
        """Work out what a file is: mod, resourcepack, shader (or None to skip it)."""
        ext = p.suffix.lower()
        self._why = "not supported"
        try:
            if ext == ".jar":
                if mod_id(p) is None:
                    ok = self.confirm("Not a Fabric mod?", f"{p.name} doesn't look like a Fabric mod "
                                      "(it may be for Forge or NeoForge). It could stop the game from "
                                      "starting. Add it anyway?", "Add anyway")
                    self._why = "you chose not to add it (it isn't a Fabric mod)"
                    return "mod" if ok else None
                return "mod"
            if ext == ".zip":
                with zipfile.ZipFile(p) as z:
                    names = z.namelist()
                if any("/shaders/" in "/" + n for n in names):
                    return "shader"
                if "pack.mcmeta" in names:
                    return "resourcepack"
                self._why = "cancelled"
                return self.dialog("What is this file?", f"{p.name}\n\nSlate can't tell whether this is "
                                   "a resource pack or a shader pack.",
                                   [("Cancel", None, "glass"), ("Shader pack", "shader", "glass"),
                                    ("Resource pack", "resourcepack", "primary")])
        except zipfile.BadZipFile:
            self._why = "the file is damaged or isn't a real zip"
            return None
        self._why = "only .jar mods and .zip packs are supported"
        return None

    def add_from_files(self):
        mc = self.version.get()
        if mc == "loading...":
            self.toast("Versions are still loading")
            return
        paths = filedialog.askopenfilenames(
            title="Add mods, resource packs or shaders",
            filetypes=[("Mods, resource packs and shaders", "*.jar *.zip"), ("Mods (.jar)", "*.jar"),
                       ("Packs (.zip)", "*.zip")])
        if not paths:
            return
        base = self.game_dir()
        added, skipped = [], []
        for raw in paths:
            src = Path(raw)
            kind = self.classify_file(src)
            if kind is None:
                skipped.append(f"{src.name} ({self._why})")
                continue
            dest_dir = base / FOLDERS[kind]
            dest_dir.mkdir(parents=True, exist_ok=True)
            if kind == "mod":
                new_id, skip = mod_id(src), False
                for old in dest_dir.glob("*.jar"):
                    if new_id and mod_id(old) == new_id:
                        if old.name.startswith("slate-"):
                            skipped.append(f"{src.name} (Slate's core mods already provide it)")
                            skip = True
                        elif self.confirm("Replace mod?", f"{old.name} is already installed. Replace it "
                                          f"with {src.name}?", "Replace"):
                            old.unlink()
                        else:
                            skip = True
                        break
                if skip:
                    continue
            dest, n = dest_dir / src.name, 1
            while dest.exists():
                dest = dest_dir / f"{src.stem} ({n}){src.suffix}"
                n += 1
            try:
                shutil.copy2(src, dest)
                added.append(kind)
            except Exception as e:
                skipped.append(f"{src.name} ({e})")
        if added:
            names = {"mod": "mod", "resourcepack": "resource pack", "shader": "shader"}
            what = ", ".join(sorted({names[k] for k in added}))
            self.toast(f"Added {len(added)} file{'s' if len(added) != 1 else ''} ({what}) to {self.profile()['name']}")
            if "shader" in added:
                self.need_iris()
            if self.kind.get() == "Installed":
                self.render_installed()
        if skipped:
            self.notify("error", "Some files were not added:\n\n" + "\n".join(skipped))


    # ---------- profiles: own version, mods, packs and worlds per profile
    def init_profiles(self):
        profs = self.cfg.get("profiles")
        if not profs:                                   # first run of this version: wrap what exists
            ver = self.cfg.get("version", "")
            profs = [{"id": "main", "name": "Main", "version": ver,
                      "mods": dict(self.cfg.get("mods", {})),
                      "dir": f"slate-{ver}" if ver else "profile-main",
                      "created": time.time(), "last_played": 0}]
            self.cfg["profiles"] = profs
        if not any(p["id"] == self.cfg.get("active_profile") for p in profs):
            self.cfg["active_profile"] = profs[0]["id"]

    def profiles(self):
        return self.cfg["profiles"]

    def profile(self):
        for p in self.cfg["profiles"]:
            if p["id"] == self.cfg.get("active_profile"):
                return p
        return self.cfg["profiles"][0]

    def game_dir(self, p=None):
        return ROOT / "instances" / (p or self.profile())["dir"]

    def save_profile_mods(self, save=True):
        if self._switching or not getattr(self, "mod_vars", None):
            return
        self.profile()["mods"] = {k: v.get() for k, v in self.mod_vars.items()}
        if save:
            self.save_cfg()

    def count_added(self, p):
        try:
            return sum(1 for f in (self.game_dir(p) / "mods").glob("*.jar") if not f.name.startswith("slate-"))
        except Exception:
            return 0

    def refresh_profile_menu(self):
        try:
            self.profile_menu.configure(values=[p["name"] for p in self.profiles()] + ["New profile..."])
            self.profile_menu.set(self.profile()["name"])
        except Exception:
            pass

    def on_profile_pick(self, choice):
        if choice == "New profile...":
            self.profile_menu.set(self.profile()["name"])
            self.show("profiles")
            self.open_profile_editor(None)
            return
        for p in self.profiles():
            if p["name"] == choice:
                self.select_profile(p["id"])
                return

    def select_profile(self, pid, msg=None):
        p = next((x for x in self.profiles() if x["id"] == pid), None)
        if not p:
            return
        self.cfg["active_profile"] = pid
        self._switching = True
        try:
            for slug, var in self.mod_vars.items():
                var.set(bool(p.get("mods", {}).get(slug, MODS[slug][2])))
        finally:
            self._switching = False
        if p.get("version"):
            self.version.set(p["version"])
            self.cfg["version"] = p["version"]
        self._browsed = False
        self.save_cfg()
        self.refresh_profile_menu()
        self.update_chips()
        if self.page == "profiles":
            self.render_profiles()
        elif self.page == "versions":
            self.render_versions()
        self.toast(msg or f"Switched to {p['name']}")

    def build_profiles(self):
        f = self.new_page()
        self.heading(f, "Profiles", "Each profile has its own Minecraft version, mods, packs and worlds.")
        self.prof_list = ctk.CTkFrame(f, fg_color="transparent")
        self.prof_list.pack(fill="both", expand=True)
        bar = ctk.CTkFrame(self.prof_list, fg_color="transparent")
        bar.pack(fill="x", padx=28, pady=(0, 4))
        FxButton(bar, ACCENT, ACCENT_HI, text="New profile", width=150, height=38, pad=8,
                 font=(HFONT, 13), command=lambda: self.open_profile_editor(None)).pack(side="left")
        self.prof_grid = SFrame(self.prof_list, fg_color=BG)
        self.prof_grid.pack(fill="both", expand=True, padx=22, pady=(4, 16))
        self.prof_edit = ctk.CTkFrame(f, fg_color="transparent")
        return f

    def render_profiles(self):
        for w in self.prof_grid.winfo_children():
            w.destroy()
        active = self.cfg.get("active_profile")
        for i, p in enumerate(self.profiles()):
            is_active = p["id"] == active
            card = self.box(self.prof_grid)
            card.grid(row=i // 3, column=i % 3, padx=8, pady=8, sticky="n")
            add_hover(card)
            ImageTile(card, 280, 84, lambda hv, p=p, a=is_active: draw_profile_banner(280, 84, p["name"], a),
                      bg=PANEL).pack(padx=10, pady=(10, 8))
            ctk.CTkLabel(card, text=p["name"], font=(HFONT, 16), text_color=TEXT, anchor="w"
                         ).pack(anchor="w", padx=16)
            ctk.CTkLabel(card, text=f"Minecraft {p.get('version') or '...'}  -  Fabric",
                         font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=16)
            on = sum(1 for s in MODS if p.get("mods", {}).get(s, MODS[s][2]))
            played = time.strftime("%b %d", time.localtime(p["last_played"])) if p.get("last_played") else "Never played"
            ctk.CTkLabel(card, text=f"{on} core mods  -  {self.count_added(p)} added  -  {played}",
                         font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=16, pady=(2, 8))
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(anchor="w", padx=12, pady=(0, 14))
            if is_active:
                FxButton(row, PANEL2, LINE, text="Selected", width=96, height=34, border_color=ACCENT,
                         font=("Segoe UI Semibold", 12)).pack(side="left")
            else:
                FxButton(row, ACCENT_DK, ACCENT, text="Select", width=96, height=34,
                         font=("Segoe UI Semibold", 12),
                         command=lambda pid=p["id"]: self.select_profile(pid)).pack(side="left")
            FxButton(row, PANEL2, LINE, text="Edit", width=70, height=34, font=("Segoe UI Semibold", 12),
                     command=lambda pid=p["id"]: self.open_profile_editor(pid)).pack(side="left", padx=(6, 0))
            FxButton(row, PANEL2, "#E5484D", text="Delete", width=76, height=34,
                     font=("Segoe UI Semibold", 12),
                     command=lambda pid=p["id"]: self.delete_profile(pid)).pack(side="left", padx=(6, 0))
        n = len(self.profiles())
        ImageTile(self.prof_grid, 300, 250, lambda hv: draw_import_tile(300, 250, hv, "New profile"),
                  command=lambda: self.open_profile_editor(None), bg=BG
                  ).grid(row=n // 3, column=n % 3, padx=8, pady=8, sticky="n")

    def close_profile_editor(self):
        self.prof_edit.pack_forget()
        self.prof_list.pack(fill="both", expand=True)
        self.render_profiles()

    def open_profile_editor(self, pid):
        p = next((x for x in self.profiles() if x["id"] == pid), None) if pid else None
        for w in self.prof_edit.winfo_children():
            w.destroy()
        self.prof_list.pack_forget()
        self.prof_edit.pack(fill="both", expand=True)
        card = self.box(self.prof_edit)
        card.pack(fill="both", expand=True, padx=28, pady=(0, 16))
        ctk.CTkLabel(card, text="New profile" if p is None else "Edit profile", font=(HFONT, 20),
                     text_color=TEXT).pack(anchor="w", padx=22, pady=(18, 0))
        ctk.CTkLabel(card, text="Name it, pick a Minecraft version and choose which core mods it starts with.",
                     font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=23, pady=(0, 6))
        form = ctk.CTkFrame(card, fg_color="transparent")
        form.pack(fill="x", padx=22, pady=(6, 4))
        entry_kw = dict(height=38, corner_radius=10, fg_color="#0B0E13", border_color=LINE, text_color=TEXT)

        c1 = ctk.CTkFrame(form, fg_color="transparent")
        c1.pack(side="left", padx=(0, 20), anchor="n")
        ctk.CTkLabel(c1, text="Name", font=("Segoe UI Semibold", 12), text_color=MUTED).pack(anchor="w")
        name_e = ctk.CTkEntry(c1, width=260, placeholder_text="e.g. Survival 1.21", **entry_kw)
        if p:
            name_e.insert(0, p["name"])
        name_e.pack(anchor="w", pady=(2, 0))

        c2 = ctk.CTkFrame(form, fg_color="transparent")
        c2.pack(side="left", padx=(0, 20), anchor="n")
        ctk.CTkLabel(c2, text="Minecraft version", font=("Segoe UI Semibold", 12), text_color=MUTED).pack(anchor="w")
        cur = (p or {}).get("version") or self.version.get()
        vals = list(self.fabric_versions) or [cur]
        if cur not in vals:
            vals.insert(0, cur)
        ver_sel = GSelect(c2, values=vals, width=200, height=38, font=("Segoe UI", 12))
        ver_sel.set(cur)
        ver_sel.pack(anchor="w", pady=(2, 0))

        copy_sel = None
        if p is None:
            c3 = ctk.CTkFrame(form, fg_color="transparent")
            c3.pack(side="left", anchor="n")
            ctk.CTkLabel(c3, text="Copy mods and packs from", font=("Segoe UI Semibold", 12),
                         text_color=MUTED).pack(anchor="w")
            copy_sel = GSelect(c3, values=["Nothing (start fresh)"] + [x["name"] for x in self.profiles()],
                               width=250, height=38, font=("Segoe UI", 12))
            copy_sel.set("Nothing (start fresh)")
            copy_sel.pack(anchor="w", pady=(2, 0))
        note = ("Changing the version keeps this profile's mods. Mods made for another version may not work."
                if p else "Copying takes mods, resource packs and shaders only, never worlds.")
        ctk.CTkLabel(card, text=note, font=("Segoe UI", 11), text_color=MUTED).pack(anchor="w", padx=23, pady=(2, 8))

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(side="bottom", fill="x", padx=22, pady=(4, 16))
        ctk.CTkLabel(card, text="Core mods in this profile", font=(HFONT, 14), text_color=TEXT
                     ).pack(anchor="w", padx=22, pady=(4, 2))
        sc = SFrame(card, fg_color=PANEL, height=300)
        sc.pack(fill="both", expand=True, padx=14)
        evars, group = {}, None
        for slug, (nm, desc, default, grp) in MODS.items():
            if grp != group:
                group = grp
                ctk.CTkLabel(sc, text=grp.upper(), font=("Segoe UI Semibold", 10), text_color=MUTED
                             ).pack(anchor="w", padx=8, pady=(10, 2))
            var = ctk.BooleanVar(value=bool((p or {}).get("mods", {}).get(slug, default)))
            evars[slug] = var
            GSwitch(sc, text=f"{nm}    {desc}", variable=var, bg=PANEL).pack(anchor="w", padx=8, pady=2)

        def save():
            self.commit_profile(p, name_e.get(), ver_sel.get(), {k: v.get() for k, v in evars.items()},
                                copy_sel.get() if copy_sel else "")
        FxButton(btns, ACCENT, ACCENT_HI, text="Create profile" if p is None else "Save changes",
                 width=170, height=40, pad=8, font=(HFONT, 13), command=save).pack(side="left")
        FxButton(btns, PANEL2, LINE, text="Cancel", width=100, height=40, font=(HFONT, 13),
                 command=self.close_profile_editor).pack(side="left", padx=8)

    def commit_profile(self, p, name, ver, mods, copy_name=""):
        """Create (p is None) or update a profile. Returns True when it worked."""
        name = name.strip()
        if not name:
            self.toast("Give the profile a name")
            return False
        if any(x["name"].lower() == name.lower() and x is not p for x in self.profiles()):
            self.toast("A profile with that name already exists")
            return False
        if p is None:
            new_id = uuid.uuid4().hex[:8]
            newp = {"id": new_id, "name": name, "version": ver, "mods": mods,
                    "dir": f"profile-{new_id}", "created": time.time(), "last_played": 0}
            (self.game_dir(newp) / "mods").mkdir(parents=True, exist_ok=True)
            src = next((x for x in self.profiles() if x["name"] == copy_name), None)
            if src:
                for sub in ("mods", "resourcepacks", "shaderpacks"):
                    s = self.game_dir(src) / sub
                    if s.exists():
                        shutil.copytree(s, self.game_dir(newp) / sub, dirs_exist_ok=True)
            self.profiles().append(newp)
            self.save_cfg()
            self.close_profile_editor()
            self.select_profile(new_id, f"Created {name} and switched to it")
        else:
            p["name"], p["version"], p["mods"] = name, ver, mods
            self.save_cfg()
            self.close_profile_editor()
            if p["id"] == self.cfg.get("active_profile"):
                self.select_profile(p["id"], f"Saved {name}")
            else:
                self.refresh_profile_menu()
                self.toast(f"Saved {name}")
        return True

    def delete_profile(self, pid):
        profs = self.profiles()
        p = next((x for x in profs if x["id"] == pid), None)
        if not p:
            return
        if len(profs) <= 1:
            self.toast("You need at least one profile")
            return
        choice = self.dialog(
            f"Delete {p['name']}?",
            f"Its game files (worlds, mods, packs and screenshots) are in:\n{self.game_dir(p)}\n\n"
            "You can keep those files on your PC, or delete them too. Deleting them can't be undone.",
            [("Cancel", None, "glass"), ("Keep files", "keep", "glass"), ("Delete files too", "all", "primary")])
        if not choice:
            return
        if choice == "all":
            shutil.rmtree(self.game_dir(p), ignore_errors=True)
        profs.remove(p)
        if self.cfg.get("active_profile") == pid:
            self.select_profile(profs[0]["id"], f"Deleted {p['name']}")
        else:
            self.save_cfg()
            self.refresh_profile_menu()
            self.toast(f"Deleted {p['name']}")
        self.render_profiles()

    # ---------- Discord link (set in Settings, or in the DISCORD_URL constant for everyone)
    def discord_link(self):
        url = (self.cfg.get("discord_url") or DISCORD_URL or "").strip()
        if url and not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        return url

    def refresh_discord(self):
        try:
            if self.discord_link():
                self.discord_btn.pack(side="bottom", pady=(6, 0), after=self.qa)
            else:
                self.discord_btn.pack_forget()
        except Exception:
            pass

    def open_discord(self):
        url = self.discord_link()
        if url:
            webbrowser.open(url)
        else:
            self.toast("Add your Discord link in Settings > General")



if __name__ == "__main__":
    Slate().mainloop()
