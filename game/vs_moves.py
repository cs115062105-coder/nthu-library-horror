"""雙人模式：換樓層、開局位置、坐下站起（從 versus.py 拆出來，行為不變）。"""
from lang import L
import time as _clock
import random
from ursina import Vec3, color
from world import CELL, cell_pos
from vs_common import (BLOCKED, UPPER)


class MoveMixin:
    """Versus 的一部分：換樓層、開局位置、坐下站起。self 就是 Versus。"""

    # ---------- 換樓層 ----------
    def set_view(self, f):
        """畫面上顯示哪一層：那層的地圖、路人、道具打開，其他層的關掉。"""
        if self.g.world is not self.world_of(f):
            self.g.load_floor(f, came="up")
        self.view = f
        for k, crowd in self.crowds.items():
            for n in crowd.npcs:
                n.root.enabled = k == f and not n.away
        for k, root in self.roots.items():
            root.enabled = k == f
        for e in self.puddles.values():
            e.enabled = e.floor == f
        for b in self.books:
            b.enabled = b.floor == f

    def go_to(self, f, came):
        """真的走到另一層（從樓梯口出來）。"""
        g = self.g
        g.load_floor(f, came=came)
        self.floor = f
        self.set_view(f)
        g.place_player()

    def take_stairs(self, direction):
        g = self.g
        stair = g.world.stairs[direction]
        if self.locks.get(self.floor, 0) > 0:
            g.show_hint(L(f"樓梯門被糾察隊長鎖住了！警鈴響了……（還有 {int(self.locks[self.floor]) + 1} 秒）", f"The Hall Monitor locked the stair door! The alarm rings... ({int(self.locks[self.floor]) + 1} s)"), 2, level="danger")
            self.lock_alarm()
            return
        blocked = BLOCKED.get((self.floor, direction))
        if blocked or not stair.get("target"):
            g.show_hint(blocked or L("這裡沒有路了。", "No way through here."), 2, level="minor")
            return
        g.play("step")
        g.flash.color = color.rgba32(0, 0, 0, 255)
        self.go_to(stair["target"], direction)
        g.flash_fade()
        g.show_hint(f"{self.floor}", 1.5, level="minor")

    def start_floor(self):
        """每個室友分到不同樓層：兩台用同一個種子洗牌，照編號順序拿（不用另外同步）。"""
        floors = [f for f in UPPER if self.spots[f]] or list(UPPER)
        random.Random(self.seed + 41).shuffle(floors)
        mates = sorted(pid for pid, rl in self.roster.items() if rl == "roommate")
        return floors[mates.index(self.me) % len(floors)] if self.me in mates else floors[0]

    def walk_map(self, f, pos):
        """這層每個走得到的格子，從 pos 走過去要幾公尺（照格子走，不穿牆）。"""
        from collections import deque
        reach = self.world_of(f).reach()
        start = min(reach, key=lambda k: (cell_pos(*k) - pos).length())
        dist = {start: 0.0}
        q = deque([start])
        while q:
            c = q.popleft()
            for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                n = (c[0] + dc, c[1] + dr)
                if n in reach and n not in dist:
                    dist[n] = dist[c] + CELL
                    q.append(n)
        return dist

    def start_spot(self, f, free):
        """開局在哪：("seat", 位子編號) 或 ("stand", 位置)。越高樓層離考古題越近（照走路距離）。"""
        task = next((t for t in self.tasks if t["floor"] == f), None)
        if task is None:
            return ("seat", random.choice(free)) if free else None
        dist = self.walk_map(f, task["pos"])
        want = self.START_WALK.get(f, 36.0) + random.uniform(-4, 4)

        def walk(p):
            c = (round(p.x / CELL), round(-p.z / CELL))
            near = [dist[k] for k in ((c[0] + a, c[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)) if k in dist]
            return min(near) if near else 999.0

        seats = [i for i in free if abs(walk(self.spots[f][i][0]) - want) <= self.START_SEAT_SLACK]
        if seats:
            return "seat", min(seats, key=lambda i: abs(walk(self.spots[f][i][0]) - want))
        cells = sorted(dist, key=lambda k: abs(dist[k] - want))[:6]
        return "stand", self.g.safe_spot(cell_pos(*random.choice(cells)))

    def free_seats(self):
        """空位子（每 0.25 秒算一次就好：按 E 的提示每幀都會問，以前每幀把每張椅子對每個路人比一遍）。"""
        c = getattr(self, "_seat_cache", None)
        now = _clock.monotonic()
        if c and c[0] == self.floor and now - c[1] < 0.25:
            return c[2]
        out = self._free_seats()
        self._seat_cache = (self.floor, now, out)
        return out

    def _free_seats(self):
        npcs = [n.root.position for n in self.crowds[self.floor].npcs]
        npcs += [n.seat[0] for n in self.crowds[self.floor].npcs if n.mode == "to_seat" and n.seat]   # 路人要去坐的位子
        taken = {p.seat[1] for p in self.peers.values() if p.seat and p.seat[0] == self.floor}
        out = []
        for i, s in enumerate(self.spots[self.floor]):
            if i in taken:
                continue
            if all((s[0] - p).length() > 0.6 for p in npcs):
                out.append(i)
        return out

    def take_seat(self, seat, taken):
        """開房間那台的路人要知道哪個位子被真人坐走了，才不會坐到他身上。seat = (樓層, 索引)。"""
        if not self.host or seat is None:
            return
        f, i = seat
        if f not in self.crowds or not 0 <= i < len(self.spots[f]):
            return
        crowd, spot = self.crowds[f], self.spots[f][i]
        if taken:
            crowd.free = [s for s in crowd.free if (s[0] - spot[0]).length() > 0.5]
            for n in crowd.npcs:          # 已經在走過去的路人換別的地方走，不然會坐到真人身上
                if n.mode == "to_seat" and n.seat and (n.seat[0] - spot[0]).length() < 0.5:
                    n.seat, n.mode, n.goal, n.path = None, "walk", None, []
        elif all((s[0] - spot[0]).length() > 0.5 for s in crowd.free):
            crowd.free.append(spot)

    def sit(self, i):
        p = self.g.player
        spot = self.spots[self.floor][i]
        self.seat = i
        self._seat_cache = None
        p.rotation_y = spot[2]
        p.position = Vec3(spot[0].x, 0.1, spot[0].z) - p.forward * 0.15
        p.camera_pivot.rotation_x = 20
        self.take_seat((self.floor, i), True)

    def stand_up(self):
        if self.seat is None:
            return
        spot = self.spots[self.floor][self.seat]
        self.take_seat((self.floor, self.seat), False)
        self.seat = None
        self._seat_cache = None
        self.g.player.position = self.g.safe_spot(cell_pos(*spot[1])) + Vec3(0, 0.1, 0)
