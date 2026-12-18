"""人物模型：全部用程式捏（不用外面的模型）。

每個關節底下掛一塊合併好的 mesh（頭、頭髮、上衣、上臂、前臂、手、大腿、小腿、腳），館內幾十個人也不會卡。
上衣、褲子、頭髮做成白色、只畫明暗（皺摺、羅紋、內側比較暗），實際顏色用 Entity.color 染，大家共用同一個形狀。

Shape 用法：
    s = Shape()
    s.loft([(y, 半徑x, 半徑z), ...], 顏色)          # 沿 y 軸一圈一圈，半徑 0 就是封口
    s.ellipsoid(中心, 半徑, 顏色)
    s.box(中心, 大小, 顏色, rot=(x, y, z))
    s.path([點, 點, ...], 半徑, 顏色)                # 沿一條折線的管子（手指、髮束、眉毛、眼線、肩帶）
    mesh = s.mesh()
paint=函式(x, y, z) → 顏色：每個頂點自己的顏色。同樣參數的模型會快取起來，第二個人以後不用重算。

座標（都相對於 npc.Person 的關節）：hip 離地 0.85，torso 從 hip 往上；頭的關節在 torso 的 0.79、縮成 HEAD_SCALE 倍；
手臂關節在 BUILDS[體型]["arm"]、手肘往下 0.33、手腕再往下 0.255；腿的關節在 (±leg, 0)、膝蓋往下 0.42、
腳踝再往下 0.355、鞋底在腳踝下 0.075。臉朝 +z。
"""
import math
import random

from ursina import Mesh, Vec3

_cache = {}
FRONT = -1          # Ursina（左手座標）裡正面三角形的繞行方向
HEAD_SCALE = 0.78   # 頭（含頭髮）大約身高的 1/7


def _rot(rx, ry, rz):
    """Ursina 的旋轉（先 z、再 x、再 y，度）→ 3×3 矩陣（列向量）。"""
    cx, sx = math.cos(math.radians(rx)), math.sin(math.radians(rx))
    cy, sy = math.cos(math.radians(ry)), math.sin(math.radians(ry))
    cz, sz = math.cos(math.radians(rz)), math.sin(math.radians(rz))

    def apply(v):
        x, y, z = v
        x, y = x * cz + y * sz, -x * sz + y * cz          # z 軸
        y, z = y * cx - z * sx, y * sx + z * cx          # x 軸（正的往前低頭）
        x, z = x * cy + z * sy, -x * sy + z * cy          # y 軸
        return (x, y, z)
    return apply


def _norm(v):
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]) or 1.0
    return (v[0] / l, v[1] / l, v[2] / l)


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _mul(a, k):
    return (a[0] * k, a[1] * k, a[2] * k)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _smooth(a, b, x):
    """x 從 a 走到 b 時，平滑地從 0 變成 1（a > b 也可以）。"""
    t = min(max((x - a) / (b - a), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def _gauss(dx, dy, sx, sy):
    return math.exp(-(dx * dx) / (sx * sx) - (dy * dy) / (sy * sy))


def shade(col, k):
    return tuple(max(0, min(255, int(round(c * k)))) for c in col[:3])


def mix(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _lerp_rows(rows, y, n=None):
    """rows = [(y, a, b, ...), ...]（y 遞增或遞減都可以）→ 在高度 y 內插出 (a, b, ...)。"""
    rs = sorted(rows, key=lambda r: r[0])
    if y <= rs[0][0]:
        return rs[0][1:]
    for r0, r1 in zip(rs, rs[1:]):
        if r0[0] <= y <= r1[0]:
            t = (y - r0[0]) / ((r1[0] - r0[0]) or 1)
            return tuple(a + (b - a) * t for a, b in zip(r0[1:], r1[1:]))
    return rs[-1][1:]


class Shape:
    def __init__(self):
        self.v, self.t, self.c, self.n = [], [], [], []

    def _col(self, col):
        if isinstance(col[0], int) or max(col[:3]) > 1.0:
            col = tuple(x / 255 for x in col[:3])
        return (col[0], col[1], col[2], 1.0)

    def _vcol(self, col, paint, p):
        if paint:
            c = paint(*p)
            if c is not None:
                return self._col(c)
        return col

    def _grid(self, rows, normals, cols, closed=True):
        """rows：一列一列的點（每列點數一樣）→ 相鄰兩列接成三角形。"""
        base = len(self.v)
        m = len(rows[0])
        for row, nrow, crow in zip(rows, normals, cols):
            self.v += row
            self.n += nrow
            self.c += crow
        k = m if closed else m - 1
        for i in range(len(rows) - 1):
            for j in range(k):
                a, b = base + i * m + j, base + i * m + (j + 1) % m
                c, d = a + m, b + m
                self.t += [(a, b, d), (a, d, c)]
        return self

    def loft(self, rings, col, seg=14, at=(0, 0, 0), rot=(0, 0, 0), deform=None, paint=None, paint_pre=False):
        """rings：[(y, rx, rz)、(y, rx, rz, cz) 或 (y, rx, rz, cx, cz), ...]，從下到上或從上到下都可以。
        deform(x, y, z) → (x, y, z)：在旋轉／平移之前，對每個點做變形（剪髮際線、V 領）。
        paint(x, y, z) → 顏色；paint_pre=True 時給的是變形前、一圈一圈的原始座標（照圈數畫羅紋）。"""
        R = _rot(*rot)
        grid = []
        for ring in rings:
            y, rx, rz = ring[:3]
            cx, cz = (ring[3], ring[4]) if len(ring) > 4 else ((0.0, ring[3]) if len(ring) == 4 else (0.0, 0.0))
            row, pre = [], []
            for j in range(seg):
                a = 2 * math.pi * j / seg
                p = (cx + rx * math.sin(a), y, cz + rz * math.cos(a))
                pre.append(p)
                if deform:
                    p = deform(*p)
                row.append(p)
            grid.append((row, (cx, y, cz), pre))
        base = len(self.v)
        col = self._col(col)
        nr = len(grid)
        for i, (row, center, pre) in enumerate(grid):
            for j, p in enumerate(row):
                du = _sub(row[(j + 1) % seg], row[j - 1])
                dv = _sub(grid[min(i + 1, nr - 1)][0][j], grid[max(i - 1, 0)][0][j])
                n = _cross(dv, du)
                if abs(n[0]) + abs(n[1]) + abs(n[2]) < 1e-9:      # 封口的尖端
                    other = grid[1][1] if i == 0 else grid[-2][1]
                    n = _sub(center, other)
                out = _sub(p, center)
                if out[0] * n[0] + out[1] * n[1] + out[2] * n[2] < 0 and (abs(out[0]) + abs(out[2])) > 1e-6:
                    n = (-n[0], -n[1], -n[2])
                q = R(p)
                w = (q[0] + at[0], q[1] + at[1], q[2] + at[2])
                self.v.append(w)
                self.n.append(_norm(R(n)))
                self.c.append(self._vcol(col, paint, pre[j] if paint_pre else w))
        for i in range(nr - 1):
            for j in range(seg):
                a, b = base + i * seg + j, base + i * seg + (j + 1) % seg
                c, d = a + seg, b + seg
                self.t += [(a, b, d), (a, d, c)]
        return self

    def ellipsoid(self, center, radii, col, seg=14, rings=9, rot=(0, 0, 0), deform=None, paint=None):
        rx, ry, rz = radii
        rows = []
        for i in range(rings + 1):
            th = math.pi * i / rings
            rows.append((ry * math.cos(th), rx * math.sin(th), rz * math.sin(th)))
        return self.loft(rows, col, seg, at=center, rot=rot, deform=deform, paint=paint)

    def tube(self, y0, y1, r0, r1, col, seg=12, at=(0, 0, 0), rot=(0, 0, 0), sx=1.0):
        """兩端封口、稍微圓頭的管子（家具的腳）。"""
        k = 0.35
        rows = [(y0 - r0 * k * math.copysign(1, y1 - y0), 0, 0),
                (y0, r0 * sx, r0), (y1, r1 * sx, r1),
                (y1 + r1 * k * math.copysign(1, y1 - y0), 0, 0)]
        mid = [(y0 - r0 * k * 0.6 * math.copysign(1, y1 - y0), r0 * 0.8 * sx, r0 * 0.8)]
        end = [(y1 + r1 * k * 0.6 * math.copysign(1, y1 - y0), r1 * 0.8 * sx, r1 * 0.8)]
        return self.loft(rows[:1] + mid + rows[1:3] + end + rows[3:], col, seg, at=at, rot=rot)

    def box(self, center, size, col, rot=(0, 0, 0)):
        R = _rot(*rot)
        col = self._col(col)
        hx, hy, hz = size[0] / 2, size[1] / 2, size[2] / 2
        faces = [((1, 0, 0), [(hx, -hy, -hz), (hx, hy, -hz), (hx, hy, hz), (hx, -hy, hz)]),
                 ((-1, 0, 0), [(-hx, -hy, hz), (-hx, hy, hz), (-hx, hy, -hz), (-hx, -hy, -hz)]),
                 ((0, 1, 0), [(-hx, hy, -hz), (-hx, hy, hz), (hx, hy, hz), (hx, hy, -hz)]),
                 ((0, -1, 0), [(-hx, -hy, hz), (-hx, -hy, -hz), (hx, -hy, -hz), (hx, -hy, hz)]),
                 ((0, 0, 1), [(hx, -hy, hz), (hx, hy, hz), (-hx, hy, hz), (-hx, -hy, hz)]),
                 ((0, 0, -1), [(-hx, -hy, -hz), (-hx, hy, -hz), (hx, hy, -hz), (hx, -hy, -hz)])]
        for n, quad in faces:
            base = len(self.v)
            for p in quad:
                q = R(p)
                self.v.append((q[0] + center[0], q[1] + center[1], q[2] + center[2]))
                self.n.append(R(n))
                self.c.append(col)
            self.t += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
        return self

    def sweep(self, path, width, thick, col, at=(0, 0, 0), rot=(0, 0, 0), r=0.03, seg=5):
        """一條圓角長方形斷面的帶子沿著側面曲線 path=[(z, y), ...] 掃過去，寬 width（x 方向）、厚 thick。
        做彎成一片的家具（3F 的波浪搖椅）。兩端封口。"""
        R = _rot(*rot)
        col = self._col(col)
        hw, ht = width / 2 - r, thick / 2 - r
        sec = []          # 斷面一圈：圓角長方形 (u, v, nu, nv)
        for cu, cv, a0 in ((hw, ht, 0), (-hw, ht, 90), (-hw, -ht, 180), (hw, -ht, 270)):
            for k in range(seg + 1):
                a = math.radians(a0 + 90 * k / seg)
                sec.append((cu + r * math.cos(a), cv + r * math.sin(a), math.cos(a), math.sin(a)))
        m = len(sec)
        base = len(self.v)
        n_path = len(path)
        for i, (z, y) in enumerate(path):
            z0, y0 = path[max(i - 1, 0)]
            z1, y1 = path[min(i + 1, n_path - 1)]
            tz, ty = z1 - z0, y1 - y0
            l = math.hypot(tz, ty) or 1.0
            nz, ny = -ty / l, tz / l
            for u, v, nu, nv in sec:
                q = R((u, y + v * ny, z + v * nz))
                self.v.append((q[0] + at[0], q[1] + at[1], q[2] + at[2]))
                self.n.append(_norm(R((nu, nv * ny, nv * nz))))
                self.c.append(col)
        for i in range(n_path - 1):
            for j in range(m):
                a, b = base + i * m + j, base + i * m + (j + 1) % m
                self.t += [(a, b, b + m), (a, b + m, a + m)]
        for i, sgn in ((0, -1), (n_path - 1, 1)):     # 兩端封口
            z, y = path[i]
            z2, y2 = path[i - sgn] if 0 <= i - sgn < n_path else path[i]
            tz, ty = (z - z2) * sgn, (y - y2) * sgn
            l = math.hypot(tz, ty) or 1.0
            c0 = len(self.v)
            cq = R((0, y, z))
            self.v.append((cq[0] + at[0], cq[1] + at[1], cq[2] + at[2]))
            self.n.append(_norm(R((0, ty * sgn / l, tz * sgn / l))))
            self.c.append(col)
            for j in range(m):
                self.t.append((c0, base + i * m + j, base + i * m + (j + 1) % m))
        return self

    def path(self, pts, radii, col, seg=8, up=(0, 0, 1), flat=1.0, caps=True, paint=None):
        """沿著 3D 折線 pts 的管子。radii：一個數字或每個點一個；斷面是橢圓：垂直 up 的方向半徑 r，
        沿 up 的方向 r*flat（flat<1 就是扁的，貼在表面上的眉毛、眼線、髮束）。"""
        n = len(pts)
        if not isinstance(radii, (list, tuple)):
            radii = [radii] * n
        rows, nrms = [], []
        prev = None
        for i, p in enumerate(pts):
            T = _norm(_sub(pts[min(i + 1, n - 1)], pts[max(i - 1, 0)]))
            u = up(p) if callable(up) else up
            N = _sub(u, _mul(T, _dot(u, T)))
            if _dot(N, N) < 1e-10:
                N = prev or (1.0, 0.0, 0.0) if abs(T[0]) < 0.9 else (0.0, 1.0, 0.0)
                N = _sub(N, _mul(T, _dot(N, T)))
            N = _norm(N)
            prev = N
            B = _cross(T, N)
            r = radii[i]
            row, nrow = [], []
            for j in range(seg):
                a = 2 * math.pi * j / seg
                ca, sa = math.cos(a), math.sin(a)
                row.append(_add(p, _add(_mul(B, r * ca), _mul(N, r * flat * sa))))
                nrow.append(_norm(_add(_mul(B, ca * flat), _mul(N, sa))))
            rows.append(row)
            nrms.append(nrow)
        if caps:
            T0 = _norm(_sub(pts[1], pts[0]))
            T1 = _norm(_sub(pts[-1], pts[-2]))
            tip0 = _sub(pts[0], _mul(T0, radii[0] * 0.55))
            tip1 = _add(pts[-1], _mul(T1, radii[-1] * 0.55))
            rows = [[tip0] * seg] + rows + [[tip1] * seg]
            nrms = [[_mul(T0, -1)] * seg] + nrms + [[T1] * seg]
        c = self._col(col)
        cols = [[self._vcol(c, paint, p) for p in row] for row in rows]
        return self._grid(rows, nrms, cols)

    @staticmethod
    def grid_normals(rows, closed=False):
        """一列一列的點 → 每個點的（沒正規化的）法線：跟相鄰的點算。"""
        nr, m = len(rows), len(rows[0])
        out = []
        for i in range(nr):
            row = []
            for j in range(m):
                if closed:
                    du = _sub(rows[i][(j + 1) % m], rows[i][j - 1])
                else:
                    du = _sub(rows[i][min(j + 1, m - 1)], rows[i][max(j - 1, 0)])
                dv = _sub(rows[min(i + 1, nr - 1)][j], rows[max(i - 1, 0)][j])
                row.append(_cross(dv, du))
            out.append(row)
        return out

    def surface(self, rows, col, closed=True, inside=None, paint=None, colors=None, normals=None):
        """rows：一列一列的點（同樣點數），自己接成曲面；法線從相鄰的點算，inside(點) 給了就讓法線朝外。
        colors：跟 rows 一樣排的每個點的顏色（不給就用 col／paint）；normals：直接給每個點的法線。"""
        nr, m = len(rows), len(rows[0])
        if normals is not None:
            c = self._col(col)
            cols = [[self._col(q) for q in row] for row in colors] if colors is not None else \
                [[self._vcol(c, paint, p) for p in row] for row in rows]
            return self._grid(rows, [[_norm(n) for n in row] for row in normals], cols, closed)
        raw = Shape.grid_normals(rows, closed)
        nrms = []
        for i in range(nr):
            nrow = []
            for j in range(m):
                n = raw[i][j]
                p = rows[i][j]
                if _dot(n, n) < 1e-16:
                    n = _sub(p, inside(p)) if inside else (0.0, 1.0, 0.0)
                n = _norm(n)
                if inside and _dot(n, _sub(p, inside(p))) < 0:
                    n = (-n[0], -n[1], -n[2])
                nrow.append(n)
            nrms.append(nrow)
        c = self._col(col)
        if colors is not None:
            cols = [[self._col(q) for q in row] for row in colors]
        else:
            cols = [[self._vcol(c, paint, p) for p in row] for row in rows]
        return self._grid(rows, nrms, cols, closed)

    def ray_z(self, x, y, start=0, end=None):
        """從正前方 (x, y, +∞) 往 -z 看過去，第一個碰到的表面的 z（把五官貼在臉上用）。"""
        best = None
        for a, b, c in self.t[start:end]:
            p0, p1, p2 = self.v[a], self.v[b], self.v[c]
            d = (p1[1] - p2[1]) * (p0[0] - p2[0]) + (p2[0] - p1[0]) * (p0[1] - p2[1])
            if abs(d) < 1e-14:
                continue
            l0 = ((p1[1] - p2[1]) * (x - p2[0]) + (p2[0] - p1[0]) * (y - p2[1])) / d
            l1 = ((p2[1] - p0[1]) * (x - p2[0]) + (p0[0] - p2[0]) * (y - p2[1])) / d
            l2 = 1 - l0 - l1
            if min(l0, l1, l2) < -1e-9:
                continue
            z = l0 * p0[2] + l1 * p1[2] + l2 * p2[2]
            if best is None or z > best:
                best = z
        return best

    def mesh(self):
        if not getattr(self, "_oriented", False):     # 每個三角形都轉成「從外面看是正面」，背面才能被剔除
            tris = []
            for a, b, c in self.t:
                g = _cross(_sub(self.v[b], self.v[a]), _sub(self.v[c], self.v[a]))
                n = self.n[a]
                if (g[0] * n[0] + g[1] * n[1] + g[2] * n[2]) * FRONT < 0:
                    b, c = c, b
                tris.append((a, b, c))
            self.t, self._oriented = tris, True
        return Mesh(vertices=[Vec3(*p) for p in self.v], triangles=self.t, colors=self.c,
                    normals=[Vec3(*n) for n in self.n])


def cached(key, build):
    """同一組參數只捏一次；回傳新的 Mesh（每個 Entity 要自己的一份）。"""
    s = _cache.get(key)
    if s is None:
        s = _cache[key] = build()
    m = s.mesh()
    m.shape_key = key           # 蒙皮權重照這個 key 快取（npc.Person）
    return m


def lod(mesh, cell=0.025, tones=3):
    """遠處用的簡化版（頂點聚類）：同一小格、差不多顏色、朝同一邊的點併成一個點。
    頭、頭髮、手這些細的東西點最多；離鏡頭遠的時候看不出差別，畫起來卻省很多（npc.Person 用 LODNode 切換）。"""
    key = getattr(mesh, "shape_key", None)
    src = _cache.get(key)
    if src is None:
        return mesh
    lk = ("lod", key, cell, tones)
    low = _cache.get(lk)
    if low is None:
        src.mesh()                       # 先讓三角形轉成朝外
        low = _cache[lk] = _cluster(src, cell, tones)
    m = low.mesh()
    m.shape_key = lk
    return m


def _cluster(src, cell, tones):
    groups, remap = {}, []
    acc = []
    for p, n, c in zip(src.v, src.n, src.c):
        ax = max(range(3), key=lambda i: abs(n[i]))
        k = (math.floor(p[0] / cell), math.floor(p[1] / cell), math.floor(p[2] / cell),
             round(c[0] * tones), round(c[1] * tones), round(c[2] * tones), ax, n[ax] > 0)
        g = groups.get(k)
        if g is None:
            g = groups[k] = len(acc)
            acc.append([0.0] * 10)
        a = acc[g]
        for i in range(3):
            a[i] += p[i]
            a[3 + i] += n[i]
            a[6 + i] += c[i]
        a[9] += 1
        remap.append(g)
    out = Shape()
    for a in acc:
        k = a[9]
        nl = math.sqrt(a[3] ** 2 + a[4] ** 2 + a[5] ** 2) or 1.0
        out.v.append((a[0] / k, a[1] / k, a[2] / k))
        out.n.append((a[3] / nl, a[4] / nl, a[5] / nl))
        out.c.append((a[6] / k, a[7] / k, a[8] / k, 1.0))
    seen = set()
    for t in src.t:
        a, b, c = (remap[i] for i in t)
        if a == b or b == c or a == c:
            continue
        key = (a, b, c) if a < b and a < c else (b, c, a) if b < c else (c, a, b)
        if key in seen:
            continue
        seen.add(key)
        out.t.append((a, b, c))
    used = sorted({i for t in out.t for i in t})        # 丟掉沒用到的點
    idx = {o: i for i, o in enumerate(used)}
    out.v, out.n, out.c = [out.v[i] for i in used], [out.n[i] for i in used], [out.c[i] for i in used]
    out.t = [(idx[a], idx[b], idx[c]) for a, b, c in out.t]
    out._oriented = True
    return out


def limb(s, rows, col, seg=12, at=(0, 0, 0), rot=(0, 0, 0), top=True, bottom=True, paint=None, paint_pre=False,
         top_h=1.0):
    """四肢：rows = [(y, 半徑x, 半徑z[, cx, cz]), ...] 從上到下，兩端自動補半球。
    關節兩邊的半球半徑一樣、球心都在關節上，彎起來就是一顆連續的球，看不到接縫。"""
    r0, r1 = rows[0], rows[-1]
    angles = (90, 70, 50, 30, 12)
    cap0 = [(r0[0] + top_h * r0[1] * math.sin(math.radians(t)), r0[1] * math.cos(math.radians(t)),
             r0[2] * math.cos(math.radians(t))) + tuple(r0[3:]) for t in angles] if top else []
    cap1 = [(r1[0] - r1[1] * math.sin(math.radians(t)), r1[1] * math.cos(math.radians(t)),
             r1[2] * math.cos(math.radians(t))) + tuple(r1[3:]) for t in reversed(angles)] if bottom else []
    return s.loft(cap0 + list(rows) + cap1, col, seg, at=at, rot=rot, paint=paint, paint_pre=paint_pre)


# ================================================================ 體型
# 身體（衣服底下）的水平切片：(y, 半寬, 前後半厚, 前後中心)。y 從 hip 關節（離地 0.85）往上量。
BUILDS = {
    "m": dict(arm=(0.152, 0.52), leg=0.08, neck=(0.066, 0.061), neck_top=0.638, dip=0.046, head_y=0.764,
              body=[(-0.13, 0.166, 0.113, -0.014), (-0.06, 0.172, 0.116, -0.012), (0.04, 0.16, 0.106, -0.005),
                    (0.14, 0.152, 0.102, 0.0), (0.24, 0.157, 0.105, 0.004), (0.33, 0.167, 0.119, 0.015),
                    (0.4, 0.177, 0.125, 0.017), (0.46, 0.19, 0.121, 0.012), (0.5, 0.2, 0.111, 0.005),
                    (0.53, 0.197, 0.1, -0.002), (0.555, 0.182, 0.094, -0.006), (0.575, 0.158, 0.087, -0.009),
                    (0.598, 0.124, 0.078, -0.012), (0.62, 0.094, 0.07, -0.013), (0.638, 0.075, 0.066, -0.013)]),
    "f": dict(arm=(0.14, 0.502), leg=0.084, neck=(0.057, 0.054), neck_top=0.614, dip=0.042, head_y=0.762,
              body=[(-0.13, 0.172, 0.116, -0.016), (-0.06, 0.18, 0.121, -0.014), (0.04, 0.163, 0.105, -0.006),
                    (0.14, 0.137, 0.094, 0.0), (0.24, 0.143, 0.097, 0.004), (0.32, 0.153, 0.11, 0.014),
                    (0.38, 0.159, 0.122, 0.02), (0.43, 0.166, 0.113, 0.012), (0.47, 0.176, 0.103, 0.006),
                    (0.5, 0.181, 0.096, 0.0), (0.525, 0.17, 0.09, -0.004), (0.545, 0.148, 0.084, -0.008),
                    (0.57, 0.115, 0.074, -0.01), (0.593, 0.086, 0.065, -0.011), (0.614, 0.068, 0.06, -0.011)]),
}

# 上衣：寬鬆多少、下襬高度、從胸口往下是不是直直垂下來（寬鬆的帽T、外套）
TOPS = {
    "tee": dict(ex=0.008, ez=0.009, hem=-0.07, drape=0.0),
    "hoodie": dict(ex=0.02, ez=0.02, hem=-0.07, drape=0.86),
    "jacket": dict(ex=0.024, ez=0.023, hem=-0.085, drape=0.9),
    "shirt": dict(ex=0.009, ez=0.009, hem=0.032, drape=0.0),      # 紮進褲子：下襬收在皮帶裡
}


def _neck_dip(build):
    """領口前面比後面低（真人的領口是斜的）：最上面那幾圈，越前面往下壓越多。"""
    B = BUILDS[build]
    top, dip = B["neck_top"], B["dip"]

    def f(x, y, z):
        if y <= top - 0.12:
            return (x, y, z)
        _, rz, cz = _lerp_rows([(r[0], r[1], r[2], r[3]) for r in B["body"]], min(y, top))[:3]
        front = max(0.0, (z - cz) / max(rz, 1e-6))
        # 往下壓的範圍拉長到 12 公分：太短的話上下兩圈會交叉，胸口看起來破一條縫
        return (x, y - dip * _smooth(top - 0.12, top, y) * front ** 1.4, z)
    return f


def garment_rings(kind, build):
    """上衣的切片（身體 + 寬鬆）；寬鬆的衣服從胸口直直垂到下襬。"""
    T, B = TOPS[kind], BUILDS[build]["body"]
    chest = max(r[1] for r in B if 0.3 < r[0] < 0.5) + T["ex"]
    chest_z = max(r[2] for r in B if 0.3 < r[0] < 0.5) + T["ez"]
    out = []
    for y, rx, rz, cz in B:
        rx2, rz2 = rx + T["ex"], rz + T["ez"]
        if T["drape"] and y < 0.42:
            rx2 = max(rx2, chest * T["drape"] + (y - 0.42) * 0.03)
            rz2 = max(rz2, chest_z * T["drape"] + (y - 0.42) * 0.03)
        out.append((y, rx2, rz2, cz))
    hem = T["hem"]
    rx, rz, cz = _lerp_rows(out, hem)
    out = [(hem, rx + 0.004, rz + 0.004, cz)] + [r for r in out if r[0] > hem + 0.02]
    return out


def torso_front(y, build="m", kind="shirt"):
    """上衣正面在高度 y 的 z（放領帶、名牌、抽繩、口袋用）。"""
    rx, rz, cz = _lerp_rows(garment_rings(kind, build), y)
    x, y2, z = _neck_dip(build)(0.0, y, cz + rz)
    return z


def _front_z(rings, x, y):
    """寬鬆上衣表面在 (x, y) 的前面 z（橢圓切片）。"""
    rx, rz, cz = _lerp_rows(rings, y)
    t = min(abs(x) / rx, 0.999)
    return cz + rz * math.sqrt(1 - t * t)


# ================================================================ 上衣
def _hood(s, build, kind, rings):
    """帽子放下來：背後一個軟軟的帽兜，領口一圈捲起來的帽緣。"""
    B = BUILDS[build]
    k = 0.93 if build == "f" else 1.0
    top = B["neck_top"]
    back = _lerp_rows(rings, top - 0.01)
    zb = back[2] - back[1]
    white = (255, 255, 255)
    s.ellipsoid((0, top - 0.006, zb - 0.03), (0.128 * k, 0.098, 0.064), white, seg=14, rings=8, rot=(-18, 0, 0),
                paint=lambda x, y, z: shade(white, 0.86 + 0.14 * _smooth(top - 0.1, top + 0.03, y)))
    zf = torso_front(top - 0.04, build, kind)
    if kind == "hoodie":         # 套頭帽T：帽緣在胸前交叉成 V
        ends = [(-0.012 * k, top - 0.07, zf + 0.006), (-0.04 * k, top - 0.04, zf + 0.002)]
    else:                        # 拉鍊外套：帽緣接到兩邊的拉鍊
        ends = [(-0.056 * k, top - 0.062, zf + 0.004), (-0.07 * k, top - 0.04, zf - 0.006)]
    mid = [(-0.094 * k, top - 0.006, 0.0), (-0.09 * k, top + 0.02, -0.055), (-0.058 * k, top + 0.036, -0.095),
           (0.0, top + 0.042, -0.112)]
    left = ends + mid
    pts = left + [(-x, y, z) for x, y, z in reversed(left[:-1])]
    radii = [0.016, 0.022, 0.027, 0.031, 0.033, 0.034]
    radii = radii + list(reversed(radii[:-1]))
    s.path(pts, radii, white, seg=9, up=(0, 1, 0), flat=0.8,
           paint=lambda x, y, z: shade(white, 0.92))
    if kind == "hoodie":          # 兩條抽繩，尾端塑膠頭
        for x in (-1, 1):
            y0, y1 = top - 0.062, top - 0.2
            pts = [(x * 0.034 * k, y, torso_front(y, build, kind) + 0.007) for y in
                   (y0, y0 - 0.04, y0 - 0.09, y1)]
            s.path(pts, 0.0042, (238, 238, 238), seg=6, flat=0.8)
            s.ellipsoid((x * 0.034 * k, y1 - 0.012, torso_front(y1, build, kind) + 0.008), (0.0055, 0.012, 0.0055),
                        (205, 205, 205), seg=6, rings=4)


def _patch(s, rings, xs, ys, lift, col, paint=None):
    """貼在上衣正面的一塊（口袋、門襟、內搭）：xs(y) → (左, 右)，lift(u, v) → 浮起多少。"""
    rows = []
    nu, nv = 9, len(ys)
    for j, y in enumerate(ys):
        x0, x1 = xs(y)
        row = []
        for i in range(nu):
            u = i / (nu - 1)
            x = x0 + (x1 - x0) * u
            row.append((x, y, _front_z(rings, x, y) + lift(u, j / max(nv - 1, 1))))
        rows.append(row)
    inside = lambda p: (0.0, p[1], _lerp_rows(rings, p[1])[2])
    return s.surface(rows, col, closed=False, inside=inside, paint=paint)


def top_shape(kind="jacket", build="m", hood=False):
    """上衣（白色，實際顏色用 Entity.color 染）：身體、下襬往內折、領口；帽T 有口袋和抽繩，外套有拉鍊邊。"""
    def make():
        s = Shape()
        B = BUILDS[build]
        T = TOPS[kind]
        rings = garment_rings(kind, build)
        hem = T["hem"]
        white = (255, 255, 255)
        rib = 0.045 if kind == "hoodie" else (0.03 if kind == "jacket" else 0.012)

        def paint(x, y, z):
            rx, rz, cz = _lerp_rows(rings, y)
            side = min(1.0, abs(x) / rx) ** 6
            k = 1.0 - 0.16 * _gauss(0, y - 0.47, 1, 0.07) * side            # 腋下比較暗
            k -= 0.05 * side * (1 if z < cz else 0)
            if kind in ("hoodie", "jacket"):
                k -= 0.08 * _gauss(0, y - (hem + rib + 0.025), 1, 0.018)       # 下襬上面衣服堆起來的皺摺
            if y < hem + rib:
                k *= 0.88                                                     # 羅紋下襬
            # 12/18 視覺升級：布料不是塑膠——往下垂的直皺摺、側縫、一點點深淺不均
            if kind != "tee" and z > cz:
                k -= 0.06 * max(0.0, math.sin(x * 58 + 1.3)) ** 5 * _smooth(hem + 0.2, hem + 0.02, y)
            k -= 0.05 * _gauss(0, abs(x) / rx - 0.97, 1, 0.03)
            k *= 1 + 0.025 * math.sin(x * 47 + y * 31) * math.sin(y * 53 - z * 29)
            return shade(white, k)
        dip = _neck_dip(build)
        top = B["neck_top"]
        neck = [(top + 0.008, B["neck"][0] + 0.012, B["neck"][1] + 0.012, -0.012)]
        if kind == "hoodie":                     # 羅紋下襬：上面鼓一點、羅紋收緊
            rx, rz, cz = _lerp_rows(rings, hem)
            rings = [(hem, rx - 0.02, rz - 0.018, cz), (hem + rib, rx - 0.018, rz - 0.016, cz),
                     (hem + rib + 0.014, rx + 0.0, rz + 0.002, cz)] + [r for r in rings if r[0] > hem + rib + 0.03]
        nx0, nz0 = B["neck"]
        lid = [(top + 0.0095, nx0 + 0.004, nz0 + 0.004, -0.012), (top + 0.01, 0.0, 0.0, -0.012)]   # 領口裡面：暗的
        s.loft(rings + neck + lid, white, seg=24, deform=dip, paint_pre=True,
               paint=lambda x, y, z: shade(white, 0.28) if y > top + 0.009 else paint(x, y, z))
        rx, rz, cz = rings[0][1:4]
        s.loft([(hem, rx, rz, cz), (hem - 0.004, rx - 0.003, rz - 0.003, cz),
                (hem + 0.012, rx - 0.012, rz - 0.012, cz), (hem + 0.016, 0.0, 0.0, cz)], shade(white, 0.42), seg=24)
        zf = lambda x, y: _front_z(rings, x, y)
        if kind == "tee":           # 圓領羅紋
            nx, nz = B["neck"]
            s.loft([(top - 0.004, nx + 0.016, nz + 0.016, -0.012), (top + 0.004, nx + 0.012, nz + 0.012, -0.012),
                    (top + 0.008, nx + 0.006, nz + 0.006, -0.012)], shade(white, 0.86), seg=20, deform=dip)
        elif kind == "hoodie":      # 大口袋：側邊斜的開口比較暗
            y0, y1 = hem + rib + 0.008, hem + rib + 0.17
            xs = lambda y: (-0.118 + (y - y0) * 0.18, 0.118 - (y - y0) * 0.18)
            ys = [y0 + (y1 - y0) * i / 6 for i in range(7)]
            lift = lambda u, v: 0.0045 * math.sin(math.pi * u) ** 0.3 * (1 - 0.3 * v)
            _patch(s, rings, xs, ys, lift, white,
                   paint=lambda x, y, z: shade(white, 0.84 if y > y1 - 0.006 else 0.97))
            for side in (-1, 1):            # 兩邊斜斜的開口：一條暗線 + 上緣的縫線
                yy = [y0 + 0.045 + (y1 - 0.012 - y0 - 0.045) * i / 4 for i in range(5)]
                pts = [(side * (abs(xs(y)[0]) - 0.004), y, _front_z(rings, side * (abs(xs(y)[0]) - 0.004), y) + 0.0042)
                       for y in yy]
                s.path(pts, 0.0024, shade(white, 0.6), seg=5, flat=0.5)
            _hood(s, build, kind, rings)
        elif kind == "jacket":      # 敞開的拉鍊：兩條拉鍊邊、斜口袋、立領或帽子
            ys = [hem + 0.004 + (top - 0.05 - hem) * i / 14 for i in range(15)]
            for side in (-1, 1):
                g = lambda y: 0.044 + 0.012 * _smooth(hem, top - 0.1, y)
                pts = [(side * g(y), y, zf(side * g(y), y) + 0.003) for y in ys]
                s.path(pts, 0.0065, shade(white, 0.9), seg=6, flat=0.55)
                pts = [(side * (g(y) - 0.004), y, zf(side * g(y), y) + 0.005) for y in ys]
                s.path(pts, 0.0028, shade(white, 0.45), seg=5, flat=0.7)           # 拉鍊齒
                pts = [(side * (0.095 + 0.03 * t), hem + 0.06 + 0.11 * t, 0) for t in (0, 0.25, 0.5, 0.75, 1)]
                pts = [(x, y, zf(x, y) + 0.002) for x, y, _ in pts]
                s.path(pts, 0.0026, shade(white, 0.68), seg=5, flat=0.5)           # 斜口袋
            if hood:
                _hood(s, build, kind, rings)
            else:                   # 立領：繞脖子一圈、前面敞開
                nx, nz = B["neck"]
                pts = []
                for a in range(-150, 151, 20):
                    r = math.radians(a)
                    pts.append((math.sin(r) * (nx + 0.022), top + 0.012 - B["dip"] * max(0.0, -math.cos(r)) ** 1.4,
                                -0.012 - math.cos(r) * (nz + 0.022)))
                s.path(pts, 0.007, shade(white, 0.95), seg=7, up=(0, 1, 0), flat=3.2)
        elif kind == "shirt":       # 襯衫：領子、門襟、扣子、胸前口袋
            nx, nz = B["neck"]
            s.loft([(top - 0.03, nx + 0.016, nz + 0.016, -0.01), (top + 0.022, nx + 0.01, nz + 0.01, -0.006),
                    (top + 0.026, nx + 0.004, nz + 0.004, -0.006)], white, seg=20, deform=dip)
            for side in (-1, 1):    # 領尖往下翻
                y0 = top - 0.034
                pts = [(side * 0.016, y0 + 0.02, torso_front(y0 + 0.02, build, kind) + 0.006),
                       (side * 0.045, y0 - 0.008, zf(side * 0.045, y0 - 0.008) + 0.006),
                       (side * 0.066, y0 - 0.036, zf(side * 0.066, y0 - 0.036) + 0.004)]
                s.path(pts, [0.016, 0.02, 0.008], shade(white, 0.97), seg=8, flat=0.25)
            ys = [hem + 0.02 + i * 0.05 for i in range(int((top - 0.06 - hem) / 0.05))]
            s.path([(0.0, y, zf(0.0, y) + 0.002) for y in ys], 0.013, shade(white, 0.95), seg=6, flat=0.2)
            for y in ys[1::2]:
                s.ellipsoid((0.0, y, zf(0.0, y) + 0.005), (0.005, 0.005, 0.0025), shade(white, 0.8), seg=8, rings=4)
            pts = [(-0.11, 0.44), (-0.11, 0.36), (-0.105, 0.35), (-0.055, 0.35), (-0.05, 0.36), (-0.05, 0.44)]
            s.path([(x, y, zf(x, y) + 0.002) for x, y in pts], 0.002, shade(white, 0.72), seg=5, flat=0.6)
        return s
    return cached(("top", kind, build, hood), make)


def hood_shape(build="m", kind="jacket"):
    """後來才加的帽子（Person.hoodie()）：只有帽兜和帽緣。"""
    def make():
        s = Shape()
        _hood(s, build, kind, garment_rings(kind, build))
        return s
    return cached(("hood", build, kind), make)


def inner_shape(build="m"):
    """敞開的外套裡面露出來的內搭 T 恤（另外染色）。"""
    def make():
        s = Shape()
        B = BUILDS[build]
        rings = garment_rings("jacket", build)
        hem, top = TOPS["jacket"]["hem"], B["neck_top"]
        ys = [hem + 0.02 + (top - B["dip"] - 0.012 - hem - 0.02) * i / 12 for i in range(13)]
        g = lambda y: 0.05 + 0.012 * _smooth(hem, top - 0.1, y)
        white = (255, 255, 255)
        _patch(s, rings, lambda y: (-g(y), g(y)), ys, lambda u, v: 0.0012, white,
               paint=lambda x, y, z: shade(white, 0.82 if y > ys[-1] - 0.012 else 1.0))
        return s
    return cached(("inner", build), make)


def upper_sleeve_shape(kind="jacket", build="m", short=False):
    """上臂（袖子，染色）：肩膀圓、到手肘變細；寬鬆的外套袖子粗一點。"""
    def make():
        k = 0.92 if build == "f" else 1.0
        e = 0.006 if kind in ("hoodie", "jacket") else 0.0
        white = (255, 255, 255)
        if short:
            rows = [(0.0, (0.062 + e) * k, (0.064 + e) * k), (-0.07, 0.061 * k, 0.063 * k),
                    (-0.15, 0.059 * k, 0.06 * k)]
            s = limb(Shape(), rows, white, bottom=False, top_h=0.6)
            r = rows[-1]
            s.loft([(r[0], r[1], r[2]), (r[0] - 0.003, r[1] - 0.002, r[2] - 0.002), (r[0] + 0.01, 0.0, 0.0)],
                   shade(white, 0.4), seg=12)
            return s
        rows = [(0.0, (0.061 + e) * k, (0.063 + e) * k), (-0.1, (0.059 + e) * k, (0.061 + e) * k),
                (-0.22, (0.054 + e) * k, (0.056 + e) * k), (-0.33, (0.05 + e * 0.8) * k, (0.051 + e * 0.8) * k)]
        return limb(Shape(), rows, white,
                    paint=lambda x, y, z: shade(white, 1.0 - 0.07 * _gauss(0, y + 0.3, 1, 0.03)))
    return cached(("upper_sleeve", kind, build, short), make)


def fore_sleeve_shape(kind="jacket", build="m"):
    """前臂（袖子，染色）：靠手肘粗、往手腕變細；外套和帽T 的袖口是收緊的羅紋，襯衫是袖扣。"""
    def make():
        k = 0.92 if build == "f" else 1.0
        white = (255, 255, 255)
        e = 0.006 if kind in ("hoodie", "jacket") else 0.0
        r0 = (0.05 + e * 0.8) * k
        if kind in ("hoodie", "jacket"):
            rows = [(0.0, r0, r0 + 0.001), (-0.1, 0.05 * k, 0.049 * k), (-0.19, 0.047 * k, 0.045 * k),
                    (-0.205, 0.045 * k, 0.043 * k), (-0.215, 0.038 * k, 0.036 * k), (-0.252, 0.036 * k, 0.034 * k)]
            cuff = -0.212
        else:
            rows = [(0.0, r0, r0), (-0.08, 0.05 * k, 0.048 * k), (-0.2, 0.041 * k, 0.038 * k),
                    (-0.215, 0.042 * k, 0.039 * k), (-0.252, 0.041 * k, 0.038 * k)]
            cuff = -0.215 if kind == "shirt" else -0.24
        s = limb(Shape(), rows, white, bottom=False,
                 paint=lambda x, y, z: shade(white, 0.86 if y < cuff else 1.0 - 0.06 * _gauss(0, y + 0.03, 1, 0.03)))
        r = rows[-1]
        s.loft([(r[0], r[1], r[2]), (r[0] - 0.003, r[1] - 0.003, r[2] - 0.003), (r[0] + 0.012, 0.0, 0.0)],
               shade(white, 0.35), seg=12)
        return s
    return cached(("fore_sleeve", kind, build), make)


def arm_skin_shape(skin, build="m"):
    """短袖：袖子下面露出來的手臂（上臂下半段 + 整個前臂）。"""
    def make():
        k = 0.92 if build == "f" else 1.0
        s = Shape()
        limb(s, [(-0.1, 0.046 * k, 0.047 * k), (-0.22, 0.044 * k, 0.045 * k), (-0.33, 0.041 * k, 0.041 * k)], skin,
             top=False)
        return s
    return cached(("arm_skin", skin, build), make)


def forearm_skin_shape(skin, build="m"):
    def make():
        k = 0.92 if build == "f" else 1.0
        return limb(Shape(), [(0.0, 0.041 * k, 0.041 * k), (-0.09, 0.041 * k, 0.039 * k),
                              (-0.2, 0.031 * k, 0.027 * k), (-0.25, 0.028 * k, 0.025 * k)], skin, bottom=False)
    return cached(("forearm_skin", skin, build), make)


def sleeve_shape(kind="jacket", build="m", short=False):
    """整條袖子：肩膀到袖口一整塊（掛在肩膀，蒙皮後手肘彎起來布是連續拉過去的）。短袖就是原本的短袖。"""
    if short:
        return upper_sleeve_shape(kind, build, True)

    def make():
        k = 0.92 if build == "f" else 1.0
        e = 0.006 if kind in ("hoodie", "jacket") else 0.0
        white = (255, 255, 255)
        rows = [(0.0, (0.061 + e) * k, (0.063 + e) * k), (-0.1, (0.059 + e) * k, (0.061 + e) * k),
                (-0.22, (0.054 + e) * k, (0.056 + e) * k), (-0.33, (0.05 + e * 0.8) * k, (0.051 + e * 0.8) * k)]
        if kind in ("hoodie", "jacket"):
            fore = [(-0.1, 0.05 * k, 0.049 * k), (-0.19, 0.047 * k, 0.045 * k), (-0.205, 0.045 * k, 0.043 * k),
                    (-0.215, 0.038 * k, 0.036 * k), (-0.252, 0.036 * k, 0.034 * k)]
            cuff = -0.212
        else:
            fore = [(-0.08, 0.05 * k, 0.048 * k), (-0.2, 0.041 * k, 0.038 * k), (-0.215, 0.042 * k, 0.039 * k),
                    (-0.252, 0.041 * k, 0.038 * k)]
            cuff = -0.215 if kind == "shirt" else -0.24
        rows += [(r[0] - 0.33,) + tuple(r[1:]) for r in fore]
        cuff -= 0.33
        s = limb(Shape(), rows, white, bottom=False, top_h=0.6,
                 paint=lambda x, y, z: shade(white, 0.86 if y < cuff else
                                             (1.0 - 0.07 * _gauss(0, y + 0.3, 1, 0.03) - 0.06 * _gauss(0, y + 0.36, 1, 0.03)
                                              - 0.05 * _gauss(0, y + 0.5, 1, 0.025) * (z > 0)      # 前臂往上堆的皺摺
                                              - 0.05 * _gauss(0, y + 0.08, 1, 0.03) * (z < 0))     # 腋下
                                             * (1 + 0.02 * math.sin(math.atan2(z, x) * 5 + y * 40))))
        r = rows[-1]
        s.loft([(r[0], r[1], r[2]), (r[0] - 0.003, r[1] - 0.003, r[2] - 0.003), (r[0] + 0.012, 0.0, 0.0)],
               shade(white, 0.35), seg=12)
        return s
    return cached(("sleeve", kind, build), make)


def bare_arm_shape(skin, build="m"):
    """短袖：袖子底下露出來的整條手臂（上臂下半段到手腕一整塊）。"""
    def make():
        k = 0.92 if build == "f" else 1.0
        return limb(Shape(), [(-0.1, 0.046 * k, 0.047 * k), (-0.22, 0.044 * k, 0.045 * k), (-0.33, 0.041 * k, 0.041 * k),
                              (-0.42, 0.041 * k, 0.039 * k), (-0.53, 0.031 * k, 0.027 * k), (-0.58, 0.028 * k, 0.025 * k)],
                    skin, top=False, bottom=False)
    return cached(("bare_arm", skin, build), make)


# ================================================================ 褲子、鞋子
PANTS = {   # 褲型：大腿、小腿的半徑、褲管怎麼收（大腿 0.455、小腿 0.385）
    "loose": dict(thigh=[(0.0, 0.0942, 0.1027), (-0.13, 0.0931, 0.0995, 0, 0.004), (-0.3033, 0.0824, 0.0867, 0, 0.004), (-0.455, 0.0738, 0.076)],
                  shin=[(0.0, 0.0738, 0.076), (-0.1085, 0.0706, 0.0738, 0, -0.003), (-0.2711, 0.0674, 0.0696), (-0.3687, 0.0685, 0.0717, 0, 0.004), (-0.4034, 0.0706, 0.076, 0, 0.012)]),
    "jogger": dict(thigh=[(0.0, 0.0945, 0.1029), (-0.13, 0.0924, 0.0998, 0, 0.004), (-0.3033, 0.0819, 0.0861, 0, 0.004), (-0.455, 0.0725, 0.0745)],
                  shin=[(0.0, 0.0725, 0.0745), (-0.1085, 0.0704, 0.0735, 0, -0.003), (-0.2386, 0.0651, 0.0672), (-0.3145, 0.0567, 0.0588), (-0.3254, 0.0483, 0.0494), (-0.3666, 0.0473, 0.0483)]),
    "slim": dict(thigh=[(0.0, 0.0865, 0.0948), (-0.13, 0.0845, 0.0896, 0, 0.003), (-0.3033, 0.0711, 0.0742, 0, 0.003), (-0.455, 0.0628, 0.0649)],
                  shin=[(0.0, 0.0628, 0.0649), (-0.1085, 0.0608, 0.0639, 0, -0.003), (-0.2711, 0.0556, 0.0577), (-0.3687, 0.0556, 0.0577), (-0.4013, 0.0577, 0.0608, 0, 0.006)]),
}


def thigh_shape(fit="loose", build="m"):
    """大腿（白色，用褲子顏色染）：上面粗、往膝蓋收；膝蓋後面有一點皺摺。"""
    def make():
        k = 1.03 if build == "f" else 1.0
        rows = [(r[0], r[1] * (k if r[0] < 0 else 1.0), r[2] * k) + tuple(r[3:]) for r in PANTS[fit]["thigh"]]
        white = (255, 255, 255)
        return limb(Shape(), rows, white,
                    paint=lambda x, y, z: shade(white, 1.0 - 0.1 * _gauss(0, y + 0.38, 1, 0.03) * (z < 0)
                                                - 0.06 * _gauss(0, y + 0.03, 1, 0.04) * (z > 0)))
    return cached(("thigh", fit, build), make)


def shin_shape(fit="loose", build="m"):
    """小腿的褲管（白色，用褲子顏色染）：膝蓋、褲管；縮口棉褲的褲腳是羅紋，長褲的褲管蓋到鞋子上。"""
    def make():
        rows = PANTS[fit]["shin"]
        white = (255, 255, 255)
        cuff = rows[-2][0] if fit == "jogger" else -1
        s = limb(Shape(), rows, white, bottom=False,
                 paint=lambda x, y, z: shade(white, 0.86 if y < cuff + 0.002 else
                                             1.0 - 0.06 * _gauss(0, y + 0.32, 1, 0.025)))
        r = rows[-1]
        cz = r[4] if len(r) > 4 else 0.0
        s.loft([(r[0], r[1], r[2], 0, cz), (r[0] - 0.003, r[1] - 0.003, r[2] - 0.003, 0, cz),
                (r[0] + 0.012, 0.0, 0.0, 0, cz)], shade(white, 0.35), seg=12)
        return s
    return cached(("shin", fit, build), make)


def leg_shape(fit="loose", build="m"):
    """整條褲管：大腿根到褲腳一整塊（掛在髖關節，蒙皮後膝蓋彎起來是連續的）。
    大腿根的圓頂壓扁、收窄，藏在褲頭和上衣下擺裡面，不會從衣服前面凸出來。"""
    def make():
        kf = 1.03 if build == "f" else 1.0
        P = PANTS[fit]
        # 大腿根前面收薄一點（貼身的 T 恤下襬才蓋得住），往膝蓋恢復原本的粗細
        # 大腿根後面多一點肉（屁股往大腿順順地接下來，不是一塊尿布掛在上面）
        thigh = [(r[0], r[1] * (kf if r[0] < 0 else 1.0), r[2] * kf * (0.92 + 0.08 * _smooth(-0.1, -0.3, r[0])),
                  r[3] if len(r) > 3 else 0.0, (r[4] if len(r) > 4 else 0.0) - 0.014 * _smooth(-0.22, -0.02, r[0]))
                 for r in P["thigh"]]
        r0 = thigh[0]
        dome = [(0.03, 0.0, 0.0, 0, r0[4]), (0.027, r0[1] * 0.45, r0[2] * 0.42, 0, r0[4]),
                (0.018, r0[1] * 0.75, r0[2] * 0.7, 0, r0[4]), (0.006, r0[1] * 0.9, r0[2] * 0.86, 0, r0[4]),
                (-0.02, r0[1] * 0.97, r0[2] * 0.95, 0, r0[4])]
        rows = dome + thigh[1:] + [(r[0] - THIGH_L,) + tuple(r[1:]) for r in P["shin"][1:]]
        # 腿不是直筒：大腿前面中段微微鼓、小腿肚在膝蓋下面往後鼓（褲子越窄越明顯）
        bulge = {"loose": 0.5, "jogger": 0.8, "slim": 1.0}.get(fit, 0.7)
        rows = [(r[0], r[1], r[2], r[3] if len(r) > 3 else 0.0,
                 (r[4] if len(r) > 4 else 0.0) + bulge * (0.006 * _gauss(0, r[0] + 0.17, 1, 0.09)
                                                          - 0.009 * _gauss(0, r[0] + THIGH_L + 0.13, 1, 0.07)))
                for r in rows]
        white = (255, 255, 255)
        cuff = P["shin"][-2][0] - THIGH_L if fit == "jogger" else -9
        s = limb(Shape(), rows, white, top=False, bottom=False,
                 paint=lambda x, y, z: shade(white, 0.86 if y < cuff + 0.002 else
                                             1.0 - 0.1 * _gauss(0, y + 0.38, 1, 0.03) * (z < 0)
                                             - 0.06 * _gauss(0, y + 0.03, 1, 0.04) * (z > 0)
                                             - 0.06 * _gauss(0, y + THIGH_L + 0.32, 1, 0.025)
                                             # 12/18 視覺升級：膝蓋前面的橫皺摺、褲管垂下來的直摺、側縫
                                             - 0.05 * _gauss(0, y + THIGH_L - 0.03, 1, 0.025) * (z > 0)
                                             - (0.05 if fit == "loose" else 0.025)
                                             * max(0.0, math.sin(math.atan2(z, x) * 3 + 0.7)) ** 6 * (y < -0.25)
                                             - 0.05 * _gauss(0, abs(z) / max(abs(x) + abs(z), 1e-4), 1, 0.08)))
        r = rows[-1]
        cz = r[4] if len(r) > 4 else 0.0
        s.loft([(r[0], r[1], r[2], 0, cz), (r[0] - 0.003, r[1] - 0.003, r[2] - 0.003, 0, cz),
                (r[0] + 0.012, 0.0, 0.0, 0, cz)], shade(white, 0.35), seg=12)
        return s
    return cached(("leg", fit, build), make)


THIGH_L = 0.455    # 髖到膝蓋（npc.THIGH）


SHOES = {   # 鞋子：(鞋面, 中底, 大底)
    "sneaker": dict(sole=0.024, out=0.006, low=0.0),
    "dress": dict(sole=0.0, out=0.01, low=0.006),
}


def foot_shape(shoes=(60, 50, 45), kind="sneaker", sole=(238, 238, 234), sock=(240, 240, 240), build="m"):
    """鞋子（掛在腳踝關節）：前面圓、腳跟、鞋口；球鞋有白色中底和鞋帶，皮鞋是薄薄的深色鞋底。"""
    def make():
        s = Shape()
        k = 0.93 if build == "f" else 1.0
        low = SHOES[kind]["low"]
        stations = [(-0.07, 0.03, -0.02, -0.074), (-0.06, 0.04, 0.008, -0.076), (-0.03, 0.045, 0.026, -0.076),
                    (0.0, 0.047, 0.022, -0.076), (0.04, 0.05, 0.004, -0.076), (0.08, 0.053, -0.013, -0.076),
                    (0.12, 0.054, -0.022, -0.076), (0.155, 0.052, -0.028, -0.076), (0.18, 0.047, -0.033, -0.075),
                    (0.198, 0.038, -0.038, -0.073), (0.21, 0.026, -0.044, -0.07), (0.216, 0.013, -0.05, -0.066),
                    (0.218, 0.0, -0.056, -0.062)]          # 鞋頭有高度（圓圓的鞋頭），不是扁扁尖尖的拖鞋
        rows = []
        n = 24
        for t, hw, top, bot in stations:
            t, hw = t * k, hw * k
            top -= low * (1 if t > 0.03 else 0.5)
            h, ry = (top + bot) / 2, (top - bot) / 2
            row = []
            for j in range(n):
                a = 2 * math.pi * j / n
                sa, ca = math.sin(a), math.cos(a)
                x = hw * math.copysign(abs(sa) ** 0.75, sa)
                y = h + ry * (ca if ca > 0 else -abs(ca) ** 0.3)
                row.append((x, y, t))
            rows.append(row)
        rows.insert(0, [(0.0, -0.05, -0.074 * k)] * n)
        midsole, out = SHOES[kind]["sole"], SHOES[kind]["out"]
        bots = [(t * k, bot) for t, _, _, bot in stations]

        def paint(x, y, z):
            b = _lerp_rows(bots, z)[0]        # 鞋底跟著鞋頭往上翹，中底的白邊才是一條平順的線
            if y < b + out:
                return shade(sole if kind == "sneaker" else shoes, 0.55)
            if y < b + out + midsole * (1 - 0.55 * _smooth(0.15 * k, 0.21 * k, z)):
                return sole
            if -0.035 * k < z < 0.03 * k and y > 0.006:
                return shade(shoes, 0.35)                            # 鞋口
            if kind == "sneaker" and 0.02 * k < z < 0.1 * k and abs(x) < 0.024 and y > -0.04 + (z - 0.02) * -0.25:
                if int(z / 0.012) % 2 == 0:
                    return mix(shoes, (235, 235, 230), 0.55)        # 鞋帶
            return shoes
        s.surface(rows, shoes, closed=True, inside=lambda p: (0.0, -0.045, p[2]), paint=paint)
        s.loft([(-0.005, 0.034 * k, 0.034 * k, 0, -0.004), (0.06, 0.036 * k, 0.036 * k, 0, -0.006)], sock, seg=10)
        return s
    return cached(("foot", shoes, kind, sole, sock, build), make)


def trunk_shape(skin, pants, build="m", belt=False):
    """不換色的身體：脖子、褲子的屁股和褲頭（繫皮帶的話加皮帶）。"""
    def make():
        s = Shape()
        B = BUILDS[build]
        nx, nz = B["neck"]
        top = B["neck_top"]
        s.loft([(top - 0.09, nx + 0.004, nz + 0.004, -0.014), (top + 0.04, nx, nz, -0.008),
                (top + 0.14, nx - 0.006, nz - 0.004, 0.0), (top + 0.18, nx - 0.012, nz - 0.01, 0.004)], skin, seg=14,
               paint=lambda x, y, z: shade(skin, 0.9 if z > 0.02 and y > top + 0.06 else 1.0))
        w = 1.03 if build == "f" else 1.0
        if belt:        # 襯衫紮進褲子：褲頭在襯衫外面
            rows = [(-0.13, 0.0, 0.0, 0, -0.05), (-0.124, 0.07 * w, 0.05, 0, -0.05), (-0.105, 0.128 * w, 0.082, 0, -0.04),
                    (-0.075, 0.16 * w, 0.103, 0, -0.03), (-0.04, 0.174 * w, 0.115, 0, -0.022),
                    (0.0, 0.177 * w, 0.123, 0, -0.012), (0.058, 0.176 * w, 0.124, 0, -0.008),
                    (0.062, 0.0, 0.0, 0, -0.008)]
        else:           # 上衣蓋住褲頭：上面縮進去，才不會從衣服底下穿出來
            rows = [(-0.13, 0.0, 0.0, 0, -0.05), (-0.124, 0.07 * w, 0.05, 0, -0.05), (-0.105, 0.126 * w, 0.08, 0, -0.04),
                    (-0.075, 0.156 * w, 0.1, 0, -0.03), (-0.04, 0.164 * w, 0.108, 0, -0.02),
                    (0.0, 0.158 * w, 0.104, 0, -0.008), (0.05, 0.148 * w, 0.097, 0, -0.004),
                    (0.054, 0.0, 0.0, 0, -0.004)]
        base = len(s.v)
        s.loft(rows, pants, seg=28,
               paint=lambda x, y, z: shade(pants, 0.82 if y > 0.035 else (0.9 if abs(x) < 0.006 and z > 0 else 1.0)))
        # 屁股、胯下往內收的那圈法線朝下，打光會比褲管暗一截（看起來像穿了一件三角褲）→ 法線放平，跟褲管一樣亮
        for i in range(base, len(s.v)):
            x, y, z = s.v[i]
            if y < -0.02:
                nx, ny, nz = s.n[i]
                if math.hypot(nx, nz) > 0.05:
                    l = math.sqrt(nx * nx + nz * nz + (ny * 0.15) ** 2)
                    s.n[i] = (nx / l, ny * 0.15 / l, nz / l)
        if belt:
            s.loft([(0.022, 0.18 * w, 0.129, 0, -0.008), (0.05, 0.179 * w, 0.128, 0, -0.008)], (38, 30, 26), seg=20)
            s.box((0, 0.036, 0.121), (0.036, 0.026, 0.006), (190, 170, 110))
        return s
    return cached(("trunk", skin, pants, build, belt), make)


# ================================================================ 頭、臉
# 頭的水平切片：(y, 半寬, 前緣 z, 後緣 z)（頭的區域座標，實際大小再 ×HEAD_SCALE）。
# 眼睛 y≈0.03（頭頂到下巴的正中間）、鼻子底 -0.033、嘴巴 -0.057、下巴 -0.12。
HEAD = [(0.178, 0.0, -0.006, -0.006), (0.172, 0.04, 0.03, -0.05), (0.16, 0.066, 0.063, -0.084),
        (0.14, 0.084, 0.089, -0.106), (0.112, 0.095, 0.105, -0.12), (0.078, 0.1, 0.113, -0.127),
        (0.042, 0.1, 0.116, -0.128), (0.008, 0.097, 0.115, -0.121), (-0.021, 0.092, 0.113, -0.106),
        (-0.048, 0.084, 0.11, -0.086), (-0.07, 0.074, 0.106, -0.062), (-0.088, 0.061, 0.102, -0.036),
        (-0.103, 0.044, 0.097, -0.012), (-0.114, 0.026, 0.089, 0.014), (-0.12, 0.0, 0.074, 0.044)]
EYE = (0.036, 0.03)          # 眼睛中心 (|x|, y)
MOUTH = -0.057               # 上下唇中間的高度
SCALP = ((0.0, 0.045, -0.006), (0.104, 0.136, 0.124))    # 頭皮近似成橢圓球：中心、半徑（帽子貼在上面）


def _catmull(rows, sub):
    """切片用 Catmull-Rom 補密：輪廓變圓滑，不會一節一節的。"""
    out = []
    n = len(rows)
    for i in range(n - 1):
        p0, p1, p2, p3 = rows[max(i - 1, 0)], rows[i], rows[i + 1], rows[min(i + 2, n - 1)]
        for k in range(sub):
            t = k / sub
            out.append(tuple(0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                    + (3 * b - a - 3 * c + d) * t * t * t) for a, b, c, d in zip(p0, p1, p2, p3)))
    out.append(rows[-1])
    return out


HEAD_FINE = _catmull(HEAD, 2)
HEAD_SEG = 36


def _head_rings():
    return [(y, w, (zf - zb) / 2, 0.0, (zf + zb) / 2) for y, w, zf, zb in HEAD_FINE]


def _head_deform(fem):
    def f(x, y, z):
        w, zf, zb = _lerp_rows(HEAD_FINE, y)
        if w < 1e-6:
            return (x, y, z)
        zc, rz = (zf + zb) / 2, (zf - zb) / 2
        sa, ca = x / w, (z - zc) / rz
        if ca > 0:              # 臉這一半：比較平、往前也收窄一點（蛋形，不是方塊）
            face = _smooth(-0.115, -0.07, y) * _smooth(0.15, 0.1, y)
            e = 2.0 / (2.0 + 0.45 * face)
            x = w * math.copysign(abs(sa) ** e, sa)
            z = zc + rz * ca ** e
            narrow = 0.1 + (0.32 + 0.06 * fem) * _smooth(0.0, -0.098, y)
            x *= 1 - narrow * ca ** 2
            front = _smooth(0.4, 0.85, ca)
            for side in (-1, 1):
                z -= 0.0075 * _gauss(x - side * EYE[0], y - EYE[1], 0.02, 0.012) * front       # 眼窩
                z += (0.0045 - 0.002 * fem) * _gauss(x - side * 0.036, y - 0.058, 0.028, 0.009) * front   # 眉骨
                x += side * 0.004 * _gauss(x - side * 0.078, y + 0.004, 0.02, 0.025) * (x * side > 0)    # 顴骨
            z += 0.005 * _gauss(x, y + 0.045, 0.03, 0.02) * front       # 嘴巴那塊往前
            z -= 0.0028 * _gauss(x, y + 0.074, 0.022, 0.007) * front     # 下唇下面的凹
            z += 0.004 * _gauss(x, y + 0.095, 0.02, 0.012) * front       # 下巴
        return (x, y, z)
    return f


_FZ = {}


def face_z(x, y, build="m"):
    """臉的表面在 (x, y) 的 z（五官、眼鏡、瘀青貼上去的位置）：直接解變形後的那一圈，算過的記起來。"""
    key = (build, round(x, 5), round(y, 5))
    z = _FZ.get(key)
    if z is None:
        w, zf, zb = _lerp_rows(HEAD_FINE, y)
        if w < 1e-6:
            z = zf
        else:
            zc, rz = (zf + zb) / 2, (zf - zb) / 2
            f = _head_deform(build == "f")
            sg = 1.0 if x >= 0 else -1.0
            lo, hi = 0.0, math.pi / 2
            for _ in range(28):
                m = (lo + hi) / 2
                if abs(f(sg * w * math.sin(m), y, zc + rz * math.cos(m))[0]) < abs(x):
                    lo = m
                else:
                    hi = m
            z = f(sg * w * math.sin(lo), y, zc + rz * math.cos(lo))[2]
        _FZ[key] = z
    return z


_FB = {}


def face_bary(x, y, build="m"):
    """(x, y) 正前方落在頭（head_shape 第一塊 loft）的哪個三角形：(三個頂點 index, 三個權重) 或 None。
    鼻子、嘴唇那塊邊緣用它拿頭本身內插出來的法線、顏色，接縫才看不出來。"""
    key = (build, round(x, 5), round(y, 5))
    if key in _FB:
        return _FB[key]
    m = _cache.get(("face_mesh", build))
    if m is None:
        s = Shape()
        s.loft(_head_rings(), (255, 255, 255), seg=HEAD_SEG, deform=_head_deform(build == "f"))
        grid = {}
        for tri in s.t:
            p = [s.v[k] for k in tri]
            if min(q[2] for q in p) < 0.02:
                continue
            for gx in range(math.floor(min(q[0] for q in p) / 0.01), math.floor(max(q[0] for q in p) / 0.01) + 1):
                for gy in range(math.floor(min(q[1] for q in p) / 0.01), math.floor(max(q[1] for q in p) / 0.01) + 1):
                    grid.setdefault((gx, gy), []).append(tri)
        m = _cache[("face_mesh", build)] = (s, grid)
    s, grid = m
    best = None
    for a, b, c in grid.get((math.floor(x / 0.01), math.floor(y / 0.01)), ()):
        p0, p1, p2 = s.v[a], s.v[b], s.v[c]
        d = (p1[1] - p2[1]) * (p0[0] - p2[0]) + (p2[0] - p1[0]) * (p0[1] - p2[1])
        if abs(d) < 1e-14:
            continue
        l0 = ((p1[1] - p2[1]) * (x - p2[0]) + (p2[0] - p1[0]) * (y - p2[1])) / d
        l1 = ((p2[1] - p0[1]) * (x - p2[0]) + (p0[0] - p2[0]) * (y - p2[1])) / d
        l2 = 1 - l0 - l1
        if min(l0, l1, l2) < -1e-9:
            continue
        z = l0 * p0[2] + l1 * p1[2] + l2 * p2[2]
        if best is None or z > best[0]:
            best = (z, (a, b, c), (l0, l1, l2))
    r = _FB[key] = best[1:] if best else None
    return r


def _blend_patch(s, rows, flat, cols, fine, build, inside):
    """貼在臉上的一塊：法線 = 自己的凸起 + 頭本身在那裡內插出來的法線；顏色在邊緣慢慢變成頭本身的顏色。
    rows：真的點；flat：同樣的格子但沒有凸起（算「臉本身」的法線）；fine(i, j) → 0..1 多像自己（邊緣 0）。"""
    ng, nf = Shape.grid_normals(rows), Shape.grid_normals(flat)
    normals, colors = [], []
    for i, row in enumerate(rows):
        nrow, crow = [], []
        for j, p in enumerate(row):
            a, b = _norm(ng[i][j]), _norm(nf[i][j])
            if _dot(b, _sub(p, inside(p))) < 0:
                a, b = _mul(a, -1), _mul(b, -1)
            c = cols[i][j]
            fb = face_bary(p[0], p[1], build)
            if fb:
                (k0, k1, k2), (w0, w1, w2) = fb
                nm = _norm(_add(_add(_mul(s.n[k0], w0), _mul(s.n[k1], w1)), _mul(s.n[k2], w2)))
                a = _add(_sub(a, b), nm)
                cm = [255 * (s.c[k0][q] * w0 + s.c[k1][q] * w1 + s.c[k2][q] * w2) for q in range(3)]
                c = mix(cm, c, fine(i, j))
            nrow.append(_norm(a))
            crow.append(c)
        normals.append(nrow)
        colors.append(crow)
    s.surface(rows, (255, 255, 255), closed=False, colors=colors, normals=normals)


_HP = []


def _head_polar():
    """頭（不含五官）每個高度的一圈，換成「方向 → 離中心軸多遠」的表（頭髮貼頭皮用）。"""
    if not _HP:
        f = _head_deform(False)
        for y, w, zf, zb in sorted(HEAD_FINE):
            zc, rz = (zf + zb) / 2, (zf - zb) / 2
            pts = []
            for k in range(91):
                a = math.pi * k / 90
                px, _, pz = f(w * math.sin(a), y, zc + rz * math.cos(a))
                pts.append((math.atan2(px, pz - zc), math.hypot(px, pz - zc)))
            pts.sort()
            _HP.append((y, zc, pts))
    return _HP


def head_radius(phi, y):
    """頭在高度 y、方向 phi（弧度，0 = 正前方）離中心軸 (0, zc) 多遠 → (半徑, zc)。"""
    t = _head_polar()
    if y <= t[0][0] or y >= t[-1][0]:
        r = t[0] if y <= t[0][0] else t[-1]
        return 0.0, r[1]
    i = 1
    while t[i][0] < y:
        i += 1
    (y0, c0, p0), (y1, c1, p1) = t[i - 1], t[i]
    u = (y - y0) / (y1 - y0)
    phi = abs(phi)

    def at(pts):
        for (a0, r0), (a1, r1) in zip(pts, pts[1:]):
            if a0 <= phi <= a1:
                return r0 + (r1 - r0) * (phi - a0) / ((a1 - a0) or 1)
        return pts[-1][1] if phi > pts[-1][0] else pts[0][1]
    return at(p0) + (at(p1) - at(p0)) * u, c0 + (c1 - c0) * u


def _skin_paint(skin, fem):
    """臉的明暗：臉頰一點血色、眉骨底下和下巴底下暗一點。"""
    blush = mix(skin, (225, 120, 110), 0.35 if fem else 0.2)

    def paint(x, y, z):
        c = skin
        if z > 0.03:
            for side in (-1, 1):
                c = mix(c, blush, 0.5 * _gauss(x - side * 0.058, y + 0.016, 0.028, 0.024))
        k = 1.0 - 0.08 * _smooth(-0.08, -0.115, y)
        k -= 0.05 * _smooth(0.0, -0.1, z) * _smooth(0.02, -0.06, y)
        k -= 0.035 * _gauss(abs(x) - 0.03, y - 0.043, 0.017, 0.008) * (z > 0.06)
        return shade(c, k)
    return paint


def _sunk(fz, h):
    """貼在臉上的一塊（鼻子、嘴唇）的表面：整塊比臉高一點點（邊緣不會跟臉打架出鋸齒），中間再凸起。"""
    return fz + h + 0.0004


def _nose(s, skin, build):
    """鼻子：貼在臉上的高度場（兩邊慢慢融進臉頰，不像水管）：鼻樑、鼻頭、兩邊鼻翼、鼻孔。"""
    nk = 0.93 if build == "f" else 1.0
    fz = lambda x, y: face_z(x, y, build)
    prof = [(0.048, 0.0, 0.0105), (0.04, 0.0009, 0.0102), (0.031, 0.0024, 0.01), (0.02, 0.0048, 0.0104),
            (0.008, 0.0078, 0.0112), (-0.003, 0.0108, 0.0124), (-0.011, 0.0136, 0.0138), (-0.017, 0.0156, 0.015),
            (-0.0215, 0.0166, 0.0156), (-0.0255, 0.0158, 0.0154), (-0.0285, 0.0128, 0.0148),
            (-0.0306, 0.0086, 0.0142), (-0.032, 0.004, 0.0138), (-0.0327, 0.0, 0.0136)]
    ax, ay, arx, ary, ah = 0.0132 * nk, -0.0245, 0.0094 * nk, 0.0082, 0.0078 * nk

    def h(x, y):
        hc, w = _lerp_rows(prof, y)
        t = abs(x) / (w * nk)
        ridge = hc * nk * (1 - t * t) ** 2 if t < 1 else 0.0
        r2 = ((abs(x) - ax) / arx) ** 2 + ((y - ay) / ary) ** 2
        ala = ah * (1 - r2) ** 2 if r2 < 1 else 0.0
        return (ridge ** 4 + ala ** 4) ** 0.25
    sp = _skin_paint(skin, build == "f")
    ts = [math.copysign(abs(t) ** 1.25, t) for t in [i / 9 - 1 for i in range(19)]]
    rows, flat, cols, hs = [], [], [], []
    for y, _, _ in prof:
        row, frow, crow, hrow = [], [], [], []
        wg = (0.0145 + 0.0125 * _smooth(-0.006, -0.017, y)) * nk       # 上面只比鼻樑寬一點，下面包到鼻翼
        for x in [wg * t for t in ts]:
            hh = h(x, y)
            row.append((x, y, _sunk(fz(x, y), hh)))
            frow.append((x, y, _sunk(fz(x, y), 0.0)))
            k = 1.0 + 0.035 * _smooth(0.005, 0.014, hh) * (y > -0.027)                  # 鼻樑、鼻頭亮一點
            k -= 0.12 * _smooth(-0.0265, -0.0315, y) * _smooth(0.0, 0.004, hh)            # 鼻頭底下暗
            r = math.sqrt(((abs(x) - ax) / arx) ** 2 + ((y - ay) / ary) ** 2)
            k -= 0.09 * _gauss(r - 1.0, 0, 0.22, 1) * (abs(x) > ax) * (y < -0.017)       # 鼻翼和臉頰之間的溝
            crow.append(shade(sp(x, y, fz(x, y)), k))
            hrow.append(hh)
        rows.append(row)
        flat.append(frow)
        cols.append(crow)
        hs.append(hrow)
    _blend_patch(s, rows, flat, cols, lambda i, j: _smooth(0.0, 0.004, hs[i][j]), build,
                 inside=lambda p: (p[0] * 0.5, p[1], p[2] - 0.05))
    for side in (-1, 1):            # 鼻孔
        x, y = side * 0.0062 * nk, -0.0312
        s.ellipsoid((x, y, _sunk(fz(x, y), h(x, y)) - 0.0004), (0.0034 * nk, 0.0014, 0.0026), (104, 64, 58),
                    seg=8, rings=4, rot=(-25, 0, side * -15))


def _mouth(s, skin, build):
    """嘴巴：貼在臉上的一塊，上唇有唇峰、下唇比較厚、中間一條嘴縫。"""
    fem = build == "f"
    fz = lambda x, y: face_z(x, y, build)
    my = MOUTH
    half = 0.0265 if fem else 0.0285
    lip = mix(skin, (192, 88, 90) if fem else (168, 96, 90), 0.52 if fem else 0.36)
    hl = 0.0094 if fem else 0.0084
    sp = _skin_paint(skin, fem)

    def ym(x):                         # 嘴縫
        return my + 0.0005 * (1 - (min(abs(x) / half, 1.0)) ** 2)

    def yu(x):                         # 上唇的唇線：中間微凹（唇峰）
        t = min(abs(x) / half, 1.0)
        return ym(x) + 0.0066 * (1 - t ** 2.4) ** 0.6 - 0.0011 * _gauss(x, 0, 0.0042, 1)

    def yl(x):
        t = min(abs(x) / (half * 0.86), 1.0)
        return ym(x) - hl * (1 - t * t) ** 0.75

    def inside(x, y):                  # 0..1：在嘴唇範圍裡多深（邊緣柔一點）
        a = _smooth(0.0, 0.0011, yu(x) - y) * _smooth(0.0, 0.0011, y - yl(x))
        return a * _smooth(half, half - 0.0022, abs(x))

    def h(x, y):
        out = 0.0
        t = min(abs(x) / half, 1.0)
        m = ym(x)
        if m <= y <= yu(x):
            u = (y - m) / max(yu(x) - m, 1e-6)
            out = 0.0024 * math.sqrt(max(4 * u * (1 - u), 0.0)) * (1 - t ** 4)
        elif yl(x) <= y < m:
            v = (m - y) / max(m - yl(x), 1e-6)
            out = (0.0031 if fem else 0.0027) * math.sqrt(max(4 * v * (1 - v), 0.0)) * (1 - t ** 4)
        out += 0.0007 * inside(x, y)
        return out
    xs = [0.036 * math.copysign(abs(t) ** 1.1, t) for t in [i / 12 - 1 for i in range(25)]]
    ys = [-0.034, -0.0375, -0.041, -0.0445, -0.0475] + [my + d for d in (
        0.0074, 0.0062, 0.005, 0.0037, 0.0024, 0.0013, 0.0005, -0.0002, -0.001, -0.0022, -0.0038, -0.0055, -0.0072,
        -0.0088, -0.0102, -0.0118, -0.0138, -0.016)]
    rows, flat, cols, fw = [], [], [], []
    for y in ys:
        row, frow, crow, wrow = [], [], [], []
        for x in xs:
            row.append((x, y, _sunk(fz(x, y), h(x, y))))
            frow.append((x, y, _sunk(fz(x, y), 0.0)))
            w = inside(x, y)
            c = mix(sp(x, y, fz(x, y)), shade(lip, 0.92 if y > ym(x) else 1.04), w)
            sh = _gauss(y - (yl(x) - 0.0026), 0, 0.0026, 1) * (abs(x) < half * 0.8) * (y < yl(x))
            crow.append(shade(c, 1.0 - 0.1 * sh))
            wrow.append(max(w, sh, _smooth(half + 0.004, half - 0.002, abs(x)) * _smooth(yl(x) - 0.006, yl(x), y)
                            * _smooth(yu(x) + 0.004, yu(x), y)))
        rows.append(row)
        flat.append(frow)
        cols.append(crow)
        fw.append(wrow)
    _blend_patch(s, rows, flat, cols, lambda i, j: fw[i][j], build,
                 inside=lambda p: (p[0] * 0.5, p[1], p[2] - 0.05))
    pts = [(x, ym(x), _sunk(fz(x, ym(x)), h(x, ym(x))) + 0.0005) for x in [half * (i / 5 - 1) * 0.97 for i in range(11)]]
    s.path(pts, 0.00075, (104, 56, 54), seg=5, flat=0.6)                                    # 嘴縫


def head_shape(skin, brow=(40, 32, 28), build="m"):
    """頭：蛋形的頭、耳朵；臉上有眼白、黑眼珠、眼線、眉毛、鼻子、嘴唇。"""
    def make():
        s = Shape()
        fem = build == "f"
        fz = lambda x, y: face_z(x, y, build)
        s.loft(_head_rings(), skin, seg=HEAD_SEG, deform=_head_deform(fem), paint=_skin_paint(skin, fem))
        # ↑ 一定要第一個加：鼻子、嘴唇用 face_bary() 拿這塊 loft 的頂點（index 從 0 開始）
        for side in (-1, 1):            # 耳朵：外圈 + 比較暗的耳窩
            s.ellipsoid((side * 0.099, 0.014, -0.016), (0.012, 0.04, 0.023), shade(skin, 0.97), seg=10, rings=7,
                        rot=(-8, side * -14, side * -6))
            s.ellipsoid((side * 0.106, 0.009, -0.012), (0.0055, 0.021, 0.013), shade(skin, 0.8), seg=8, rings=5,
                        rot=(-8, side * -14, side * -6))
        dark = (40, 30, 28)
        bcol = mix(brow, skin, 0.22)
        for side in (-1, 1):
            ex, ey = side * EYE[0], EYE[1]
            z = fz(ex, ey)
            yaw = side * 16
            s.ellipsoid((ex, ey, z + 0.0012), (0.0185, 0.0068, 0.0032), (226, 222, 216), seg=14, rings=6,
                        rot=(0, yaw, 0))                                                    # 眼白
            s.ellipsoid((ex + side * 0.0008, ey - 0.0004, z + 0.0036), (0.0072, 0.0068, 0.0016), (62, 42, 32),
                        seg=12, rings=5)                                                    # 黑眼珠（深棕）
            s.ellipsoid((ex + side * 0.0008, ey - 0.0004, z + 0.0049), (0.0032, 0.0032, 0.001), (16, 12, 12),
                        seg=10, rings=4)
            s.ellipsoid((ex - 0.0022, ey + 0.002, z + 0.0058), (0.0016, 0.0016, 0.0007), (255, 255, 255), seg=6,
                        rings=3)                                                            # 反光
            lid = [(-0.0195, -0.0008), (-0.0115, 0.0042), (-0.002, 0.006), (0.008, 0.0055), (0.0172, 0.0018),
                   (0.0222, 0.0036 if fem else 0.0022)]
            pts = [(ex + side * dx, ey + dy, fz(ex + side * dx, ey + dy) + 0.0038 - 0.002 * abs(dx) / 0.02)
                   for dx, dy in lid]
            s.path(pts, [0.0011, 0.002, 0.0025, 0.0025, 0.002, 0.0009 if fem else 0.0006], dark, seg=6,
                   flat=0.55)                                                               # 上眼皮的線（蓋住黑眼珠上緣）
            low = [(-0.017, -0.0024), (-0.004, -0.0068), (0.008, -0.0064), (0.018, -0.002)]
            pts = [(ex + side * dx, ey + dy, fz(ex + side * dx, ey + dy) + 0.0026) for dx, dy in low]
            s.path(pts, 0.0007, shade(skin, 0.74), seg=5, flat=0.6)                         # 下眼瞼
            if fem:
                crease = [(-0.011, 0.0092), (-0.002, 0.0114), (0.01, 0.0104), (0.018, 0.0066)]
                pts = [(ex + side * dx, ey + dy, fz(ex + side * dx, ey + dy) + 0.001) for dx, dy in crease]
                s.path(pts, 0.0005, shade(skin, 0.86), seg=5, flat=0.5)                     # 淡淡的雙眼皮
            arch = 0.004 if fem else 0.0015
            bpts = [(0.012, 0.051), (0.024, 0.0565 + arch * 0.5), (0.04, 0.059 + arch), (0.055, 0.0565 + arch * 0.4),
                    (0.064, 0.0515)]
            pts = [(side * bx, by, fz(side * bx, by) + 0.0015) for bx, by in bpts]
            br = [0.0024, 0.0027, 0.0023, 0.0016, 0.0008] if fem else [0.0034, 0.0037, 0.0032, 0.0023, 0.0011]
            s.path(pts, br, bcol, seg=7, flat=0.42)                                        # 眉毛
        _nose(s, skin, build)
        _mouth(s, skin, build)
        return s
    return cached(("head", skin, brow, build), make)


def lid_shape(skin, build="m"):
    """眨眼：蓋住眼睛的眼皮（平常關掉，眨眼時開 0.1 秒）。"""
    def make():
        s = Shape()
        for side in (-1, 1):
            ex, ey = side * EYE[0], EYE[1]
            z = face_z(ex, ey, build)
            s.ellipsoid((ex, ey + 0.0008, z + 0.0028), (0.0205, 0.0088, 0.0052), shade(skin, 0.96), seg=12, rings=6,
                        rot=(0, side * 16, 0))
            pts = [(ex + side * dx, ey - 0.0042 + dy, face_z(ex + side * dx, ey, build) + 0.0074)
                   for dx, dy in ((-0.018, 0.002), (0.0, -0.0006), (0.018, 0.0016))]
            s.path(pts, 0.0012, (40, 30, 28), seg=5, flat=0.6)
        return s
    return cached(("lids", skin, build), make)


# ================================================================ 頭髮
def _scalp(th, ph, d=0.0):
    """頭皮橢圓球上的一點：th = 從正面往右轉幾度，ph = 從頭頂往下幾度，d = 離頭皮多高（帽子用）。"""
    (cx, cy, cz), (a, b, c) = SCALP
    t, p = math.radians(th), math.radians(ph)
    return (cx + (a + d) * math.sin(p) * math.sin(t), cy + (b + d) * math.cos(p), cz + (c + d) * math.sin(p) * math.cos(t))


def _hair_base(th, ph, d=0.0):
    """頭髮貼的點：方向照頭皮橢圓球，但半徑換成真的頭（額頭兩邊比橢圓球鼓、後頸比較瘦），再往外 d。"""
    (cx, cy, cz), (a, b, c) = SCALP
    P = _scalp(th, ph)
    n = _norm(((P[0] - cx) / (a * a), (P[1] - cy) / (b * b), (P[2] - cz) / (c * c)))
    y = P[1]
    w = _smooth(0.168, 0.15, y)
    if w > 0:
        _, zf, zb = _lerp_rows(HEAD_FINE, y)
        zc = (zf + zb) / 2
        phi = math.atan2(P[0], P[2] - zc)
        r0 = math.hypot(P[0], P[2] - zc)
        rh, zc = head_radius(phi, y)
        r = r0 + (rh - r0) * w
        P = (math.sin(phi) * r, y, zc + math.cos(phi) * r)
    return (P[0] + n[0] * d, P[1] + n[1] * d, P[2] + n[2] * d)


def hairline(th):
    """髮際線：每個方向從頭頂往下幾度（額頭 55°、鬢角、耳朵上面、後頸）。"""
    a = abs((th + 180) % 360 - 180)
    return _lerp_rows([(0, 55), (35, 60), (60, 70), (85, 86), (120, 104), (150, 114), (180, 117)], a)[0]


def _cap_line(th, kind):
    """帽子邊緣（從頭頂往下幾度）：棒球帽在額頭和耳朵上面；毛帽拉到眉毛、蓋住耳朵。"""
    a = abs((th + 180) % 360 - 180)
    if kind == "beanie":
        return _lerp_rows([(0, 70), (60, 80), (90, 96), (140, 104), (180, 106)], a)[0]
    return _lerp_rows([(0, 64), (60, 74), (90, 83), (140, 92), (180, 96)], a)[0]


HAIR_STYLES = ("short", "side", "bangs", "long", "bun", "ponytail", "bob")
HAIR_VOL = dict(short=0.011, side=0.014, bangs=0.016, long=0.013, bun=0.0045, ponytail=0.0045, bob=0.015)
HAIR_PART = dict(side=28, long=20)          # 旁分的分線在哪個方向


def _rnd(k):
    """固定的假亂數：同一個 k 永遠一樣（不用 hash()，那個每次執行都不同）。"""
    v = math.sin(k * 12.9898 + 78.233) * 43758.5453
    return v - math.floor(v)


def _notch(th, depth, period, seed=0):
    """髮尾一撮一撮：每 period 度一撮、中間最長，長短有點亂。"""
    u = (th + 720) / period
    k = math.floor(u)
    f = u - k
    return depth * (0.5 + _rnd(k + seed * 31)) * (1 - abs(2 * f - 1)) ** 1.3


def _hair_end(style, th):
    """每條經線的頭髮在頭皮上到哪裡（從頭頂往下幾度），會垂下來的話再給垂到哪個 y。"""
    a = abs((th + 180) % 360 - 180)
    hl = hairline(th)
    if style == "short":
        return hl + 6 - 4.5 * _smooth(40, 78, a) + _notch(th, 3.0 if a < 75 else 1.0, 12, 1), None
    if style == "side":
        return hl + 3 + 13 * _smooth(12, -42, th) * _smooth(85, 60, a) + _notch(th, 3.0 if a < 75 else 1.0, 12, 2), None
    if style in ("bangs", "bob"):
        fr = 79 + 9 * min(a / 62, 1.0) ** 2 + _notch(th, 4.0, 10, 3)
        if style == "bob" and a >= 56:          # 最前面幾條從太陽穴就開始垂，貼著臉頰（不會一片斜斜的）
            return (fr + (96 - fr) * _smooth(56, 74, a),
                    -0.07 - 0.014 * _smooth(90, 180, a) + 0.006 * (_rnd(math.floor((th + 720) / 8)) - 0.5))
        if a < 62:
            return fr, None
        return fr + (hl + 3 + _notch(th, 1.2, 14, 4) - fr) * _smooth(62, 88, a), None
    if style == "long":
        fr = hl + 4 + 15 * _smooth(8, -38, th)
        if a >= 50:
            return (fr + (96 - fr) * _smooth(50, 74, a),
                    -0.15 - 0.01 * _smooth(50, 72, a) - 0.2 * _smooth(105, 150, a)
                    + 0.014 * (_rnd(math.floor((th + 720) / 8) + 5) - 0.5))
        return fr + _notch(th, 2.5, 12, 5), None
    return hl + 0.6, None                   # 綁起來：剛好到髮際線


# 背上（含外套的厚度）在每個高度的 z（頭的區域座標）：長髮垂下來貼著背，不穿進身體
_BACK = [(-0.115, -0.1), (-0.162, -0.114), (-0.203, -0.14), (-0.231, -0.158), (-0.263, -0.171), (-0.308, -0.177),
         (-0.385, -0.183), (-0.474, -0.186)]


def hair_shape(style="short", hat=None):
    """頭髮（白色、用 Entity.color 染）：一整片貼著頭的髮殼（有厚度、一撮撮的尖、髮流的深淺），
    上面再鋪幾撮扁扁的髮束；長髮、鮑伯頭從頭皮一路垂下來，有內外兩面。
    hat：戴棒球帽／毛帽時，帽子蓋住的地方壓扁、只留帽緣底下露出來的頭髮。"""
    def make():
        s = Shape()
        rng = random.Random(sum(map(ord, style)) * 7919 + (7 if hat else 0))
        white = (255, 255, 255)
        vol = HAIR_VOL[style]
        rim = (lambda th: _cap_line(th, hat)) if hat else None
        hang = style in ("bob", "long")
        thetas = [-180 + 8 * i for i in range(11)] + [-96 + 4 * i for i in range(48)] + [96 + 8 * i for i in range(11)]
        NS, NH = 13, (8 if hang else 1)
        part = HAIR_PART.get(style)
        ends = {th: _hair_end(style, th) for th in thetas}

        def d_of(th, ph, e, j=0):
            """髮殼離頭皮多厚：頭頂蓬、往髮尾變薄；瀏海、垂下來的頭髮髮尾還有一點厚度。"""
            t = min(ph / e, 1.0)
            a = abs((th + 180) % 360 - 180)
            d = vol * (1 - t ** 2.4) + 0.0015
            if style in ("short", "side"):
                d += 0.004 * (1 - t) * _smooth(80, 30, a)
            if style == "side":
                d += 0.004 * _smooth(30, -30, th) * (1 - t)
            if e > hairline(th) + 3:                 # 蓋在額頭上的瀏海
                d += 0.0032 * _smooth(0.55, 1.0, t)
            d *= 1 + 0.16 * (_rnd(j * 3 + 1) - 0.5) * _smooth(0.15, 0.6, t)
            if hat and ph < rim(th) + 5:
                d = min(d, 0.0025)
            return d

        outer, inner, cols = [], [], []
        for j, th in enumerate(thetas):
            a = abs((th + 180) % 360 - 180)
            e, y_end = ends[th]
            streak = 0.17 * (_rnd(j * 7 + 3) - 0.5) + 0.05 * math.sin(j * 1.7)     # 12/18 視覺升級：髮束深淺更明顯
            sheen = 0.07 + 0.11 * _rnd(j * 5 + 11)
            col_o, col_i, col_c = [], [], []
            for i in range(NS):
                t = i / (NS - 1)
                ph = e * t ** 0.85
                d = d_of(th, ph, e, j)
                p = _hair_base(th, ph, d)
                col_o.append(p)
                col_i.append(_hair_base(th, ph, max(d - 0.008, 0.0)))
                k = 0.84 + streak + sheen * _gauss(ph - 40, 0, 13, 1) - 0.12 * _smooth(0.6, 1.0, t)
                if part is not None and abs(th - part) < 2.5 and ph < hairline(th) - 6:
                    k = 0.5                                                      # 分線看得到頭皮
                col_c.append(k)
            last = col_o[-1]
            if y_end is None:                     # 髮尾往下收到頭皮上（瀏海的厚度）
                tip = _hair_base(th, e, 0.0006)
                for k in range(NH):
                    col_o.append(tip)
                    col_i.append(_hair_base(th, e, 0.0))
                    col_c.append(0.62)
            else:
                zc0 = (_lerp_rows(HEAD_FINE, last[1])[1] + _lerp_rows(HEAD_FINE, last[1])[2]) / 2
                vx, vz = last[0], last[2] - zc0
                r0 = math.hypot(vx, vz)
                ux, uz = vx / r0, vz / r0
                tk = 0.012 if style == "bob" else 0.009
                for k in range(1, NH + 1):
                    u = k / NH
                    y = last[1] + (y_end - last[1]) * u
                    if style == "bob":
                        dr = 0.011 * math.sin(math.pi * min(u / 0.7, 1.0) * 0.5) - 0.017 * _smooth(0.7, 1.0, u)
                        y += 0.006 * _smooth(0.8, 1.0, u)
                    else:
                        dr = 0.01 * math.sin(math.pi * min(u / 0.5, 1.0) * 0.5) + 0.01 * _smooth(0.5, 1.0, u) * _smooth(60, 100, a)
                    r = r0 + dr
                    if 50 < a < 128 and -0.05 < y < 0.07:                       # 蓋住耳朵
                        r = max(r, 0.124 * _smooth(50, 70, a) + r0 * (1 - _smooth(50, 70, a)))
                    if a < 80:                                                  # 不要穿進臉頰
                        rh, zh = head_radius(math.atan2(ux, uz), y)
                        r = max(r, rh + 0.008 + (zh - zc0) * uz)
                    x, z = ux * r, zc0 + uz * r
                    if a > 100:                                                 # 背後：貼著背垂下來
                        z = min(z, _lerp_rows(_BACK, y)[0] - 0.008 * _smooth(100, 140, a))
                    col_o.append((x, y, z))
                    tki = tk * (1 - 0.6 * _smooth(0.75, 1.0, u))
                    col_i.append((x - ux * tki, y, z - uz * tki))
                    col_c.append(0.84 + streak - 0.1 * u)
            outer.append(col_o)
            inner.append(col_i)
            cols.append(col_c)
        # 經線一條條 → surface 要「一列一列」：轉置
        n = len(outer[0])
        rows_o = [[outer[j][i] for j in range(len(thetas))] for i in range(n)]
        cols_o = [[shade(white, cols[j][i]) for j in range(len(thetas))] for i in range(n)]
        (cx, cy, cz), _ = SCALP
        s.surface(rows_o, white, closed=True, inside=lambda p: (0.0, min(p[1], cy) - 0.02, cz), colors=cols_o)
        if hang:                                  # 垂下來的那段：內面 + 髮尾的厚度
            start = NS - 2
            rows_i = [[inner[j][i] for j in range(len(thetas))] for i in range(start, n)]
            s.surface(rows_i, shade(white, 0.55), closed=True,
                      inside=lambda p: (p[0] * 1.6, p[1], cz + (p[2] - cz) * 1.6))
            s.surface([rows_o[-1], rows_i[-1]], shade(white, 0.5), closed=True,
                      inside=lambda p: (p[0] * 0.9, p[1] + 0.05, cz + (p[2] - cz) * 0.9))

        def lock(pts, r0, flat=0.32, tone=None, tip=0.55):
            """一撮扁扁的髮束：pts 是 ("s", th, ph, 高出髮殼多少) 或 3D 點；根部粗、尾巴收。"""
            k = tone if tone is not None else 0.86 + 0.16 * rng.random()
            pp = []
            for p in pts:
                if len(p) == 4:
                    _, th, ph, lift = p
                    if hat and ph < rim(th) - 2:
                        continue
                    e, _ = _hair_end(style, th)
                    pp.append(_hair_base(th, ph, d_of(th, min(ph, e), e) + lift))
                else:
                    pp.append(p)
            if len(pp) < 2:
                return
            m = len(pp)
            radii = [r0 * (1 - (1 - tip) * (i / (m - 1)) ** 1.6) for i in range(m)]
            s.path(pp, radii, shade(white, min(k, 1.0)), seg=6, flat=flat,
                   up=lambda p: _norm(_sub(p, (cx, cy - 0.02, cz))))

        def flow(th0, ph0, th1, ph1, n=6, lift=0.0018, bulge=0.002):
            return [("s", th0 + (th1 - th0) * i / (n - 1), ph0 + (ph1 - ph0) * i / (n - 1),
                     lift + bulge * math.sin(math.pi * i / (n - 1))) for i in range(n)]
        if hat:
            pass                                  # 戴帽子：頭頂的髮束都被蓋住，不用鋪
        elif style in ("short", "side", "bangs", "bob"):
            for i in range(11):                   # 頭頂往前梳的幾撮
                if style == "side":
                    th0 = part + rng.uniform(-3, 3)
                    th1 = part - 20 - 110 * i / 10 + rng.uniform(-5, 5)
                    ph0 = 8 + 28 * i / 10
                else:
                    th1 = -66 + 132 * i / 10 + rng.uniform(-5, 5)
                    th0 = th1 * 0.5
                    ph0 = 10 + rng.uniform(0, 8)
                e, _ = _hair_end(style, th1)
                lock(flow(th0, ph0, th1, e - 5 - rng.uniform(0, 4)), 0.016 + rng.uniform(0, 0.005))
        elif style == "long":
            for i in range(5):                    # 從分線往兩邊撥
                th1 = (-58 + 26 * i) if i < 3 else (40 + 22 * (i - 3))
                e, _ = _hair_end(style, th1)
                ph1 = min(e, 96) - 8
                lock(flow(part + rng.uniform(-2, 2), 10, th1 + rng.uniform(-4, 4), ph1, lift=0.0012, bulge=0.0015),
                     0.018, flat=0.22)
        if style in ("bun", "ponytail"):          # 綁起來：往後梳的髮束（從後面繞，不會穿過額頭）+ 髮髻／馬尾
            for i in range(18 if not hat else 0):
                th = -100 + 200 * i / 17 + rng.uniform(-3, 3)
                th1 = (180 if th >= 0 else -180) + th * 0.15
                lock(flow(th, hairline(th) - 3, th1, 52, n=7, lift=0.0012, bulge=0.002), 0.016, tip=0.8)
            for side in (-1, 1):                  # 耳朵前面垂下來的兩小撮
                p0 = _hair_base(side * 74, 70, 0.002)
                lock([p0, _hair_base(side * 78, 86, 0.004), (side * 0.104, 0.012, 0.05), (side * 0.101, -0.018, 0.047)],
                     0.0085, flat=0.45, tip=0.35)
            bc = _hair_base(180, 88 if hat else 50, 0.004)
            if style == "bun":
                c0 = (bc[0], bc[1] + 0.004, bc[2] - 0.03)
                s.ellipsoid(c0, (0.042, 0.036, 0.034), white, seg=14, rings=8,
                            paint=lambda x, y, z: shade(white, 0.82 + 0.1 * math.sin(math.atan2(y - c0[1], x) * 5)))
                for k in range(4):                # 髮髻：幾撮繞起來
                    a0 = k * 90
                    pts = [(c0[0] + 0.036 * math.cos(math.radians(a0 + t)), c0[1] + 0.031 * math.sin(math.radians(a0 + t)),
                            c0[2] - 0.026 + 0.008 * math.sin(math.radians(t * 2))) for t in range(0, 200, 40)]
                    lock(pts, 0.014, flat=0.6, tip=0.5)
                s.loft([(-0.006, 0.02, 0.02), (0.006, 0.02, 0.02)], shade(white, 0.3), seg=10,
                       at=(bc[0], bc[1], bc[2] - 0.004), rot=(70, 0, 0))
            else:                                 # 馬尾：綁帶 + 一大把往後往下、髮尾收細
                s.loft([(-0.008, 0.019, 0.019), (0.008, 0.019, 0.019)], shade(white, 0.28), seg=10,
                       at=(bc[0], bc[1] - 0.004, bc[2] - 0.004), rot=(70, 0, 0))
                pts = [(bc[0], bc[1] - 0.006, bc[2] - 0.012), (bc[0], bc[1] - 0.035, bc[2] - 0.042),
                       (bc[0], bc[1] - 0.1, bc[2] - 0.062), (bc[0], bc[1] - 0.18, bc[2] - 0.06),
                       (bc[0], bc[1] - 0.25, bc[2] - 0.048), (bc[0], bc[1] - 0.29, bc[2] - 0.04)]
                s.path(pts, [0.02, 0.028, 0.027, 0.022, 0.014, 0.005], white, seg=12, flat=0.78, up=(0, 0, 1),
                       paint=lambda x, y, z: shade(white, 0.8 + 0.08 * math.sin((x - bc[0]) * 420)
                                                   - 0.08 * _smooth(bc[1] - 0.15, bc[1] - 0.29, y)))
        return s
    return cached(("hair", style, hat), make)


def glasses_shape(build="m"):
    """細框眼鏡（另外一塊，可以每局換戴不戴）：圓角方框、鼻橋、鏡腳掛到耳朵。"""
    def make():
        s = Shape()
        g = (28, 28, 32)
        ex, ey = EYE
        z = face_z(ex, ey, build) + 0.02
        w, h, r = 0.025, 0.017, 0.006
        for side in (-1, 1):
            cx = side * (ex + 0.002)
            pts = []
            for a in range(0, 361, 20):
                t = math.radians(a)
                c, si = math.cos(t), math.sin(t)
                px = cx + (w - r) * (1 if c > 0 else -1) * min(1.0, abs(c) * 3) + r * c
                py = ey - 0.001 + (h - r) * (1 if si > 0 else -1) * min(1.0, abs(si) * 3) + r * si
                pts.append((px, py, z - 0.004 * abs(px - side * 0.012) / 0.04 * (px * side > 0)))
            s.path(pts, 0.0022, g, seg=5, flat=1.0, caps=False)
            tx = side * (ex + w + 0.003)
            s.path([(tx, ey + 0.01, z - 0.004), (side * 0.099, ey + 0.014, 0.03), (side * 0.106, ey + 0.016, -0.02),
                    (side * 0.108, ey + 0.004, -0.045)], 0.0022, g, seg=5)
        s.path([(-0.012, ey + 0.009, z + 0.001), (0.0, ey + 0.012, z + 0.003), (0.012, ey + 0.009, z + 0.001)], 0.002, g,
               seg=5)
        return s
    return cached(("glasses", build), make)


# 被痛扁的傷（使用者：扁室友時加細節，例如瘀青）：越打越多，照順序一塊一塊加上去
def _bruise_list():
    def eye(side):
        def f(s):
            ex, ey = side * EYE[0], EYE[1]
            z = face_z(ex, ey)
            s.ellipsoid((ex, ey - 0.002, z + 0.0006), (0.028, 0.022, 0.003), (98, 58, 112), seg=14, rings=6,
                        rot=(0, side * 16, 0))
            s.ellipsoid((ex, ey + 0.004, z + 0.0055), (0.02, 0.0075, 0.006), (150, 96, 120), seg=12, rings=6,
                        rot=(0, side * 16, 0))                                      # 腫起來半閉的眼皮
        return f

    def spot(x, y, r, col, out=0.0015):
        return lambda s: s.ellipsoid((x, y, face_z(x, y) + out), (r, r * 0.85, 0.004), col, seg=12, rings=6,
                                     rot=(0, math.degrees(math.atan2(x, 0.1)) * 0.6, 0))

    def nose(s):
        s.ellipsoid((0, -0.02, face_z(0, -0.02) + 0.03), (0.015, 0.014, 0.012), (205, 75, 75), seg=10, rings=6)
        s.path([(0.006, -0.037, face_z(0.006, -0.037) + 0.012), (0.007, -0.045, face_z(0.007, -0.045) + 0.006),
                (0.008, -0.056, face_z(0.008, -0.056) + 0.004)], 0.0022, (170, 22, 28), seg=5, flat=0.6)

    def plaster(s):
        z = face_z(0.05, 0.088) + 0.002
        s.box((0.05, 0.088, z), (0.05, 0.016, 0.004), (235, 205, 170), rot=(0, 25, 30))
        s.box((0.05, 0.088, z), (0.016, 0.05, 0.004), (235, 205, 170), rot=(0, 25, 30))
    return [("eye_l", eye(-1)), ("cheek_r", spot(0.06, -0.022, 0.022, (150, 72, 92))),
            ("bump", lambda s: s.ellipsoid((0.03, 0.1, face_z(0.03, 0.1) - 0.006), (0.026, 0.026, 0.02),
                                           (236, 142, 126), seg=12, rings=7)),
            ("nose", nose), ("eye_r", eye(1)), ("lip", spot(-0.01, -0.07, 0.012, (178, 52, 62), out=0.006)),
            ("cheek_l", spot(-0.064, -0.026, 0.02, (122, 72, 122))), ("plaster", plaster)]


BRUISES = _bruise_list()


def bruise_shape(i):
    def make():
        s = Shape()
        BRUISES[i][1](s)
        return s
    return cached(("bruise", i), make)


def bandage_shape():
    """被揍過的室友：頭上一圈繃帶，臉上一塊 OK 繃。"""
    def make():
        s = Shape()
        rows = []
        for y in (0.07, 0.076, 0.124, 0.13):
            w, zf, zb = _lerp_rows(HEAD, y)
            e = 0.012 if 0.075 < y < 0.125 else 0.009
            rows.append((y, w + e + 0.006, (zf - zb) / 2 + e, 0.0, (zf + zb) / 2))
        s.loft(rows, (245, 245, 242), seg=22)
        z = face_z(0.065, 0.0) + 0.002
        s.box((0.065, 0.0, z), (0.045, 0.016, 0.006), (235, 195, 170), rot=(0, 28, 30))
        s.box((0.065, 0.0, z), (0.045, 0.016, 0.006), (235, 195, 170), rot=(0, 28, -30))
        return s
    return cached(("bandage",), make)


# ================================================================ 手
def hand_shape(skin, side=-1, build="m"):
    """手：手腕、手掌、四根微彎的手指、大拇指在前面，掌心朝身體（自然垂下的樣子）。"""
    def make():
        s = Shape()
        k = 0.9 if build == "f" else 1.0
        cd = -side                     # 手指往這個 x 方向彎（掌心那邊）
        palm_col = mix(skin, (245, 205, 190), 0.25)
        s.loft([(-0.235, 0.027 * k, 0.029 * k), (-0.258, 0.024 * k, 0.031 * k)], skin, seg=12)
        rows = [(-0.25, 0.022, 0.031), (-0.275, 0.019, 0.037), (-0.305, 0.0165, 0.041), (-0.33, 0.0145, 0.042),
                (-0.342, 0.0125, 0.04), (-0.35, 0.0, 0.0)]
        rows = [(-0.25 + (y + 0.25) * k, rx * k, rz * k, -cd * 0.001, 0.002) for y, rx, rz in rows]
        s.loft(rows, skin, seg=14, paint=lambda x, y, z: palm_col if x * cd > 0.006 * k else skin)
        s.ellipsoid((cd * 0.007 * k, -0.288 * k + 0.0, 0.024 * k), (0.011 * k, 0.022 * k, 0.014 * k), palm_col,
                    seg=10, rings=6)                                                           # 大拇指根部的肉
        fingers = [(0.026, (0.036, 0.022, 0.018), (24, 40, 28), 0.0086, 2),      # 食指（放鬆時手指自然捲起來、越外面彎越多）
                   (0.0092, (0.039, 0.025, 0.02), (28, 44, 30), 0.0088, 0.3),   # 中指
                   (-0.0075, (0.037, 0.023, 0.019), (32, 48, 30), 0.0083, -1.5),  # 無名指
                   (-0.023, (0.029, 0.018, 0.016), (36, 52, 30), 0.0072, -3.5)]  # 小指
        for z0, lens, bends, r, splay in fingers:
            p = (-cd * 0.001, -0.332 * k, z0 * k)
            pts, radii = [p], [r * k]
            ang = 0.0
            sp = math.radians(splay)
            for L, b in zip(lens, bends):
                ang += math.radians(b)
                for half in (0.5, 1.0):
                    d = (cd * math.sin(ang), -math.cos(ang) * math.cos(sp), math.sin(sp) * math.cos(ang))
                    p = _add(p, _mul(d, L * 0.5 * k))
                    pts.append(p)
                    radii.append(r * k * (1 - 0.22 * len(pts) / 7))
            s.path(pts, radii, skin, seg=7, up=(cd, 0, 0), flat=0.88)
        d0 = _norm((cd * 0.35, -0.7, 0.62))
        p0 = (cd * 0.01 * k, -0.272 * k, 0.03 * k)
        p1 = _add(p0, _mul(d0, 0.034 * k))
        d1 = _norm(_add(d0, (cd * 0.25, -0.15, -0.05)))
        p2 = _add(p1, _mul(d1, 0.027 * k))
        s.path([p0, _add(p0, _mul(d0, 0.017 * k)), p1, _add(p1, _mul(d1, 0.014 * k)), p2],
               [0.0115 * k, 0.0108 * k, 0.0098 * k, 0.009 * k, 0.0082 * k], skin, seg=7, flat=0.85)   # 大拇指
        return s
    return cached(("hand", skin, side, build), make)


# ================================================================ 配件
def cap_shape(col):
    """棒球帽：六片縫線、頂上的扣子、有弧度的帽簷；後面和兩邊露出頭髮。"""
    def make():
        s = Shape()
        dark = shade(col, 0.72)
        n_th, n_ph = 30, 8
        rows = []
        for i in range(n_ph + 1):
            row = []
            for j in range(n_th):
                th = 360 * j / n_th
                ph = _cap_line(th, "cap") * i / n_ph
                row.append(_scalp(th, ph, 0.016 + 0.006 * (1 - i / n_ph)))
            rows.append(row)
        (cx, cy, cz), _ = SCALP

        def seams(x, y, z):
            a = math.degrees(math.atan2(x, z - cz)) % 60
            return dark if (a < 2.2 or a > 57.8) and y > cy + 0.02 else col
        s.surface(rows, col, inside=lambda p: (cx, cy - 0.02, cz), paint=seams)
        top = _scalp(0, 0, 0.022)
        s.ellipsoid(top, (0.011, 0.006, 0.011), dark, seg=8, rings=4)
        rows = []                       # 帽簷：半圓形往前伸、往下斜一點、兩邊稍微彎下來
        for i in range(6):
            u = i / 5
            row = []
            for j in range(15):
                th = -72 + 144 * j / 14
                base = _scalp(th, _cap_line(th, "cap"), 0.017)
                q = max(0.0, 1 - (th / 74) ** 2) ** 0.5
                out = 0.092 * u * q
                t = math.radians(th)
                row.append((base[0] + math.sin(t) * out * 0.45, base[1] - (0.022 + 0.014 * (th / 72) ** 2) * u * q,
                            base[2] + math.cos(t) * out))
            rows.append(row)
        top_rows = [[(x, y + 0.0045, z) for x, y, z in r] for r in rows]
        s.surface(top_rows, col, closed=False, inside=lambda p: (p[0], p[1] - 1, p[2]))
        s.surface(rows, dark, closed=False, inside=lambda p: (p[0], p[1] + 1, p[2]))
        s.surface([top_rows[-1], rows[-1]], shade(col, 0.85), closed=False,
                  inside=lambda p: (p[0] * 0.5, p[1] + 0.002, p[2] - 0.05))           # 帽簷的厚度
        return s
    return cached(("cap", col), make)


def beanie_shape(col):
    """毛帽：直條紋針織、反摺的帽緣、毛球。"""
    def make():
        s = Shape()
        n_th, n_ph = 30, 9
        rows = []
        for i in range(n_ph + 1):
            row = []
            for j in range(n_th):
                th = 360 * j / n_th
                ph = _cap_line(th, "beanie") * i / n_ph
                d = 0.022 + 0.012 * (1 - i / n_ph) ** 2
                row.append(_scalp(th, ph, d))
            rows.append(row)
        (cx, cy, cz), _ = SCALP
        rib = lambda x, y, z: shade(col, 0.9 if int((math.degrees(math.atan2(x, z - cz)) + 360) / 6) % 2 else 1.0)
        s.surface(rows, col, inside=lambda p: (cx, cy - 0.02, cz), paint=rib)
        rows = []
        for v in (0.0, 1.0):
            row = []
            for j in range(n_th):
                th = 360 * j / n_th
                ph = _cap_line(th, "beanie") - 14 * v
                row.append(_scalp(th, ph, 0.028))
            rows.append(row)
        s.surface(rows, shade(col, 0.85), inside=lambda p: (cx, p[1], cz), paint=rib)
        s.ellipsoid(_scalp(0, 0, 0.06), (0.04, 0.036, 0.04), (245, 245, 245), seg=10, rings=6)
        return s
    return cached(("beanie", col), make)


def backpack_shape(col, build="m"):
    """後背包（掛在 torso 上，torso 座標）：圓角的大包、前面小口袋和拉鍊、提把、兩條肩帶從肩膀繞到腋下。"""
    def make():
        s = Shape()
        dark = shade(col, 0.72)
        rings = garment_rings("jacket", build)
        k = 0.94 if build == "f" else 1.0
        back = lambda y: _lerp_rows(rings, y)[2] - _lerp_rows(rings, y)[1]
        z0 = back(0.3) - 0.012
        rows = []
        for y, hw, hd in ((0.04, 0.0, 0.0), (0.045, 0.13, 0.065), (0.08, 0.155, 0.08), (0.3, 0.16, 0.085),
                          (0.44, 0.15, 0.08), (0.5, 0.12, 0.07), (0.53, 0.07, 0.05), (0.54, 0.0, 0.0)):
            rows.append((y, hw * k, hd, 0.0, z0 - hd))
        s.loft(rows, col, seg=20, deform=lambda x, y, z: (math.copysign(abs(x) ** 0.85 * 0.16 ** 0.15, x) if abs(x) > 0 else x, y, z),
               paint=lambda x, y, z: shade(col, 0.9 if z > z0 - 0.02 else 1.0))
        zb = z0 - 0.17
        s.loft([(0.07, 0.0, 0.0, 0, zb + 0.01), (0.075, 0.11 * k, 0.035, 0, zb + 0.005), (0.25, 0.115 * k, 0.04, 0, zb),
                (0.29, 0.1 * k, 0.03, 0, zb + 0.004), (0.3, 0.0, 0.0, 0, zb + 0.008)], dark, seg=16)
        pts = [(math.sin(math.radians(a)) * 0.135 * k, 0.33 + math.cos(math.radians(a)) * 0.13, 0)
               for a in range(-80, 81, 20)]
        s.path([(x, y, zb - 0.02 - 0.03 * (1 - abs(x) / 0.14)) for x, y, _ in pts], 0.004, (200, 200, 205), seg=5)
        s.path([(-0.04, 0.53, z0 - 0.05), (-0.03, 0.57, z0 - 0.05), (0.03, 0.57, z0 - 0.05), (0.04, 0.53, z0 - 0.05)],
               0.008, dark, seg=6)                                                   # 提把
        top = BUILDS[build]["neck_top"]
        for side in (-1, 1):            # 肩帶
            ax = BUILDS[build]["arm"][0]
            pts = [(side * 0.075 * k, 0.5, z0 + 0.004), (side * 0.095 * k, top - 0.03, back(top - 0.04) + 0.012),
                   (side * 0.115 * k, top - 0.022, -0.01),
                   (side * 0.12 * k, top - 0.07, torso_front(top - 0.07, build, "jacket") - 0.01)]
            for y in (0.5, 0.42, 0.36):
                pts.append((side * (0.125 + (0.5 - y) * 0.25) * k, y,
                            _front_z(rings, side * (0.125 + (0.5 - y) * 0.25) * k, y) + 0.008))
            pts.append((side * (ax - 0.04), 0.3, 0.02))
            pts.append((side * 0.14 * k, 0.12, z0 - 0.02))
            s.path(pts, 0.022, dark, seg=8, up=lambda p: _norm((p[0] * 1.2, 0.2, p[2] + 0.01)), flat=0.28)
        return s
    return cached(("backpack", col, build), make)


def vest_shape(col, build="m"):
    """館員的針織背心：V 領、羅紋下襬、鈕扣、胸前名牌和一支筆。"""
    def make():
        s = Shape()
        rings = [(y, min(rx + 0.012, 0.178 if y > 0.46 else 9), rz + 0.012, cz) for y, rx, rz, cz in
                 garment_rings("shirt", build) if y > -0.03]
        top = BUILDS[build]["neck_top"]

        def vneck(x, y, z):
            if z > 0 and y > 0.36 and abs(x) < (y - 0.36) * 0.32:
                return (x * 0.9, y, z * 0.86)       # V 領：前面這塊縮進去，露出裡面的襯衫和領帶
            return (x, y, z)
        rib = shade(col, 0.82)
        s.loft([(0.0, rings[0][1] + 0.002, rings[0][2] + 0.002, rings[0][3])] + rings[1:] +
               [(top + 0.012, BUILDS[build]["neck"][0] + 0.016, BUILDS[build]["neck"][1] + 0.016, -0.012),
                (top + 0.014, 0.0, 0.0, -0.012)], col, seg=24, deform=lambda x, y, z: vneck(*_neck_dip(build)(x, y, z)),
               paint=lambda x, y, z: rib if y < 0.035 else None, paint_pre=True)
        for y in (0.25, 0.17, 0.09):
            s.ellipsoid((0, y, torso_front(y, build) + 0.014), (0.01, 0.01, 0.005), (235, 230, 215), seg=8, rings=4)
        z = torso_front(0.47, build) + 0.016
        s.box((0.095, 0.47, z), (0.075, 0.048, 0.006), (250, 250, 250), rot=(-8, 0, 0))     # 名牌
        s.box((0.095, 0.487, z + 0.003), (0.075, 0.012, 0.004), (40, 110, 80), rot=(-8, 0, 0))
        s.box((0.085, 0.465, z + 0.004), (0.045, 0.006, 0.003), (90, 90, 90), rot=(-8, 0, 0))
        s.box((-0.1, 0.44, torso_front(0.44, build) + 0.016), (0.012, 0.09, 0.012), (30, 60, 140), rot=(-8, 0, 0))
        return s
    return cached(("vest", col, build), make)


def tie_shape(col, build="m"):
    """領帶：領結 + 往下變寬的一條，尾巴是尖的。"""
    def make():
        s = Shape()
        top = BUILDS[build]["neck_top"] - BUILDS[build]["dip"]
        s.ellipsoid((0, top + 0.004, torso_front(top, build) + 0.012), (0.017, 0.015, 0.011), col, seg=10, rings=6)
        ys = [top - 0.01 - i * 0.04 for i in range(8)]
        pts = [(0.0, y, torso_front(y, build) + 0.008) for y in ys]
        s.path(pts, [0.012 + 0.012 * i / 7 for i in range(8)], col, seg=8, up=(0, 0, 1), flat=0.22)
        y = ys[-1] - 0.012
        s.box((0, y, torso_front(y, build) + 0.008), (0.03, 0.03, 0.006), col, rot=(0, 0, 45))
        return s
    return cached(("tie", col, build), make)


def book_stack():
    def make():
        s = Shape()
        for i, c in enumerate(((150, 40, 40), (40, 80, 140), (200, 170, 70))):
            s.box((0, 0.12 - i * 0.045, 0), (0.17, 0.04, 0.24 - i * 0.02), c, rot=(0, i * 6 - 6, 0))
            s.box((0.004, 0.12 - i * 0.045, 0), (0.17, 0.032, 0.235 - i * 0.02), (245, 240, 225), rot=(0, i * 6 - 6, 0))
        return s
    return cached(("books",), make)


def phone_shape():
    """手機：黑色機身，螢幕那面（+z）亮一點。原點在機身中心。"""
    def make():
        s = Shape()
        s.box((0, 0, 0), (0.072, 0.15, 0.009), (28, 28, 32))
        s.box((0, 0.002, 0.0048), (0.064, 0.136, 0.001), (120, 150, 190))
        return s
    return cached(("phone",), make)


def open_book_shape(col):
    """打開的書：兩半頁面稍微成 V 字，封面在背面（-z）。原點在書脊。"""
    def make():
        s = Shape()
        for side in (-1, 1):
            rot = (0, side * 14, 0)
            cx = side * 0.075 * math.cos(math.radians(14))
            cz = 0.075 * math.sin(math.radians(14))
            s.box((cx, 0, cz - 0.004), (0.152, 0.22, 0.004), col, rot=rot)
            s.box((cx * 0.97, 0, cz + 0.004), (0.142, 0.21, 0.012), (246, 242, 230), rot=rot)
        return s
    return cached(("open_book", col), make)
