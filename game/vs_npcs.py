"""雙人模式：路人：引開、跨樓層、換位、同步（從 versus.py 拆出來，行為不變）。"""
import math
import random
from crowd import path_to, random_outfit
from ursina import Vec3, time
from world import cell_pos
from vs_common import (CLONE_SWAP, FLOORS, angle_lerp)


class NpcMixin:
    """Versus 的一部分：路人：引開、跨樓層、換位、同步。self 就是 Versus。"""

    def lure_npcs(self, dt):
        """開房間那台：路人偶爾走去任務點前面站一下，室友在那邊做任務才不會太明顯。"""
        floors = self.watched()
        for t in self.tasks:
            if t["floor"] not in floors:
                continue
            for n in self.crowds[t["floor"]].npcs:
                n.task_t = getattr(n, "task_t", 0.0) - dt
                if n.mode != "walk" or n.task_t > 0:
                    continue
                for stand, look in t["spots"]:        # 路人走到那排書櫃前也會停下來翻一翻
                    if (n.root.position - stand).length() < 0.7:
                        n.pause = self.rng.uniform(3, 8)
                        n.task_t = 30
                        n.root.look_at_2d(Vec3(look.x, 0, look.z), "y")
                        break
        self.lure_cd -= dt
        if self.lure_cd > 0:
            return
        self.lure_cd = self.rng.uniform(6, 12)
        here = [t for t in self.tasks if t["floor"] in floors]
        if not here:
            return
        t = self.rng.choice(here)
        crowd = self.crowds[t["floor"]]
        walkers = [n for n in crowd.npcs if n.mode == "walk" and n.pause <= 0 and n.exit is None]
        if walkers:
            n = min(walkers, key=lambda n: (n.root.position - t["pos"]).length() + self.rng.uniform(0, 12))
            path = path_to(crowd.world.reach(), n.root.position, t["pos"])
            if path:
                n.goal, n.path = t["pos"], path

    # ---------- 路人換樓層 ----------
    # 使用者（12/6）：路人要會走樓梯、搭電梯，但每層人數要平均 → 一次配一對：A 層一個人走去樓梯（或電梯），
    # 同時 B 層一個人也走去，兩個都進去之後交換樓層。每層人數永遠不變，跟室友穿一樣的人只跟一樣的人換。
    # 電梯門上的樓層燈不跟著路人動（那是給玩家看的線索）。
    def npc_exit_spot(self, f, via):
        w = self.world_of(f)
        if via == "lift":
            door = self.car_door(f)
            if door:
                return door[0]
        pts = [st["pos"] for st in w.stairs.values()] if w.stairs else []
        if not pts:
            return None
        p = self.rng.choice(pts)
        return cell_pos(*min(w.reach(), key=lambda k: (cell_pos(*k) - p).length()))

    def npc_trips(self, dt):
        if not self.started or self.over:
            return
        active = self.watched()
        trip = getattr(self, "trip", None)
        if trip is None:
            self.trip_cd = getattr(self, "trip_cd", self.rng.uniform(8, 20)) - dt
            if self.trip_cd > 0:
                return
            self.trip_cd = self.rng.uniform(12, 30)
            fa, fb = self.rng.sample(FLOORS, 2)
            via = "lift" if self.car_door(fa) and self.car_door(fb) and self.rng.random() < 0.4 else "stairs"
            ok = lambda n, f: (n.mode == "walk" and n.seat is None and n.exit is None and not n.away
                               and (f, self.crowds[f].npcs.index(n)) != self.target)
            pa = [n for n in self.crowds[fa].npcs if ok(n, fa)]
            if not pa:
                return
            a = self.rng.choice(pa)
            pb = [n for n in self.crowds[fb].npcs if ok(n, fb) and n.twin == a.twin]
            if not pb:
                return
            b = self.rng.choice(pb)
            ea, eb = self.npc_exit_spot(fa, via), self.npc_exit_spot(fb, via)
            if ea is None or eb is None:
                return
            for n, f, e in ((a, fa, ea), (b, fb, eb)):
                n.exit, n.at_exit, n.goal = e, False, e
                n.path = n.route(self.crowds[f].world.reach(), e) or [e]
                n.pause = 0
            self.trip = trip = dict(a=(fa, a, ea), b=(fb, b, eb), via=via, t=60.0, wait={})
        trip["t"] -= dt
        done = 0
        for key in ("a", "b"):
            f, n, e = trip[key]
            if n.away:
                done += 1
                continue
            if f not in active:                 # 沒人在看那層：直接當作走到了
                n.at_exit = True
            if n.at_exit:
                if trip["via"] == "lift" and f in active:      # 在電梯門口站著等一下才進去
                    w = trip["wait"].setdefault(key, self.rng.uniform(1.5, 4.5))
                    trip["wait"][key] = w - dt
                    if w > 0:
                        continue
                n.away = True
                n.root.enabled = False
                done += 1
        if done == 2:
            (fa, a, ea), (fb, b, eb) = trip["a"], trip["b"]
            ia, ib = self.crowds[fa].npcs.index(a), self.crowds[fb].npcs.index(b)
            self.swap_npcs(fa, ia, fb, ib, ea, eb)
            self.net.send({"t": "npcswap", "fa": fa, "ia": ia, "fb": fb, "ib": ib,
                           "ea": [round(ea.x, 2), round(ea.z, 2)], "eb": [round(eb.x, 2), round(eb.z, 2)]})
            self.trip = None
        elif trip["t"] <= 0:                    # 卡住走不到：取消，大家照常走
            for key in ("a", "b"):
                f, n, e = trip[key]
                n.exit, n.at_exit, n.goal, n.path = None, False, None, []
                n.away = False
                n.root.enabled = f == self.view
            self.trip = None

    def swap_npcs(self, fa, ia, fb, ib, ea=None, eb=None):
        """A 層第 ia 個和 B 層第 ib 個交換樓層（兩台做一樣的事，路人編號才對得上）。"""
        la, lb = self.crowds[fa].npcs, self.crowds[fb].npcs
        a, b = la[ia], lb[ib]
        la[ia], lb[ib] = b, a
        ea = ea or Vec3(a.root.x, 0, a.root.z)
        eb = eb or Vec3(b.root.x, 0, b.root.z)
        for n, f, at in ((a, fb, eb), (b, fa, ea)):      # 從另一層的樓梯口／電梯門口走出來
            n.root.position = Vec3(at.x, 0, at.z)
            n.exit, n.at_exit, n.away = None, False, False
            n.goal, n.path, n.trips = None, [], n.rng.randint(1, 3)
            n.pause = n.rng.uniform(0.3, 1.5)
            n.root.enabled = f == self.view
            n.stand()

    def watched(self):
        """有人正在看的樓層（開房間那台只算這幾層的路人）。"""
        out = {self.view}
        for pr in self.peers.values():
            if pr.s and not pr.left:
                out.add(pr.s.get("v", "1F"))
        return out

    def swap_with_lookalike(self, p):
        """影分身（使用者 12/16）：跟這層（整層隨便一個）穿一樣衣服的路人互換位置。
        他坐著的話：你坐到他的位子，他站到你原本的地方。找不到人就在煙裡往旁邊閃 1 公尺。"""
        g = self.g
        cur = tuple(self.cur_outfit)
        spots = self.spots.get(self.floor, [])
        cands = []
        for i, n in enumerate(self.crowds[self.floor].npcs):
            if not (getattr(n, "outfit", None) and tuple(n.outfit) == cur and n.root.enabled):
                continue
            if (n.root.position - p).length() < CLONE_SWAP[0]:
                continue
            sitting = n.mode == "read" if self.host else getattr(n, "net_pose", None) == 2
            if self.host and (n.mode not in ("walk", "to_seat", "read") or getattr(n, "away", False)
                              or getattr(n, "exit", None) is not None):
                continue
            seat = None
            if sitting:
                near = [(((sp[0] - n.root.position).length()), k) for k, sp in enumerate(spots)]
                d, k = min(near) if near else (9, None)
                if d > 0.6:
                    continue
                seat = k
            cands.append((i, n, seat))
        if not cands:
            a = random.uniform(0, 360)
            g.player.position = g.safe_spot(p + Vec3(math.sin(math.radians(a)), 0, math.cos(math.radians(a)))) + Vec3(0, 0.1, 0)
            return False
        i, n, seat = random.choice(cands)
        there = Vec3(n.root.x, 0, n.root.z)
        self.move_npc(self.floor, i, p)
        self.net.send({"t": "npcmove", "f": self.floor, "i": i, "x": round(p.x, 2), "z": round(p.z, 2)})
        if seat is not None:
            self.sit(seat)
        else:
            g.player.position = g.safe_spot(there) + Vec3(0, 0.1, 0)
        self.puff(self.floor, there)
        return True

    def move_npc(self, f, i, pos):
        """把某層第 i 個路人搬到 pos（開房間那台算路人，加入的那台跟著它的位置走）。坐著的會站起來，位子讓出來。"""
        if not self.host or not 0 <= i < len(self.crowds[f].npcs):
            return
        n = self.crowds[f].npcs[i]
        if n.mode in ("read", "to_seat"):      # 坐著的位子不放回空位清單：影分身本人馬上坐上去
            if n.mode == "to_seat":
                self.crowds[f].release(n.seat)
            n.seat, n.timer = None, None
            n.mode, n.trips = "walk", n.rng.randint(1, 3)
            n.stand()
        n.root.position = Vec3(pos.x, 0, pos.z)
        n.goal, n.path = None, []
        n.pause = n.rng.uniform(0.3, 1.2)

    def nearest_outfit(self):
        """變裝達人：這層離你最近、穿成套衣服（而且跟你現在不一樣）的路人那一套。"""
        p = self.g.player.position
        cur = tuple(self.cur_outfit)
        best = [n for n in self.crowds[self.floor].npcs
                if getattr(n, "outfit", None) and tuple(n.outfit) != cur and n.root.enabled]
        if not best:
            return random_outfit(random.Random(), avoid=cur)
        return tuple(min(best, key=lambda n: (n.root.position - p).length()).outfit)

    def apply_npcs(self):
        """加入的那台：路人照開房間那台傳來的位置走（中間平滑補上）。"""
        if self.host or self.view not in self.npc_rows:
            return
        k = min(1.0, time.dt * 12)      # 跟對方玩家（update_avatar）一樣的平滑
        for n, (x, z, yaw, pose) in zip(self.crowds[self.view].npcs, self.npc_rows[self.view]):
            target = Vec3(x, 0, z)
            d = target - n.root.position
            n.root.position = target if d.length() > 3 else n.root.position + d * k
            n.root.rotation_y = angle_lerp(n.root.rotation_y, yaw, min(1.0, time.dt * 6))
            last = getattr(n, "net_pose", None)
            on = pose != 3                      # 走進樓梯間／電梯了
            if n.root.enabled != on:            # 只在有變的時候設（每幀重設很貴）
                n.root.enabled = on
            if pose == 3:
                n.net_pose = pose
                continue
            if pose == 2:
                if last != 2:
                    n.sit()
                n.t += time.dt
                n.update_glance()           # 抬頭張望兩台各自算（身體方向照房主的）
                lift = min(1.0, abs(n.look_yaw) / 30)
                n.torso.rotation_x = 15 - 9 * lift
                n.head.rotation = (22 - 24 * lift + math.sin(n.t * 1.3) * 1.5, n.look_yaw * 0.65, 0)
            elif pose == 1:
                n.walk_anim(6 * n.speed / 1.3)
                n.t += time.dt
                n.update_glance(lo=10, hi=45, every=(3, 12))       # 走路時轉頭看旁邊（兩台各自算）
                n.head.rotation_y = n.look_yaw
            else:
                n.idle()
            n.net_pose = pose
