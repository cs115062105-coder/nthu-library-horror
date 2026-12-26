"""雙人躲貓貓的 3D 選角大廳（使用者：做成真的大廳，走到角色前面按 E 看介紹）。

· 使用者（12/2）：兩邊在同一間會看到對方走去哪個角色前面 → 分成兩間：每台電腦只蓋「自己陣營」那間，
  抓人的在「糾察隊辦公室」、偷卷室友在「宿舍交誼廳」，看不到對方，也不傳位置。
· 角色台沿著左右兩面牆排，房間長度照角色數量自動變長（之後加角色只要在 CHARS／LOOK 加一筆）。
· 走到角色前面按 E 跳出角色卡，再按一次 E 選他；選好後走到門口的地墊上就是「準備好了」，
  兩邊都站上去才開始。門旁邊有一張「對手角色一覽」海報，按 E 看對方陣營有哪些技能。
· 角色卡、名牌、狀態列的字都先用 PIL 畫成圖片再貼上去，字不會糊掉或疊在一起。
"""
from lang import EN, L, tokens
import math

from PIL import Image, ImageDraw
from ursina import Entity, Texture, Vec3, camera, color, destroy, time

import body
import fastops
import textures as tx
from npc import Person
from shading import light_scene, person_shader

BASE = Vec3(-600, 0, -600)
HALF_X = 5.0                         # 房間半寬（x）；半長照角色數量算（room_len）
MAT_HALF = (1.5, 0.9)                # 門口「準備好了」地墊的半寬、半長
NEAR = 2.0                           # 離角色多近可以按 E
SIDE_COL = {"catcher": (200, 70, 50), "roommate": (60, 110, 190)}
GAP = 2.4                            # 同一面牆上兩個角色台的間距
ROOM = {   # 兩間房間的樣子：名字、牆、地板、護牆板
    "catcher": dict(name=L("糾察隊辦公室", "Hall Monitor Office"), wall=(214, 220, 228), floor=(128, 132, 140), trim=(70, 80, 100)),
    "roommate": dict(name=L("宿舍交誼廳", "Dorm Lounge"), wall=(240, 228, 206), floor=(176, 136, 96), trim=(150, 112, 78)),
}


def room_len(n):
    """n 個角色，左右牆各放一半，算出房間半長。"""
    per = (n + 1) // 2
    return max(6.0, per * GAP / 2 + 3.4)


def slot_pos(i, n):
    """第 i 個角色台的位置和面向：偶數在左牆、奇數在右牆，從南往北排。"""
    RL = room_len(n)
    x = -HALF_X + 1.5 if i % 2 == 0 else HALF_X - 1.5
    z = -RL + 2.6 + (i // 2) * GAP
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


def ball_shape(r=0.12):
    """籃球：橘色顆粒表面＋黑色溝紋（兩條大圓＋兩側的弧線）。原點在球心。"""
    def make():
        sh = body.Shape()

        def pebble(x, y, z):        # 表面細細的顆粒：顏色微微深淺不一
            n = math.sin(x * 420 + 1.3) * math.sin(y * 390 + 0.7) * math.sin(z * 450 + 2.1)
            return (int(206 + 16 * n), int(98 + 8 * n), int(36 + 5 * n))
        sh.ellipsoid((0, 0, 0), (r, r, r), (206, 98, 36), seg=40, rings=26, paint=pebble)
        k, w, seam = r * 1.004, r * 0.028, (34, 24, 20)

        def ring(fn, n=72):
            return [fn(2 * math.pi * i / n) for i in range(n + 1)]
        out = lambda q: q            # 溝紋的斷面扁扁地貼著球面
        sh.path(ring(lambda a: (k * math.cos(a), k * math.sin(a), 0.0)), w, seam, seg=6, up=out, flat=0.45, caps=False)
        sh.path(ring(lambda a: (0.0, k * math.sin(a), k * math.cos(a))), w, seam, seg=6, up=out, flat=0.45, caps=False)
        c = 0.64
        rr = math.sqrt(1 - c * c)
        for side in (-1, 1):         # 兩側彎彎的那兩條
            sh.path(ring(lambda a: (side * c * k, rr * k * math.sin(a), rr * k * math.cos(a))), w, seam, seg=6,
                    up=out, flat=0.45, caps=False)
        return sh
    return body.cached(("basketball", r), make)


def hanger_shape(col):
    """變裝達人手上：衣架掛著一件外套。原點在掛鉤。"""
    def make():
        sh = body.Shape()
        metal = (200, 200, 205)
        sh.path([(0, 0, 0), (0.02, 0.03, 0), (0, 0.05, 0), (-0.02, 0.03, 0), (0, -0.03, 0)], 0.005, metal, seg=6)
        sh.path([(-0.2, -0.1, 0), (0, -0.03, 0), (0.2, -0.1, 0)], 0.007, metal, seg=6)
        dark = tuple(int(c * 0.7) for c in col)

        def paint(x, y, z):          # 拉鍊、下擺羅紋、兩個口袋
            if z > 0 and abs(x) < 0.008:
                return (200, 200, 205)
            if y < -0.58:
                return dark
            if z > 0 and -0.5 < y < -0.4 and 0.06 < abs(x) < 0.15:
                return dark
            return None
        sh.loft([(-0.06, 0.04, 0.025), (-0.08, 0.12, 0.04), (-0.12, 0.2, 0.06), (-0.2, 0.2, 0.065),
                 (-0.62, 0.185, 0.065), (-0.65, 0.17, 0.05), (-0.655, 0.0, 0.0)], col, seg=20, paint=paint)
        sh.loft([(-0.06, 0.05, 0.035), (-0.1, 0.065, 0.05)], dark, seg=14)        # 領子
        for side in (-1, 1):         # 兩隻袖子垂在身體兩側
            sh.path([(side * 0.2, -0.12, 0), (side * 0.25, -0.32, 0.0), (side * 0.25, -0.56, 0.0)],
                    [0.055, 0.05, 0.045], col, seg=12)
            sh.path([(side * 0.25, -0.55, 0.0), (side * 0.25, -0.6, 0.0)], 0.047, dark, seg=12)
        return sh
    return body.cached(("hanger", tuple(col)), make)


# 每個角色在台子上的姿勢：手臂、手肘是 (x, y, z) 旋轉，[左, 右]；head／torso 是 (x, y, z)。
# （12/9 使用者：動作都不正常 → 照側面、正面截圖一個一個重擺：雙手抱胸、手插腰、轉籃球、低頭滑手機…）
AKIMBO_L = ((10, 0, 45), (0, 0, -110))        # 左手插腰
AKIMBO_R = ((10, 0, -45), (0, 0, 110))
POSE = {
    "senior":  dict(arms=[(4, 14, 6), (2, -18, -6)], elbows=[(-104, 0, 0), (-96, 0, 0)], head=(16, 0, 0)),
    "athlete": dict(arms=[AKIMBO_L[0], (-125, 0, -12)], elbows=[AKIMBO_L[1], (-48, 0, 0)], head=(-10, 0, 0)),
    "guard":   dict(arms=[(0, 90, 40), (0, -90, -40)], elbows=[(-100, 0, 0), (-100, 0, 0)], head=(-4, 0, 0)),
    "stalker": dict(arms=[(2, 18, 5), (2, -18, -5)], elbows=[(-100, 0, 0), (-100, 0, 0)], head=(20, 0, 0),
                    torso=(5, 0, 0)),
    "dresser": dict(arms=[AKIMBO_L[0], (-70, 0, -35)], elbows=[AKIMBO_L[1], (-70, 0, 0)], head=(-4, -12, 0)),
    "faker":   dict(arms=[(-3, 0, 3), (-10, -16, -4)], elbows=[(-16, 0, 0), (-112, 0, 0)], head=(20, 0, 0)),
    "nerd":    dict(arms=[(-25, 0, 0), (-25, 0, 0)], elbows=[(-75, 0, 0), (-75, 0, 0)], head=(6, 0, 0)),
    "shy":     dict(arms=[(14, 60, 40), (14, -60, -40)], elbows=[(-92, 0, 0), (-92, 0, 0)], head=(24, 0, 0),
                    torso=(7, 0, 0)),
    "twin":    dict(arms=[(40, 0, 6), (-55, 0, -6)], elbows=[(-70, 0, 0), (-85, 0, 0)], head=(-12, 0, 0),
                    torso=(18, 0, 0), hip_y=0.83, legs=[(-38, 0, 2), (22, 0, -2)], knees=[50, 30]),
    "worker":  dict(arms=[(-28, 0, 14), (-28, 0, -14)], elbows=[(-62, 0, 0), (-62, 0, 0)], head=(4, 0, 0)),
}


def add_prop(p, key):
    """手上的東西和姿勢。小人的正面是 +z。"""
    _add_prop(p, key)
    pose_anim(p, key, 0.0)


def _add_prop(p, key):
    kind = LOOK[key]["prop"]
    p.stand()
    p.pick_key = key
    p.anim = {}
    pose_anim(p, key, 0.0)
    if kind == "books":          # 兩手抱一大疊書在胸前，疊到下巴（使用者 12/9：看起來要像學霸）
        cols = [(170, 50, 45), (50, 90, 160), (230, 190, 70), (70, 130, 80), (120, 70, 140), (236, 236, 232),
                (40, 40, 46)]
        def books(s):           # 每本書：上下封面＋左邊書背是書皮顏色，中間一疊米白色的書頁（往內縮一點）
            for k, c in enumerate(cols):
                w, h, d = 0.3 - (k % 3) * 0.03, 0.048, 0.22 - (k % 2) * 0.02
                at = (0.012 * ((k * 5) % 3 - 1), 0.27 + k * 0.052, 0.24)
                rot = (0, (k * 7) % 11 - 5, 0)
                R = math.radians(rot[1])

                def off(dx, dy):
                    return (at[0] + dx * math.cos(R), at[1] + dy, at[2] - dx * math.sin(R))
                s.box(off(0, h / 2 - 0.004), (w, 0.008, d), c, rot=rot)
                s.box(off(0, -h / 2 + 0.004), (w, 0.008, d), c, rot=rot)
                s.box(off(-w / 2 + 0.005, 0), (0.01, h, d), c, rot=rot)
                s.box(off(0.002, 0), (w - 0.014, h - 0.014, d - 0.012), (238, 232, 214), rot=rot)
        p.anim["prop"] = p._part(p.torso, _mesh(books))
    elif kind == "ball":         # 體保生：運動頭帶、球衣白條紋，右手舉高用指尖轉籃球、左手插腰（使用者 12/9：籃球要有紋路）
        p.anim["prop"] = p._part(p.hands[1], ball_shape(), position=(0, -0.16, 0.0))
        p._part(p.head, _mesh(lambda s: s.loft([(0.075, 0.136, 0.146), (0.12, 0.127, 0.139)], (245, 245, 245),
                                               seg=18)))
        p._part(p.torso, _mesh(lambda s: [s.loft([(y, rx + 0.006, rz + 0.006), (y + 0.03, rx + 0.006, rz + 0.006)],
                                                 (245, 245, 245), seg=18)
                                          for y, rx, rz in ((0.36, 0.166, 0.104), (0.42, 0.176, 0.11))]))
    elif kind == "clipboard":    # 學長左手拿板夾在看、右手拿筆
        board = p._part(p.torso, _mesh(lambda s: (s.box((0, 0, 0), (0.22, 0.29, 0.012), (150, 110, 70)),
                                                  s.box((0, -0.01, 0.008), (0.19, 0.24, 0.004), (245, 245, 240)),
                                                  s.box((0, 0.13, 0.012), (0.08, 0.025, 0.02), (180, 180, 186)),
                                                  *[s.box((0, 0.07 - j * 0.035, 0.011), (0.13 - (j % 2) * 0.04, 0.006,
                                                                                         0.002), (80, 90, 120))
                                                    for j in range(5)])))
        p.anim["follow"] = [(board, 0, (0.07, 0.1, 0.02), (-55, -10, 0))]     # 板面朝上斜斜對著臉
        p.anim["prop"] = p._part(p.hands[1], _mesh(lambda s: s.tube(-0.07, 0.07, 0.006, 0.006, (30, 60, 160))),
                                 position=(0, -0.06, 0.03), rotation=(70, 0, 0))
    elif kind == "armband":      # 糾察隊：左臂紅色臂章、雙手抱胸
        p._part(p.arms[0], _mesh(lambda s: s.loft([(-0.16, 0.064, 0.064), (-0.06, 0.066, 0.066)], (200, 40, 35),
                                                  seg=14)))
    elif kind == "sensor":       # 埋伏者：兩手捧著一個閃紅燈的小感應器，低頭在設定
        p._part(p.hands[1], _mesh(lambda s: (s.box((0, 0, 0), (0.11, 0.06, 0.1), (226, 226, 230)),
                                            s.tube(0.03, 0.09, 0.004, 0.004, (60, 60, 64), at=(0.04, 0, -0.03)))),
                position=(0.07, -0.07, 0.03))
        p.anim["led"] = p._part(p.hands[1], _mesh(lambda s: s.ellipsoid((0, 0, 0), (0.016, 0.012, 0.016),
                                                                         (255, 40, 40))),
                                position=(0.07, -0.035, 0.03))
    elif kind == "phone":        # 騙子學弟：低頭滑手機（跟路人滑手機同一個姿勢）
        p.anim["prop"] = p._part(p.torso, _mesh(lambda s: (
            s.box((0, 0, 0), (0.072, 0.15, 0.009), (28, 28, 32)),
            s.box((0, 0.002, 0.0048), (0.064, 0.136, 0.001), (120, 180, 240)),
            s.box((0, 0, -0.006), (0.078, 0.156, 0.006), (240, 200, 60)))),     # 黃色手機殼：深色衣服前面才看得到
            )
        p.anim["follow"] = [(p.anim["prop"], 1, (0.0, 0.03, 0.02), (150, 0, 0))]   # 螢幕斜斜朝上對著臉
    elif kind == "rack":         # 變裝達人：右手把一件外套舉起來給你看、左手插腰
        hanger = p._part(p.torso, hanger_shape((60, 130, 200)))
        p.anim["follow"] = [(hanger, 1, (0, -0.02, 0.0), (0, 0, 0))]      # 衣架勾在右手上、外套直直垂下來
    elif kind == "smoke":        # 影分身：壓低身體準備衝出去，腳邊一團軟軟的煙（半透明、慢慢往上飄散）
        t_ = tex(puff_image())
        p.anim["puffs"] = []
        for k in range(9):
            e = Entity(parent=p.root, model="quad", billboard=True, texture=t_, color=color.rgba(1, 1, 1, 0.6))
            e.setDepthWrite(False)
            e.setBin("fixed", 10)
            p.anim["puffs"].append((e, k / 9, 0.5 * math.cos(k * 2.4), -0.25 - 0.25 * math.sin(k * 2.4)))
    elif kind == "box":          # 工讀生：兩手從兩側抱一箱要上架的書
        p.anim["prop"] = p._part(p.torso, _mesh(lambda s: (s.box((0, 0.16, 0.25), (0.34, 0.26, 0.28), (190, 150, 100)),
                                                           s.box((0, 0.292, 0.25), (0.35, 0.012, 0.03), (220, 200, 150)),
                                                           s.box((-0.07, 0.31, 0.23), (0.07, 0.06, 0.2), (50, 90, 160)),
                                                           s.box((0.05, 0.31, 0.23), (0.07, 0.05, 0.2), (170, 50, 45)))))


def pose_anim(p, key, t):
    """台子上的小人每幀的動作：照 POSE 擺好，再加呼吸和各自的小動作（轉球、滑手機、東張西望…）。"""
    ps = POSE.get(key)
    if not ps:
        return
    br = math.sin(t * 1.7)
    look = math.sin(t * 0.45) * 0.7 + math.sin(t * 0.23) * 0.3
    hx, hy, hz = ps.get("head", (0, 0, 0))
    tx_, ty, tz = ps.get("torso", (0, 0, 0))
    p.hip.y = ps.get("hip_y", npc_hip_y()) - 0.003 * (br + 1)
    p.torso.rotation = (tx_ - 0.8 * br, ty, tz)
    p.head.rotation = (hx + 0.5 * br, hy + 6 * look, hz)
    for i in (0, 1):
        p.arms[i].rotation = ps["arms"][i]
        p.elbows[i].rotation = ps["elbows"][i]
        if "legs" in ps:
            p.legs[i].rotation = ps["legs"][i]
            p.knees[i].rotation_x = ps["knees"][i]
            p.feet[i].rotation = (-(ps["legs"][i][0] + ps["knees"][i]) * 0.6, 0, 0)
    a = getattr(p, "anim", {})
    _follow(p, a)
    if key == "athlete":         # 籃球在指尖上轉，手跟著輕輕顛
        p.elbows[1].rotation_x = -48 - 6 * max(0.0, math.sin(t * 5))
        if a.get("prop"):
            a["prop"].rotation = (0, t * 540 % 360, 12)
    elif key == "guard":         # 抱胸、慢慢左右看（在巡）
        p.head.rotation_y = 22 * math.sin(t * 0.6)
    elif key == "senior":        # 拿筆在板夾上點
        p.elbows[1].rotation_x = -96 - 5 * max(0.0, math.sin(t * 7)) * (math.sin(t * 0.8) > 0)
    elif key == "faker":         # 拇指滑手機、偶爾偷笑抖一下
        p.elbows[1].rotation_x = -112 + 2 * math.sin(t * 3.0)
        p.torso.rotation_x += 1.5 * max(0.0, math.sin(t * 9)) * (math.sin(t * 0.5) > 0.6)
    elif key == "stalker":       # 紅燈一閃一閃，偶爾抬頭看一下
        if a.get("led"):
            a["led"].enabled = (t * 2) % 1 < 0.5
        p.head.rotation_x = hx - 16 * max(0.0, math.sin(t * 0.5)) ** 4
    elif key == "shy":           # 低著頭，偶爾偷瞄你一眼又縮回去、手指在搓
        p.head.rotation_x = hx - 16 * max(0.0, math.sin(t * 0.6)) ** 6
        p.elbows[0].rotation_x = -92 + 3 * math.sin(t * 4)
        p.elbows[1].rotation_x = -92 - 3 * math.sin(t * 4)
    elif key == "dresser":       # 把外套左右晃給你看
        p.arms[1].rotation_z = -35 + 8 * math.sin(t * 1.3)
        p.torso.rotation_y = 4 * math.sin(t * 1.3)
    elif key == "twin":          # 原地踮腳準備衝；煙一團團從腳邊冒出來、變大、往上淡掉
        p.hip.y += 0.018 * abs(math.sin(t * 3.2))
        for e, ph, x, z in a.get("puffs", ()):
            u = (t * 0.22 + ph) % 1.0
            e.position = (x * (1 + 0.4 * u), 0.12 + 0.7 * u, z * (1 + 0.3 * u))
            e.scale = 0.35 + 0.55 * u
            e.alpha = 0.55 * math.sin(u * math.pi) ** 1.2
    elif key == "worker":        # 箱子很重：偶爾往上顛一下重新抱好
        bump = max(0.0, math.sin(t * 0.9)) ** 8
        p.arms[0].rotation_x = p.arms[1].rotation_x = -28 - 8 * bump
        if a.get("prop"):
            a["prop"].y = 0.04 * bump
    elif key == "nerd":          # 書太重，身體跟著晃
        p.torso.rotation_z = 1.5 * math.sin(t * 1.1)


def _follow(p, a):
    """掛在身體上、但要跟著手走的東西（板夾、衣架）：每幀放到手的位置，方向保持不變（不會跟著手腕亂轉）。"""
    for e, i, off, rot in a.get("follow", ()):
        e.position = p.hands[i].getPos(p.torso) + Vec3(*off)
        e.rotation = rot


def npc_hip_y():
    import npc
    return npc.HIP_Y


def rack(parent, x, z):
    """變裝達人旁邊的移動衣架。"""
    def build(s):
        metal = (190, 190, 195)
        for dz in (-0.45, 0.45):
            s.tube(0.02, 1.55, 0.018, 0.018, metal, at=(0, 0, dz))
            s.box((0, 0.02, dz), (0.4, 0.03, 0.05), metal)
        s.tube(-0.47, 0.47, 0.016, 0.016, metal, at=(0, 1.55, 0), rot=(90, 0, 0))
    e = Entity(parent=parent, model=_mesh(build), position=(x, 0, z))
    # 衣架上掛的外套（跟變裝達人手上那件同一種，有袖子、拉鍊、口袋），斜斜排開讓正面看得到一點
    for k, c in enumerate([(50, 90, 170), (225, 190, 50), (60, 130, 70), (200, 50, 45), (236, 236, 232)]):
        g = Entity(parent=e, model=hanger_shape(c), position=(0, 1.55, -0.34 + k * 0.17),
                   rotation=(0, 60 * (1 if x < 0 else -1), 0))
        g.shader = person_shader
    return e


def _font_img(font_path, size):
    return tx._font(font_path, size)


def fit_font(d, font_path, text, size, width):
    """放得進 width 的最大字級（不超過 size）：英文比較長、每台電腦字型寬度也不同，不要超出框。"""
    while size > 14 and d.textlength(text, font=_font_img(font_path, size)) > width:
        size -= 1
    return _font_img(font_path, size)


def card_image(font_path, title, sub, body_lines, foot, accent=(226, 112, 42), w=900, h=380, cd="", detail=""):
    """角色卡（跟主選單同一個樣式）：圓角深色底、黃色名字、技能標籤、說明、最下面一行操作提示。"""
    fb = _font_img(font_path, 34 if detail else 30)
    fd = _font_img(font_path, 23)
    n = sum(len(wrap_px(line, fb, w - 88)) for line in body_lines)
    dl = wrap_px(L("詳細：", "Details: ") + detail, fd, w - 88) if detail else []
    h = max(h, 126 + (48 if detail else 42) * n + (20 + 32 * len(dl) + 24 if dl else 0) + 60)   # 字多就長高，不要壓到最下面那行提示
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 26, fill=(14, 16, 24, 225), outline=accent + (255,), width=3)
    f = _font_img(font_path, 58)
    d.text((44, 26), title, font=f, fill=(255, 206, 64))
    x = 44 + d.textlength(title, font=f) + 26
    fs = fit_font(d, font_path, sub, 28, w - x - 36 - 24)
    tw = d.textlength(sub, font=fs)
    d.rounded_rectangle([x, 44, x + tw + 36, 92], 24, fill=accent + (255,))
    d.text((x + 18, 68), sub, font=fs, fill=(255, 255, 255), anchor="lm")
    if cd:
        d.text((w - 40, 68), cd, font=_font_img(font_path, 28), fill=(165, 170, 185), anchor="rm")
    y = 126
    for line in body_lines:
        for chunk in wrap_px(line, fb, w - 88):
            d.text((44, y), chunk, font=fb, fill=(235, 235, 240))
            y += 48 if detail else 42
    if dl:                       # 長說明縮成小灰字放最下面，想研究的人再看
        y += 8
        d.line([(44, y), (w - 44, y)], fill=(70, 74, 88), width=2)
        y += 12
        for chunk in dl:
            d.text((44, y), chunk, font=fd, fill=(140, 146, 160))
            y += 32
    d.text((w - 40, h - 30), foot, font=fit_font(d, font_path, foot, 25, w - 80), fill=(165, 170, 185), anchor="rd")
    return img


def wrap(s, n):
    """每行 n 個中文字寬（英文算半個字、單字不拆開）。"""
    out, cur, w = [], "", 0
    for tok in tokens(s):
        tw = sum(2 if ord(ch) > 0x2E80 else 1 for ch in tok)
        if w + tw > 2 * n and cur:
            out.append(cur.rstrip())
            tok = tok.lstrip()
            cur, w = "", 0
            tw = sum(2 if ord(ch) > 0x2E80 else 1 for ch in tok)
        cur += tok
        w += tw
    return out + [cur] if cur or not out else out


NO_START = "，。、；：！？）」』…%,.;:!?)"


def wrap_px(s, font, width):
    """照實際字寬換行（英數字比較窄），標點不放在行首、英數字串不拆開。"""
    d = ImageDraw.Draw(Image.new("L", (1, 1)))
    out, cur = [], ""
    if EN:                      # 英文照空白斷：don't、'glitch' 這種不從引號切開
        for tok in tokens(s):
            if cur and d.textlength((cur + tok).rstrip(), font=font) > width:
                out.append(cur.rstrip())
                cur = ""
            cur += tok
        return out + [cur] if cur or not out else out
    i = 0
    while i < len(s):
        j = i + 1
        while j < len(s) and s[i].isascii() and s[i].isalnum() and s[j].isascii() and (s[j].isalnum() or s[j] in ":.–-"):
            j += 1                                    # 22:00、1F–6F 這種不拆
        tok = s[i:j]
        if cur and d.textlength(cur + tok, font=font) > width and tok[0] not in NO_START:
            out.append(cur)
            cur = tok.lstrip()
        else:
            cur += tok
        i = j
    return out + [cur] if cur or not out else out


def plate_image(font_path, name, skill, accent):
    """角色頭上的名牌：圓角半透明深色底、上緣一條陣營色、名字＋技能標籤。"""
    w, h = 400, 150
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, w - 5, h - 5], 26, fill=(16, 17, 22, 225), outline=(*accent, 255), width=3)
    d.rounded_rectangle([4, 4, w - 5, 20], 10, fill=(*accent, 255))
    d.rectangle([4, 14, w - 5, 20], fill=(16, 17, 22, 225))
    f = fit_font(d, font_path, name, 52, w - 40)
    d.text((w / 2, 62), name, font=f, fill=(248, 244, 232), anchor="mm")
    fs = fit_font(d, font_path, skill, 28, w - 60)
    tw = d.textlength(skill, font=fs)
    d.rounded_rectangle([w / 2 - tw / 2 - 18, 96, w / 2 + tw / 2 + 18, 134], 19, fill=(*accent, 255))
    d.text((w / 2, 115), skill, font=fs, fill=(255, 255, 255), anchor="mm")
    return img


def banner_image(font_path, text, sub, bg, w=1024, h=200):
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    for t, size, y in ((text, 92, 18), (sub, 40, 130)):
        f = fit_font(d, font_path, t, size, w - 60)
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
    d.text((60, 30), L("選角大廳", "Character Lobby"), font=f, fill=(255, 206, 64), stroke_width=2, stroke_fill=(60, 40, 0))
    x = 60 + d.textlength(L("選角大廳", "Character Lobby"), font=f) + 36
    d.text((62, 116), sub, font=_font_img(font_path, 32), fill=(215, 217, 228))
    fc = _font_img(font_path, 32 if len(chips) <= 2 else 26)
    right = w - 50
    for text, on in reversed(chips):
        tw = d.textlength(text, font=fc)
        d.rounded_rectangle([right - tw - 56, 34, right, 98], 32,
                            fill=(70, 170, 100, 255) if on else (70, 72, 84, 255))
        d.text((right - 28, 66), text, font=fc, fill=(245, 245, 245), anchor="rm")
        right -= tw + 56 + 20
    size = 38          # 英文版標題比較長：放不下就縮小，不要被右邊的標籤蓋住
    while size > 24 and d.textlength(head, font=_font_img(font_path, size)) > right - x:
        size -= 2
    d.text((x, 46 + (38 - size) // 2), head, font=_font_img(font_path, size), fill=(238, 238, 242))
    return img


def poster_image(font_path, title, rows, accent, w=520, h=680):
    """門旁邊的「對手角色一覽」海報。"""
    img = Image.new("RGB", (w, h), (250, 246, 236))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, 110], fill=accent)
    f = fit_font(d, font_path, title, 52, w - 40)
    d.text(((w - d.textlength(title, font=f)) / 2, 24), title, font=f, fill=(255, 255, 255))
    y = 140
    step = min(110, (h - 210) // max(1, len(rows)))      # 角色變多就排緊一點，不壓到最下面那行字
    for name, skill in rows:
        d.text((36, y), name, font=_font_img(font_path, 40), fill=(40, 40, 46))
        d.text((36, y + 46), skill, font=_font_img(font_path, 30), fill=accent)
        y += step
    f = _font_img(font_path, 28)
    t = L("走過來按 E 看技能", "Walk up and press E to see skills")
    d.text(((w - d.textlength(t, font=f)) / 2, h - 50), t, font=f, fill=(120, 120, 126))
    return img


def steps_image(font_path, rows, w=600, h=780):
    """門右邊的「怎麼玩」看板：兩邊陣營各三步（使用者 12/16 新手引導）。rows = [(標題, 顏色, 三句)]。
    跟角色卡同一套樣式：深色圓角底、黃色標題、陣營色小標。"""
    img = Image.new("RGB", (w, h), (24, 26, 34))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([6, 6, w - 7, h - 7], 26, outline=(255, 206, 64), width=5)
    f = _font_img(font_path, 64)
    d.text((w / 2, 62), L("怎麼玩？", "How to play?"), font=f, fill=(255, 206, 64), anchor="mm")
    y = 128
    fb = _font_img(font_path, 33)
    for title, col, steps in rows:
        tw = d.textlength(title, font=_font_img(font_path, 36))
        d.rounded_rectangle([30, y, 30 + tw + 36, y + 52], 26, fill=col)
        d.text((48, y + 26), title, font=_font_img(font_path, 36), fill=(255, 255, 255), anchor="lm")
        y += 70
        for k, line in enumerate(steps):
            for j, chunk in enumerate(wrap_px(line, fb, w - 120)):
                d.text((36 if j == 0 else 80, y), (f"{k + 1}. " if j == 0 else "") + chunk, font=fb, fill=(236, 236, 240))
                y += 44
            y += 6
        y += 26
    d.text((w / 2, h - 36), L("站在這裡按 E 看小教學", "Stand here and press E for the tutorial"), font=_font_img(font_path, 28), fill=(165, 170, 185), anchor="mm")
    return img


TUT_PAGES = [   # 使用者 12/16：第一次進選角大廳的小教學（躲貓貓）
    (L("躲貓貓在玩什麼？", "What is Hide & Seek?"), (90, 90, 100), [
        L("偷卷室友混在路人裡偷考古題，抓人的（鬼）要在人群裡把他認出來。", "The sneaky roommate hides among NPCs stealing past exams; the catcher has to spot them in the crowd."),
        L("整棟圖書館 1F–6F 都能跑，一局 5 分鐘，到 22:00 閉館。", "The whole library 1F-6F is open. A round lasts 5 minutes, until closing at 22:00."),
        L("每層都有好幾個路人跟室友穿得一模一樣，所以要看「動作」不是看衣服。", "Several NPCs on every floor dress exactly like the roommate, so watch how people move, not their clothes."),
        L("每個角色都有一個技能，按 Q 使用；道具按 1、2。", "Every character has one skill on Q; items are on 1 and 2.")]),
    (L("偷卷室友怎麼贏", "How the roommate wins"), (60, 110, 190), [
        L("1. 用走的裝路人。跑步（Shift）有腳步聲，速度也比路人快，很顯眼。", "1. Walk like an NPC. Running (Shift) makes footsteps and is faster than NPCs, so it stands out."),
        L("2. 找頭上有「！」的書櫃，按 E 翻，答對題目才拿到考古題（答錯鬼會知道是哪層）。", "2. Find a shelf with a ! above it, press E to search, and answer correctly to get the exam (a wrong answer tells the catcher the floor)."),
        L("3. 拿齊考古題，出口會冒出綠色光柱，走過去溜出去就贏。", "3. With all the exams, a green beam marks the exit. Walk out to win."),
        L("撐到閉館都沒被抓算和局。多人時考古題全隊共用，一個人溜出去全隊贏。", "Uncaught at closing time is a draw. With more players the exams are shared and one escape wins for the team.")]),
    (L("抓人的（鬼）怎麼贏", "How the catcher wins"), (200, 70, 50), [
        L("1. 開局先閉眼 10 秒，讓室友躲好。", "1. Keep your eyes closed for the first 10 s while the roommate hides."),
        L("2. 聽跑步聲、看右上角的通報、用道具「問館員」，找出室友在哪層。", "2. Listen for running, read the alerts (top right), and use the 'Ask Librarian' item to find the floor."),
        L("3. 靠近動作怪怪的人按 E 抓。抓到室友就贏（多人要全部抓到）。", "3. Get close to anyone acting odd and press E. Catch the roommate to win (all of them with more players)."),
        L("小心：抓錯 2 次就輸，抓錯後 5 秒不能再抓。", "Careful: 2 wrong grabs and you lose, and you can't grab for 5 s after a miss.")]),
]


def tutorial_image(font_path, page, w=1100, h=620):
    """小教學一頁：跟角色卡同一套樣式（深色圓角底、陣營色外框、黃色標題、右上頁數標籤）。"""
    title, col, lines = TUT_PAGES[page]
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 26, fill=(14, 16, 24, 235), outline=(*col, 255), width=4)
    d.text((48, 30), title, font=_font_img(font_path, 58), fill=(255, 206, 64))
    chip = f"{page + 1} / {len(TUT_PAGES)}"
    fs = _font_img(font_path, 30)
    tw = d.textlength(chip, font=fs)
    d.rounded_rectangle([w - 48 - tw - 36, 40, w - 48, 90], 25, fill=(*col, 255))
    d.text((w - 48 - 18, 65), chip, font=fs, fill=(255, 255, 255), anchor="rm")
    y = 136
    size = 33          # 字太多就縮一點，不要壓到最下面那行提示
    while size > 20 and sum(len(wrap_px(t, _font_img(font_path, size), w - 136)) * (size + 13) + 16 for t in lines) > h - 136 - 70:
        size -= 1
    fb = _font_img(font_path, size)
    for line in lines:
        for j, chunk in enumerate(wrap_px(line, fb, w - 136)):
            d.text((48 if j == 0 else 88, y), chunk, font=fb, fill=(235, 235, 240))
            y += size + 13
        y += 16
    foot = L("空白鍵下一頁　Esc 跳過　（門邊的「怎麼玩」看板按 E 可以重看）", "Space next page   Esc skip   (press E at the 'How to play' board by the door to see this again)") if page < len(TUT_PAGES) - 1 else \
        L("空白鍵或 Esc 關掉，去選角色吧！（門邊的「怎麼玩」看板按 E 可以重看）", "Space or Esc to close and go pick a character! (press E at the 'How to play' board to see this again)")
    d.text((w - 40, h - 30), foot, font=fit_font(d, font_path, foot, 25, w - 80), fill=(165, 170, 185), anchor="rd")
    return img


def _tut_seen(mark=False):
    """這台電腦看過小教學了沒（存在跟設定同一個檔案）。"""
    import json
    from pathlib import Path
    path = Path.home() / ".tou_juan_settings.json"
    try:
        data = json.loads(path.read_text()) if path.exists() else {}
        if mark:
            data["tut_seen"] = True
            path.write_text(json.dumps(data))
        return bool(data.get("tut_seen"))
    except Exception:
        return mark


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


def glow(c, k=1.35):
    """會發亮的顏色（超過 1 的顏色在光影 shader 裡看起來像燈）。"""
    return color.rgb(c[0] / 255 * k, c[1] / 255 * k, c[2] / 255 * k)


def pedestal_mesh():
    """角色台：圓角的白色展示台，底下一圈深色腳、上緣倒角（不是一根平平的圓柱）。"""
    def make():
        sh = body.Shape()
        sh.loft([(0.0, 0.0, 0.0), (0.0, 0.69, 0.69), (0.045, 0.69, 0.69), (0.05, 0.655, 0.655)], (60, 62, 70), seg=48)
        sh.loft([(0.075, 0.655, 0.655), (0.08, 0.63, 0.63), (0.19, 0.615, 0.615), (0.21, 0.6, 0.6),
                 (0.22, 0.575, 0.575), (0.222, 0.0, 0.0)], (238, 235, 228), seg=48)
        sh.loft([(0.223, 0.5, 0.5), (0.224, 0.0, 0.0)], (226, 222, 214), seg=40)
        return sh
    return body.cached(("pedestal",), make)


def pool_image(n=128):
    """地上一圈柔柔的光（中間亮、往外淡掉）。"""
    img = Image.new("RGBA", (n, n), (255, 255, 255, 0))
    px = img.load()
    for y in range(n):
        for x in range(n):
            r = math.hypot(x - n / 2 + 0.5, y - n / 2 + 0.5) / (n / 2)
            px[x, y] = (255, 255, 255, int(255 * max(0.0, 1 - r) ** 1.6))
    return img


def runner_image(accent, n=256):
    """走道地毯：陣營顏色、兩邊一條淺色滾邊。"""
    img = Image.new("RGB", (n, n), tuple(int(c * 0.75) for c in accent))
    d = ImageDraw.Draw(img)
    for x0 in (10, n - 22):
        d.rectangle([x0, 0, x0 + 12, n], fill=(225, 215, 190))
    for y in range(0, n, 4):     # 細細的織紋
        d.line([(24, y), (n - 26, y)], fill=tuple(int(c * 0.7) for c in accent))
    return img



# ---------- 房間材質（numpy 畫的，第一次進大廳畫一次就快取起來） ----------
_IMG = {}


def _cached_img(key, make):
    if key not in _IMG:
        _IMG[key] = make()
    return _IMG[key]


def _noise(n, m, scale, seed):
    """平滑的雜訊（幾層放大的亂數疊起來），0..1。"""
    import numpy as np
    rng = np.random.default_rng(seed)
    out = np.zeros((n, m))
    amp, tot = 1.0, 0.0
    for k in range(4):
        s = max(1, int(scale / 2 ** k))
        small = Image.fromarray((rng.random((n // s + 2, m // s + 2)) * 255).astype("uint8"))
        big = np.asarray(small.resize(((m // s + 2) * s, (n // s + 2) * s), Image.BICUBIC), dtype=float)[:n, :m] / 255
        out += big * amp
        tot += amp
        amp *= 0.5
    return out / tot


def wood_floor_image(base, n=1024, planks=16, seed=3):
    """交誼廳木地板（一張 = 3 m × 3 m，16 片寬約 19 cm）：一片片長短不一、錯縫的木板，每片顏色深淺不同、有木紋。"""
    def make():
        import numpy as np
        rng = np.random.default_rng(seed)
        img = np.zeros((n, n, 3))
        w = n // planks
        ys = np.arange(n)
        for i in range(planks):
            x0 = i * w
            y, covered = int(rng.integers(0, n)), 0
            while covered < n:
                ln = int(rng.integers(n // 4, n // 2))
                tone = 0.82 + 0.3 * rng.random()
                hue = np.array(base) / 255 * tone * np.array([1.0, 0.97 + 0.05 * rng.random(), 0.95 + 0.08 * rng.random()])
                grain = 0.92 + 0.08 * np.sin(np.linspace(0, rng.uniform(6, 14), w)[None, :] * np.pi
                                              + rng.uniform(0, 6) + np.sin(ys[:ln, None] / rng.uniform(40, 90)) * 1.5)
                rows = np.arange(y, y + ln) % n
                img[rows, x0:x0 + w] = hue[None, None, :] * grain[:, :, None]
                img[rows[:3], x0:x0 + w] *= 0.6          # 木板頭尾的縫
                y += ln
                covered += ln
            img[:, x0:x0 + 2] *= 0.55                      # 木板之間的縫
        img *= (0.94 + 0.12 * _noise(n, n, 64, seed + 1))[:, :, None]
        return Image.fromarray(np.clip(img * 255, 0, 255).astype("uint8"))
    return _cached_img(("wood", base), make)


def tile_floor_image(base, n=512, k=5, seed=5):
    """辦公室的塑膠地磚（一張 = 3 m × 3 m，5×5 塊）：每塊顏色微差、細細的雜點、深色磚縫。"""
    def make():
        import numpy as np
        rng = np.random.default_rng(seed)
        t = n // k
        img = np.ones((n, n, 3)) * (np.array(base) / 255)
        for i in range(k):
            for j in range(k):
                img[i * t:(i + 1) * t, j * t:(j + 1) * t] *= 0.95 + 0.08 * rng.random()
        speck = rng.random((n, n))
        img[speck > 0.985] *= 0.75
        img[speck < 0.012] *= 1.15
        img *= (0.95 + 0.08 * _noise(n, n, 32, seed))[:, :, None]
        for i in range(k):
            img[i * t:i * t + 2, :] *= 0.7
            img[:, i * t:i * t + 2] *= 0.7
        return Image.fromarray(np.clip(img * 255, 0, 255).astype("uint8"))
    return _cached_img(("tile", base), make)


def wall_image(base, role, n=512, seed=7):
    """牆面（一張 = 1.5 m × 1.5 m）：交誼廳是淡淡直條紋壁紙，辦公室是有一點顆粒的油漆牆。"""
    def make():
        import numpy as np
        img = np.ones((n, n, 3)) * (np.array(base) / 255)
        img *= (0.97 + 0.05 * _noise(n, n, 16, seed))[:, :, None]
        if role == "roommate":
            x = np.arange(n)
            stripe = np.where((x // (n // 16)) % 2 == 0, 1.0, 0.955)
            fine = 1 - 0.03 * ((x % (n // 16)) == (n // 32))
            img *= (stripe * fine)[None, :, None]
        return Image.fromarray(np.clip(img * 255, 0, 255).astype("uint8"))
    return _cached_img(("wall", base, role), make)


def wainscot_image(trim, n=256, h=256):
    """護牆板（一張 = 1 m 寬 × 1 m 高）：凸起的方框，上緣亮、下緣暗，看起來是一塊一塊的板子。"""
    def make():
        import numpy as np
        img = np.ones((h, n, 3)) * (np.array(trim) / 255)
        img *= (0.96 + 0.06 * _noise(h, n, 16, 11))[:, :, None]
        m, b = 34, 6           # 框離邊多遠、框的粗細
        y0, y1, x0, x1 = 50, h - 40, m, n - m
        img[y0:y0 + b, x0:x1] *= 1.18                   # 上緣受光
        img[y1 - b:y1, x0:x1] *= 0.7                    # 下緣陰影
        img[y0:y1, x0:x0 + b] *= 1.1
        img[y0:y1, x1 - b:x1] *= 0.78
        img[:, :3] *= 0.75                              # 板跟板的接縫
        return Image.fromarray(np.clip(img * 255, 0, 255).astype("uint8"))
    return _cached_img(("wainscot", trim), make)


def ceiling_image(n=512, seed=13):
    """礦纖天花板（一張 = 2 × 2 片，每片 1.2 m）：細細的孔洞、深色的 T 型骨架。"""
    def make():
        import numpy as np
        rng = np.random.default_rng(seed)
        img = np.ones((n, n, 3)) * np.array([0.86, 0.855, 0.84])
        holes = rng.random((n, n))
        img[holes > 0.97] *= 0.82
        img *= (0.97 + 0.04 * _noise(n, n, 16, seed))[:, :, None]
        for k in (0, n // 2):
            img[k:k + 6, :] = (0.78, 0.775, 0.76)
            img[:, k:k + 6] = (0.78, 0.775, 0.76)
        return Image.fromarray(np.clip(img * 255, 0, 255).astype("uint8"))
    return _cached_img(("ceiling",), make)


def puff_image(n=96, seed=17):
    """影分身腳邊的煙：邊緣軟、裡面有一點一團一團的濃淡。"""
    def make():
        import numpy as np
        y, x = np.mgrid[0:n, 0:n]
        r = np.hypot(x - n / 2 + 0.5, y - n / 2 + 0.5) / (n / 2)
        a = np.clip(1 - r, 0, 1) ** 1.4 * (0.6 + 0.4 * _noise(n, n, 12, seed))
        rgba = np.zeros((n, n, 4))
        rgba[..., :3] = 0.92
        rgba[..., 3] = a
        return Image.fromarray((rgba * 255).astype("uint8"), "RGBA")
    return _cached_img(("puff",), make)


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
        self.tut = Entity(parent=self.ui, model="quad", position=(0, 0.02), scale=(1.1, 0.62), z=-0.1, enabled=False)
        self.tut_page = None
        self.cache = {}
        self.driver = Entity(update=self.update, enabled=False)

    # ---------- 蓋房間 ----------
    def build(self, role):
        from versus import CHARS, MODES, ROLE_NAME, STEPS, TAGS
        root = Entity(position=BASE)
        self.root = root
        look = ROOM[role]
        keys = list(CHARS[role])
        n = len(keys)
        W, RL = HALF_X, room_len(n)
        self.L = RL
        wall, trim = color.rgb32(*look["wall"]), color.rgb32(*look["trim"])

        def box(pos, scale, col, solid=True, **kw):
            return Entity(parent=root, model="cube", position=pos, scale=scale, color=col,
                          collider="box" if solid else None, **kw)
        # 地板：交誼廳木地板、辦公室塑膠地磚（有材質，不是一片平平的顏色）
        floor_img = (wood_floor_image(look["floor"]) if role == "roommate" else tile_floor_image(look["floor"]))
        Entity(parent=root, model="quad", rotation_x=90, position=(0, 0.002, 0), scale=(2 * W, 2 * RL),
               texture=tex(floor_img), texture_scale=(2 * W / 3, 2 * RL / 3))
        box((0, -0.05, 0), (2 * W, 0.1, 2 * RL), color.rgb32(120, 110, 100), solid=False)
        H = 3.4
        wt = tex(wall_image(look["wall"], role))
        pt = tex(wainscot_image(look["trim"]))
        rail = color.rgb32(*[int(c * 0.8) for c in look["trim"]])
        base_c = color.rgb32(60, 52, 46) if role == "roommate" else color.rgb32(52, 56, 64)
        for z in (-RL, RL):
            box((0, H / 2, z), (2 * W, H, 0.2), color.white, texture=wt, texture_scale=(2 * W / 1.5, H / 1.5))
            zz = z - math.copysign(0.11, z)
            box((0, 0.5, zz), (2 * W, 1.0, 0.02), color.white, solid=False, texture=pt, texture_scale=(2 * W, 1))
            box((0, 1.02, z - math.copysign(0.125, z)), (2 * W, 0.05, 0.05), rail, solid=False)     # 扶手線板
            box((0, 0.06, z - math.copysign(0.125, z)), (2 * W, 0.12, 0.05), base_c, solid=False)  # 踢腳板
        for x in (-W, W):
            box((x, H / 2, 0), (0.2, H, 2 * RL), color.white, texture=wt, texture_scale=(2 * RL / 1.5, H / 1.5))
            xx = x - math.copysign(0.11, x)
            box((xx, 0.5, 0), (0.02, 1.0, 2 * RL), color.white, solid=False, texture=pt, texture_scale=(2 * RL, 1))
            box((x - math.copysign(0.125, x), 1.02, 0), (0.05, 0.05, 2 * RL), rail, solid=False)
            box((x - math.copysign(0.125, x), 0.06, 0), (0.05, 0.12, 2 * RL), base_c, solid=False)
        box((0, H + 0.05, 0), (2 * W, 0.1, 2 * RL), color.rgb32(196, 194, 190), solid=False)
        Entity(parent=root, model="quad", rotation_x=-90, position=(0, H - 0.001, 0), scale=(2 * W, 2 * RL),
               texture=tex(ceiling_image()), texture_scale=(2 * W / 2.4, 2 * RL / 2.4))
        for z in (-RL + 0.06, RL - 0.06):          # 天花板邊的線板（兩層，有一點階梯）
            box((0, H - 0.05, z), (2 * W, 0.1, 0.12), color.rgb32(235, 233, 228), solid=False)
            box((0, H - 0.12, z - math.copysign(0.04, z)), (2 * W, 0.05, 0.06), color.rgb32(225, 223, 218), solid=False)
        for x in (-W + 0.06, W - 0.06):
            box((x, H - 0.05, 0), (0.12, 0.1, 2 * RL), color.rgb32(235, 233, 228), solid=False)
            box((x - math.copysign(0.04, x), H - 0.12, 0), (0.06, 0.05, 2 * RL), color.rgb32(225, 223, 218), solid=False)
        z = -RL + 2.0                        # 走道上方一排嵌燈（方形燈盤：金屬框＋發亮的乳白面板）
        while z < RL - 1:
            box((0, H - 0.01, z), (0.66, 0.02, 1.26), color.rgb32(205, 205, 208), solid=False)
            box((0, H - 0.022, z), (0.58, 0.01, 1.18), color.rgb(1.45, 1.43, 1.36), solid=False)
            for dz in (-0.3, 0.3):
                box((0, H - 0.028, z + dz), (0.58, 0.004, 0.02), color.rgb(1.1, 1.1, 1.05), solid=False)
            z += 3.2
        # 兩邊牆上的壁燈（夾在兩個角色台中間，不在人背後）：燈罩發亮、牆上一片往上下散開的光
        per = (n + 1) // 2
        warm = color.rgba(1, 0.9, 0.7, 0.45)
        washes = set()
        for k in range(per + 1):
            zl = -RL + 2.6 + (k - 0.5) * GAP
            if zl < -RL + 1.0:
                continue
            for x in (-W + 0.1, W - 0.1):
                sx = math.copysign(1, x)
                Entity(parent=root, model=_mesh(lambda s_: (
                    s_.box((0, 0, 0.0), (0.14, 0.22, 0.03), (70, 66, 60)),
                    s_.tube(-0.09, 0.09, 0.075, 0.11, (255, 236, 200), seg=20, at=(0, 0, 0.1)))),
                    position=(x, 2.25, zl), rotation_y=-90 * sx)
                washes.add(id(Entity(parent=root, model="quad", position=(x - sx * 0.005, 2.25, zl), rotation_y=90 * sx,
                                     scale=(1.0, 1.8), texture=tex(pool_image()), color=warm, double_sided=True)))
        # 中間走道一條陣營顏色的地毯
        Entity(parent=root, model="quad", rotation_x=90, position=(0, 0.006, 0), scale=(2.3, 2 * RL - 1.0),
               texture=tex(runner_image(SIDE_COL[role])), texture_scale=(1, (2 * RL - 1.0) / 2.3))
        # 門：北面牆中間一扇雙開門（門框、門板上的凹板、橫的推桿），上面是房間名字
        frame = color.rgb32(96, 70, 50)
        box((0, 2.36, RL - 0.13), (2.3, 0.14, 0.08), frame, solid=False)
        for x in (-1.08, 1.08):
            box((x, 1.18, RL - 0.13), (0.14, 2.36, 0.08), frame, solid=False)
        box((0, 1.15, RL - 0.12), (2.0, 2.3, 0.06), color.rgb32(110, 80, 55), solid=False)
        for x in (-0.5, 0.5):
            box((x, 1.15, RL - 0.16), (0.96, 2.26, 0.04), color.rgb32(140, 104, 72), solid=False)
            for y, h in ((1.62, 0.9), (0.52, 0.62)):        # 門板上下兩塊凹板
                box((x, y, RL - 0.185), (0.66, h, 0.01), color.rgb32(126, 92, 62), solid=False)
                box((x, y + h / 2, RL - 0.19), (0.66, 0.02, 0.01), color.rgb32(160, 122, 88), solid=False)
            box((x, 1.05, RL - 0.21), (0.7, 0.05, 0.04), color.rgb32(200, 200, 205), solid=False)   # 推桿
            for dx in (-0.33, 0.33):
                box((x + dx, 1.05, RL - 0.195), (0.05, 0.08, 0.03), color.rgb32(170, 170, 176), solid=False)
        # 門右邊：「怎麼玩」看板（使用者 12/16 新手引導；原本是掛鐘），自己陣營寫在上面
        mine_first = [role] + [r for r in ("roommate", "catcher") if r != role]
        if self.duo.pick_mode == "hide":
            rows = [(L(f"{ROLE_NAME[r]}{'（你）' if r == role else ''}", f"{ROLE_NAME[r]}{' (you)' if r == role else ''}"), SIDE_COL[r], STEPS[r]) for r in mine_first]
            Entity(parent=root, model="quad", position=(2.85, 1.95, RL - 0.13), scale=(1.2, 1.56),   # 下緣在護牆板上面
                   texture=tex(steps_image(self.font, rows)))
        self.howto = dict(howto=True, pos=Vec3(2.85, 0, RL - 0.6)) if self.duo.pick_mode == "hide" else None
        # 門的燈箱招牌：後面一圈陣營顏色的光
        box((0, 2.85, RL - 0.105), (4.36, 0.96, 0.02), glow(SIDE_COL[role], 1.2), solid=False)
        Entity(parent=root, model="quad", position=(0, 2.85, RL - 0.125), scale=(4.2, 0.8),
               texture=tex(banner_image(self.font, look["name"],
                                        L(f"{ROLE_NAME[role]}｜選好角色，站上門口地墊", f"{ROLE_NAME[role]} | pick a character, then stand on the doormat"), SIDE_COL[role])))
        self.mat_pos = Vec3(0, 0, RL - 1.4)
        self.mat = Entity(parent=root, model="quad", rotation_x=90, position=self.mat_pos + Vec3(0, 0.01, 0),
                          scale=(MAT_HALF[0] * 2, MAT_HALF[1] * 2), color=color.rgb32(70, 70, 76))
        # 門左邊：「對手角色一覽」海報
        other = MODES[self.duo.pick_mode][0] if MODES[self.duo.pick_mode][1] == role else MODES[self.duo.pick_mode][1]
        self.other_role = other
        self.poster_pos = Vec3(-2.6, 0, RL - 0.6)
        Entity(parent=root, model="quad", position=(-2.6, 1.6, RL - 0.13), scale=(1.3, 1.7),
               texture=tex(poster_image(self.font, L(f"對手：{ROLE_NAME[other]}", f"Opponent: {ROLE_NAME[other]}"),
                                        [(v[0], v[1]) for v in CHARS[other].values()], SIDE_COL[other])))
        self.poster = dict(poster=True, role=other, key=None, pos=self.poster_pos)
        self.decor(root, role, W, RL)
        # 角色台：沿著左右牆排
        self.stands = []
        for i, key in enumerate(keys):
            name, skill, desc, cd = CHARS[role][key]
            pos, face = slot_pos(i, n)
            sx, z = pos.x, pos.z
            ped = Entity(parent=root, model=pedestal_mesh(), position=(sx, 0, z), collider="box")
            ped.shader = person_shader
            ring = Entity(parent=root, model=fastops.cylinder(radius=0.668, height=0.026, resolution=48),
                          position=(sx, 0.05, z), color=glow(SIDE_COL[role]))
            # 天花板一盞投射燈、地上一圈光（背後牆上的看板拿掉了：使用者 12/9 覺得不好看）
            Entity(parent=root, model=fastops.cylinder(radius=0.26, height=0.03, resolution=24),
                   position=(sx, 3.36, z), color=color.rgb(1.7, 1.65, 1.5))
            Entity(parent=root, model="quad", rotation_x=90, position=(sx, 0.008, z), scale=2.4,
                   texture=tex(pool_image()), color=color.rgba(1, 0.96, 0.85, 0.55))
            p = make_person(key) if key in LOOK else Person(shirt=color.rgb32(*SIDE_COL[role]))
            if key in LOOK:
                add_prop(p, key)
            p.root.parent = root
            p.root.position = (sx, 0.22, z)
            p.root.rotation_y = face
            if LOOK.get(key, {}).get("prop") == "rack":
                rack(root, sx - math.copysign(0.05, sx), z + 0.85)
            plate = Entity(parent=root, model="quad", position=(sx, 2.14, z), scale=(0.64, 0.24), billboard=True,
                           texture=tex(plate_image(self.font, name, TAGS.get(key, skill), SIDE_COL[role])))
            self.stands.append(dict(role=role, key=key, pos=Vec3(sx, 0, z), person=p, ring=ring, plate=plate,
                                    ped=ped, t=z))
        light_scene([e for e in root.children if id(e) not in washes])     # 壁燈打在牆上的光不吃光影（才會亮）

    def decor(self, root, role, W, RL):
        """兩間房間各自的擺設（平滑的 body.Shape，不用一塊塊方塊）。放在南邊兩個角落，不擋角色台。"""
        z0 = -RL + 0.75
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
            Entity(parent=root, model="quad", position=(1.2, 1.7, -RL + 0.11), rotation_y=180, scale=(1.2, 0.9),
                   texture=tex(note_image(self.font, ["宿舍公告", "期末考週", "請保持安靜", "（偷卷的人除外）"],
                                          (150, 60, 40), bg=(252, 246, 226))))

        # 兩間都有：北邊兩個角落的大盆栽，東牆靠門那邊一個櫃子（辦公室是檔案櫃、交誼廳是書櫃）
        def plant(s):
            s.tube(0.0, 0.5, 0.2, 0.25, (235, 232, 226) if role == "catcher" else (150, 90, 60), seg=24)
            s.tube(0.47, 0.5, 0.235, 0.235, (60, 45, 35), seg=24)
            s.tube(0.45, 1.1, 0.025, 0.02, (90, 70, 50), seg=8)
            for k in range(26):        # 一片片往外垂的大葉子
                a = k * 2.4
                h = 0.62 + 0.55 * ((k * 7) % 9) / 9
                r = 0.16 + 0.14 * ((k * 3) % 5) / 5
                s.ellipsoid((r * math.cos(a), h, r * math.sin(a)), (0.19, 0.022, 0.085),
                            (60 + (k * 13) % 40, 120 + (k * 17) % 50, 60), seg=10, rings=5,
                            rot=(0, -math.degrees(a), 25 + (k * 11) % 30))
        for x in (-W + 0.55, W - 0.55):
            Entity(parent=root, model=_mesh(plant), position=(x, 0, RL - 0.6), scale=1.35, collider="box")

        if role == "catcher":
            def cabinet(s):     # 四層鐵製檔案櫃
                s.box((0, 0.66, 0), (0.48, 1.32, 0.62), (150, 156, 166))
                for k in range(4):
                    y = 0.17 + k * 0.32
                    s.box((0, y, 0.312), (0.44, 0.29, 0.01), (166, 172, 182))
                    s.box((0, y + 0.06, 0.322), (0.16, 0.025, 0.02), (90, 94, 100))
                    s.box((0, y - 0.04, 0.318), (0.1, 0.05, 0.004), (240, 240, 236))
            for dz in (0, 0.5):
                Entity(parent=root, model=_mesh(cabinet), position=(W - 0.42, 0, RL - 2.0 - dz), rotation_y=-90,
                       collider="box")
        else:
            def shelf(s):       # 交誼廳的書櫃，塞著漫畫和桌遊
                wood = (150, 110, 74)
                s.box((0, 0.9, -0.15), (1.0, 1.8, 0.03), (120, 88, 60))
                for dx in (-0.49, 0.49):
                    s.box((dx, 0.9, 0), (0.03, 1.8, 0.32), wood)
                for k in range(5):
                    s.box((0, 0.02 + k * 0.44, 0), (1.0, 0.03, 0.32), wood)
                cols = [(200, 60, 50), (60, 110, 180), (230, 190, 70), (70, 140, 90), (240, 240, 236), (130, 80, 150)]
                for k in range(4):
                    x = -0.44
                    j = 0
                    while x < 0.4:
                        w_ = 0.03 + 0.03 * ((k * 5 + j * 3) % 3)
                        h_ = 0.22 + 0.04 * ((k + j * 7) % 4)
                        if k == 3 and j > 4:        # 最上層擺兩盒桌遊
                            s.box((x + 0.12, 1.4, 0.0), (0.26, 0.08, 0.26), cols[j % 6])
                            s.box((x + 0.12, 1.48, 0.0), (0.24, 0.07, 0.24), cols[(j + 2) % 6])
                            break
                        s.box((x + w_ / 2, 0.035 + k * 0.44 + h_ / 2, 0.02), (w_ - 0.004, h_, 0.22), cols[(k * 3 + j) % 6])
                        x += w_
                        j += 1
            Entity(parent=root, model=_mesh(shelf), position=(W - 0.3, 0, RL - 2.3), rotation_y=-90, collider="box")

    def clear(self):
        if self.root:
            # 連同底下的東西一起拆：Ursina 的 destroy 只拆最上層，一百多個小物件會留在場景清單裡，
            # 每進一次選角大廳就多一批、越玩越重
            doomed = []
            for e in [s["person"].root for s in self.stands] + [self.root]:
                doomed += fastops._descendants(e) + [e]
            fastops.bulk_destroy(doomed)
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
        self.their_ready = 0
        g.player.position = BASE + Vec3(0, 0, -self.L + 1.6)
        g.player.rotation_y = 0
        g.player.camera_pivot.rotation_x = 0
        g.player.enabled = True
        g.player.speed = 3.5
        self.my_role_name = ROLE_NAME[duo.pick_role]
        self.last_bar = None
        self.tut.enabled, self.tut_page = False, None
        if duo.pick_mode == "hide" and not _tut_seen():     # 第一次玩：先跳小教學（不擋別人選角）
            self.show_tut(0)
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
        for s in self.stands + [self.poster] + ([self.howto] if getattr(self, "howto", None) else []):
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
        self.anim_t = getattr(self, "anim_t", 0.0) + time.dt
        for k, s in enumerate(self.stands):
            mine = s["role"] == duo.pick_role and s["key"] == duo.char and self.chosen
            s["ring"].color = glow((255, 200, 90), 1.6) if mine else glow(SIDE_COL[s["role"]])
            if (me - s["pos"]).length() < 9:          # 遠的角色不用動（省一點）
                pose_anim(s["person"], s["key"], self.anim_t + k * 1.7)
                s["person"].tick()
        near = self.nearest()
        for st in self.stands:          # 站在角色前面時，他頭上的名牌收起來，不擋視線
            st["plate"].enabled = st is not near
        if self.viewing and (near is not self.viewing):
            self.close_card()
        if self.tut_page is not None:
            self.prompt.enabled = False
        elif near and near.get("howto"):
            self.show_prompt(L("E 看怎麼玩（小教學）", "E: how to play (tutorial)"))
        elif near and near.get("poster") and not self.viewing:
            self.show_prompt(L("E 看對手有哪些角色", "E: see the opponent's characters"))
        elif near and not self.viewing:
            mine = near["role"] == duo.pick_role
            self.show_prompt(L(f"E 查看〈{self.char_name(near)}〉", f"E: view <{self.char_name(near)}>") if mine else L(f"E 查看對方的角色〈{self.char_name(near)}〉", f"E: view the opponent's character <{self.char_name(near)}>"))
        else:
            self.prompt.enabled = False
        on = abs(me.x - self.mat_pos.x) < MAT_HALF[0] and abs(me.z - self.mat_pos.z) < MAT_HALF[1]
        if on != self.on_mat:
            self.on_mat = on
            if on and not self.chosen:
                self.toast(L("先去你那排選一個角色，再站上地墊。", "Pick a character from your row first, then stand on the mat."), 3)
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
        f = fit_font(d, self.font, text, size, w - 56)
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
            foot = L("已經選了這個角色。走到門口的地墊上就是準備好了。", "You picked this character. Walk onto the doormat to get ready.") if picked else L("再按一次 E 選這個角色　　走開就關掉", "Press E again to pick   Walk away to close")
        else:
            foot = L(f"這是{ROLE_NAME[s['role']]}的角色，你不能選。知己知彼！", f"This is a {ROLE_NAME[s['role']]} character; you can't pick it. Know your enemy!")
        from versus import TAGS, short_lines
        img = card_image(self.font, name, L(f"技能：{skill}（Q）·{'充能制' if not cd else f'冷卻 {cd} 秒'}", f"Skill: {skill} (Q) · {'charges' if not cd else f'cooldown {cd} s'}"),
                         [f"【{TAGS.get(s['key'], skill)}】"] + short_lines(s["key"], skill), foot,
                         accent=SIDE_COL[s["role"]], detail=desc)
        self.card.texture = tex(img)
        hh = 0.84 * img.size[1] / img.size[0]
        self.card.scale, self.card.y = (0.84, hh), -0.42 + hh / 2      # 下緣固定，長的卡片往上長
        self.card.enabled = True
        self.viewing = s
        self.prompt.enabled = False

    def open_poster(self, s):
        """對手角色一覽：看得到對方陣營有哪些技能，但看不到對方選了誰。"""
        from versus import CHARS, ROLE_NAME
        role = s["role"]
        w, accent = 1100, SIDE_COL[role]
        rows = []
        from versus import short_lines
        for key, (name, skill, desc, cd) in CHARS[role].items():
            rows.append((L(f"{name}｜{skill}（{'充能制' if not cd else f'冷卻 {cd} 秒'}）", f"{name} | {skill} ({'charges' if not cd else f'cooldown {cd} s'})"),
                         [c for ln in short_lines(key, skill) for c in wrap(ln, 34)]))
        h = 120 + sum(56 + 40 * len(r[1]) + 14 for r in rows) + 60
        img = Image.new("RGBA", (w, h), (16, 16, 20, 235))
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, w - 1, h - 1], outline=accent, width=4)
        d.rectangle([0, 0, 14, h], fill=accent)
        d.text((44, 26), L(f"對手（{ROLE_NAME[role]}）可能會選", f"The opponent ({ROLE_NAME[role]}) may pick"), font=_font_img(self.font, 50), fill=(245, 240, 228))
        y = 120
        for head, lines in rows:
            d.text((44, y), head, font=fit_font(d, self.font, head, 36, w - 88), fill=accent)
            y += 56
            for ln in lines:
                d.text((64, y), ln, font=fit_font(d, self.font, ln, 28, w - 100), fill=(220, 214, 200))
                y += 40
            y += 14
        foot = L("對方選了誰開局才公布　　走開或按 E 關掉", "Who they picked is revealed when the round starts   Walk away or press E to close")
        d.text((44, h - 50), foot, font=fit_font(d, self.font, foot, 26, w - 88), fill=(170, 170, 170))
        sw = 1.25
        self.card.texture = tex(img)
        self.card.scale, self.card.y = (sw, sw * h / w), -0.02
        self.card.enabled = True
        self.viewing = s
        self.prompt.enabled = False

    def show_tut(self, page):
        """小教學第 page 頁；None 或翻完就關掉（並記住這台看過了）。"""
        if page is None or page >= len(TUT_PAGES):
            self.tut.enabled = False
            self.tut_page = None
            _tut_seen(mark=True)
            return
        self.close_card()
        self.tut.texture = tex(tutorial_image(self.font, page))
        self.tut.enabled = True
        self.tut_page = page

    def close_card(self):
        self.card.enabled = False
        self.viewing = None

    def input(self, key):
        if not self.active:
            return
        duo = self.duo
        if self.tut_page is not None:           # 小教學開著：空白鍵／Enter／→ 翻頁，Esc 跳過（其他鍵照常，可以邊看邊走）
            if key in ("space", "enter", "right arrow"):
                self.show_tut(self.tut_page + 1)
                return
            if key == "escape":
                self.show_tut(None)
                return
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
        if s.get("howto"):
            self.show_tut(None if self.tut_page is not None else 0)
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
            self.toast(L("你已經站在地墊上準備好了，先走下來再換角色。", "You're on the mat and ready. Step off first to change character."), 3)
            return
        duo.char = s["key"]
        self.chosen = True
        duo.send_pick()
        self.toast(L(f"你選了{self.char_name(s)}！走到門口的地墊上就是準備好了。", f"You picked {self.char_name(s)}! Walk onto the doormat to get ready."), 3)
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
        mine = CHARS[role][duo.char][0] if self.chosen else L("還沒選", "not picked")
        head = L(f"{ROOM[role]['name']}·你是{ROLE_NAME[role]}", f"{ROOM[role]['name']} · you are the {ROLE_NAME[role]}")
        sub = L("角色前按 E 看介紹，再按 E 選他；選好站上門口地墊就是準備好了。Esc 離開", "Press E in front of a character to read about them, E again to pick; stand on the doormat when ready. Esc to leave")
        rows = duo.peer_rows()
        if len(rows) <= 1:
            chips = [(L(f"你：{mine}{'·準備好了' if duo.ready_me else ''}", f"You: {mine}{' · ready' if duo.ready_me else ''}"), duo.ready_me),
                     (L(f"對方（{ROLE_NAME[other]}）：{'已選好' if duo.their_chosen else '選擇中'}"
                      f"{'·準備好了' if duo.ready_them else ''}", f"Opponent ({ROLE_NAME[other]}): {'picked' if duo.their_chosen else 'choosing'}"
                      f"{' · ready' if duo.ready_them else ''}"), duo.ready_them)]
        else:       # 多人：每個人一個小標籤（綠色＝站上地墊了）
            chips = [(L(f"你：{mine}", f"You: {mine}"), duo.ready_me)] + [(L(f"{n}：{'準備好了' if r else '已選好' if c else '選擇中'}", f"{n}: {'ready' if r else 'picked' if c else 'choosing'}"), r)
                                                       for n, c, r in rows]
        ready = sum(1 for _, _, r in rows if r)
        if ready > self.their_ready:
            who = next((n for n, _, r in rows if r), L("對方", "Opponent"))
            self.toast(L(f"對方（{ROLE_NAME[other]}）準備好了！", f"The opponent ({ROLE_NAME[other]}) is ready!") if len(rows) <= 1 else
                       L(f"{ready}/{len(rows)} 個人準備好了（{who}…）", f"{ready}/{len(rows)} players ready ({who}...)"), 3)
            self.game.play("chime")
        self.their_ready = ready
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
        f = fit_font(d, font_path, text, size, w - 80)
        d.text(((w - d.textlength(text, font=f)) / 2, y), text, font=f, fill=fill)
    center(head, 76, 34, accent)
    y = 140
    for chunk in wrap(why, 30):
        center(chunk, 32, y, (225, 220, 205))
        y += 44
    center(time_line, 26, y + 6, (160, 160, 165))
    top = y + 60
    n = max(2, len(cols))
    colw = (w - 120) // n
    big = n <= 2           # 多人（3–4 欄）字小一點，名字太長換行
    for i, (who, title, rows) in enumerate(cols):
        x0 = 60 + i * colw
        d.rounded_rectangle([x0 + 10, top, x0 + colw - 10, h - 175], 16, fill=(30, 30, 38))
        pad = 36 if big else 24
        d.text((x0 + pad, top + 18), who, font=_font_img(font_path, 28 if big else 24), fill=(170, 170, 175))
        yy = top + 56
        tf = _font_img(font_path, 40 if big else 28)
        for part in ([title] if big or d.textlength(title, font=tf) < colw - 2 * pad else title.split("·")):
            d.text((x0 + pad, yy), part, font=fit_font(d, font_path, part, 40 if big else 28, colw - 20 - 2 * pad), fill=(245, 240, 228))
            yy += 48 if big else 34
        yy += 14 if big else 8
        for r in rows:
            d.text((x0 + pad, yy), r, font=fit_font(d, font_path, r, 30 if big else 24, colw - 20 - 2 * pad), fill=(220, 214, 200))
            yy += 44 if big else 32
    f = fit_font(d, font_path, foot, 30, w - 60)
    d.text(((w - d.textlength(foot, font=f)) / 2, h - 158), foot, font=f, fill=(255, 210, 120))   # 下面留給按鈕
    return img
