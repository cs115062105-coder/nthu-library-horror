"""第一人稱玩家：取代 Ursina 內建 FirstPersonController 的移動和滑鼠視角。

內建的版本有兩個問題：
1. 撞牆時只要前進方向被擋住就整個不動，斜著貼牆走會卡住。這裡改成 x、z 分開檢查，可以沿著牆滑過去。
2. 滑鼠鎖定靠「每幀把游標拉回中間」。macOS 拉回去的位置常常差一截，滑鼠不動視角也會一直往下轉。
   這裡在 macOS 用 Panda3D 的 relative 滑鼠模式；不支援時就只在游標快到邊緣才拉回中間，平常只看前後兩幀的位置差。
"""
import math
import sys

import builtins

from panda3d.core import CollisionHandlerQueue, CollisionNode, CollisionSegment, CollisionTraverser, WindowProperties
from ursina import Vec3, application, clamp, held_keys, mouse, scene, time, window
from ursina.prefabs.first_person_controller import FirstPersonController

RADIUS = 0.35          # 玩家的「身體半徑」：離牆這麼近就不能再往前
DEG_PER_PIXEL = 0.12   # 滑鼠靈敏度（mouse_sensitivity 是 40 時）
SENS = 1.0             # 設定頁的滑鼠靈敏度倍數（main 會改）
MAX_PIXELS = 150
PERSON_GAP = 0.6       # 玩家和路人中心最近能靠多近       # 一幀超過這麼多像素的移動當成雜訊丟掉


class Ray:
    """自己的射線檢查。Ursina 內建的 raycast 會先把一個隱形物件「轉向」要打的方向，
    可是連續兩次方向剛好相反時（例如先往右、再往左）它轉不過去，射線還是往右打：
    明明左邊是空的卻說撞到東西，人就卡住。這裡改用線段，從起點直接畫到終點，不用轉向。"""

    def __init__(self):
        self.segment = CollisionSegment()
        node = CollisionNode("player_ray")
        node.set_into_collide_mask(0)
        node.add_solid(self.segment)
        self.np = builtins.render.attach_new_node(node)
        self.queue = CollisionHandlerQueue()
        self.trav = CollisionTraverser()
        self.trav.add_collider(self.np, self.queue)

    def cast(self, origin, direction, distance, ignore=()):
        """回傳最近碰到的距離；沒碰到回傳 None。"""
        self.segment.set_point_a(origin)
        self.segment.set_point_b(origin + direction * distance)
        self.trav.traverse(scene)
        if not self.queue.get_num_entries():
            return None
        self.queue.sort_entries()
        for e in self.queue.get_entries():
            ent = e.get_into_node_path().parent.getPythonTag("Entity")
            if ent in ignore:
                continue
            return (Vec3(*e.get_surface_point(builtins.render)) - origin).length()
        return None


class RayFan:
    """很多條射線一次打完。走路每一步要看幾十條線（前方 9 條＋身體四周 8 方向×2 高度），
    以前一條一條打，每條都把整棟場景從頭走一遍，一幀 40 幾趟＝Python 時間的一半以上。
    這裡把線段放在同一個節點裡，場景只走一趟；打到什麼、距離多少跟一條一條打完全一樣
    （tools/test_walk.py 會比對）。"""

    def __init__(self, count):
        node = CollisionNode("player_fan")
        node.set_into_collide_mask(0)
        self.segments = [CollisionSegment() for _ in range(count)]
        for seg in self.segments:
            node.add_solid(seg)
        self.index = {seg.this: k for k, seg in enumerate(self.segments)}
        self.np = builtins.render.attach_new_node(node)
        self.queue = CollisionHandlerQueue()
        self.trav = CollisionTraverser()
        self.trav.add_collider(self.np, self.queue)

    def cast(self, lines, ignore=()):
        """lines：[(起點, 終點)…]，數量要等於 count。回傳每條最近碰到的距離（沒碰到是 None）。"""
        for seg, (a, b) in zip(self.segments, lines):
            seg.set_point_a(a)
            seg.set_point_b(b)
        self.trav.traverse(scene)
        best = [None] * len(self.segments)
        for e in self.queue.get_entries():
            if ignore and e.get_into_node_path().parent.getPythonTag("Entity") in ignore:
                continue
            k = self.index[e.get_from().this]
            d = (Vec3(*e.get_surface_point(builtins.render)) - lines[k][0]).length()
            if best[k] is None or d < best[k]:
                best[k] = d
        return best


RADIAL = [Vec3(math.cos(k * math.pi / 4), 0, math.sin(k * math.pi / 4)) for k in range(8)]
AROUND = [r * RADIUS for r in RADIAL]


class Player(FirstPersonController):
    def __init__(self, **kwargs):
        self.relative = False
        self.last = None
        self.skip = 2
        self.stuck_time = 0.0
        self.unstick = None      # 卡在東西裡面時要回到的位置（由遊戲設定）
        self.look_locked = False  # 答題時 True：滑鼠是游標，不轉視角
        self.people = None       # 回傳附近的人（路人、館員……）位置的函式，撞到會停（由遊戲設定）
        self.ray = Ray()
        self.fan = RayFan(9 + 16)      # 前方 9 條＋走過去之後四周 16 條
        self.ring = RayFan(16)         # 某個位置四周 16 條
        super().__init__(**kwargs)

    # ---------- 滑鼠 ----------
    def on_enable(self):
        super().on_enable()
        mouse.enabled = False    # 不讓 Ursina 自己把游標拉回中間，改由這裡處理
        self.grab_mouse()

    def on_disable(self):
        super().on_disable()
        mouse.enabled = True
        self.relative = False

    def grab_mouse(self):
        win = application.base.win if application.base else None
        if not win:
            return
        # Ursina 自己的 window 也是一份 WindowProperties，它之後每次更新視窗都會整份重新送出去。
        # 所以滑鼠模式要寫在它身上，不然會被蓋回 M_confined。
        window.set_cursor_hidden(True)
        window.set_mouse_mode(WindowProperties.M_relative if sys.platform == "darwin" else WindowProperties.M_confined)
        win.requestProperties(window)
        self.relative = sys.platform == "darwin"
        self.last = None
        self.skip = 2

    def mouse_delta(self):
        """這一幀滑鼠移動了多少：一律用「這次讀到的位置減上次讀到的位置」。
        以前每幀都把游標拉回中間、再看它離中間多遠；可是 Mac 拉回去的位置常常差了一截（例如標題列的高度），
        滑鼠沒動也每幀算成往下移，視角就一直往下轉。現在只有游標快碰到視窗邊緣才拉回中間，
        而且拉回後下一幀重新取參考點，不假設它真的停在正中間。"""
        win = application.base.win
        if not win or not win.getProperties().getForeground():
            self.last = None
            return 0, 0
        if self.relative and win.getProperties().getMouseMode() != WindowProperties.M_relative:
            self.relative = False     # 系統不支援 relative 模式，改用「碰到邊緣才拉回中間」
        p = win.getPointer(0)
        x, y = p.getX(), p.getY()
        if self.last is None:
            dx = dy = 0
        else:
            dx, dy = x - self.last[0], y - self.last[1]
        self.last = (x, y)
        if not self.relative:
            w, h = win.getXSize(), win.getYSize()
            if abs(x - w / 2) > w / 4 or abs(y - h / 2) > h / 4:
                moved = win.movePointer(0, w // 2, h // 2)
                if moved and sys.platform == "win32":
                    # Windows 拉回去的位置是準的：直接把中間當參考點。以前這裡也設成 None，
                    # 拉回後的那一幀轉頭量會變 0，一直轉頭時就規律地頓一下（使用者：Windows 沒 Mac 順）
                    self.last = (w // 2, h // 2)
                else:
                    self.last = None  # Mac：拉回去之後實際停在哪裡不一定，下一幀讀了才算數
        if self.skip > 0:          # 剛鎖定滑鼠的前幾幀位置還不準
            self.skip -= 1
            return 0, 0
        # 高解析度螢幕（Windows 開了 DPI 之後像素變多）快速轉頭一幀可能超過 150 像素 → 門檻跟著視窗大小放大，不然會被當雜訊丟掉、頓一下
        limit = max(MAX_PIXELS, win.getYSize() * 0.3)
        if abs(dx) > limit or abs(dy) > limit:
            return 0, 0
        return dx, dy

    # ---------- 每幀 ----------
    def update(self):
        if self.look_locked:     # 答題中：滑鼠拿去點選項，不轉視角
            self.last = None
            dx = dy = 0
        else:
            dx, dy = self.mouse_delta()
        k = DEG_PER_PIXEL * SENS * self.mouse_sensitivity[0] / 40
        self.rotation_y += dx * k
        self.camera_pivot.rotation_x = clamp(self.camera_pivot.rotation_x + dy * k, -85, 85)

        self.direction = Vec3(self.forward * (held_keys["w"] - held_keys["s"])
                              + self.right * (held_keys["d"] - held_keys["a"])).normalized()
        before = Vec3(self.position)
        self.slide(self.direction * self.speed * time.dt)
        self.y = 0               # 每層樓地板都是平的
        self.check_stuck(before)

    def blocked(self, along, dist):
        """往 along 方向走 dist 會不會撞到東西。
        1. 在腳、腰、頭三個高度，從身體中間和左右兩側往前打射線。
        2. 斜的牆（落地窗、玻璃房、弧形矮櫃）會從身體斜前方擠進來，前方的射線看不到，
           所以再看走過去之後身體四周八個方向有沒有東西貼得比現在更近；只准越走越鬆，不准越走越擠。"""
        here = self.position
        side = Vec3(along.z, 0, -along.x) * (RADIUS * 0.8)
        reach = along * (dist + RADIUS)
        lines = []
        for h in (0.3, 1.0, 1.7):
            for off in (side, -side, Vec3(0, 0, 0)):
                a = here + Vec3(0, h, 0) + off
                lines.append((a, a + reach))
        hits = self.fan.cast(lines + self.around(here + along * dist), self.ignore_list)
        if any(d is not None for d in hits[:9]):
            return True
        after = min([RADIUS] + [d for d in hits[9:] if d is not None])
        return after < RADIUS * 0.95 and after < self.clearance(here) - 1e-3

    @staticmethod
    def around(pos):
        """pos 四周：膝蓋、腰兩個高度，各往八個方向伸 RADIUS 長的線段。"""
        out = []
        for h in (0.3, 1.0):
            a = pos + Vec3(0, h, 0)
            out += [(a, a + r) for r in AROUND]
        return out

    def clearance(self, pos):
        """從 pos 往八個方向看，最近的東西有多遠（最多看到 RADIUS）。"""
        return min([RADIUS] + [d for d in self.ring.cast(self.around(pos), self.ignore_list) if d is not None])

    def slide(self, move):
        self._bumped = False
        for axis in (Vec3(1, 0, 0), Vec3(0, 0, 1)):
            amount = move.x if axis.x else move.z
            if abs(amount) < 1e-6:
                continue
            along = axis if amount > 0 else -axis
            if not self.blocked(along, abs(amount)) and not self.bumps(along * abs(amount)):
                self.position += along * abs(amount)
        # 使用者（12/13）：路人站在出入口（閘門、門口）時玩家被人擋住、路人又在等玩家讓路 → 兩邊都卡死。
        # 被人擋住超過 0.4 秒就直接擠過去（路人本來就能穿過人，玩家擠過去只是不再被擋）
        self.bump_time = getattr(self, "bump_time", 0.0) + time.dt if self._bumped else 0.0

    def bumps(self, move):
        """使用者（12/8）：路人、館員會被穿過去 → 走路撞到人也會停住（只擋越走越近，往外走不擋，不會被人卡死）。"""
        if not self.people:
            return False
        p = Vec3(self.x, 0, self.z)
        n = p + move
        for q in self.people():
            d0 = math.hypot(q.x - p.x, q.z - p.z)
            d1 = math.hypot(q.x - n.x, q.z - n.z)
            if d1 < PERSON_GAP and d1 < d0:
                self._bumped = True
                return getattr(self, "bump_time", 0.0) <= 0.4
        return False

    def check_stuck(self, before):
        """按著方向鍵卻一直動不了，而且四個方向都被擋住超過 1.5 秒，就是卡進桌子或牆裡了，把人送回最近的走道。"""
        trying = self.direction.length() > 0 and self.speed > 0
        if trying and (self.position - before).length() < 1e-4 and all(
                self.blocked(d, 0.05) for d in (Vec3(1, 0, 0), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 0, -1))):
            self.stuck_time += time.dt
            if self.stuck_time > 1.5 and self.unstick:
                self.position = self.unstick(self.position)
                self.stuck_time = 0.0
        else:
            self.stuck_time = 0.0

    def input(self, key):
        pass                     # 不能跳
