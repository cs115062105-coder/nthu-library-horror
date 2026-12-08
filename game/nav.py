"""NPC 走路用的細格子導航。

使用者（12/8）：NPC 可以穿過任何東西。原因：以前 NPC 只看 2 公尺一格的「走道格子」，
桌子、椅子、沙發、展示櫃這些放在走道格子上的家具它們看不到，就直接穿過去。
這裡把整層樓切成 0.5 公尺的小格子，把所有會擋玩家的碰撞箱（牆、書架、桌椅……）畫上去，
NPC 只走沒被擋住的小格子（A* 找路，再把路拉直，所以還是斜斜地走，不會直角轉彎）。
"""
import heapq
import math

from panda3d.core import Point3
from ursina import Vec3

RES = 0.5          # 小格子邊長（公尺）；一個 2 公尺走道格子剛好 4x4 個小格子
BODY = 0.26        # NPC 身體半徑：離家具這麼近就算擋住
PIX = 0.125        # 俯視圖每個像素幾公尺
LOW, HIGH = 0.15, 1.6   # 碰撞箱要擋到腳到胸口這段高度才算（地板、天花板上的東西不算）

FLIP_X, FLIP_Z = False, False   # 俯視圖的方向（測試時對過碰撞箱）
_REG = {}          # id(走道格子集合) → (集合, Nav)


def register(cells, nav):
    _REG[id(cells)] = (cells, nav)


def unregister(nav):
    for k in [k for k, v in _REG.items() if v[1] is nav]:
        del _REG[k]


def lookup(cells):
    hit = _REG.get(id(cells))
    return hit[1] if hit and hit[0] is cells else None


class Nav:
    def __init__(self, entities, cells, cell_size, rows, cols, owned=None):
        self.cell_size = cell_size
        self.cells = cells
        # 地圖範圍：x 0..cols*CELL，z 0..-rows*CELL（多留一格邊）。小格子中心落在走道格子裡面（不壓在格線上）
        self.x0 = -cell_size - (cell_size - RES) / 2
        self.z0 = -(rows + 1) * cell_size - (cell_size - RES) / 2
        self.w = int((cols + 2) * cell_size / RES) + 1
        self.h = int((rows + 2) * cell_size / RES) + 1
        free = bytearray(self.w * self.h)
        for i in range(self.w * self.h):
            x, z = self.pos_of(i)
            if self.cell_of(x, z) in cells:
                free[i] = 1
        for e in entities:          # 1. 碰撞箱（牆、書架、玻璃……）
            self._stamp(e, free)
        if owned is not None:       # 2. 看得到的家具（椅子、凳子、書車、盆栽……很多沒有碰撞箱）
            try:
                self._stamp_view(owned, free)
            except Exception as err:      # 顯示卡不給開離屏畫面：至少還有碰撞箱
                print("nav: 俯視圖失敗", err)
        self.free = free
        self.masks = {}

    def _stamp_view(self, owned, free):
        """從腳到胸口這一段高度，正上方往下拍一張俯視圖：有東西的像素就是擋路的家具。
        不管那個家具有沒有碰撞箱、有沒有被合併成一大塊 mesh，拍得到就算。"""
        import builtins
        import numpy as np
        from panda3d.core import (BitMask32, ColorAttrib, CullFaceAttrib, FogAttrib, LightAttrib,
                                  OrthographicLens, RenderState, ShaderAttrib, Texture, TextureAttrib,
                                  TransparencyAttrib, Vec3 as PVec3)
        from ursina import scene
        base = builtins.base
        X0, Z0 = self.x0 - RES / 2, self.z0 - RES / 2
        W, H = self.w * int(RES / PIX), self.h * int(RES / PIX)
        tex = Texture()
        buf = base.win.make_texture_buffer("nav_view", W, H, tex, True)
        if buf is None:
            raise RuntimeError("no buffer")
        buf.set_clear_color((0, 0, 0, 1))
        lens = OrthographicLens()
        lens.set_film_size(W * PIX, H * PIX)
        lens.set_near_far(0.0, HIGH - LOW)
        cam = base.make_camera(buf, lens=lens)
        bit = BitMask32.bit(23)
        cam.node().set_camera_mask(bit)
        state = RenderState.make_empty()
        for a in (ShaderAttrib.make_off(), LightAttrib.make_all_off(), TextureAttrib.make_all_off(),
                  ColorAttrib.make_flat((1, 1, 1, 1)), FogAttrib.make_off(), TransparencyAttrib.make(0),
                  CullFaceAttrib.make(CullFaceAttrib.M_cull_none)):
            state = state.add_attrib(a, 10000)
        cam.node().set_initial_state(state)
        cx, cz = X0 + W * PIX / 2, Z0 + H * PIX / 2
        cam.reparent_to(scene)
        cam.set_pos(cx, HIGH, cz)
        cam.look_at(PVec3(cx, 0, cz), PVec3(0, 0, 1))
        mine = set(map(id, owned))
        others = [e for e in scene.children if id(e) not in mine]
        for e in others:
            e.hide(bit)
        try:
            for _ in range(2):
                base.graphicsEngine.render_frame()
            img = np.frombuffer(bytes(tex.get_ram_image_as("R")), dtype=np.uint8).reshape(H, W)
        finally:
            for e in others:
                e.show(bit)
            base.graphicsEngine.remove_window(buf)
            cam.remove_node()
        hit = img[::-1] > 40 if FLIP_Z else img > 40        # 第 0 列 = 最南邊（z 最小）
        if FLIP_X:
            hit = hit[:, ::-1]
        self.view = hit
        # 每個小格子：中心 BODY 以內有任何一個像素拍到東西 → 擋住
        r = int(math.ceil(BODY / PIX))
        k = int(RES / PIX)
        pad = np.pad(hit, r)
        grow = np.zeros_like(hit)
        for dy in range(-r, r + 1):
            for dx in range(-r, r + 1):
                if (dx * dx + dy * dy) * PIX * PIX <= (BODY + PIX / 2) ** 2:
                    grow |= pad[r + dy:r + dy + H, r + dx:r + dx + W]
        node = grow[k // 2::k, k // 2::k][:self.h, :self.w]
        for j, i in zip(*np.nonzero(node)):
            free[int(i) + int(j) * self.w] = 0

    # ---------- 座標 ----------
    def cell_of(self, x, z):
        return (round(x / self.cell_size), round(-z / self.cell_size))

    def pos_of(self, i):
        return self.x0 + (i % self.w) * RES, self.z0 + (i // self.w) * RES

    def index(self, x, z):
        ix, iz = round((x - self.x0) / RES), round((z - self.z0) / RES)
        if 0 <= ix < self.w and 0 <= iz < self.h:
            return ix + iz * self.w
        return -1

    # ---------- 把碰撞箱畫上去 ----------
    def _stamp(self, e, free):
        col = getattr(e, "collider", None)
        if col is None or not hasattr(col, "size"):
            return
        c, s = Vec3(*col.center), Vec3(*col.size)
        pts = [Point3(c.x + dx * s.x / 2, c.y + dy * s.y / 2, c.z + dz * s.z / 2)
               for dx in (-1, 1) for dy in (-1, 1) for dz in (-1, 1)]
        try:
            from ursina import scene
            w = [scene.get_relative_point(e, p) for p in pts]
        except Exception:
            return
        ys = [p.y for p in w]
        if max(ys) < LOW or min(ys) > HIGH:
            return
        o = w[0]                        # (-,-,-)
        u = w[4] - o                    # 沿 x
        v = w[1] - o                    # 沿 z
        lu, lv = math.hypot(u.x, u.z), math.hypot(v.x, v.z)
        if lu < 1e-4 or lv < 1e-4:
            return
        ux, uz, vx, vz = u.x / lu, u.z / lu, v.x / lv, v.z / lv
        xs = [p.x for p in w]
        zs = [p.z for p in w]
        i0 = max(0, int((min(xs) - BODY - self.x0) / RES))
        i1 = min(self.w - 1, int((max(xs) + BODY - self.x0) / RES) + 1)
        j0 = max(0, int((min(zs) - BODY - self.z0) / RES))
        j1 = min(self.h - 1, int((max(zs) + BODY - self.z0) / RES) + 1)
        for j in range(j0, j1 + 1):
            pz = self.z0 + j * RES - o.z
            for i in range(i0, i1 + 1):
                px = self.x0 + i * RES - o.x
                a = px * ux + pz * uz
                b = px * vx + pz * vz
                if -BODY <= a <= lu + BODY and -BODY <= b <= lv + BODY:
                    free[i + j * self.w] = 0

    # ---------- 查詢 ----------
    def mask(self, cells):
        """只准走 cells 這些走道格子裡沒被擋住的小格子（館員不進夜讀區之類）。"""
        hit = self.masks.get(id(cells))
        if hit and hit[0] is cells:
            return hit[1]
        if cells is self.cells:
            m = bytearray(self.free)
        else:
            m = bytearray(self.free)
            for i in range(len(m)):
                if m[i] and self.cell_of(*self.pos_of(i)) not in cells:
                    m[i] = 0
        m = self._largest(m)
        self.masks[id(cells)] = (cells, m)
        return m

    def _largest(self, m):
        """只留最大的一塊連通空地：被家具圍住的小角落不走（不然路人走進去就出不來）。"""
        w, h = self.w, self.h
        label = [0] * len(m)
        best, best_n, k = 0, 0, 0
        for i in range(len(m)):
            if m[i] and not label[i]:
                k += 1
                label[i] = k
                todo, n = [i], 0
                while todo:
                    c = todo.pop()
                    n += 1
                    x = c % w
                    for nxt in (c - 1 if x > 0 else -1, c + 1 if x < w - 1 else -1, c - w, c + w):
                        if 0 <= nxt < len(m) and m[nxt] and not label[nxt]:
                            label[nxt] = k
                            todo.append(nxt)
                if n > best_n:
                    best, best_n = k, n
        return bytearray(1 if v == best else 0 for v in label)

    def nearest(self, pos, m, reach=10):
        """離 pos 最近、可以走的小格子（找不到回傳 -1）。"""
        i = self.index(pos.x, pos.z)
        if i >= 0 and m[i]:
            return i
        ix, iz = round((pos.x - self.x0) / RES), round((pos.z - self.z0) / RES)
        best, bd = -1, 1e9
        for dz in range(-reach, reach + 1):
            for dx in range(-reach, reach + 1):
                x, z = ix + dx, iz + dz
                if 0 <= x < self.w and 0 <= z < self.h and m[x + z * self.w]:
                    d = dx * dx + dz * dz
                    if d < bd:
                        best, bd = x + z * self.w, d
        return best

    def snap(self, pos, cells=None):
        """把 pos 移到最近的空地上（站起來的人不要卡在桌子裡）。"""
        m = self.mask(cells if cells is not None else self.cells)
        i = self.nearest(pos, m)
        if i < 0:
            return Vec3(pos.x, 0, pos.z)
        x, z = self.pos_of(i)
        return Vec3(x, 0, z)

    def clear(self, a, b, m):
        dx, dz = b[0] - a[0], b[1] - a[1]
        n = max(1, int(math.hypot(dx, dz) / (RES * 0.5)))
        for k in range(n + 1):
            i = self.index(a[0] + dx * k / n, a[1] + dz * k / n)
            if i < 0 or not m[i]:
                return False
        return True

    def path(self, start, goal, cells=None, rng=None):
        """start 到 goal 的路（一串 Vec3 轉折點，不含起點）；走不到回傳 []。"""
        m = self.mask(cells if cells is not None else self.cells)
        s, g = self.nearest(start, m), self.nearest(goal, m)
        if s < 0 or g < 0:
            return []
        if s == g:
            x, z = self.pos_of(g)
            return [Vec3(x, 0, z)]
        w, h = self.w, self.h
        gx, gz = g % w, g // w
        INF = 1e18
        cost = [INF] * len(m)
        prev = [-2] * len(m)
        cost[s], prev[s] = 0.0, -1
        heap = [(0.0, s)]
        D = 1.4142
        K = 1.5          # 加權 A*：多找幾步路、少算很多格（之後還會拉直，差一點點看不出來）
        push, pop = heapq.heappush, heapq.heappop
        while heap:
            f, cur = pop(heap)
            if cur == g:
                break
            cx, cz = cur % w, cur // w
            base = cost[cur]
            for dx, dz, step in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1),
                                 (1, 1, D), (1, -1, D), (-1, 1, D), (-1, -1, D)):
                nx, nz = cx + dx, cz + dz
                if nx < 0 or nx >= w or nz < 0 or nz >= h:
                    continue
                nxt = nx + nz * w
                if not m[nxt]:
                    continue
                if dx and dz and not (m[cx + dx + cz * w] and m[cx + (cz + dz) * w]):
                    continue          # 不准切桌角
                nc = base + step
                if nc < cost[nxt]:
                    cost[nxt] = nc
                    prev[nxt] = cur
                    ax, az = abs(nx - gx), abs(nz - gz)
                    push(heap, (nc + K * (max(ax, az) + 0.4142 * min(ax, az)), nxt))
        if prev[g] == -2:
            return []
        chain, cur = [], g
        while cur != -1:
            chain.append(self.pos_of(cur))
            cur = prev[cur]
        chain.reverse()
        chain[0] = (start.x, start.z) if self.clear((start.x, start.z), chain[min(1, len(chain) - 1)], m) else chain[0]
        # 拉直：能直線走到的中間點都跳過
        out, i = [], 0
        cur = chain[0]
        while i < len(chain) - 1:
            j = len(chain) - 1
            while j > i + 1 and not self.clear(cur, chain[j], m):
                j -= 1
            nxt = chain[j]
            if rng is not None and j < len(chain) - 1:     # 轉折點隨機偏一點，每次走的線都不一樣
                for _ in range(3):
                    cand = (nxt[0] + rng.uniform(-0.4, 0.4), nxt[1] + rng.uniform(-0.4, 0.4))
                    if self.clear(cur, cand, m) and self.clear(cand, chain[min(j + 1, len(chain) - 1)], m):
                        nxt = cand
                        break
            out.append(Vec3(nxt[0], 0, nxt[1]))
            cur, i = nxt, j
        return out
