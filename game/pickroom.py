"""雙人躲貓貓的 3D 選角大廳（使用者：做成真的大廳，走到角色前面按 E 看介紹）。

· 使用者（12/2）：兩邊在同一間會看到對方走去哪個角色前面 → 分成兩間：每台電腦只蓋「自己陣營」那間，
  抓人的在「糾察隊辦公室」、偷卷室友在「宿舍交誼廳」，看不到對方，也不傳位置。
· 角色台沿著左右兩面牆排，房間長度照角色數量自動變長（之後加角色只要在 CHARS／LOOK 加一筆）。
· 走到角色前面按 E 跳出角色卡，再按一次 E 選他；選好後走到門口的地墊上就是「準備好了」，
  兩邊都站上去才開始。門旁邊有一張「對手角色一覽」海報，按 E 看對方陣營有哪些技能。
· 角色卡、名牌、狀態列的字都先用 PIL 畫成圖片再貼上去，字不會糊掉或疊在一起。
"""
import lang
import math

from PIL import Image, ImageDraw
from ursina import Entity, Texture, Vec3, camera, color, destroy, time

import body
import fastops
import textures as tx
from npc import Person
from shading import light_scene

BASE = Vec3(-600, 0, -600)
HALF_X = 5.0                         # 房間半寬（x）；半長照角色數量算（room_len）
MAT_HALF = (1.5, 0.9)                # 門口「準備好了」地墊的半寬、半長
NEAR = 2.0                           # 離角色多近可以按 E
SIDE_COL = {"catcher": (200, 70, 50), "roommate": (60, 110, 190)}
GAP = 2.4                            # 同一面牆上兩個角色台的間距
ROOM = {   # 兩間房間的樣子：名字、牆、地板、護牆板
    "catcher": dict(name="糾察隊辦公室", wall=(214, 220, 228), floor=(128, 132, 140), trim=(70, 80, 100)),
    "roommate": dict(name="宿舍交誼廳", wall=(240, 228, 206), floor=(176, 136, 96), trim=(150, 112, 78)),
}


def room_len(n):
    """n 個角色，左右牆各放一半，算出房間半長。"""
    per = (n + 1) // 2
    return max(6.0, per * GAP / 2 + 3.4)


def slot_pos(i, n):
    """第 i 個角色台的位置和面向：偶數在左牆、奇數在右牆，從南往北排。"""
    L = room_len(n)
    x = -HALF_X + 1.5 if i % 2 == 0 else HALF_X - 1.5
    z = -L + 2.6 + (i // 2) * GAP
    return Vec3(x, 0, z), (90 if x < 0 else -90)


# 角色的打扮：外套、褲子、頭髮、髮型、眼鏡、帽子、書包、手上的東西
LOOK = {
    "senior":   dict(shirt=(55, 65, 110), pants=(50, 50, 60), hair=(30, 25, 22), style="side", glasses=True,
                     prop="clipboard"),
    "athlete":  dict(shirt=(200, 50, 45), pants=(30, 30, 34), hair=(25, 22, 20), style="short", glasses=False,
                     hat=("cap", (30, 30, 34)), prop="ball"),
    "guard":    dict(shirt=(225, 190, 50), pants=(40, 45, 60), hair=(30, 25, 22), style="short", glasses=False,
                     hat=("cap", (40, 55, 110)), prop="armband"),
    "stalker":  dict(shirt=(38, 38, 44), pants=(30, 30, 34), hair=(20, 18, 18), style="bangs", glasses=False,
                     hat=("beanie", (30, 30, 34)), hood=True, prop="sensor"),
    "dresser":  dict(shirt=(230, 120, 170), pants=(70, 95, 140), hair=(140, 100, 70), style="long", glasses=False,
                     hat=("beanie", (200, 60, 60)), prop="rack"),
    "faker":    dict(shirt=(60, 130, 70), pants=(150, 135, 105), hair=(55, 38, 28), style="short", glasses=False,
                     hat=("cap", (225, 190, 50)), prop="phone"),
    "nerd":     dict(shirt=(236, 236, 232), pants=(40, 45, 60), hair=(30, 25, 22), style="bun", glasses=True,
                     bag=(40, 80, 150), prop="books"),
    "shy":      dict(shirt=(130, 130, 142), pants=(30, 30, 34), hair=(55, 38, 28), style="bangs", glasses=False,
                     hood=True, prop="shy"),
    "twin":     dict(shirt=(80, 60, 120), pants=(30, 30, 34), hair=(25, 22, 20), style="bangs", glasses=False,
                     prop="smoke"),
    "worker":   dict(shirt=(70, 120, 90), pants=(40, 45, 60), hair=(30, 25, 22), style="short", glasses=False,
                     hat=("cap", (70, 120, 90)), prop="box"),
}


def dress_char(p, key):
    """把小人打扮成某個角色（選角大廳的台子上、對方玩家的身體都用這個）。"""
    lk = LOOK.get(key)
    if not lk:
        return
    p.dress(jacket=lk["shirt"], hat=lk.get("hat"), bag=lk.get("bag"))
    p.set_glasses(lk["glasses"])


def make_person(key):
    lk = LOOK[key]
    p = Person(shirt=color.rgb32(*lk["shirt"]), pants=lk["pants"], hair=lk["hair"], style=lk["style"],
               glasses=lk["glasses"], top="hoodie" if lk.get("hood") else "jacket")
    dress_char(p, key)
    return p


def _mesh(build):
    s = body.Shape()
    build(s)
    return s.mesh()


def add_prop(p, key):
    """手上的東西和姿勢。小人的正面是 +z。"""
    kind = LOOK[key]["prop"]
    arms, elbows = p.arms, p.elbows

    def hold(i, up=-25, bend=-75):
        arms[i].rotation_x, arms[i].rotation_z = up, 0
        elbows[i].rotation_x = bend

    if kind == "books":          # 兩手抱一大疊書在胸前，疊到下巴（使用者 12/9：看起來要像學霸）
        hold(0), hold(1)
        cols = [(170, 50, 45), (50, 90, 160), (230, 190, 70), (70, 130, 80), (120, 70, 140), (236, 236, 232),
                (40, 40, 46)]
        p._part(p.torso, _mesh(lambda s: [s.box((0.012 * ((k * 5) % 3 - 1), 0.27 + k * 0.052, 0.24),
                                                (0.3 - (k % 3) * 0.03, 0.048, 0.22 - (k % 2) * 0.02), c,
                                                rot=(0, (k * 7) % 11 - 5, 0))
                                          for k, c in enumerate(cols)]))
    elif kind == "ball":         # 體保生：運動頭帶、球衣白條紋，右手把籃球舉高、左手插腰（使用者 12/9：看起來要強）
        hold(1, up=-70, bend=-45)
        arms[0].rotation_z, arms[0].rotation_x = 25, 15
        elbows[0].rotation_x = -100
        p._part(p.hands[1], _mesh(lambda s: s.ellipsoid((0, -0.02, 0.1), (0.12, 0.12, 0.12), (220, 110, 40),
                                                        seg=16, rings=10)))
        p._part(p.head, _mesh(lambda s: s.loft([(0.075, 0.136, 0.146), (0.12, 0.127, 0.139)], (245, 245, 245),
                                               seg=18)))
        p._part(p.torso, _mesh(lambda s: [s.loft([(y, rx + 0.006, rz + 0.006), (y + 0.03, rx + 0.006, rz + 0.006)],
                                                 (245, 245, 245), seg=18)
                                          for y, rx, rz in ((0.36, 0.166, 0.104), (0.42, 0.176, 0.11))]))
    elif kind == "clipboard":    # 學長拿著板夾在看
        hold(0, up=-30, bend=-80)
        p._part(p.hands[0], _mesh(lambda s: (s.box((0, 0, 0.05), (0.24, 0.32, 0.02), (150, 110, 70), rot=(60, 0, 0)),
                                            s.box((0, 0.01, 0.065), (0.2, 0.26, 0.004), (245, 245, 240),
                                                  rot=(60, 0, 0)))))
    elif kind == "armband":      # 糾察隊：左臂紅色臂章、手插腰
        p._part(p.arms[0], _mesh(lambda s: s.loft([(-0.16, 0.062, 0.062), (-0.06, 0.064, 0.064)], (200, 40, 35),
                                                  seg=14)))
        for i in (0, 1):
            arms[i].rotation_z = 35 if i == 0 else -35
            elbows[i].rotation_x = -95
    elif kind == "sensor":       # 埋伏者：手上一個閃紅燈的小感應器
        hold(1, up=-40, bend=-55)
        p._part(p.hands[1], _mesh(lambda s: (s.box((0, -0.02, 0.05), (0.1, 0.06, 0.1), (40, 40, 45)),
                                            s.ellipsoid((0, 0.015, 0.05), (0.025, 0.02, 0.025), (255, 40, 40)))))
    elif kind == "phone":        # 騙子學弟：低頭滑手機
        hold(1, up=-30, bend=-90)
        p.head.rotation_x = 14
        p._part(p.hands[1], _mesh(lambda s: (s.box((0, 0, 0.04), (0.08, 0.15, 0.012), (25, 25, 28), rot=(70, 0, 0)),
                                            s.box((0, 0.003, 0.048), (0.07, 0.13, 0.002), (120, 200, 255),
                                                  rot=(70, 0, 0)))))
    elif kind == "shy":          # 社恐：低頭、兩手抱胸
        p.head.rotation_x = 18
        for i in (0, 1):
            arms[i].rotation_x, arms[i].rotation_z = -30, 15 if i == 0 else -15
            elbows[i].rotation_x = -110
    elif kind == "rack":         # 變裝達人：旁邊一個衣架，掛幾件外套
        pass
    elif kind == "smoke":        # 影分身：起跑的姿勢，腳邊一團煙
        arms[0].rotation_x, arms[1].rotation_x = -45, 40
        elbows[0].rotation_x = elbows[1].rotation_x = -70
        p._part(p.root, _mesh(lambda s: [s.ellipsoid((x, y, z), (r, r * 0.8, r), (215, 215, 222), seg=12, rings=8)
                                         for x, y, z, r in ((-0.35, 0.2, -0.1, 0.22), (0.3, 0.15, 0.05, 0.18),
                                                            (-0.1, 0.12, -0.35, 0.16), (0.12, 0.35, -0.25, 0.14))]))
    elif kind == "box":          # 工讀生：兩手抱一箱要上架的書
        hold(0, up=-30, bend=-70), hold(1, up=-30, bend=-70)
        p._part(p.torso, _mesh(lambda s: (s.box((0, 0.3, 0.27), (0.42, 0.28, 0.3), (190, 150, 100)),
                                          s.box((0, 0.445, 0.27), (0.43, 0.012, 0.03), (220, 200, 150)),
                                          s.box((-0.08, 0.47, 0.25), (0.07, 0.06, 0.2), (50, 90, 160)),
                                          s.box((0.05, 0.47, 0.25), (0.07, 0.05, 0.2), (170, 50, 45)))))


def rack(parent, x, z):
    """變裝達人旁邊的移動衣架。"""
    def build(s):
        metal = (190, 190, 195)
        for dz in (-0.45, 0.45):
            s.tube(0.02, 1.55, 0.018, 0.018, metal, at=(0, 0, dz))
            s.box((0, 0.02, dz), (0.4, 0.03, 0.05), metal)
        s.tube(-0.47, 0.47, 0.016, 0.016, metal, at=(0, 1.55, 0), rot=(90, 0, 0))
        for k, c in enumerate([(50, 90, 170), (225, 190, 50), (60, 130, 70), (200, 50, 45), (236, 236, 232)]):
            zz = -0.36 + k * 0.18
            s.loft([(1.5, 0.03, 0.02), (1.42, 0.2, 0.06), (0.85, 0.2, 0.07)], c, seg=10, at=(0, 0, zz))
    e = Entity(parent=parent, model=_mesh(build), position=(x, 0, z))
    return e


def _font_img(font_path, size):
    return tx._font(font_path, size)


def card_image(font_path, title, sub, body_lines, foot, accent=(226, 112, 42), w=900, h=380, cd=""):
    """角色卡（跟主選單同一個樣式）：圓角深色底、黃色名字、技能標籤、說明、最下面一行操作提示。"""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 26, fill=(14, 16, 24, 225), outline=accent + (255,), width=3)
    f = _font_img(font_path, 58)
    d.text((44, 26), title, font=f, fill=(255, 206, 64))
    x = 44 + d.textlength(title, font=f) + 26
    fs = _font_img(font_path, 28)
    tw = d.textlength(sub, font=fs)
    d.rounded_rectangle([x, 44, x + tw + 36, 92], 24, fill=accent + (255,))
    d.text((x + 18, 68), sub, font=fs, fill=(255, 255, 255), anchor="lm")
    if cd:
        d.text((w - 40, 68), cd, font=_font_img(font_path, 28), fill=(165, 170, 185), anchor="rm")
    y = 126
    fb = _font_img(font_path, 30)
    for line in body_lines:
        for chunk in wrap(line, 27):
            d.text((44, y), chunk, font=fb, fill=(235, 235, 240))
            y += 42
    d.text((w - 40, h - 30), foot, font=_font_img(font_path, 25), fill=(165, 170, 185), anchor="rd")
    return img


def wrap(s, n):
    if lang.en():
        return lang.wrap_words(lang.tr(s), int(n * 1.8)).split("\n")
    return [s[i:i + n] for i in range(0, len(s), n)] or [""]


def plate_image(font_path, name, skill, accent):
    img = Image.new("RGB", (320, 120), (20, 20, 24))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 319, 119], outline=accent, width=4)
    for text, size, y, fill in ((name, 46, 10, (245, 240, 228)), (skill, 30, 68, accent)):
        f = _font_img(font_path, size)
        d.text(((320 - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)
    return img


def banner_image(font_path, text, sub, bg, w=1024, h=200):
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    for t, size, y in ((text, 92, 18), (sub, 40, 130)):
        f = _font_img(font_path, size)
        d.text(((w - d.textlength(t, font=f)) / 2, y), t, font=f, fill=(250, 246, 236))
    return img


def bar_image(font_path, head, sub, chips, w=1900, h=200):
    """選角大廳上方的狀態列：左邊「選角大廳」＋你是誰，右邊兩個狀態標籤（準備好了變綠色）。"""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    grad = Image.new("L", (1, h))
    grad.putdata([int(215 * (1 - y / h) ** 0.9) for y in range(h)])
    band = Image.new("RGBA", (w, h), (8, 8, 14, 255))
    band.putalpha(grad.resize((w, h)))
    img.alpha_composite(band)
    d = ImageDraw.Draw(img)
    f = _font_img(font_path, 60)
    d.text((60, 30), "選角大廳", font=f, fill=(255, 206, 64), stroke_width=2, stroke_fill=(60, 40, 0))
    x = 60 + d.textlength("選角大廳", font=f) + 36
    d.text((x, 46), head, font=_font_img(font_path, 38), fill=(238, 238, 242))
    d.text((62, 116), sub, font=_font_img(font_path, 32), fill=(215, 217, 228))
    fc = _font_img(font_path, 32)
    right = w - 50
    for text, on in reversed(chips):
        tw = d.textlength(text, font=fc)
        d.rounded_rectangle([right - tw - 56, 34, right, 98], 32,
                            fill=(70, 170, 100, 255) if on else (70, 72, 84, 255))
        d.text((right - 28, 66), text, font=fc, fill=(245, 245, 245), anchor="rm")
        right -= tw + 56 + 20
    return img


def poster_image(font_path, title, rows, accent, w=520, h=680):
    """門旁邊的「對手角色一覽」海報。"""
    img = Image.new("RGB", (w, h), (250, 246, 236))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, 110], fill=accent)
    f = _font_img(font_path, 52)
    d.text(((w - d.textlength(title, font=f)) / 2, 24), title, font=f, fill=(255, 255, 255))
    y = 140
    step = min(110, (h - 210) // max(1, len(rows)))      # 角色變多就排緊一點，不壓到最下面那行字
    for name, skill in rows:
        d.text((36, y), name, font=_font_img(font_path, 40), fill=(40, 40, 46))
        d.text((36, y + 46), skill, font=_font_img(font_path, 30), fill=accent)
        y += step
    f = _font_img(font_path, 28)
    t = "走過來按 E 看技能"
    d.text(((w - d.textlength(t, font=f)) / 2, h - 50), t, font=f, fill=(120, 120, 126))
    return img


def note_image(font_path, lines, ink, bg, w=560, h=340):
    """白板上的字、宿舍公告。"""
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    y = 22
    for i, t in enumerate(lines):
        f = _font_img(font_path, 64 if i == 0 else 46)
        d.text(((w - d.textlength(t, font=f)) / 2, y), t, font=f, fill=ink)
        y += 92 if i == 0 else 70
    return img


def tex(img):
    return Texture(img, filtering="bilinear")


class PickRoom:
    def __init__(self, game):
        self.game = game
        self.font = game.font_path
        self.root = None
        self.active = False
        self.ui = Entity(parent=camera.ui, z=-0.5, enabled=False)
        self.bar = Entity(parent=self.ui, model="quad", position=(0, 0.42), scale=(1.78, 0.156))
        self.card = Entity(parent=self.ui, model="quad", position=(0, -0.24), scale=(0.84, 0.355), enabled=False)
        self.prompt = Entity(parent=self.ui, model="quad", position=(0, -0.06), scale=(0.7 * 0.8, 0.084 * 0.8), enabled=False)
        self.note = Entity(parent=self.ui, model="quad", position=(0, 0.26), scale=(1.1 * 0.9, 0.084 * 0.9), enabled=False)
        self.note_t = 0.0
        self.cache = {}
        self.driver = Entity(update=self.update, enabled=False)

    # ---------- 蓋房間 ----------
    def build(self, role):
        from versus import CHARS, MODES, ROLE_NAME
        root = Entity(position=BASE)
        self.root = root
        look = ROOM[role]
        keys = list(CHARS[role])
        n = len(keys)
        W, L = HALF_X, room_len(n)
        self.L = L
        wall, trim = color.rgb32(*look["wall"]), color.rgb32(*look["trim"])

        def box(pos, scale, col, solid=True, **kw):
            return Entity(parent=root, model="cube", position=pos, scale=scale, color=col,
                          collider="box" if solid else None, **kw)
        Entity(parent=root, model="quad", rotation_x=90, position=(0, 0.002, 0), scale=(2 * W, 2 * L),
               color=color.rgb32(*look["floor"]))
        if role == "roommate":          # 交誼廳：木地板的縫
            for k in range(int(2 * W / 0.6)):
                Entity(parent=root, model="quad", rotation_x=90, position=(-W + 0.3 + k * 0.6, 0.004, 0),
                       scale=(0.015, 2 * L), color=color.rgb32(140, 104, 72))
        else:                           # 辦公室：地磚格線
            for k in range(int(2 * L / 0.8)):
                Entity(parent=root, model="quad", rotation_x=90, position=(0, 0.004, -L + k * 0.8),
                       scale=(2 * W, 0.015), color=color.rgb32(110, 114, 122))
        box((0, -0.05, 0), (2 * W, 0.1, 2 * L), color.rgb32(120, 110, 100), solid=False)
        H = 3.4
        for z in (-L, L):
            box((0, H / 2, z), (2 * W, H, 0.2), wall)
            box((0, 0.5, z - math.copysign(0.11, z)), (2 * W, 1.0, 0.02), trim, solid=False)   # 護牆板
        for x in (-W, W):
            box((x, H / 2, 0), (0.2, H, 2 * L), wall)
            box((x - math.copysign(0.11, x), 0.5, 0), (0.02, 1.0, 2 * L), trim, solid=False)
        box((0, H, 0), (2 * W, 0.1, 2 * L), color.rgb32(244, 242, 236), solid=False)
        for x in (-2.2, 2.2):              # 天花板燈條
            z = -L + 2.0
            while z < L - 1:
                Entity(parent=root, model="quad", rotation_x=-90, position=(x, H - 0.06, z), scale=(1.8, 0.35),
                       color=color.rgb(1.5, 1.5, 1.45))
                z += 3.2
        # 中間走道一條陣營顏色的地毯
        Entity(parent=root, model="quad", rotation_x=90, position=(0, 0.006, 0), scale=(2.2, 2 * L - 1.0),
               color=color.rgba32(*SIDE_COL[role], 70))
        # 門：北面牆中間一扇雙開門，上面是房間名字
        box((0, 1.15, L - 0.12), (2.0, 2.3, 0.06), color.rgb32(110, 80, 55), solid=False)
        for x in (-0.5, 0.5):
            box((x, 1.15, L - 0.16), (0.9, 2.15, 0.04), color.rgb32(140, 104, 72), solid=False)
            box((x * 0.2, 1.05, L - 0.2), (0.04, 0.35, 0.04), color.rgb32(210, 210, 210), solid=False)
        Entity(parent=root, model="quad", position=(0, 2.85, L - 0.12), scale=(4.2, 0.8),
               texture=tex(banner_image(self.font, look["name"],
                                        f"{ROLE_NAME[role]}｜選好角色，站上門口地墊", SIDE_COL[role])))
        self.mat_pos = Vec3(0, 0, L - 1.4)
        self.mat = Entity(parent=root, model="quad", rotation_x=90, position=self.mat_pos + Vec3(0, 0.01, 0),
                          scale=(MAT_HALF[0] * 2, MAT_HALF[1] * 2), color=color.rgb32(70, 70, 76))
        # 門左邊：「對手角色一覽」海報
        other = MODES[self.duo.pick_mode][0] if MODES[self.duo.pick_mode][1] == role else MODES[self.duo.pick_mode][1]
        self.other_role = other
        self.poster_pos = Vec3(-2.6, 0, L - 0.6)
        Entity(parent=root, model="quad", position=(-2.6, 1.6, L - 0.13), scale=(1.3, 1.7),
               texture=tex(poster_image(self.font, f"對手：{ROLE_NAME[other]}",
                                        [(v[0], v[1]) for v in CHARS[other].values()], SIDE_COL[other])))
        self.poster = dict(poster=True, role=other, key=None, pos=self.poster_pos)
        self.decor(root, role, W, L)
        # 角色台：沿著左右牆排
        self.stands = []
        for i, key in enumerate(keys):
            name, skill, desc, cd = CHARS[role][key]
            pos, face = slot_pos(i, n)
            sx, z = pos.x, pos.z
            ped = Entity(parent=root, model=fastops.cylinder(radius=0.62, height=0.22, resolution=24),
                         position=(sx, 0, z), color=color.rgb32(230, 226, 218), collider="box")
            ring = Entity(parent=root, model=fastops.cylinder(radius=0.7, height=0.05, resolution=24),
                          position=(sx, 0, z), color=color.rgb32(*SIDE_COL[role]))
            p = make_person(key) if key in LOOK else Person(shirt=color.rgb32(*SIDE_COL[role]))
            if key in LOOK:
                add_prop(p, key)
            p.root.parent = root
            p.root.position = (sx, 0.22, z)
            p.root.rotation_y = face
            if LOOK.get(key, {}).get("prop") == "rack":
                rack(root, sx - math.copysign(0.05, sx), z + 0.85)
            plate = Entity(parent=root, model="quad", position=(sx, 2.12, z), scale=(0.62, 0.23), billboard=True,
                           texture=tex(plate_image(self.font, name, skill, SIDE_COL[role])))
            self.stands.append(dict(role=role, key=key, pos=Vec3(sx, 0, z), person=p, ring=ring, plate=plate,
                                    ped=ped, t=z))
        light_scene([e for e in root.children])

    def decor(self, root, role, W, L):
        """兩間房間各自的擺設（平滑的 body.Shape，不用一塊塊方塊）。放在南邊兩個角落，不擋角色台。"""
        z0 = -L + 0.75
        if role == "catcher":
            def desk(s):            # 辦公桌＋桌上的文件夾、名牌座
                s.box((0, 0.74, 0), (1.6, 0.05, 0.7), (180, 150, 115))
                for dx in (-0.74, 0.74):
                    s.box((dx, 0.37, 0), (0.05, 0.72, 0.64), (150, 150, 156))
                s.box((0.35, 0.79, 0.05), (0.3, 0.05, 0.22), (40, 70, 130))
                s.box((0.35, 0.82, 0.05), (0.28, 0.02, 0.2), (200, 60, 50))
                s.box((-0.4, 0.8, -0.18), (0.36, 0.06, 0.04), (40, 40, 45), rot=(-20, 0, 0))
                s.tube(0.45, 0.47, 0.26, 0.26, (40, 40, 45), seg=18, at=(0, 0, 0.62))
                s.tube(0.0, 0.45, 0.03, 0.03, (60, 60, 64), at=(0, 0, 0.62))
                s.box((0, 0.75, 0.86), (0.5, 0.55, 0.05), (40, 40, 45), rot=(-8, 0, 0))
            Entity(parent=root, model=_mesh(desk), position=(-W + 1.3, 0, z0 + 0.2), rotation_y=180,
                   collider="box")

            def board(s):           # 白板＋腳架
                s.box((0, 1.45, 0), (1.5, 0.95, 0.04), (246, 246, 244))
                s.box((0, 1.45, -0.01), (1.56, 1.01, 0.03), (170, 170, 176))
                s.box((0, 0.95, 0.06), (1.4, 0.03, 0.08), (170, 170, 176))
                for dx in (-0.72, 0.72):
                    s.tube(0.0, 1.95, 0.02, 0.02, (170, 170, 176), at=(dx, 0, 0))
                    s.box((dx, 0.02, 0), (0.06, 0.04, 0.5), (90, 90, 96))
            Entity(parent=root, model=_mesh(board), position=(W - 1.3, 0, z0), collider="box")
            Entity(parent=root, model="quad", position=(W - 1.3, 1.45, z0 + 0.03), rotation_y=180, scale=(1.4, 0.85),
                   texture=tex(note_image(self.font, ["今晚巡館", "1F 沒人  2F 沒人", "3F 待查  4F 待查", "找出偷卷的人"],
                                          (40, 60, 150), bg=(246, 246, 244))))
        else:
            def sofa(s):            # 三人沙發
                c = (90, 120, 150)
                s.box((0, 0.22, 0), (1.9, 0.3, 0.8), c)
                for dx in (-0.6, 0, 0.6):      # 三個坐墊
                    s.ellipsoid((dx, 0.42, 0.04), (0.29, 0.07, 0.34), (110, 140, 170), seg=16, rings=8)
                s.loft([(0.3, 0.95, 0.14, 0, -0.34), (0.95, 0.95, 0.13, 0, -0.36), (1.0, 0.9, 0.1, 0, -0.36)], c,
                       seg=18)
                for dx in (-0.95, 0.95):
                    s.loft([(0.05, 0.1, 0.4, dx, 0), (0.62, 0.1, 0.4, dx, 0), (0.66, 0.07, 0.36, dx, 0)], c, seg=12)
                for dx in (-0.85, 0.85):
                    for dz in (-0.3, 0.3):
                        s.tube(0.0, 0.08, 0.03, 0.03, (60, 45, 35), at=(dx, 0, dz))
            Entity(parent=root, model=_mesh(sofa), position=(-W + 1.5, 0, z0 + 0.05),
                   collider="box")

            def table(s):           # 小圓桌＋泡麵、可樂罐、筆記
                s.tube(0.42, 0.45, 0.42, 0.42, (200, 170, 130), seg=24)
                s.tube(0.0, 0.42, 0.04, 0.04, (90, 70, 55))
                s.tube(0.0, 0.02, 0.25, 0.25, (90, 70, 55), seg=18)
                s.tube(0.45, 0.56, 0.07, 0.085, (240, 236, 226), seg=16, at=(-0.12, 0, 0.05))
                s.tube(0.45, 0.57, 0.033, 0.033, (210, 40, 40), seg=12, at=(0.16, 0, -0.08))
                s.box((0.05, 0.46, 0.2), (0.26, 0.015, 0.2), (250, 250, 245), rot=(0, 15, 0))
            Entity(parent=root, model=_mesh(table), position=(-W + 1.5, 0, z0 + 1.15), collider="box")

            def fridge(s):          # 交誼廳的飲料櫃
                s.box((0, 0.95, 0), (0.75, 1.9, 0.65), (235, 235, 238))
                s.box((0, 1.05, 0.33), (0.62, 1.3, 0.02), (150, 200, 230))
                for k in range(4):
                    for j in range(4):
                        s.tube(0.48 + k * 0.32, 0.66 + k * 0.32, 0.04, 0.04,
                               [(210, 40, 40), (60, 130, 200), (240, 190, 60), (70, 160, 90)][(k + j) % 4],
                               seg=8, at=(-0.22 + j * 0.15, 0, 0.18))
                s.box((0, 1.82, 0.335), (0.7, 0.12, 0.02), (200, 50, 45))
            Entity(parent=root, model=_mesh(fridge), position=(W - 0.8, 0, z0 - 0.05), collider="box")
            Entity(parent=root, model="quad", position=(1.2, 1.7, -L + 0.11), rotation_y=180, scale=(1.2, 0.9),
                   texture=tex(note_image(self.font, ["宿舍公告", "期末考週", "請保持安靜", "（偷卷的人除外）"],
                                          (150, 60, 40), bg=(252, 246, 226))))

    def clear(self):
        if self.root:
            for s in self.stands:
                destroy(s["person"].root)
            destroy(self.root)
        self.root = None
        self.stands = []
        if getattr(self, "other", None):
            destroy(self.other.root)
        self.other = None

    # ---------- 進出 ----------
    def enter(self, duo):
        from versus import ROLE_NAME
        g = self.game
        self.duo = duo
        self.build(duo.pick_role)
        self.active = True
        self.viewing = None
        self.chosen = False
        self.on_mat = False
        self.send_t = 0.0
        self.other = None
        self.other_key = None
        self.other_target = None
        self.ui.enabled = True
        self.note.enabled = self.card.enabled = self.prompt.enabled = False     # 上一局留下的提示收掉
        self.driver.enabled = True
        g.state = "pickroom"
        g.minimap.show(False)
        self.saved_unstick = g.player.unstick
        g.player.unstick = None
        self.their_ready = duo.ready_them
        g.player.position = BASE + Vec3(0, 0, -self.L + 1.6)
        g.player.rotation_y = 0
        g.player.camera_pivot.rotation_x = 0
        g.player.enabled = True
        g.player.speed = 3.5
        self.my_role_name = ROLE_NAME[duo.pick_role]
        self.last_bar = None
        self.refresh()

    def exit(self):
        if not self.active:
            return
        g = self.game
        self.active = False
        self.ui.enabled = False
        self.driver.enabled = False
        g.player.unstick = self.saved_unstick
        g.player.enabled = False
        self.clear()

    # ---------- 對方 ----------
    def remote(self, m):
        """舊版會傳對方的位置（"lp"）。使用者：兩邊分開房間 → 不再顯示對方，收到也不理。"""
        return

    # ---------- 每幀 ----------
    def nearest(self):
        me = self.game.player.position - BASE
        best, bd = None, NEAR
        for s in self.stands + [self.poster]:
            d = (Vec3(me.x, 0, me.z) - s["pos"]).length()
            if d < bd:
                best, bd = s, d
        return best

    def update(self):
        if not self.active:
            return
        g, duo = self.game, self.duo
        me = g.player.position - BASE
        # 角色台上的人輕輕呼吸、選到的那個台子發亮
        if self.note.enabled:
            self.note_t -= time.dt
            self.note.enabled = self.note_t > 0
        for s in self.stands:
            mine = s["role"] == duo.pick_role and s["key"] == duo.char and self.chosen
            s["ring"].color = (color.rgb32(255, 200, 90) if mine else color.rgb32(*SIDE_COL[s["role"]]))
        near = self.nearest()
        for st in self.stands:          # 站在角色前面時，他頭上的名牌收起來，不擋視線
            st["plate"].enabled = st is not near
        if self.viewing and (near is not self.viewing):
            self.close_card()
        if near and near.get("poster") and not self.viewing:
            self.show_prompt("E 看對手有哪些角色")
        elif near and not self.viewing:
            mine = near["role"] == duo.pick_role
            self.show_prompt(f"E 查看〈{self.char_name(near)}〉" if mine else f"E 查看對方的角色〈{self.char_name(near)}〉")
        else:
            self.prompt.enabled = False
        on = abs(me.x - self.mat_pos.x) < MAT_HALF[0] and abs(me.z - self.mat_pos.z) < MAT_HALF[1]
        if on != self.on_mat:
            self.on_mat = on
            if on and not self.chosen:
                self.toast("先去你那排選一個角色，再站上地墊。", 3)
            ready = on and self.chosen
            if ready != duo.ready_me:
                duo.ready_me = ready
                duo.send_pick()
                duo.check_both()
        self.mat.color = (color.rgb32(90, 200, 110) if duo.ready_me else color.rgb32(70, 70, 76))

    def char_name(self, s):
        from versus import CHARS
        return CHARS[s["role"]][s["key"]][0]

    def text_img(self, text, size=40, w=1100, h=84, bg=(0, 0, 0, 170), fg=(255, 255, 255)):
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        f = _font_img(self.font, size)
        tw = d.textlength(text, font=f)
        d.rounded_rectangle([(w - tw) / 2 - 24, 4, (w + tw) / 2 + 24, h - 4], 14, fill=bg)
        d.text(((w - tw) / 2, (h - size) / 2 - 4), text, font=f, fill=fg)
        return tex(img)

    def toast(self, text, seconds=3):
        self.note.texture = self.text_img(text, 38, fg=(255, 220, 140))
        self.note.enabled = True
        self.note_t = seconds

    def show_prompt(self, text):
        key = ("prompt", text)
        if key not in self.cache:
            self.cache[key] = self.text_img(text, 40, w=700)
        self.prompt.texture = self.cache[key]
        self.prompt.enabled = True

    # ---------- 角色卡 ----------
    def open_card(self, s):
        from versus import CHARS, ROLE_NAME
        duo = self.duo
        name, skill, desc, cd = CHARS[s["role"]][s["key"]]
        mine = s["role"] == duo.pick_role
        if mine:
            picked = self.chosen and duo.char == s["key"]
            foot = "已經選了這個角色。走到門口的地墊上就是準備好了。" if picked else "再按一次 E 選這個角色　　走開就關掉"
        else:
            foot = f"這是{ROLE_NAME[s['role']]}的角色，你不能選。知己知彼！"
        img = card_image(self.font, name, f"技能：{skill}（Q）·{'充能制' if not cd else f'冷卻 {cd} 秒'}", [desc], foot,
                         accent=SIDE_COL[s["role"]])
        self.card.texture = tex(img)
        self.card.scale, self.card.y = (0.84, 0.355), -0.24
        self.card.enabled = True
        self.viewing = s
        self.prompt.enabled = False

    def open_poster(self, s):
        """對手角色一覽：看得到對方陣營有哪些技能，但看不到對方選了誰。"""
        from versus import CHARS, ROLE_NAME
        role = s["role"]
        w, accent = 1100, SIDE_COL[role]
        rows = []
        for name, skill, desc, cd in CHARS[role].values():
            rows.append((f"{name}｜{skill}（{'充能制' if not cd else f'冷卻 {cd} 秒'}）", wrap(desc, 34)))
        h = 120 + sum(56 + 40 * len(r[1]) + 14 for r in rows) + 60
        img = Image.new("RGBA", (w, h), (16, 16, 20, 235))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, w - 1, h - 1], outline=accent, width=4)
        d.rectangle([0, 0, 14, h], fill=accent)
        d.text((44, 26), f"對手（{ROLE_NAME[role]}）可能會選", font=_font_img(self.font, 50), fill=(245, 240, 228))
        y = 120
        for head, lines in rows:
            d.text((44, y), head, font=_font_img(self.font, 36), fill=accent)
            y += 56
            for ln in lines:
                d.text((64, y), ln, font=_font_img(self.font, 28), fill=(220, 214, 200))
                y += 40
            y += 14
        d.text((44, h - 50), "對方選了誰開局才公布　　走開或按 E 關掉", font=_font_img(self.font, 26), fill=(170, 170, 170))
        sw = 1.25
        self.card.texture = tex(img)
        self.card.scale, self.card.y = (sw, sw * h / w), -0.02
        self.card.enabled = True
        self.viewing = s
        self.prompt.enabled = False

    def close_card(self):
        self.card.enabled = False
        self.viewing = None

    def input(self, key):
        if not self.active:
            return
        duo = self.duo
        if key == "escape":
            if self.viewing:
                self.close_card()
            else:
                duo.leave_room()
            return
        if key != "e":
            return
        s = self.nearest()
        if not s:
            return
        if s.get("poster"):
            if self.viewing is s:
                self.close_card()
            else:
                self.open_poster(s)
            return
        if self.viewing is not s:
            self.open_card(s)
            return
        if s["role"] != duo.pick_role:
            self.close_card()
            return
        if duo.ready_me:
            self.toast("你已經站在地墊上準備好了，先走下來再換角色。", 3)
            return
        duo.char = s["key"]
        self.chosen = True
        duo.send_pick()
        self.toast(f"你選了{self.char_name(s)}！走到門口的地墊上就是準備好了。", 3)
        self.open_card(s)

    # ---------- 狀態列 ----------
    def refresh(self):
        """上面的狀態列：你是誰、你選了誰、對方選了誰、誰準備好了。"""
        if not self.active:
            return
        from versus import CHARS, MODES, ROLE_NAME
        duo = self.duo
        role = duo.pick_role
        other = MODES[duo.pick_mode][0] if MODES[duo.pick_mode][1] == role else MODES[duo.pick_mode][1]
        mine = CHARS[role][duo.char][0] if self.chosen else "還沒選"
        head = f"{ROOM[role]['name']}·你是{ROLE_NAME[role]}"
        sub = "角色前按 E 看介紹，再按 E 選他；選好站上門口地墊就是準備好了。Esc 離開"
        chips = [(f"你：{mine}{'·準備好了' if duo.ready_me else ''}", duo.ready_me),
                 (f"對方（{ROLE_NAME[other]}）：{'已選好' if duo.their_chosen else '選擇中'}"
                  f"{'·準備好了' if duo.ready_them else ''}", duo.ready_them)]
        if duo.ready_them and not self.their_ready:
            self.toast(f"對方（{ROLE_NAME[other]}）準備好了！", 3)
            self.game.play("chime")
        self.their_ready = duo.ready_them
        key = (head, sub) + tuple(t for t, _ in chips)
        if key != self.last_bar:
            self.last_bar = key
            self.bar.texture = tex(bar_image(self.font, head, sub, chips))
            from ursina import window
            a = window.aspect_ratio
            self.bar.scale = (a, a * 200 / 1900)
            self.bar.y = 0.5 - a * 200 / 1900 / 2


def result_image(font_path, head, why, time_line, cols, foot, win=False, w=1200, h=720):
    """雙人一局結束的結算畫面：輸贏、原因、雙方角色和數據、下一步按什麼。"""
    img = Image.new("RGBA", (w, h), (14, 14, 18, 236))
    d = ImageDraw.Draw(img)
    accent = (240, 190, 70) if win else (150, 160, 175)
    d.rectangle([0, 0, w - 1, h - 1], outline=accent, width=5)

    def center(text, size, y, fill):
        f = _font_img(font_path, size)
        d.text(((w - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)
    center(head, 76, 34, accent)
    y = 140
    for chunk in wrap(why, 30):
        center(chunk, 32, y, (225, 220, 205))
        y += 44
    center(time_line, 26, y + 6, (160, 160, 165))
    top = y + 60
    colw = (w - 120) // 2
    for i, (who, title, rows) in enumerate(cols):
        x0 = 60 + i * colw
        d.rounded_rectangle([x0 + 10, top, x0 + colw - 10, h - 110], 16, fill=(30, 30, 38))
        d.text((x0 + 36, top + 18), who, font=_font_img(font_path, 28), fill=(170, 170, 175))
        d.text((x0 + 36, top + 56), title, font=_font_img(font_path, 40), fill=(245, 240, 228))
        yy = top + 118
        for r in rows:
            d.text((x0 + 36, yy), r, font=_font_img(font_path, 30), fill=(220, 214, 200))
            yy += 44
    f = _font_img(font_path, 30)
    d.text(((w - d.textlength(foot, font=f)) / 2, h - 80), foot, font=f, fill=(255, 210, 120))
    return img
