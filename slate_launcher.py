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
import tkinter as tk
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tkinter import filedialog, messagebox

import customtkinter as ctk
import minecraft_launcher_lib as mll
import requests
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageTk

# ------------------------------------------------------------------ config
APP_NAME = "Slate Client"
CLIENT_ID = "db114934-5b66-4fdc-b20c-f363a2a26ce8"   # Azure app id (Microsoft login)
REDIRECT_URI = "http://localhost:3000/login"
DISCORD_URL = ""        # put your Discord invite link here to show a Join button
FABRIC_API_ID = "P7dR8mSH"

BG, SIDE = "#0B0E13", "#080A0E"
PANEL, PANEL2, LINE = "#11151C", "#1A212B", "#252E3B"
THEMES = {"Slate blue": ("#2BA6F5", "#5EBBF8", "#1B5C8A"), "Violet": ("#8B7BFF", "#A99CFF", "#4B3FA8"),
          "Emerald": ("#2FCB86", "#62DDA6", "#1B7F55"), "Amber": ("#F5A524", "#F8BD5A", "#935F0F"),
          "Rose": ("#F2557A", "#F77F9C", "#8E2C45")}


def _theme_name():
    try:
        p = Path(mll.utils.get_minecraft_directory()).parent / "slate-client" / "config.json"
        return json.loads(p.read_text()).get("theme", "Slate blue")
    except Exception:
        return "Slate blue"


THEME = _theme_name()
ACCENT, ACCENT_HI, ACCENT_DK = THEMES.get(THEME, THEMES["Slate blue"])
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
    S = max(4.0, min((h - 260) / 32.0, 15.0))
    feet = int(min(h - 150, h * 0.44 + 16 * S))
    return S, feet


def make_scene(w, h):
    """Quiet slate-coloured stage: faint slabs, soft spotlight, grain, platform, dust."""
    S, feet = scene_layout(w, h)
    cx = w / 2
    g = Image.linear_gradient("L").resize((w, h))
    base = ImageOps.colorize(g, black=(15, 20, 28), white=(10, 13, 19)).convert("RGBA")

    sw, sh = max(1, w // 4), max(1, h // 4)                      # spotlight (cheap blur)
    spot = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(spot).ellipse((sw * 0.5 - sw * 0.30, sh * 0.30 - sh * 0.30,
                                  sw * 0.5 + sw * 0.30, feet / 4 + sh * 0.05),
                                 fill=(70, 96, 128, 120))
    base.alpha_composite(spot.filter(ImageFilter.GaussianBlur(22)).resize((w, h), Image.BILINEAR))

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))                  # two very faint slate slabs
    d = ImageDraw.Draw(ov)
    sl = int(w * 0.30)
    d.polygon([(-20, h * 0.62), (sl, h * 0.40), (sl + w * 0.12, h * 0.40), (w * 0.12, h * 0.62)],
              fill=(255, 255, 255, 5), outline=(255, 255, 255, 14))
    d.polygon([(w + 20, h * 0.30), (w - sl, h * 0.52), (w - sl - w * 0.12, h * 0.52),
               (w - w * 0.12 + 20, h * 0.30)], fill=(255, 255, 255, 5), outline=(255, 255, 255, 14))
    base.alpha_composite(ov)

    shadow = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))            # platform
    ImageDraw.Draw(shadow).ellipse(((cx - 15 * S) / 4, (feet - 2 * S) / 4,
                                    (cx + 15 * S) / 4, (feet + 2.6 * S) / 4), fill=(0, 0, 0, 190))
    base.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(5)).resize((w, h), Image.BILINEAR))
    rd = ImageDraw.Draw(base)                                    # opaque, pre-blended colours
    rd.ellipse((cx - 13 * S, feet - 1.6 * S, cx + 13 * S, feet + 2.2 * S),
               outline=(40, 47, 58, 255), width=1)
    rd.ellipse((cx - 9 * S, feet - 1.0 * S, cx + 9 * S, feet + 1.5 * S),
               outline=(30, 70, 102, 255), width=1)

    noise = Image.effect_noise((w, h), 26)                         # film grain
    base.alpha_composite(Image.merge("RGBA", (noise, noise, noise, Image.new("L", (w, h), 9))))

    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius=12, fill=255)
    base.putalpha(mask)
    ImageDraw.Draw(base).rounded_rectangle((0, 0, w - 1, h - 1), radius=12,
                                           outline=hex2rgb(LINE) + (255,), width=1)

    rnd = random.Random(7)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    for _ in range(18):
        x, y, r = rnd.randint(24, w - 24), rnd.randint(24, h - 24), rnd.choice((1, 1, 2))
        dr.ellipse((x - r, y - r, x + r, y + r), fill=(200, 220, 240, rnd.randint(18, 60)))
    base.alpha_composite(layer)
    return base


# ------------------------------------------------------------------ animated widgets
class FxButton(ctk.CTkButton):
    """Button whose colour glides between normal and hover instead of snapping."""

    def __init__(self, master, base, hover, **kw):
        kw.pop("hover", None)
        super().__init__(master, fg_color=base, hover=False, **kw)
        self._fx_base, self._fx_hover = base, hover
        self._fx_t, self._fx_dir, self._fx_job = 0.0, 0, None
        self.bind("<Enter>", lambda e: self._fx_go(1), add="+")
        self.bind("<Leave>", lambda e: self._fx_go(0), add="+")

    def _fx_go(self, d):
        if getattr(self, "fx_lock", False):
            return
        self._fx_dir = d
        if self._fx_job is None:
            self._fx_step()

    def _fx_step(self):
        self._fx_job = None
        try:
            self._fx_t = min(1.0, self._fx_t + 0.3) if self._fx_dir else max(0.0, self._fx_t - 0.22)
            self.configure(fg_color=lerp_color(self._fx_base, self._fx_hover, self._fx_t))
        except Exception:
            return
        if (self._fx_dir and self._fx_t < 1) or (not self._fx_dir and self._fx_t > 0):
            self._fx_job = self.after(16, self._fx_step)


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


# ------------------------------------------------------------------ app
class Slate(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(APP_NAME)
        self.geometry("1220x740")
        self.minsize(1060, 680)
        self.configure(fg_color=BG)
        try:
            self.iconbitmap(res("assets/logo.ico"))
        except Exception:
            pass
        self.cfg = load_cfg()
        self.accts = load_accts()
        self.busy = False
        self.login_lock = threading.Lock()
        self.fullscreen = False
        self.page = "home"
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
        self.ind_y = 100.0

        self.build_sidebar()
        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.pack(side="right", fill="both", expand=True)
        self.pages = {"home": self.build_home(), "versions": self.build_versions(),
                      "skins": self.build_skins(), "mods": self.build_mods(),
                      "browse": self.build_browse(), "settings": self.build_settings()}
        self.show("home", animate=False)
        self.bind("<F11>", self.toggle_full)
        self.bind("<Escape>", self.exit_full)
        self.protocol("WM_DELETE_WINDOW", self.on_close)
        self.sb.bind("<Configure>", lambda e: self.after(60, lambda: self.move_ind(self.page, False)))
        self.refresh_acct_ui()
        threading.Thread(target=self.load_versions, daemon=True).start()
        threading.Thread(target=self.load_news, daemon=True).start()
        threading.Thread(target=self.load_thumbs, daemon=True).start()
        self.tick()

    # ---------- shell
    def build_sidebar(self):
        sb = ctk.CTkFrame(self, width=72, fg_color=SIDE, corner_radius=0)
        sb.pack(side="left", fill="y")
        sb.pack_propagate(False)
        self.sb = sb
        logo = ctk.CTkImage(Image.open(res("assets/logo.png")), size=(40, 40))
        ctk.CTkLabel(sb, image=logo, text="").pack(pady=(18, 18))
        names = ("home", "versions", "skins", "mods", "browse", "settings", "full")
        self.icons = {n: {"mute": ctk.CTkImage(make_icon(n, MUTED), size=(26, 26)),
                          "act": ctk.CTkImage(make_icon(n, ACCENT), size=(26, 26))} for n in names}

        def nav_btn(key, side, cmd, pady):
            b = ctk.CTkButton(sb, text="", image=self.icons[key]["mute"], width=46, height=46,
                              corner_radius=10, fg_color="transparent", hover_color=PANEL2,
                              command=cmd)
            b.pack(side=side, pady=pady)
            return b
        self.nav = {}
        for key in ("home", "versions", "skins", "mods", "browse"):
            self.nav[key] = nav_btn(key, "top", lambda k=key: self.show(k), 4)
        self.nav["settings"] = nav_btn("settings", "bottom", lambda: self.show("settings"), (4, 16))
        self.full_btn = nav_btn("full", "bottom", self.toggle_full, 4)
        self.nav_ind = ctk.CTkFrame(sb, width=3, height=22, fg_color=ACCENT, corner_radius=2)
        self.nav_ind.place(x=0, y=100)

    def show(self, key, animate=True):
        old, self.page = self.page, key
        for k, b in self.nav.items():
            b.configure(image=self.icons[k]["act" if k == key else "mute"],
                        fg_color=PANEL if k == key else "transparent")
        for k, p in self.pages.items():
            if k != key:
                p.place_forget()
        page = self.pages[key]
        moving = animate and key != old
        page.place(x=40 if moving else 0, y=0, relwidth=1, relheight=1)
        if moving:
            self.slide(page, 40.0)
        self.move_ind(key, moving)
        if key == "browse" and not self._browsed:
            self._browsed = True
            self.search(True)
        elif key == "versions":
            self.render_versions()
        elif key == "skins":
            self.render_skin_tiles()

    def slide(self, page, off):
        if self.pages.get(self.page) is not page:
            return
        off *= 0.55
        if off < 1:
            page.place(x=0, y=0, relwidth=1, relheight=1)
            return
        page.place(x=int(off), y=0, relwidth=1, relheight=1)
        self.after(16, lambda: self.slide(page, off))

    def move_ind(self, key, animate=True):
        try:
            b = self.nav[key]
            self.update_idletasks()
            target = b.winfo_y() + b.winfo_height() // 2 - 11
        except Exception:
            return
        if not animate:
            self.ind_y = float(target)
            self.nav_ind.place(x=0, y=target)
            return
        self._ind_anim(target)

    def _ind_anim(self, target):
        d = target - self.ind_y
        self.ind_y = float(target) if abs(d) < 2 else self.ind_y + d * 0.4
        self.nav_ind.place(x=0, y=int(self.ind_y))
        if self.ind_y != target:
            self.after(16, lambda: self._ind_anim(target))

    def toggle_full(self, e=None):
        self.fullscreen = not self.fullscreen
        self.attributes("-fullscreen", self.fullscreen)

    def exit_full(self, e=None):
        if self.fullscreen:
            self.fullscreen = False
            self.attributes("-fullscreen", False)

    def on_close(self):
        try:
            self.sync_cfg()
        except Exception:
            pass
        self.destroy()

    def new_page(self):
        return ctk.CTkFrame(self.main, fg_color=BG)

    def heading(self, parent, title, sub=None):
        ctk.CTkLabel(parent, text=title, font=(HFONT, 24), text_color=TEXT
                     ).pack(anchor="w", padx=28, pady=(24, 0 if sub else 10))
        if sub:
            ctk.CTkLabel(parent, text=sub, font=("Segoe UI", 12), text_color=MUTED
                         ).pack(anchor="w", padx=28, pady=(0, 10))

    def box(self, parent):
        return ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=10,
                            border_width=1, border_color=LINE)

    def click_all(self, widget, cb):
        widget.bind("<Button-1>", lambda e: cb(), add="+")
        for c in widget.winfo_children():
            self.click_all(c, cb)

    # ---------- home
    def build_home(self):
        f = self.new_page()
        f.grid_columnconfigure(0, weight=1)
        f.grid_rowconfigure(0, weight=1)
        self.cv = tk.Canvas(f, bg=BG, highlightthickness=0, bd=0)
        self.cv.grid(row=0, column=0, padx=(22, 10), pady=22, sticky="nsew")
        self.cv_bg = self.cv.create_image(0, 0, anchor="nw")
        self.cv_skin = self.cv.create_image(0, 0, anchor="nw")
        self.cv.bind("<Configure>", self.on_cv_resize)
        self.cv.bind("<ButtonPress-1>", self.drag_start)
        self.cv.bind("<B1-Motion>", self.drag_move)
        self.cv.bind("<ButtonRelease-1>", self.drag_end)

        self.greet = ctk.CTkLabel(self.cv, text="Welcome", text_color=TEXT, font=(HFONT, 18),
                                  fg_color=TOP_BG, anchor="w")
        self.greet.place(x=22, y=20, anchor="nw")
        self.acct_menu = ctk.CTkOptionMenu(
            self.cv, values=["Sign in with Microsoft"], width=220, height=36, corner_radius=8,
            fg_color=PANEL2, button_color=LINE, button_hover_color=ACCENT_DK,
            dropdown_fg_color=PANEL, dropdown_hover_color=PANEL2, text_color=TEXT,
            font=(HFONT, 13), dropdown_font=("Segoe UI", 13), dynamic_resizing=False,
            bg_color=TOP_BG, command=self.on_acct_pick)
        self.acct_menu.place(relx=1.0, x=-20, y=16, anchor="ne")
        ctk.CTkLabel(self.cv, text="Drag to rotate", text_color=MUTED, font=("Segoe UI", 11),
                     fg_color=BOT_BG).place(x=22, rely=1.0, y=-18, anchor="sw")

        self.launch_btn = FxButton(
            self.cv, ACCENT, ACCENT_HI, text="LAUNCH", width=272, height=56, corner_radius=8,
            font=(HFONT, 18), text_color="#04131E", text_color_disabled="#D6ECFA",
            bg_color=BOT_BG, command=self.play)
        self.launch_btn.place(relx=0.5, x=-206, rely=1.0, y=-124, anchor="nw")
        self.version = ctk.CTkOptionMenu(
            self.cv, values=["loading..."], width=132, height=56, corner_radius=8,
            fg_color=PANEL2, button_color=LINE, button_hover_color=ACCENT_DK,
            dropdown_fg_color=PANEL, dropdown_hover_color=PANEL2, text_color=TEXT,
            font=(HFONT, 14), dynamic_resizing=False, bg_color=BOT_BG)
        self.version.place(relx=0.5, x=74, rely=1.0, y=-124, anchor="nw")
        self.status = ctk.CTkLabel(self.cv, text="Fabric  +  performance mods", text_color=MUTED,
                                   font=("Segoe UI", 11), wraplength=520, fg_color=BOT_BG)
        self.status.place(relx=0.5, rely=1.0, y=-56, anchor="n")
        self.bar = ctk.CTkProgressBar(self.cv, progress_color=ACCENT, fg_color=PANEL2,
                                      height=4, width=412, bg_color=BOT_BG)
        self.bar.set(0)
        self.bar.place(relx=0.5, rely=1.0, y=-28, anchor="n")

        right = ctk.CTkFrame(f, fg_color="transparent", width=340)
        right.grid(row=0, column=1, padx=(0, 22), pady=22, sticky="ns")
        right.pack_propagate(False)
        qa = ctk.CTkFrame(right, fg_color="transparent")
        qa.pack(side="bottom", fill="x", pady=(10, 0))
        qa.grid_columnconfigure((0, 1), weight=1)
        for i, (text, cmd) in enumerate((("Core mods", lambda: self.show("mods")),
                                         ("Game folder", lambda: open_path(ROOT)))):
            FxButton(qa, PANEL, PANEL2, text=text, height=36, corner_radius=8, border_width=1,
                     border_color=LINE, text_color=TEXT, font=("Segoe UI", 12), command=cmd
                     ).grid(row=0, column=i, sticky="ew", padx=(0, 6) if i == 0 else (6, 0))
        if DISCORD_URL:
            FxButton(right, "#4752C4", "#5865F2", text="Join our Discord", height=36,
                     corner_radius=8, font=("Segoe UI Semibold", 12), text_color="white",
                     command=lambda: webbrowser.open(DISCORD_URL)).pack(side="bottom", fill="x",
                                                                         pady=(8, 0))
        self.signin_card = self.box(right)
        self.signin_card.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(self.signin_card, text="Sign in to play", font=(HFONT, 16), text_color=TEXT
                     ).pack(anchor="w", padx=18, pady=(14, 0))
        ctk.CTkLabel(self.signin_card, text="Use the Microsoft account that owns Minecraft "
                     "Java Edition.", text_color=MUTED, font=("Segoe UI", 11), wraplength=290,
                     justify="left").pack(anchor="w", padx=18, pady=(2, 0))
        FxButton(self.signin_card, ACCENT_DK, ACCENT, text="Sign in with Microsoft", height=36,
                 corner_radius=8, font=("Segoe UI Semibold", 13), text_color=TEXT,
                 command=self.add_account_click).pack(fill="x", padx=18, pady=(10, 16))
        self.news_hdr = ctk.CTkLabel(right, text="What's new in Minecraft", font=(HFONT, 16),
                                     text_color=TEXT)
        self.news_hdr.pack(anchor="w", padx=4, pady=(0, 6))
        self.news_box = ctk.CTkScrollableFrame(right, fg_color="transparent")
        self.news_box.pack(fill="both", expand=True)
        return f

    # ---------- hero scene: static background + pre-baked opaque rotation frames
    def on_cv_resize(self, e):
        w, h = e.width, e.height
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
                patches, pos = build_patches(render_skin(skin, S), bg, w, S, feet)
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
        self.after(30, self.tick)

    # ---------- news (Mojang's public launcher feed)
    def load_news(self):
        self.news = fetch_news()
        self.after(0, self.render_news)
        self.after(0, self.render_versions)

    def render_news(self):
        for w in self.news_box.winfo_children():
            w.destroy()
        if not self.news:
            ctk.CTkLabel(self.news_box, text="News unavailable right now.", text_color=MUTED,
                         font=("Segoe UI", 12)).pack(pady=20)
            return
        icons = []
        for it in self.news[:8]:
            card = self.box(self.news_box)
            card.pack(fill="x", pady=5, padx=(0, 4))
            add_hover(card)
            ic = ctk.CTkLabel(card, text="", width=84, height=84, fg_color=PANEL2, corner_radius=8)
            ic.pack(side="left", padx=10, pady=10)
            if it["image"]:
                icons.append((ic, it["image"], 84))
            col = ctk.CTkFrame(card, fg_color="transparent")
            col.pack(side="left", fill="both", expand=True, padx=(0, 10))
            release = it["type"] == "release"
            ctk.CTkLabel(col, text="RELEASE" if release else "SNAPSHOT",
                         text_color=ACCENT if release else MUTED,
                         font=("Segoe UI Semibold", 10)).pack(anchor="w", pady=(10, 0))
            title = it["title"].replace("Minecraft: Java Edition", "Minecraft")
            ctk.CTkLabel(col, text=title, text_color=TEXT, font=(HFONT, 13), wraplength=170,
                         justify="left", anchor="w").pack(anchor="w")
            if release:
                self.click_all(card, lambda v=it["version"]: self.pick_version(v, go_home=False))
        threading.Thread(target=self.load_icons, args=(icons,), daemon=True).start()

    # ---------- versions page (tiles, like the other clients)
    def build_versions(self):
        f = self.new_page()
        self.heading(f, "Versions", "Pick what to play. Fabric and your mods are set up for you.")
        self.ver_box = ctk.CTkScrollableFrame(f, fg_color=BG)
        self.ver_box.pack(fill="both", expand=True, padx=20, pady=(0, 16))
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
        icons = []
        for i, it in enumerate(tiles):
            card = self.box(self.ver_box)
            card.grid(row=i // 4, column=i % 4, padx=8, pady=8, sticky="n")
            add_hover(card)
            ic = ctk.CTkLabel(card, text="", width=176, height=176, fg_color=PANEL2, corner_radius=8)
            ic.pack(padx=10, pady=(10, 6))
            if it.get("image"):
                icons.append((ic, it["image"], 176))
            ctk.CTkLabel(card, text=it["title"].replace("Minecraft: Java Edition", "Minecraft"),
                         text_color=TEXT, font=(HFONT, 13), wraplength=170).pack()
            v = it["version"]
            supported = (not self.fabric_versions) or v in self.fabric_versions
            if v == cur:
                text, base, hover, state = "Selected", ACCENT, ACCENT_HI, "disabled"
            elif supported:
                text, base, hover, state = "Select", PANEL2, LINE, "normal"
            else:
                text, base, hover, state = "No Fabric yet", PANEL, PANEL, "disabled"
            FxButton(card, base, hover, text=text, height=32, width=170, corner_radius=8,
                     text_color="#04131E" if v == cur else TEXT, state=state,
                     text_color_disabled="#04131E" if v == cur else MUTED,
                     command=lambda v=v: self.pick_version(v)).pack(padx=10, pady=(6, 12))
        threading.Thread(target=self.load_icons, args=(icons,), daemon=True).start()

    def pick_version(self, v, go_home=True):
        if self.fabric_versions and v not in self.fabric_versions:
            self.say(f"Minecraft {v} isn't available for Fabric yet")
            return
        self.version.set(v)
        self.sync_cfg()
        self.say(f"Selected Minecraft {v}")
        if go_home:
            self.show("home")

    # ---------- skins page (wardrobe)
    def build_skins(self):
        f = self.new_page()
        self.heading(f, "Skins", "Your selection shows on the Home screen. Drag the character to look around.")
        bar = ctk.CTkFrame(f, fg_color="transparent")
        bar.pack(fill="x", padx=28, pady=(0, 6))
        FxButton(bar, ACCENT_DK, ACCENT, text="Import .png", width=120, height=34, corner_radius=8,
                 text_color=TEXT, command=self.import_skin).pack(side="left")
        FxButton(bar, PANEL2, LINE, text="Apply to my account", width=170, height=34,
                 corner_radius=8, text_color=TEXT, command=self.apply_skin_account
                 ).pack(side="left", padx=8)
        FxButton(bar, PANEL2, DANGER, text="Remove custom skin", width=160, height=34,
                 corner_radius=8, text_color=TEXT, command=self.remove_custom_skin).pack(side="left")
        ctk.CTkLabel(f, text="Selecting a skin is a preview. \"Apply to my account\" makes other "
                     "players see it too.", text_color=MUTED, font=("Segoe UI", 11)
                     ).pack(anchor="w", padx=30)
        self.skin_box = ctk.CTkScrollableFrame(f, fg_color=BG)
        self.skin_box.pack(fill="both", expand=True, padx=20, pady=(8, 16))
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
            body = self.bodies.get(key)
            ci = ctk.CTkImage(body, size=(80, 160)) if body is not None else None
            FxButton(self.skin_box, PANEL, PANEL2, text=label, image=ci, compound="top",
                     width=140, height=226, corner_radius=10, border_width=2,
                     border_color=ACCENT if sel == self.skin_sel else LINE, text_color=TEXT,
                     font=(HFONT, 13), command=lambda s=sel: self.choose_skin(s)
                     ).grid(row=i // 5, column=i % 5, padx=8, pady=8)
        n = len(tiles)
        FxButton(self.skin_box, PANEL, PANEL2, text="Import\n.png", width=140, height=226,
                 corner_radius=10, border_width=1, border_color=LINE, text_color=MUTED,
                 font=(HFONT, 14), command=self.import_skin
                 ).grid(row=n // 5, column=n % 5, padx=8, pady=8)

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
            messagebox.showerror("Slate Client", str(e))
            return
        key = str(dest)
        self.custom_skins.append(key)
        self.cfg["custom_skins"] = self.custom_skins
        self.bodies[key] = body_icon(normalize_skin(Image.open(dest)))
        self.choose_skin({"kind": "file", "path": key})

    def remove_custom_skin(self):
        if self.skin_sel.get("kind") != "file":
            messagebox.showinfo("Slate Client", "Select one of your custom skins first.")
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
            messagebox.showinfo("Slate Client", "Sign in first, then you can apply a skin.")
            return
        if self.skin_sel.get("kind") == "account":
            messagebox.showinfo("Slate Client", "That already is your account's skin. "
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
            self.signin_card.pack(fill="x", pady=(0, 12), before=self.news_hdr)
        if self.skin_sel.get("kind") == "account":
            self.load_selected_skin()
        if a:
            threading.Thread(target=lambda: (self.load_my_thumb(),
                                             self.after(0, self.render_skin_tiles)),
                             daemon=True).start()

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

    def on_ram(self, v):
        self.ram_lbl.configure(text=f"{int(v)} GB")

    # ---------- core mods page
    def build_mods(self):
        f = self.new_page()
        self.heading(f, "Core mods", "Installed automatically on every launch while switched on")
        sc = ctk.CTkScrollableFrame(f, fg_color=BG)
        sc.pack(fill="both", expand=True, padx=20, pady=(0, 16))
        saved = self.cfg.get("mods", {})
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
            ctk.CTkSwitch(row, text="", variable=var, width=46, progress_color=ACCENT
                          ).pack(side="left", padx=16, pady=12)
            col = ctk.CTkFrame(row, fg_color="transparent")
            col.pack(side="left")
            ctk.CTkLabel(col, text=name, text_color=TEXT, font=(HFONT, 14)).pack(anchor="w")
            ctk.CTkLabel(col, text=desc, text_color=MUTED, font=("Segoe UI", 11)).pack(anchor="w")
        return f

    # ---------- browse page
    def build_browse(self):
        f = self.new_page()
        self.heading(f, "Browse", "Everything on Modrinth: mods, resource packs and shaders")
        top = ctk.CTkFrame(f, fg_color="transparent")
        top.pack(fill="x", padx=28)
        self.kind = ctk.CTkSegmentedButton(
            top, values=["Mods", "Resource Packs", "Shaders", "Installed"], fg_color=PANEL,
            selected_color=LINE, selected_hover_color=LINE, unselected_color=PANEL,
            unselected_hover_color=PANEL2, text_color=TEXT, command=self.on_kind)
        self.kind.set("Mods")
        self.kind.pack(side="left")
        FxButton(top, ACCENT_DK, ACCENT, text="Search", width=90, height=30, corner_radius=8,
                 text_color=TEXT, command=lambda: self.search(True)).pack(side="right")
        self.q = ctk.CTkEntry(top, placeholder_text="Search...", width=250, height=30,
                              corner_radius=8, fg_color=PANEL, border_color=LINE)
        self.q.pack(side="right", padx=10)
        self.q.bind("<Return>", lambda e: self.search(True))

        r2 = ctk.CTkFrame(f, fg_color="transparent")
        r2.pack(fill="x", padx=28, pady=(8, 0))
        menu = dict(height=28, corner_radius=8, fg_color=PANEL2, button_color=LINE,
                    button_hover_color=ACCENT_DK, dropdown_fg_color=PANEL,
                    dropdown_hover_color=PANEL2, text_color=TEXT)
        self.sort_menu = ctk.CTkOptionMenu(r2, values=list(SORTS), width=150,
                                           command=lambda _: self.search(True), **menu)
        self.sort_menu.set("Most downloaded")
        self.sort_menu.pack(side="left")
        self.cat_map = {}
        self.cat_menu = ctk.CTkOptionMenu(r2, values=["All categories"], width=170,
                                          command=lambda _: self.search(True), **menu)
        self.cat_menu.pack(side="left", padx=8)
        self.match_var = ctk.BooleanVar(value=True)
        ctk.CTkSwitch(r2, text="Match my game version", variable=self.match_var,
                      progress_color=ACCENT, text_color=MUTED, font=("Segoe UI", 11),
                      command=lambda: self.search(True)).pack(side="left", padx=10)

        self.trend_hdr = ctk.CTkLabel(f, text="Trending", font=(HFONT, 15), text_color=TEXT)
        self.trend = ctk.CTkScrollableFrame(f, orientation="horizontal", height=178,
                                            fg_color="transparent")
        self.trend_hdr.pack(anchor="w", padx=30, pady=(10, 0))
        self.trend.pack(fill="x", padx=20)
        self.results = ctk.CTkScrollableFrame(f, fg_color=BG)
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
            self.after(0, lambda: safe(btn, text="Installed" if ok else "Unavailable",
                                       state="disabled" if ok else "normal"))
        threading.Thread(target=work, daemon=True).start()

    def need_iris(self):
        for slug in ("iris", "sodium"):
            if slug in self.mod_vars:
                self.mod_vars[slug].set(True)
        self.say("Shader installed. Iris is switched on in Core mods.")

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

    # ---------- settings page (sections, like the other clients)
    def setting_row(self, parent, title, desc=""):
        row = self.box(parent)
        row.pack(fill="x", pady=5)
        left = ctk.CTkFrame(row, fg_color="transparent")
        left.pack(side="left", padx=16, pady=12)
        ctk.CTkLabel(left, text=title, font=(HFONT, 14), text_color=TEXT).pack(anchor="w")
        if desc:
            ctk.CTkLabel(left, text=desc, font=("Segoe UI", 11), text_color=MUTED,
                         wraplength=330, justify="left").pack(anchor="w")
        right = ctk.CTkFrame(row, fg_color="transparent")
        right.pack(side="right", padx=16)
        return right

    def build_settings(self):
        f = self.new_page()
        self.heading(f, "Settings")
        body = ctk.CTkFrame(f, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=28, pady=(0, 20))
        side = self.box(body)
        side.pack(side="left", fill="y", padx=(0, 14))
        content = ctk.CTkFrame(body, fg_color="transparent")
        content.pack(side="left", fill="both", expand=True)
        om = dict(height=30, width=210, corner_radius=8, fg_color=PANEL2, button_color=LINE,
                  button_hover_color=ACCENT_DK, dropdown_fg_color=PANEL,
                  dropdown_hover_color=PANEL2, text_color=TEXT, dynamic_resizing=False)
        self.set_pages, self.set_btns = {}, {}

        def section(name):
            fr = ctk.CTkFrame(content, fg_color="transparent")
            self.set_pages[name] = fr
            return fr

        g = section("General")
        r = self.setting_row(g, "When the game starts", "What the launcher does after Minecraft opens.")
        self.close_menu = ctk.CTkOptionMenu(r, values=["Keep launcher open", "Minimize launcher",
                                                       "Close launcher"], **om)
        self.close_menu.set(self.cfg.get("close", "Keep launcher open"))
        self.close_menu.pack()
        r = self.setting_row(g, "Auto-rotate the character", "Turn off on slow computers.")
        self.anim_var = ctk.BooleanVar(value=self.cfg.get("anim", True))
        ctk.CTkSwitch(r, text="", variable=self.anim_var, progress_color=ACCENT).pack()

        gm = section("Game")
        r = self.setting_row(gm, "Window size", "Size of the Minecraft window when it opens.")
        self.size_menu = ctk.CTkOptionMenu(r, values=["Default", "1280x720", "1600x900",
                                                      "1920x1080"], **om)
        self.size_menu.set(self.cfg.get("size", "Default"))
        self.size_menu.pack()
        r = self.setting_row(gm, "Game folder", "Worlds, mods, packs and screenshots live here.")
        FxButton(r, PANEL2, LINE, text="Open", width=110, height=30, corner_radius=8,
                 text_color=TEXT, command=lambda: open_path(ROOT)).pack()

        pf = section("Performance")
        r = self.setting_row(pf, "Memory", "RAM for Minecraft. 4 to 6 GB suits most PCs.")
        self.ram_lbl = ctk.CTkLabel(r, text="", text_color=ACCENT, font=("Segoe UI", 13))
        self.ram_lbl.pack(anchor="e")
        self.ram = ctk.CTkSlider(r, from_=2, to=16, number_of_steps=14, width=210,
                                 progress_color=ACCENT, button_color=ACCENT,
                                 button_hover_color=ACCENT_HI, command=self.on_ram)
        self.ram.set(self.cfg.get("ram", 4))
        self.on_ram(self.ram.get())
        self.ram.pack()
        r = self.setting_row(pf, "Optimized Java flags", "Tuned garbage collection for smoother frametimes.")
        self.opt_flags = ctk.BooleanVar(value=self.cfg.get("flags", True))
        ctk.CTkSwitch(r, text="", variable=self.opt_flags, progress_color=ACCENT).pack()

        ap = section("Appearance")
        r = self.setting_row(ap, "Colour theme", "Restart Slate after changing it.")
        self.theme_menu = ctk.CTkOptionMenu(
            r, values=list(THEMES), command=lambda v: (self.sync_cfg(), self.say(
                "Restart Slate to apply the new colours")), **om)
        self.theme_menu.set(THEME)
        self.theme_menu.pack()

        ab = section("About")
        r = self.setting_row(ab, "Slate Client 1.5", "Not an official Minecraft product. "
                             "Not affiliated with Mojang or Microsoft.")
        for text, p in (("Game log", GAME_LOG), ("Launcher log", APP_LOG)):
            FxButton(r, PANEL2, LINE, text=f"Open {text.lower()}", width=150, height=30,
                     corner_radius=8, text_color=TEXT,
                     command=lambda p=p: open_path(p) if Path(p).exists() else None
                     ).pack(pady=2)
        ctk.CTkLabel(ab, text=f"Files: {ROOT}", text_color=MUTED, font=("Segoe UI", 11)
                     ).pack(anchor="w", pady=10)

        for i, name in enumerate(self.set_pages):
            b = FxButton(side, PANEL, PANEL2, text=name, anchor="w", width=170, height=36,
                         corner_radius=8, text_color=TEXT, font=("Segoe UI", 13),
                         command=lambda n=name: self.show_setting(n))
            b.pack(padx=10, pady=(10 if i == 0 else 3, 3))
            self.set_btns[name] = b
        self.show_setting("General")
        return f

    def show_setting(self, name):
        for n, fr in self.set_pages.items():
            fr.pack_forget()
            b = self.set_btns[n]
            b._fx_base = LINE if n == name else PANEL
            safe(b, fg_color=b._fx_base)
        self.set_pages[name].pack(fill="both", expand=True)

    # ---------- versions & config
    def load_versions(self):
        try:
            vs = mll.fabric.get_stable_minecraft_versions()
        except Exception as e:
            self.say(f"Version list failed: {e}")
            return
        self.fabric_versions = list(vs)

        def apply():
            self.version.configure(values=vs)
            self.version.set(self.cfg.get("version", vs[0]) if vs else "")
            self.render_versions()
        self.after(0, apply)

    def sync_cfg(self):
        self.cfg.update({"ram": int(self.ram.get()), "flags": self.opt_flags.get(),
                         "anim": self.anim_var.get(), "skin": self.skin_sel,
                         "custom_skins": self.custom_skins, "close": self.close_menu.get(),
                         "size": self.size_menu.get(), "theme": self.theme_menu.get(),
                         "mods": {k: v.get() for k, v in self.mod_vars.items()}})
        if self.version.get() != "loading...":
            self.cfg["version"] = self.version.get()
        self.save_cfg()

    # ---------- launch
    def set_busy(self, busy):
        self.busy = busy
        self.launch_btn.fx_lock = busy
        self.launch_btn.configure(state="disabled" if busy else "normal",
                                  text="WORKING..." if busy else "LAUNCH")
        if busy:
            self.pulse(0.0)
        else:
            safe(self.launch_btn, fg_color=ACCENT)

    def pulse(self, t):
        if not self.busy:
            return
        safe(self.launch_btn, fg_color=lerp_color(ACCENT_DK, ACCENT, (math.sin(t) + 1) / 2))
        self.after(60, lambda: self.pulse(t + 0.3))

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
            self.on_close()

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
                "launcherVersion": "1.5", "username": s["name"], "uuid": s["id"],
                "token": s["access_token"]}
        size = self.cfg.get("size", "Default")
        if "x" in size:
            rw, rh = size.split("x")
            opts.update(customResolution=True, resolutionWidth=rw, resolutionHeight=rh)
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
