"""雙人躲貓貓的 3D 選角大廳（使用者：做成真的大廳，走到角色前面按 E 看介紹）。

· 一間獨立的房間蓋在離圖書館很遠的地方。左邊一排是抓人的 4 個角色、右邊一排是偷卷室友的 4 個角色，
  每個人站在圓台上，穿著和手上的東西跟技能有關。
· 走到角色前面按 E 跳出角色卡，再按一次 E 選他；選好後走到門口的地墊上就是「準備好了」，
  兩邊都站上去才開始（房主送出開始訊息，跟原本的流程一樣）。
· 兩個玩家在同一間房間：對方的位置每秒傳 10 次，看得到他走去哪個角色前面，選好後也會換成那個角色的打扮。
· 角色卡、名牌、狀態列的字都先用 PIL 畫成圖片再貼上去，字不會糊掉或疊在一起。
"""
import math

from PIL import Image, ImageDraw
from ursina import Entity, Texture, Vec3, camera, color, destroy, time

import body
import fastops
import textures as tx
from npc import Person
from shading import light_scene

BASE = Vec3(-600, 0, -600)
HALF_X, HALF_Z = 7.0, 6.0            # 房間半寬（x）、半長（z）
MAT = Vec3(0, 0, 4.6)                # 門口的「準備好了」地墊（相對房間中心）
MAT_HALF = (1.5, 0.9)
NEAR = 2.3                           # 離角色多近可以按 E
SIDE_X = {"catcher": -5.0, "roommate": 5.0}
SIDE_COL = {"catcher": (200, 70, 50), "roommate": (60, 110, 190)}
SLOTS_Z = (-3.3, -1.1, 1.1, 3.3)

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
               glasses=lk["glasses"])
    if lk.get("hood"):
        p.hoodie()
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

    if kind == "books":          # 兩手抱一疊書在胸前
        hold(0), hold(1)
        cols = [(170, 50, 45), (50, 90, 160), (230, 190, 70), (70, 130, 80)]
        p._part(p.torso, _mesh(lambda s: [s.box((0, 0.27 + k * 0.055, 0.24), (0.3 - k * 0.02, 0.05, 0.22), c)
                                          for k, c in enumerate(cols)]))
    elif kind == "ball":         # 右手托著籃球
        hold(1, up=-35, bend=-60)
        p._part(p.hands[1], _mesh(lambda s: s.ellipsoid((0, -0.02, 0.06), (0.12, 0.12, 0.12), (220, 110, 40),
                                                        seg=16, rings=10)))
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


def card_image(font_path, title, sub, body_lines, foot, accent=(226, 112, 42), w=900, h=380):
    img = Image.new("RGBA", (w, h), (16, 16, 20, 235))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], outline=accent, width=4)
    d.rectangle([0, 0, 14, h], fill=accent)
    d.text((44, 26), title, font=_font_img(font_path, 58), fill=(245, 240, 228))
    d.text((44, 104), sub, font=_font_img(font_path, 32), fill=accent)
    y = 160
    f = _font_img(font_path, 30)
    for line in body_lines:
        for chunk in wrap(line, 26):
            d.text((44, y), chunk, font=f, fill=(220, 214, 200))
            y += 42
    d.text((44, h - 58), foot, font=_font_img(font_path, 26), fill=(170, 170, 170))
    return img


def wrap(s, n):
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


def bar_image(font_path, lines, w=1400, h=120):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, w - 1, h - 1], 18, fill=(12, 12, 16, 200))
    for i, (t, fill) in enumerate(lines):
        d.text((30, 14 + i * 50), t, font=_font_img(font_path, 36), fill=fill)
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
        self.bar = Entity(parent=self.ui, model="quad", position=(0, 0.42), scale=(1.4, 0.12))
        self.card = Entity(parent=self.ui, model="quad", position=(0, -0.24), scale=(0.84, 0.355), enabled=False)
        self.prompt = Entity(parent=self.ui, model="quad", position=(0, -0.06), scale=(0.7 * 0.8, 0.084 * 0.8), enabled=False)
        self.note = Entity(parent=self.ui, model="quad", position=(0, 0.3), scale=(1.1 * 0.9, 0.084 * 0.9), enabled=False)
        self.note_t = 0.0
        self.cache = {}
        self.driver = Entity(update=self.update, enabled=False)

    # ---------- 蓋房間 ----------
    def build(self):
        from versus import CHARS, ROLE_NAME
        root = Entity(position=BASE)
        self.root = root
        cream, wood = color.rgb32(236, 230, 214), color.rgb32(150, 112, 78)

        def box(pos, scale, col, solid=True, **kw):
            return Entity(parent=root, model="cube", position=pos, scale=scale, color=col,
                          collider="box" if solid else None, **kw)
        W, L = HALF_X, HALF_Z
        carpet = Texture(str(__import__("pathlib").Path(__file__).parent / "photos" / "carpet_6f.png"))
        Entity(parent=root, model="quad", rotation_x=90, position=(0, 0.002, 0), scale=(2 * W, 2 * L),
               texture=carpet, texture_scale=(W / 2, L / 2))
        box((0, -0.05, 0), (2 * W, 0.1, 2 * L), color.rgb32(120, 110, 100), solid=False)
        H = 3.4
        for z in (-L, L):
            box((0, H / 2, z), (2 * W, H, 0.2), cream)
            box((0, 0.5, z - math.copysign(0.11, z)), (2 * W, 1.0, 0.02), wood, solid=False)   # 木頭護牆板
        for x in (-W, W):
            box((x, H / 2, 0), (0.2, H, 2 * L), cream)
            box((x - math.copysign(0.11, x), 0.5, 0), (0.02, 1.0, 2 * L), wood, solid=False)
        box((0, H, 0), (2 * W, 0.1, 2 * L), color.rgb32(244, 242, 236), solid=False)
        for x in (-3.5, 0, 3.5):           # 天花板燈條
            for z in (-3.5, 0, 3.5):
                Entity(parent=root, model="quad", rotation_x=-90, position=(x, H - 0.06, z), scale=(1.8, 0.35),
                       color=color.rgb(1.5, 1.5, 1.45))
        # 兩邊牆上的大字橫幅
        for role in ("catcher", "roommate"):
            sx = SIDE_X[role]
            x = -W + 0.12 if sx < 0 else W - 0.12
            Entity(parent=root, model="quad", position=(x, 2.85, 0), rotation_y=-90 if sx < 0 else 90,
                   scale=(4.2, 0.8), texture=tex(banner_image(self.font, ROLE_NAME[role],
                                                              "走過來按 E 看技能", SIDE_COL[role])))
            # 地上一條顏色帶
            Entity(parent=root, model="quad", rotation_x=90, position=(sx, 0.006, 0), scale=(3.2, 9.4),
                   color=color.rgba32(*SIDE_COL[role], 60))
        # 門：北面牆中間一扇雙開門，上面寫「兩邊都站上地墊就開始」
        box((0, 1.15, L - 0.12), (2.0, 2.3, 0.06), color.rgb32(110, 80, 55), solid=False)
        for x in (-0.5, 0.5):
            box((x, 1.15, L - 0.16), (0.9, 2.15, 0.04), color.rgb32(140, 104, 72), solid=False)
            box((x * 0.2, 1.05, L - 0.2), (0.04, 0.35, 0.04), color.rgb32(210, 210, 210), solid=False)
        Entity(parent=root, model="quad", position=(0, 2.85, L - 0.12), scale=(3.6, 0.7),
               texture=tex(banner_image(self.font, "準備好就站上地墊", "兩邊都站上來就開始", (40, 40, 46),
                                        w=1024, h=200)))
        self.mat = Entity(parent=root, model="quad", rotation_x=90, position=MAT + Vec3(0, 0.01, 0),
                          scale=(MAT_HALF[0] * 2, MAT_HALF[1] * 2), color=color.rgb32(70, 70, 76))
        # 角色台
        self.stands = []
        for role in ("catcher", "roommate"):
            sx = SIDE_X[role]
            face = 90 if sx < 0 else -90
            for key, z in zip(CHARS[role], SLOTS_Z):
                name, skill, desc, cd = CHARS[role][key]
                ped = Entity(parent=root, model=fastops.cylinder(radius=0.62, height=0.22, resolution=24),
                             position=(sx, 0, z), color=color.rgb32(230, 226, 218), collider="box")
                ring = Entity(parent=root, model=fastops.cylinder(radius=0.7, height=0.05, resolution=24),
                              position=(sx, 0, z), color=color.rgb32(*SIDE_COL[role]))
                p = make_person(key)
                add_prop(p, key)
                p.root.parent = root
                p.root.position = (sx, 0.22, z)
                p.root.rotation_y = face
                if LOOK[key]["prop"] == "rack":
                    rack(root, sx - math.copysign(0.05, sx), z + 0.85)
                plate = Entity(parent=root, model="quad", position=(sx, 2.12, z), scale=(0.62, 0.23), billboard=True,
                               texture=tex(plate_image(self.font, name, skill, SIDE_COL[role])))
                self.stands.append(dict(role=role, key=key, pos=Vec3(sx, 0, z), person=p, ring=ring, plate=plate,
                                        ped=ped, t=z))
        light_scene([e for e in root.children])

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
        self.build()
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
        host = duo.net is not None and duo.net.is_host
        g.player.position = BASE + Vec3(-1.2 if host else 1.2, 0, -4.4)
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
        """對方的位置（每秒 10 次）。"""
        if not self.active:
            return
        key = None      # 使用者：看得到對方選誰會被針對克制 → 對方一律穿便服，開局才公布
        if self.other is None or key != self.other_key:
            pos = self.other.root.position if self.other else None
            if self.other:
                destroy(self.other.root)
            self.other = make_person(key) if key in LOOK else Person(shirt=color.rgb32(120, 120, 120),
                                                                    pants=(40, 40, 45), hair=(30, 25, 22))
            self.other.root.parent = self.root
            self.other_key = key
            if pos is not None:
                self.other.root.position = pos
            else:
                self.other.root.position = (m["x"], 0, m["z"])
        self.other_target = (Vec3(m["x"], 0, m["z"]), m["ry"])

    def move_other(self):
        if not (self.other and self.other_target):
            return
        target, ry = self.other_target
        r = self.other.root
        d = target - r.position
        dist = d.length()
        r.position += d * min(1.0, time.dt * 10)
        r.rotation_y += ((ry - r.rotation_y + 180) % 360 - 180) * min(1.0, time.dt * 10)
        if dist > 0.03:
            self.other.walk_anim(9)
        else:
            self.other.stand()

    # ---------- 每幀 ----------
    def nearest(self):
        me = self.game.player.position - BASE
        best, bd = None, NEAR
        for s in self.stands:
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
        if near and not self.viewing:
            mine = near["role"] == duo.pick_role
            self.show_prompt(f"E 查看〈{self.char_name(near)}〉" if mine else f"E 查看對方的角色〈{self.char_name(near)}〉")
        else:
            self.prompt.enabled = False
        on = abs(me.x - MAT.x) < MAT_HALF[0] and abs(me.z - MAT.z) < MAT_HALF[1]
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
        self.move_other()
        self.send_t -= time.dt
        if self.send_t <= 0 and duo.net:
            self.send_t = 0.1
            duo.net.send({"t": "lp", "x": round(me.x, 2), "z": round(me.z, 2),
                          "ry": round(g.player.rotation_y, 1)})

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
        img = card_image(self.font, name, f"{ROLE_NAME[s['role']]}｜{skill}（按 Q，冷卻 {cd} 秒）", [desc], foot,
                         accent=SIDE_COL[s["role"]])
        self.card.texture = tex(img)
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
        them = "已選好（開局才公布）" if duo.their_chosen else "還沒選"
        lines = [(f"選角大廳｜你是{ROLE_NAME[role]}：角色前按 E 看介紹，再按 E 選他，選好站上門口地墊",
                  (235, 228, 210)),
                 (f"你：{mine}{'（準備好了）' if duo.ready_me else ''}　　對方（{ROLE_NAME[other]}）：{them}"
                  f"{'（準備好了）' if duo.ready_them else ''}　　Esc 離開", (240, 160, 80))]
        key = tuple(t for t, _ in lines)
        if key != self.last_bar:
            self.last_bar = key
            self.bar.texture = tex(bar_image(self.font, lines))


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
