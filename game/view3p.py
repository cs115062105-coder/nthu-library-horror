"""第三人稱視角（按 V 切換）。

使用者（12/8）：被鬼追的時候不知道鬼從哪個方向來 → 加第三人稱；單人、雙人兩邊都可以用。
· 鏡頭在肩膀右後方；中間碰到牆、書架就往前縮，不能隔牆偷看
· 看得到自己的身體：雙人模式長得跟對方螢幕上的你一模一樣（同一個亂數種子）
· 選擇存在設定檔，下一局也一樣
"""
from lang import L
import math
import random

from ursina import Vec3, camera, time

BACK = 2.6        # 鏡頭離頭多遠
SIDE = 0.45       # 往右偏一點，人不會擋在畫面正中間
UP = 0.3
MARGIN = 0.25     # 碰到牆時離牆多遠


class ThirdPerson:
    def __init__(self, game):
        self.g = game
        self.mode = 0          # 0 第一人稱、2 前面往回看自己（使用者：背後看的那種不要，只留這兩種）
        self.body = None
        self.dist = BACK
        self.owner = None      # 身體是為哪一局做的（換局就重做）

    @property
    def on(self):
        return self.mode > 0

    def toggle(self):
        """V／F5：第一人稱 ↔ 從前面看自己（不用轉頭就看得到後面）。"""
        self.mode = 0 if self.mode else 2
        self.dist = 0.4
        self.g.show_hint(L("看後面：從前面看自己（V 切回）", "Looking behind: see yourself from the front (V to switch back)") if self.mode else L("第一人稱（V 看後面）", "First person (V to look behind)"), 1.8)
        return self.mode

    # ---------- 自己的身體 ----------
    def make_body(self):
        from crowd import NPC
        g = self.g
        v = g.versus
        if v is None:
            body = NPC("學生", random.Random(2026), g.font_path)
        else:
            rng = random.Random(v.seed + 7)        # 跟對方螢幕上的我同一個種子 → 同一個樣子
            if v.role == "librarian":
                from npc import Librarian
                lib = Librarian(g)
                lib.shh.enabled = False
                body = lib
            elif v.role == "roommate":
                body = NPC("學生", rng, g.font_path, outfit=v.outfit)
            else:
                body = NPC("學生", rng, g.font_path)
        body.root.enabled = False
        return body

    def drop_body(self):
        if self.body is not None:
            from fastops import _descendants, bulk_destroy
            try:
                bulk_destroy(_descendants(self.body.root) + [self.body.root])
            except Exception:
                pass
        self.body, self.owner = None, None

    # ---------- 每幀 ----------
    def update(self):
        g = self.g
        p = g.player
        mine = camera.parent is p.camera_pivot
        active = self.on and g.state == "play" and p.enabled and mine and not g.hidden
        if not active:
            if self.body is not None:
                self.body.root.enabled = False
            if mine and (camera.position != Vec3(0, 0, 0) or camera.rotation != Vec3(0, 0, 0)) \
                    and not getattr(g, "shaking", False):
                camera.position = Vec3(0, 0, 0)
                camera.rotation = Vec3(0, 0, 0)
            return
        if self.owner is not g.versus or self.body is None:
            self.drop_body()
            self.body = self.make_body()
            self.owner = g.versus
        b = self.body
        b.root.enabled = True
        b.root.position = Vec3(p.x, getattr(g, "jump_y", 0.0), p.z)
        b.root.rotation_y = p.rotation_y
        seated = (g.versus is not None and g.versus.seat is not None) or getattr(g, "reading", 0) > 0
        if seated:
            b.sit()
        elif g.moving:
            b.walk_anim(10 if g.running else 6)
        else:
            b.idle()
        # 鏡頭：從頭往右後方拉，中間碰到東西就停在東西前面
        pivot = p.camera_pivot
        want = Vec3(SIDE, UP, -BACK) if self.mode == 1 else Vec3(0, UP + 0.15, BACK)
        start = pivot.world_position
        end = pivot.world_position + pivot.right * want.x + pivot.up * want.y + pivot.forward * want.z
        d = end - start
        length = d.length()
        hit = p.ray.cast(start, d / length, length + MARGIN, ignore=(p,))
        allowed = length if hit is None else max(0.0, hit - MARGIN)
        k = allowed / length
        # 往前縮要馬上（不然會穿牆一下），往後退慢慢來
        self.dist = k if k < self.dist else self.dist + (k - self.dist) * min(1, time.dt * 4)
        camera.position = want * self.dist
        camera.rotation = (12 if self.mode == 2 else 0, 180 if self.mode == 2 else 0, 0)   # 前面那台轉過來看著自己、稍微往下
        b.root.visible = self.dist > 0.25      # 鏡頭擠到頭裡面就不畫自己
