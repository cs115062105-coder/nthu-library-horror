"""大廳背景的鏡頭和路人（從 main.py 拆出來，行為不變）。"""
from lang import L
import fastops
import math
import random
from ursina import Entity, Texture, Vec3, camera, time
from world import cell_pos
from game_data import (MENU_SPOT, MENU_YAW, menu_bubble)


class MenuSceneMixin:
    """Game 的一部分：大廳背景的鏡頭和路人。self 就是 Game。"""

    def aim_menu_camera(self, forward, sway):
        yaw = math.radians(MENU_YAW)
        camera.position = cell_pos(*MENU_SPOT) + Vec3(math.sin(yaw), 0, math.cos(yaw)) * forward * 0.4 + Vec3(0, 1.6, 0)
        camera.rotation = (6, MENU_YAW + sway, 0)
        self.animate_menu_people()

    # ---------- 大廳背景的人：窗邊坐著讀書的學生 + 走來走去的路人 ----------
    def spawn_menu_people(self):
        from crowd import NPC
        self.clear_menu_people()
        rng = random.Random()
        eye = cell_pos(*MENU_SPOT)
        yaw = math.radians(MENU_YAW)
        ahead = Vec3(math.sin(yaw), 0, math.cos(yaw))
        seats = []
        for pos, rot in getattr(self.world, "seats", []):
            d = pos - eye
            dist = Vec3(d.x, 0, d.z).length()
            if 2.5 < dist < 9 and Vec3(d.x, 0, d.z).normalized().dot(ahead) > 0.8:
                seats.append((dist, pos, rot))
        seats.sort(key=lambda s: s[0])
        picked = []
        for dist, pos, rot in seats:
            if all((pos - q).length() > 1.2 for q in picked):
                picked.append(pos)
                n = NPC("學生", rng, self.font_path)
                n.sit_at((pos, None, rot))
                self.menu_people.append(n)
            if len(picked) == 3:
                break
        if self.menu_people:      # 最靠近鏡頭的那個嘴硬
            talker = self.menu_people[0]
            img = menu_bubble(L("我真的沒讀啦！", "I swear I didn't study!"), self.font_path)
            size = L(0.42, 0.3)      # 英文比較長，照原本大小會被畫面右邊切掉
            self.menu_bubble = Entity(parent=talker.root, model="quad", y=1.75, billboard=True,
                                      scale=(size * img.width / img.height, size),
                                      texture=Texture(img, filtering="bilinear"))
        for i in range(2):        # 窗邊走道來回走的人
            n = NPC(rng.choice(["學生", "學生", "市民"]), rng, self.font_path)
            a = eye + ahead * (5.5 + i * 2.2) + Vec3(0, 0, 5)
            b = a + Vec3(0, 0, -11)
            if i:
                a, b = b, a
            n.root.position = a + (b - a) * rng.uniform(0, 0.8)
            n.menu_path = (a, b)
            n.menu_go = b
            self.menu_people.append(n)

    def animate_menu_people(self):
        if self.menu_bubble:       # 泡泡只在主選單出現（標題字、其他面板後面看到會很亂）
            self.menu_bubble.enabled = self.lobby.screen == "main"
        for n in self.menu_people:
            path = getattr(n, "menu_path", None)
            if not path:
                continue
            to = n.menu_go - n.root.position
            to.y = 0
            if to.length() < 0.2:
                n.menu_go = path[0] if n.menu_go == path[1] else path[1]
                continue
            n.root.position += to.normalized() * min(1.1 * time.dt, to.length())
            n.root.rotation_y = math.degrees(math.atan2(to.x, to.z))
            n.walk_anim(7)

    def clear_menu_people(self):
        doomed = []
        for n in self.menu_people:
            doomed += fastops._descendants(n.root) + [n.root]
        fastops.bulk_destroy(doomed)
        self.menu_people = []
        self.menu_bubble = None
