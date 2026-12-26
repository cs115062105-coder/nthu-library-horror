"""躲貓貓（雙人）的新介面（使用者 12/3：「做新介面」，照示意圖）：
- 上方訊息會疊起來（最多 3 則），紅＝危險、橘＝通報、黃＝一般、綠＝好事；不重要的放左下小字
- 物品欄、技能改成圖示格：冷卻時變暗＋秒數，可以用時框變綠
- 左上精簡：樓層、時間（剩 30 秒變紅閃）、考古題圈、抓錯叉、穿著
- 小地圖下面 1F–6F 樓層條：你在哪層、哪層有事
- 準心下方狀態倒數條；危險時畫面邊緣泛紅
- 按住 Tab 看事件紀錄
圖示都是 PIL 畫的，不靠字型（字型缺字會變方塊）。"""
from lang import EN, L, tokens
import math
import re

from PIL import Image, ImageDraw
from ursina import Entity, Text, Texture, camera, color, window

COL = {"danger": (235, 70, 60), "report": (245, 150, 50), "info": (245, 205, 80), "good": (90, 210, 120),
       "minor": (225, 225, 225)}
WHITE = (245, 245, 245)
FLOORS = ["6F", "5F", "4F", "3F", "2F", "1F"]
_tex = {}


def _en(e, on):
    """只有真的要切換才設 enabled（Ursina 每次設都會重新 stash/unstash，HUD 每幀幾十個）。"""
    if e.enabled != on:
        e.enabled = on


def text_w(msg, scale):
    """畫面上大概多寬（Text.width 對中文不準）：全形字算 2，半形算 1。"""
    line = max((msg or "").split("\n"), key=len)
    n = sum(2 if ord(ch) > 0x2E80 else 1 for ch in line)
    return n * 0.0118 * scale


def wrap(msg, limit):
    out = []
    for line in msg.split("\n"):
        cur, n = "", 0
        for tok in tokens(line):      # 英文單字不從中間切開
            w = sum(2 if ord(ch) > 0x2E80 else 1 for ch in tok)
            if n + w > limit and cur:
                out.append(cur.rstrip())
                tok = tok.lstrip()
                cur, n = "", 0
                w = sum(2 if ord(ch) > 0x2E80 else 1 for ch in tok)
            cur += tok
            n += w
        out.append(cur)
    return "\n".join(out)


def read_time(msg, secs):
    """英文同一句話長一倍，照長度多留一點時間（中文版不變）。"""
    return max(secs, min(7.0, 1.2 + len(msg) / 17)) if EN else secs


def rgb(c, a=255):
    return color.rgba32(c[0], c[1], c[2], a)


def _round_box(w, h, r, fill, outline=None, width=0):
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rounded_rectangle([width // 2, width // 2, w - 1 - width // 2, h - 1 - width // 2], r,
                                         fill=fill, outline=outline, width=width)
    return im


def card_tex(w, h, fill=(16, 17, 23, 225), outline=(255, 255, 255, 40), r=0.022, line=0.0025):
    """照畫面上的寬高（UI 單位）畫圓角卡片，圓角不會被拉歪（使用者 12/20：單人介面也統一成深色卡片）。"""
    key = ("card", round(w, 3), round(h, 3), fill, outline)
    if key not in _tex:
        k = 900
        W, H, R = max(8, int(w * k)), max(8, int(h * k)), int(r * k)
        t = Texture(_round_box(W, H, R, fill, outline, max(1, int(line * k)) if outline else 0))
        t.filtering = True
        _tex[key] = t
    return _tex[key]


def tex(name):
    """畫好的貼圖（快取）。"""
    if name in _tex:
        return _tex[name]
    if name.startswith("icon_"):
        im = draw_icon(name[5:], 256)
    elif name == "slot":
        im = _round_box(128, 128, 18, (20, 22, 28, 215), (230, 230, 230, 210), 5)
    elif name == "slot_ready":
        im = _round_box(128, 128, 18, (20, 22, 28, 215), (90, 210, 120, 255), 9)
    elif name == "slot_empty":
        im = _round_box(128, 128, 18, (20, 20, 25, 110), (200, 200, 200, 140), 4)
    elif name == "badge":
        im = _round_box(64, 64, 12, (240, 240, 240, 255))
    elif name == "panel":
        im = _round_box(256, 128, 20, (15, 15, 20, 190))
    elif name == "logbg":
        im = _round_box(256, 256, 18, (12, 12, 16, 245))
    elif name == "toast":
        im = _round_box(256, 64, 14, (15, 15, 20, 215))
    elif name == "pill":
        im = _round_box(128, 96, 18, (245, 245, 245, 235))
    elif name == "cross":
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line([(12, 12), (52, 52)], fill=(255, 255, 255, 255), width=11)
        d.line([(52, 12), (12, 52)], fill=(255, 255, 255, 255), width=11)
    elif name == "ring":
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse([6, 6, 58, 58], outline=(255, 255, 255, 255), width=7)
    elif name == "dot":
        im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse([4, 4, 60, 60], fill=(255, 255, 255, 255))
    elif name == "edge":
        w, h = 160, 90
        im = Image.new("RGBA", (w, h), (255, 255, 255, 0))
        px = im.load()
        for y in range(h):
            for x in range(w):
                d = min(x / w, (w - 1 - x) / w, y / h * 0.56, (h - 1 - y) / h * 0.56)   # 離邊多近
                a = max(0.0, 1 - d / 0.06) ** 2
                px[x, y] = (255, 255, 255, int(a * 255))
    else:
        raise KeyError(name)
    t = Texture(im)
    t.filtering = "mipmap" if name.startswith("icon_") else True
    _tex[name] = t
    return t


def draw_icon(kind, s):
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    W = (245, 245, 245, 255)
    Y = (245, 205, 80, 255)
    R = (235, 70, 60, 255)
    G = (90, 210, 120, 255)
    B = (120, 190, 250, 255)

    def person(cx, cy, sc, c):
        d.ellipse([cx - 9 * sc, cy - 30 * sc, cx + 9 * sc, cy - 12 * sc], fill=c)
        d.rounded_rectangle([cx - 15 * sc, cy - 8 * sc, cx + 15 * sc, cy + 28 * sc], 10 * sc, fill=c)

    def q(x0, y0, x1, y1):
        return [s * x0, s * y0, s * x1, s * y1]

    if kind == "ask":                   # 館員＋問號泡泡
        person(s * .36, s * .56, s / 80, W)
        d.rounded_rectangle(q(.52, .1, .92, .42), s * .06, fill=Y)
        d.polygon([(s * .58, s * .40), (s * .55, s * .53), (s * .68, s * .41)], fill=Y)
        d.arc(q(.64, .15, .80, .29), 200, 20, fill=(40, 40, 40, 255), width=int(s * .035))
        d.line([(s * .76, s * .26), (s * .72, s * .31)], fill=(40, 40, 40, 255), width=int(s * .035))
        d.ellipse(q(.705, .335, .745, .375), fill=(40, 40, 40, 255))
    elif kind == "cover":               # 兩個同學
        person(s * .34, s * .58, s / 90, B)
        person(s * .62, s * .52, s / 75, W)
    elif kind == "water":
        d.rounded_rectangle(q(.34, .3, .66, .88), s * .07, fill=B)
        d.rectangle(q(.42, .14, .58, .3), fill=(220, 220, 220, 255))
        d.rectangle(q(.34, .5, .66, .62), fill=(70, 130, 210, 255))
    elif kind == "boost":               # 針筒
        d.rounded_rectangle(q(.3, .38, .72, .58), s * .04, fill=W)
        d.rectangle(q(.36, .42, .58, .54), fill=R)
        d.rectangle(q(.72, .45, .88, .51), fill=W)
        d.rectangle(q(.18, .34, .3, .62), fill=W)
        d.rectangle(q(.1, .44, .18, .52), fill=W)
    elif kind == "book":
        d.polygon([(s * .5, s * .3), (s * .14, s * .22), (s * .14, s * .78), (s * .5, s * .86)], fill=(200, 80, 70, 255))
        d.polygon([(s * .5, s * .3), (s * .86, s * .22), (s * .86, s * .78), (s * .5, s * .86)], fill=(230, 110, 90, 255))
        for k in range(3):
            y = s * (.4 + k * .12)
            d.line([(s * .58, y), (s * .78, y - s * .03)], fill=W, width=int(s * .025))
    elif kind == "scan":                # 學長：探查（雷達）
        d.ellipse(q(.12, .12, .88, .88), outline=G, width=int(s * .05))
        d.ellipse(q(.32, .32, .68, .68), outline=G, width=int(s * .04))
        d.pieslice(q(.12, .12, .88, .88), -90, -30, fill=(90, 210, 120, 140))
        d.ellipse(q(.6, .25, .7, .35), fill=R)
    elif kind == "dash":                # 體保生：暴衝（跑鞋＋速度線）
        d.polygon([(s * .3, s * .45), (s * .55, s * .45), (s * .62, s * .58), (s * .88, s * .64), (s * .88, s * .76),
                   (s * .3, s * .76)], fill=Y)
        d.rectangle(q(.3, .72, .88, .78), fill=W)
        for k in range(3):
            y = s * (.42 + k * .12)
            d.line([(s * .06, y), (s * .22, y)], fill=W, width=int(s * .04))
    elif kind == "lock":                # 糾察隊長：鎖
        d.arc(q(.3, .12, .7, .56), 180, 360, fill=W, width=int(s * .08))
        d.line([(s * .34, s * .34), (s * .34, s * .46)], fill=W, width=int(s * .08))
        d.line([(s * .66, s * .34), (s * .66, s * .46)], fill=W, width=int(s * .08))
        d.rounded_rectangle(q(.22, .44, .78, .86), s * .06, fill=Y)
        d.ellipse(q(.45, .56, .55, .66), fill=(40, 40, 40, 255))
        d.rectangle(q(.48, .62, .52, .74), fill=(40, 40, 40, 255))
    elif kind == "trap":                # 埋伏者：感應器
        d.ellipse(q(.08, .5, .92, .9), outline=(235, 70, 60, 150), width=int(s * .03))
        d.ellipse(q(.22, .58, .78, .84), outline=R, width=int(s * .04))
        d.ellipse(q(.4, .64, .6, .78), fill=R)
        d.line([(s * .5, s * .62), (s * .5, s * .22)], fill=W, width=int(s * .05))
        d.ellipse(q(.42, .14, .58, .3), fill=W)
    elif kind == "dress":               # 變裝達人：外套
        d.polygon([(s * .3, s * .2), (s * .42, s * .15), (s * .5, s * .25), (s * .58, s * .15), (s * .7, s * .2),
                   (s * .88, s * .4), (s * .76, s * .5), (s * .7, s * .44), (s * .7, s * .85), (s * .3, s * .85),
                   (s * .3, s * .44), (s * .24, s * .5), (s * .12, s * .4)], fill=R)
        d.line([(s * .5, s * .25), (s * .5, s * .85)], fill=(120, 30, 30, 255), width=int(s * .03))
    elif kind == "frame":               # 騙子學弟：栽贓（假通報）
        d.rounded_rectangle(q(.16, .14, .84, .7), s * .06, fill=W)
        d.polygon([(s * .3, s * .68), (s * .26, s * .86), (s * .46, s * .7)], fill=W)
        d.line([(s * .3, s * .3), (s * .7, s * .54)], fill=R, width=int(s * .07))
        d.line([(s * .7, s * .3), (s * .3, s * .54)], fill=R, width=int(s * .07))
    elif kind == "elim":                # 書呆子：刪去法
        for k in range(4):
            y = s * (.16 + k * .19)
            d.rounded_rectangle([s * .16, y, s * .84, y + s * .13], s * .03, fill=W if k in (1, 3) else (110, 110, 110, 255))
        for k in (0, 2):
            y = s * (.225 + k * .19)
            d.line([(s * .1, y), (s * .9, y)], fill=R, width=int(s * .05))
    elif kind == "cloak":               # 社恐：虛線人影
        for k in range(10):
            a = k / 10 * 2 * math.pi
            x, y = s * .5 + math.cos(a) * s * .12, s * .3 + math.sin(a) * s * .12
            d.ellipse([x - s * .025, y - s * .025, x + s * .025, y + s * .025], fill=W)
        for k in range(9):
            y = s * (.5 + k * .045)
            d.line([(s * .3, y), (s * .7, y)], fill=(245, 245, 245, 70 + 20 * (k % 2)), width=int(s * .02))
    elif kind == "twin":                # 影分身：三個人影
        person(s * .25, s * .58, s / 95, (180, 180, 190, 140))
        person(s * .75, s * .58, s / 95, (180, 180, 190, 140))
        person(s * .5, s * .55, s / 78, W)
    elif kind == "lift":                # 工讀生：運書電梯
        d.rounded_rectangle(q(.2, .1, .8, .9), s * .05, outline=W, width=int(s * .05))
        d.line([(s * .5, s * .12), (s * .5, s * .88)], fill=W, width=int(s * .03))
        d.polygon([(s * .35, s * .38), (s * .27, s * .5), (s * .43, s * .5)], fill=Y)
        d.polygon([(s * .65, s * .62), (s * .57, s * .5), (s * .73, s * .5)], fill=Y)
    else:
        d.ellipse(q(.3, .3, .7, .7), fill=W)
    return im


def ui_quad(parent, texture=None, col=color.white, z=0.0, **kw):
    return Entity(parent=parent, model="quad", texture=texture, color=col, z=z, **kw)


class Slot:
    """一格：外框、圖示、冷卻遮罩、秒數、左上角按鍵、下面名字。"""
    SIZE = 0.085

    def __init__(self, parent, key):
        s = self.SIZE
        self.root = Entity(parent=parent)
        self.frame = ui_quad(self.root, tex("slot"), scale=s, z=0.02)
        self.icon = ui_quad(self.root, None, scale=s * 0.8, z=0.01)
        self.dim = ui_quad(self.root, None, color.rgba32(0, 0, 0, 175), origin=(0, -0.5), z=0.005,
                           position=(0, -s / 2 + 0.003), scale=(s - 0.006, 0))
        self.secs = Text(parent=self.root, origin=(0, 0), z=-0.01, scale=1.5, color=color.white)
        self.badge = ui_quad(self.root, tex("badge"), scale=0.026, position=(-s / 2 + 0.004, s / 2 - 0.004), z=-0.01)
        self.key = Text(parent=self.root, text=key, origin=(0, 0), position=(-s / 2 + 0.004, s / 2 - 0.004), z=-0.02,
                        scale=0.85, color=color.rgb32(20, 20, 20))
        # 英文名字比格子寬：小一點、換行，不然會跟隔壁疊在一起
        self.name = Text(parent=self.root, origin=L((0, 0), (0, 0.5)), position=(0, -s / 2 - L(0.018, 0.008)),
                         scale=L(0.85, 0.75), color=color.white)

    def set(self, icon, name, frac=0.0, secs="", ready=False):
        """icon=None：空格。frac：冷卻剩幾成（0 = 可以用）。"""
        if icon is None:
            self.frame.texture = tex("slot_empty")
            self.icon.enabled = False
            self.dim.scale_y = 0
            self.secs.text = ""
            self.name.text = L("（空）", "(empty)")
            self.name.color = color.rgb32(160, 160, 160)
            return
        self.frame.texture = tex("slot_ready" if ready else "slot")
        self.icon.enabled = True
        self.icon.texture = tex("icon_" + icon)
        self.dim.scale_y = (self.SIZE - 0.006) * max(0.0, min(1.0, frac))
        self.secs.text = secs
        self.name.text = wrap(name, 11) if EN else name
        self.name.color = color.white


class Hud:
    def __init__(self, g):
        self.g = g
        self.root = Entity(parent=camera.ui, z=-0.2, enabled=False)
        self.left = Entity(parent=self.root)      # 貼左緣
        self.right = Entity(parent=self.root)     # 貼右緣
        # 左上資訊
        self.panel = ui_quad(self.left, tex("panel"), origin=(-0.5, 0.5), position=(0.015, 0.49), scale=(0.5, 0.2),
                             z=0.05)
        self.floor_t = Text(parent=self.left, position=(0.035, 0.468), scale=1.3, color=color.white)
        self.time_t = Text(parent=self.left, position=(0.105, 0.475), scale=2.0, color=color.white)
        self.role_t = Text(parent=self.left, position=(0.32, 0.465), scale=1.0, color=rgb(COL["info"]))
        self.row = []
        for k in range(3):          # 第三行：多人時「還在場上幾個室友」
            y = 0.405 - k * 0.048
            lab = Text(parent=self.left, position=(0.035, y + 0.012), scale=1.0, color=color.white)
            pips = [ui_quad(self.left, None, scale=0.024, position=(0.175 + i * 0.032, y)) for i in range(6)]
            note = Text(parent=self.left, position=(0.255, y + 0.011), scale=0.85, color=color.rgb32(170, 170, 170))
            self.row.append((lab, pips, note))
        self.look_t = Text(parent=self.left, position=(0.035, 0.322), scale=0.8, color=color.rgb32(150, 200, 245))
        # 上方訊息（最多 3 則）
        self.toasts = []
        for k in range(3):
            bg = ui_quad(self.root, tex("toast"), z=0.03)
            stripe = ui_quad(self.root, None, z=0.02)
            t = Text(parent=self.root, origin=(0, 0), z=0.01, scale=1.55 if k == 0 else 1.15)
            self.toasts.append((bg, stripe, t))
        self.items = []           # [text, level, 剩幾秒]
        # 左下小字
        self.minor_t = [Text(parent=self.left, position=(0.03, -0.2 - k * 0.035), scale=0.95, color=color.white)
                        for k in range(3)]
        self.minors = []
        self.tab_t = Text(parent=self.left, text=L("按住 Tab 看紀錄", "Hold Tab for the log"), position=(0.03, -0.31), scale=0.75,
                          color=color.rgb32(150, 150, 150))
        # 物品欄＋技能
        self.bar = Entity(parent=self.root, y=-0.4)
        self.slots = [Slot(self.bar, "1"), Slot(self.bar, "2"), Slot(self.bar, "Q")]
        for i, s in enumerate(self.slots):
            s.root.x = (-0.11, 0.0, 0.13)[i]
        # 樓層條
        self.strip = []
        for i, f in enumerate(FLOORS):
            pill = ui_quad(self.right, tex("pill"), scale=(0.058, 0.04), z=0.02)
            t = Text(parent=self.right, text=f, origin=(0, 0), scale=1.0, z=0.01)
            mark = ui_quad(self.right, None, scale=0.02, z=0.01)
            self.strip.append((f, pill, t, mark))
        self.strip_bg = ui_quad(self.right, tex("panel"), z=0.03)
        self.marks = {}           # 樓層 -> [level, 剩幾秒]
        # 狀態倒數
        self.st_bg = ui_quad(self.root, tex("toast"), position=(0, -0.125), scale=(0.2, 0.045), z=0.03)
        self.st_bar = ui_quad(self.root, None, origin=(-0.5, 0), position=(-0.085, -0.142), scale=(0.17, 0.005), z=0.02)
        self.st_t = Text(parent=self.root, origin=(0, 0), position=(0, -0.12), scale=1.0, z=0.01)
        # 畫面邊緣泛紅
        self.edge = ui_quad(self.root, tex("edge"), rgb((230, 40, 40), 0), z=0.5)
        self.edge_t = 0.0
        # Tab 紀錄
        self.log = []
        self.log_bg = ui_quad(self.root, tex("logbg"), scale=(0.8, 0.66), position=(0, 0.02), z=-0.1, enabled=False)
        self.log_title = Text(parent=self.root, text=L("事件紀錄（放開 Tab 關閉）", "Event log (release Tab to close)"), origin=(0, 0), position=(0, 0.31),
                              z=-0.11, scale=1.3, enabled=False)
        self.log_rows = []
        for k in range(9):
            y = 0.24 - k * 0.058
            tt = Text(parent=self.root, position=(-0.34, y), z=-0.11, scale=1.0, color=color.rgb32(160, 160, 160),
                      enabled=False)
            bar = ui_quad(self.root, None, position=(-0.255, y - 0.012), scale=(0.007, 0.03), z=-0.11, enabled=False)
            mt = Text(parent=self.root, position=(-0.23, y), z=-0.11, scale=L(1.05, 0.8), enabled=False)
            self.log_rows.append((tt, bar, mt))
        self.clock = L("開局", "start")

    # ---------- 開關 ----------
    def show(self, on):
        self.active = on
        self.root.enabled = False      # 第一次 update 才出現（載入畫面時不要先冒出來）
        self.items, self.minors, self.log, self.marks = [], [], [], {}
        self.clock = L("開局", "start")
        self.edge_t = 0.0
        self.show_log(False)
        self.layout_toasts()

    @property
    def on(self):
        return getattr(self, "active", False)

    # ---------- 訊息 ----------
    def push(self, msg, level=None, secs=3.0):
        msg = (msg or "").strip()
        if not msg:
            return
        level = level or "info"
        self.log.append((self.clock, level, msg.replace("\n", " ")))
        self.log = self.log[-40:]
        if level == "minor":
            self.minors.insert(0, [msg.replace("\n", " "), max(2.5, secs)])
            self.minors = self.minors[:3]
            self.layout_minor()
            return
        self.items = [it for it in self.items if it[0] != msg]
        secs = read_time(msg, secs)
        self.items.insert(0, [msg, level, max(2.5, secs + 1.0)])
        self.items = self.items[:3]
        if level in ("danger", "report"):
            for f in re.findall(r"([1-6]F)", msg)[:1]:
                self.marks[f] = [level, 30.0]
        if level == "danger":
            self.edge_t = 1.2
        self.layout_toasts()

    def layout_toasts(self):
        if getattr(self, "log_open", False):
            return
        y = 0.355
        for k, (bg, stripe, t) in enumerate(self.toasts):
            on = k < len(self.items)
            bg.enabled = stripe.enabled = t.enabled = on
            if not on:
                continue
            msg, level, _ = self.items[k]
            small = EN and (k > 0 or len(msg) > 34)      # 英文長句：字小一點、一行寬一點，才不會一路蓋到準心
            size = (1.15 if k == 0 else 0.95) if small else (1.55 if k == 0 else 1.15)
            if t.scale_x != size:
                t.scale = size
            msg = wrap(msg, (48 if k == 0 else 58) if small else (34 if k == 0 else 48))
            t.text = msg
            t.color = rgb(COL[level])
            lines = msg.count("\n") + 1
            h = ((0.036 if k == 0 else 0.03) if small else (0.05 if k == 0 else 0.04)) * lines + 0.012
            w = text_w(msg, t.scale_x) + 0.07
            t.position = (0.008, y - h / 2)
            bg.position, bg.scale = (0, y - h / 2), (w, h)
            stripe.color = rgb(COL[level])
            stripe.position, stripe.scale = (-w / 2 + 0.006, y - h / 2), (0.009, h - 0.01)
            y -= h + 0.012

    def layout_minor(self):
        for k, t in enumerate(self.minor_t):
            t.text = self.minors[k][0] if k < len(self.minors) else ""

    def show_log(self, on):
        on = on and self.root.enabled
        self.log_bg.enabled = self.log_title.enabled = on
        self.log_open = on
        for bg, stripe, t in self.toasts:          # 紀錄打開時上方訊息先收起來，不然會疊在一起
            bg.enabled = stripe.enabled = t.enabled = False
        if not on:
            self.layout_toasts()
        rows = self.log[-len(self.log_rows):][::-1]
        for k, (tt, bar, mt) in enumerate(self.log_rows):
            have = on and k < len(rows)
            tt.enabled = bar.enabled = mt.enabled = have
            if have:
                tt.text, lv, mt.text = rows[k]
                bar.color = rgb(COL[lv])
                if EN:                       # 英文一行放不下：小字排兩行，最後面的樓層才看得到
                    two = wrap(mt.text, 60).split("\n")
                    mt.text = "\n".join(two[:2]) + ("..." if len(two) > 2 else "")
                    mt.y = tt.y + (0.008 if len(two) > 1 else -0.003)
                    continue
                most = 26
                if len(mt.text) > most:
                    mt.text = mt.text[:most - 1] + "…"
        if on and not rows:
            self.log_rows[0][2].enabled = True
            self.log_rows[0][2].text = L("還沒有事情發生。", "Nothing has happened yet.")

    # ---------- 每幀 ----------
    def update(self, dt, panel, slots, floor, floor_marks, status):
        """panel=dict(floor,time,secs_left,role,rows=[(label,filled,total,kind,note)],look)
        slots=[(icon,name,frac,secs,ready)]*3，floor_marks={樓層:'done'/'todo'}，status=(text,level,frac) 或 None"""
        self.root.enabled = True
        ar = window.aspect_ratio
        self.left.x = -ar / 2
        self.right.x = ar / 2
        # 左上
        self.clock = panel["time"]
        self.floor_t.text = panel["floor"]
        self.time_t.text = L("剩 ", "Left ") + panel["time"]
        hurry = panel["secs_left"] <= 30
        blink = hurry and int(panel["secs_left"] * 2) % 2 == 0
        self.time_t.color = rgb(COL["danger"], 140 if blink else 255) if hurry else color.white
        self.role_t.text = panel["role"]
        for k, (lab, pips, note) in enumerate(self.row):
            r = panel["rows"][k] if k < len(panel["rows"]) else None
            _en(lab, r is not None)
            _en(note, r is not None)
            for i, p in enumerate(pips):
                _en(p, r is not None and i < r[2])
                if not p.enabled:
                    continue
                filled = i < r[1]
                if r[3] == "circle":
                    p.texture = tex("dot" if filled else "ring")
                    p.color = rgb(COL["good"]) if filled else color.white
                else:
                    p.texture = tex("cross")
                    p.color = rgb(COL["danger"]) if filled else color.rgba32(120, 120, 120, 255)
            if r:
                lab.text = r[0]
                note.text = r[4]
                note.x = 0.175 + r[2] * 0.032 - 0.005
        self.look_t.text = panel.get("look", "")
        extra = 0.048 * max(0, len(panel["rows"]) - 2)
        self.look_t.y = 0.322 - extra
        # 12/16 使用者：黑框要對齊 → 高度照實際字的底算，上下留一樣的邊（0.02）
        if self.look_t.text:
            bottom = self.look_t.y - self.look_t.height * self.look_t.scale_y
        else:
            bottom = 0.405 - 0.048 * (len(panel["rows"]) - 1) - 0.014
        self.panel.scale_y = self.panel.y - bottom + 0.016
        self.panel.scale_x = max(0.5, text_w(self.look_t.text, 0.8) + 0.04,
                                 self.role_t.x + text_w(self.role_t.text, 1.0) + 0.04,
                                 *(n.x + text_w(n.text, 0.85) + 0.02 for _, _, n in self.row if n.enabled))
        # 訊息倒數
        changed = False
        for it in self.items:
            it[2] -= dt
        if any(it[2] <= 0 for it in self.items):
            self.items = [it for it in self.items if it[2] > 0]
            changed = True
        if changed:
            self.layout_toasts()
        if self.minors:
            for it in self.minors:
                it[1] -= dt
            n = len(self.minors)
            self.minors = [it for it in self.minors if it[1] > 0]
            if len(self.minors) != n:
                self.layout_minor()
        # 物品欄
        for s, v in zip(self.slots, slots):
            s.set(*v)
        # 樓層條（小地圖下面）
        mm = self.g.minimap
        top = (mm.root.y - mm.h / 2 - 0.035) if mm.root.enabled and not mm.big else 0.4
        x = -0.06
        for i, (f, pill, t, mark) in enumerate(self.strip):
            y = top - 0.022 - i * 0.046
            pill.position = (x, y)
            t.position = (x, y)
            here = f == floor
            pill.enabled = here
            t.color = color.rgb32(20, 20, 20) if here else color.white
            mark.position = (x - 0.046, y)
            m = self.marks.get(f)
            fm = floor_marks.get(f)
            if m:
                mark.enabled = True
                mark.texture = tex("dot")
                mark.color = rgb(COL[m[0]], int(255 * min(1.0, m[1] / 5 + 0.25)))
            elif fm:
                mark.enabled = True
                mark.texture = tex("dot" if fm == "done" else "ring")
                mark.color = rgb(COL["good"] if fm == "done" else COL["info"])
            else:
                mark.enabled = False
        self.strip_bg.position = (x - 0.012, top - 0.022 - 2.5 * 0.046)
        self.strip_bg.scale = (0.11, 6 * 0.046 + 0.02)
        for f in list(self.marks):
            self.marks[f][1] -= dt
            if self.marks[f][1] <= 0:
                del self.marks[f]
        # 狀態
        on = status is not None
        self.st_bg.enabled = self.st_bar.enabled = self.st_t.enabled = on
        if on:
            text, level, frac = status
            self.st_t.text = text
            self.st_t.color = self.st_bar.color = rgb(COL[level])
            self.st_bg.scale_x = max(0.2, text_w(self.st_t.text, 1.0) + 0.05)
            self.st_bar.x = -0.085
            self.st_bar.scale_x = 0.17 * max(0.0, min(1.0, frac))
        # 邊緣泛紅
        self.edge.scale = (ar, 1)
        if self.edge_t > 0:
            self.edge_t -= dt
        a = max(0.0, min(1.0, self.edge_t / 0.6)) * (0.75 + 0.25 * math.sin(self.edge_t * 18))
        self.edge.alpha = a * 0.6
