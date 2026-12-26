"""右上角的小地圖：整層樓的格子圖，北邊朝上。

· 走得到的地方是淺色，書架、牆、桌子是深色
· 綠色方塊是樓梯
· 橘色箭頭是你，箭頭指著你面向的方向
· 館員走到附近（聽得到腳步聲的距離）才會出現紅點，遠的看不到
· 卡關太久或錯太多次時，下一步要去的地方會出現黃色驚嘆號（在別層就標樓梯）
按 M 可以開關。
"""
from PIL import Image, ImageDraw
from lang import EN
import time

from ursina import Entity, Mesh, Text, Texture, camera, color, destroy, window

from world import CELL

SIZE = 0.3          # 小地圖最長的那一邊，佔畫面高度的幾成
NEAR = 14           # 館員離你幾公尺內才會出現在地圖上


def to_grid(pos):
    """3D 座標換成格子座標（可以是小數）。"""
    return pos.x / CELL, -pos.z / CELL


def bang_texture():
    """黃色圓底、深色驚嘆號的小圖示，小地圖和場景裡的提示共用。"""
    k = 128
    img = Image.new("RGBA", (k, k), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, k - 4, k - 4), fill=(255, 205, 30, 255), outline=(120, 80, 0, 255), width=6)
    d.rounded_rectangle((k / 2 - 10, 22, k / 2 + 10, 82), radius=8, fill=(50, 36, 10, 255))
    d.ellipse((k / 2 - 11, 90, k / 2 + 11, 112), fill=(50, 36, 10, 255))
    return Texture(img)


def close_texture():
    """深灰圓底、白色叉叉（字型沒有 ✕，用畫的）。"""
    k = 128
    img = Image.new("RGBA", (k, k), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, k - 4, k - 4), fill=(70, 70, 78, 255), outline=(200, 200, 205, 255), width=5)
    d.line((40, 40, 88, 88), fill=(245, 245, 245, 255), width=12)
    d.line((88, 40, 40, 88), fill=(245, 245, 245, 255), width=12)
    return Texture(img)


def arrow_texture():
    """往上指的黃色箭頭（畫面上方的方向指引）。"""
    k = 128
    img = Image.new("RGBA", (k, k), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.polygon([(64, 6), (118, 70), (84, 70), (84, 122), (44, 122), (44, 70), (10, 70)],
              fill=(255, 205, 30, 255), outline=(90, 60, 0, 255))
    return Texture(img)


def triangle():
    return Mesh(vertices=[(0, 0.5, 0), (-0.38, -0.45, 0), (0.38, -0.45, 0)], triangles=[(0, 1, 2)], mode="triangle")


class Minimap:
    def __init__(self):
        self.root = Entity(parent=camera.ui, z=-0.1)
        self.frame = Entity(parent=self.root, model="quad", color=color.rgba32(20, 20, 24, 110))
        self.map = Entity(parent=self.root, model="quad", z=-0.01)
        self.title = Text(parent=self.root, origin=(0.5, 0.5), scale=0.9, color=color.rgb32(30, 30, 36))
        self.you = Entity(parent=self.root, model=triangle(), color=color.rgb32(235, 110, 30), z=-0.03,
                          scale=0.022, double_sided=True)
        self.guard = Entity(parent=self.root, model="circle", color=color.rgb32(220, 40, 40), z=-0.02, scale=0.016)
        self.bang = Entity(parent=self.root, model="quad", texture=bang_texture(), z=-0.04, scale=0.03, enabled=False)
        self.bang_pos = None
        self.more_pos = []          # 同一層同時有好幾個驚嘆號（多人：學長探查到兩個室友在同一層）
        self.more = []
        self.on = True
        self.big = False            # 回饋：小地圖可以點開看 → M：小 → 大 → 關
        self.cols = self.rows = 1
        self.labels = []

    def load(self, world):
        """換樓層時重畫一張地圖。一格畫成 4×4 個像素。"""
        level = world.level
        self.rows, self.cols = len(level), len(level[0])
        k = 4
        img = Image.new("RGBA", (self.cols * k, self.rows * k), (0, 0, 0, 0))
        stairs = {(round(s["pos"].x / CELL), round(-s["pos"].z / CELL)) for s in world.stairs.values()}
        for r in range(self.rows):
            for c in range(self.cols):
                ch = level[r][c]
                if (c, r) in stairs:
                    col = (60, 170, 90, 255)
                elif (c, r) in world.walkable:
                    col = (236, 234, 228, 235)
                elif ch == "x":          # 建築物外面
                    continue
                else:
                    col = (66, 66, 74, 240)
                img.paste(col, (c * k, r * k, c * k + k, r * k + k))      # 以前一點一點畫，換一次樓層要多停幾十毫秒
        self.map.texture = Texture(img, filtering=None)
        w, h = self.cols / max(self.cols, self.rows) * SIZE, self.rows / max(self.cols, self.rows) * SIZE
        self.w, self.h = w, h
        self.map.scale = (w, h)
        self.frame.scale = (w + 0.012, h + 0.04)
        self.frame.y = 0.014
        self.title.text = world.floor
        self.title.position = (w / 2, h / 2 + 0.032)
        # 回饋：小地圖標區域名稱（校史展示區找不到）→ 用每層吊牌的名字，標在吊牌那格
        for t in self.labels:          # 換樓層：舊的名字拆掉（以前只是關掉，換一次樓層就多十幾個字留在記憶體裡）
            if getattr(t, "background_entity", None) is not None:      # 底色是另一個 Entity，Ursina 不會一起拆
                destroy(t.background_entity)
            destroy(t)
        self.labels = []
        seen, boxes = set(), []
        for (c, r), (zh, en) in world.spec.get("hanging", {}).items():
            if "樓梯" in zh or zh in seen:
                continue
            seen.add(zh)
            name = en if EN and en else zh          # 英文版：用吊牌上的英文名
            w_name = sum(1 if ord(ch) > 0x2E80 else 0.75 for ch in name) if EN else len(name)
            x, y = ((c + 0.5) / self.cols - 0.5) * w, (0.5 - (r + 0.5) / self.rows) * h
            half = w_name * 0.0062 + 0.004
            gap = 0.018 if EN else 0.013
            for _ in range(5 if EN else 4):          # 跟已經放的名字疊在一起：往下挪一點
                if not any(abs(x - px) < half + ph and abs(y - py) < gap for px, py, ph in boxes):
                    break
                y -= gap
            boxes.append((x, y, half))
            t = Text(parent=self.root, text=name, position=(x, y), origin=(0, 0), z=-0.025, scale=0.5,
                     color=color.rgb32(30, 50, 120))
            t.create_background(padding=0.004, radius=0.003, color=color.rgba32(255, 255, 255, 170))
            self.labels.append(t)

    def spot(self, pos):
        """3D 座標換成小地圖上的位置。"""
        c, r = to_grid(pos)
        return ((c + 0.5) / self.cols - 0.5) * self.w, (0.5 - (r + 0.5) / self.rows) * self.h

    def update(self, player, librarian):
        if self.big:            # 放大：畫面正中間，高度 0.85
            k = 0.85 / max(self.h, 0.01)
            k = min(k, (window.aspect_ratio - 0.1) / max(self.w, 0.01))
            self.root.scale = k
            self.root.x, self.root.y, self.root.z = 0, -0.01, -0.9     # 蓋在其他介面上面
        else:
            self.root.scale = 1
            self.root.z = -0.1
            self.root.x = window.aspect_ratio / 2 - self.w / 2 - 0.025
            self.root.y = 0.5 - self.h / 2 - 0.045
        self.you.position = (*self.spot(player.position), -0.03)
        self.you.rotation_z = player.rotation_y
        self.bang.enabled = self.bang_pos is not None
        if self.bang_pos is not None:
            self.bang.position = (*self.spot(self.bang_pos), -0.04)
            self.bang.scale = 0.03 + 0.006 * abs(((time.time() * 2) % 2) - 1)     # 一縮一放比較顯眼
        while len(self.more) < len(self.more_pos):
            self.more.append(Entity(parent=self.root, model="quad", texture=self.bang.texture, z=-0.04, scale=0.03))
        for i, e in enumerate(self.more):
            e.enabled = i < len(self.more_pos)
            if e.enabled:
                e.position = (*self.spot(self.more_pos[i]), -0.04)
                e.scale = self.bang.scale
        g = librarian.root.position
        near = (g - player.position).length() < NEAR
        self.guard.enabled = near
        if near:
            self.guard.position = (*self.spot(g), -0.02)

    def mark(self, pos):
        """在小地圖上標一個黃色驚嘆號；pos 是 None 就拿掉。"""
        self.bang_pos = pos

    def mark_more(self, spots):
        """bang 以外再多標幾個驚嘆號（空清單就全拿掉）。"""
        self.more_pos = list(spots)

    def show(self, on):
        self.root.enabled = on and self.on

    def toggle(self):
        """M：小地圖 → 放大 → 關掉 → 小地圖。"""
        if self.on and not self.big:
            self.big = True
        elif self.big:
            self.big, self.on = False, False
        else:
            self.on = True
        self.root.enabled = self.on
