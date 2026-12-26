"""館內的兩個人：巡館的館員，還有躲在 4F 偷卷的室友。

館員：在走道上巡邏，聽到聲音會走過去看。看到你在館內奔跑（或吵到聲音條滿）就會警告你，
      警告三次你就被請出圖書館，隔天重來。
室友：坐在 4F 的桌子讀書，每隔幾秒抬頭張望。被他看到（或聽到你跑步），他就抱著書逃到別張桌子。
      趁他低頭讀書時躡手躡腳靠近按 E，或在他逃跑時追上去碰到他，就抓到了。
"""
from lang import L
import math
import os
import weakref
import random
import sys
from collections import deque

from panda3d.core import BoundingSphere, LMatrix4f, Point3, PTA_LMatrix4f
from ursina import Entity, Mesh, Texture, Vec3, application, camera, color, destroy, raycast, scene, time

import body
from shading import person_shader, person_skin_shader

import nav
import textures as tx
from world import CELL, cell_pos


def to_cell(pos):
    return (round(pos.x / CELL), round(-pos.z / CELL))


def next_step(walkable, start, goal, owner=None):
    """回傳往目標方向的下一個轉折點。
    有細格子導航就整條路算一次記在 owner 身上（繞開桌椅），之後每幀只取下一個點；沒有才退回走道格子 BFS。"""
    nv = nav.lookup(walkable)
    if nv is not None and owner is not None:
        key = (id(walkable), round(goal.x, 1), round(goal.z, 1))
        route = getattr(owner, "_route", None)
        if route is not None and route[0] == key:
            m = nv.mask(walkable)
            i = nv.index(start.x, start.z)
            if i >= 0 and m[i] and not nv.clear((start.x, start.z), (route[1][0].x, route[1][0].z), m):
                route = None        # 被傳送走了／路被擋：重算
        if route is None or route[0] != key:
            path = nv.path(start, goal, walkable)
            if not path:
                owner._route = None
                return Vec3(start)
            route = owner._route = (key, path)
        path = route[1]
        while len(path) > 1 and (Vec3(path[0].x, 0, path[0].z) - Vec3(start.x, 0, start.z)).length() < 0.02:
            path.pop(0)
        return path[0]
    s, g = to_cell(start), to_cell(goal)
    if s == g or g not in walkable:
        return Vec3(goal.x, 0, goal.z) if s == g else Vec3(start)
    prev = {s: None}
    queue = deque([s])
    while queue:
        cur = queue.popleft()
        if cur == g:
            break
        c, r = cur
        for nxt in ((c + 1, r), (c - 1, r), (c, r + 1), (c, r - 1)):
            if nxt in walkable and nxt not in prev:
                prev[nxt] = cur
                queue.append(nxt)
    if g not in prev:
        return Vec3(start)
    cell = g
    while prev[cell] != s and prev[cell] is not None:
        cell = prev[cell]
    return cell_pos(*cell)


def step_toward(entity, target, speed):
    """往 target 走一步，到了回傳 True。"""
    move = target - entity.position
    move.y = 0
    step = speed * time.dt
    if move.length() <= step:
        entity.position = Vec3(target.x, 0, target.z)
        return True
    entity.position += move.normalized() * step
    entity.look_at_2d(entity.position + move, "y")
    return False


def can_see(eye, forward, target, max_dist, half_angle, solids, ignore):
    """target 在 eye 的視野錐裡、距離內，而且中間沒有牆或書架擋住。"""
    to = target - eye
    dist = to.length()
    if dist < 0.01:
        return True
    if dist > max_dist:
        return False
    flat = Vec3(to.x, 0, to.z)
    if flat.length() > 0.01 and flat.normalized().dot(Vec3(forward.x, 0, forward.z).normalized()) < math.cos(math.radians(half_angle)):
        return False
    hit = raycast(eye, to.normalized(), distance=dist, ignore=ignore)
    return not (hit.hit and hit.entity in solids)


def bubble(text, font_path, fg, bg=(255, 255, 255)):
    return Texture(tx.sign([text], font_path, w=128, h=64, bg=bg, fg=fg, sizes=[40]), filtering="bilinear")


TAU = 2 * math.pi


def _periodic(keys, t):
    """keys = [(t, 值), ...]（t 從 0 開始、首尾相接）→ 平滑內插（Catmull-Rom）。"""
    n = len(keys)
    i = max(j for j in range(n) if keys[j][0] <= t)
    t0, v0 = keys[i]
    t1, v1 = keys[(i + 1) % n]
    tm, vm = keys[i - 1]
    t2, v2 = keys[(i + 2) % n]
    if i == n - 1:
        t1 += 1.0
    if i == 0:
        tm -= 1.0
    if i + 2 >= n:
        t2 += 1.0
    u = (t - t0) / (t1 - t0)
    m0 = (v1 - vm) / (t1 - tm) * (t1 - t0)
    m1 = (v2 - v0) / (t2 - t0) * (t1 - t0)
    u2, u3 = u * u, u * u * u
    return (2 * u3 - 3 * u2 + 1) * v0 + (u3 - 2 * u2 + u) * m0 + (-2 * u3 + 3 * u2) * v1 + (u3 - u2) * m1


# 步態（一隻腳一個週期：0 = 腳跟著地，0.6 左右腳尖離地，之後往前擺）。度數：髖往前彎、膝蓋彎、腳掌仰角（腳尖往上為正）
GAIT_KEYS = {
    "walk": dict(hip=[(0.0, 24), (0.12, 21), (0.3, 6), (0.5, -11), (0.6, -7), (0.75, 16), (0.88, 27)],
                 knee=[(0.0, 4), (0.12, 16), (0.3, 6), (0.45, 7), (0.6, 36), (0.72, 60), (0.85, 30), (0.95, 6)],
                 pitch=[(0.0, 18), (0.07, 2), (0.1, 0), (0.25, 0), (0.42, 0), (0.52, -12), (0.62, -34), (0.7, -24),
                        (0.8, -6), (0.9, 10)]),
    "run": dict(hip=[(0.0, 32), (0.15, 16), (0.32, -14), (0.42, -18), (0.55, 5), (0.75, 50), (0.88, 42)],
                knee=[(0.0, 22), (0.12, 40), (0.3, 24), (0.42, 22), (0.55, 70), (0.7, 110), (0.85, 70), (0.95, 30)],
                pitch=[(0.0, 10), (0.1, -2), (0.25, -5), (0.38, -25), (0.48, -40), (0.6, -20), (0.8, 0), (0.92, 12)]),
}
GAIT_N = 96
GAIT = {name: [tuple(_periodic(k[part], i / GAIT_N) for part in ("hip", "knee", "pitch")) for i in range(GAIT_N)]
        for name, k in GAIT_KEYS.items()}
THIGH, SHIN, ANKLE = 0.455, 0.385, 0.075
HEEL, TOE = (-0.07, -0.075), (0.212, -0.07)       # 鞋底兩端相對腳踝 (z, y)


def _gait(u, run):
    """週期上 u（0~1）的 (髖, 膝, 腳掌仰角)，走路和跑步照 run 混合。"""
    f = u * GAIT_N
    i = int(f) % GAIT_N
    j = (i + 1) % GAIT_N
    t = f - int(f)
    w = [a + (b - a) * t for a, b in zip(GAIT["walk"][i], GAIT["walk"][j])]
    if run <= 0:
        return w
    r = [a + (b - a) * t for a, b in zip(GAIT["run"][i], GAIT["run"][j])]
    return [a + (b - a) * run for a, b in zip(w, r)]


def _sole_low(h, k, p):
    """腿照 (髖, 膝, 腳掌仰角) 擺好時，鞋底最低點比髖關節低多少（負的）。"""
    a1, a2, ap = math.radians(h), math.radians(h - k), math.radians(p)
    ay = -THIGH * math.cos(a1) - SHIN * math.cos(a2)
    cp, sp = math.cos(ap), math.sin(ap)
    return min(ay + HEEL[0] * sp + HEEL[1] * cp, ay + TOE[0] * sp + TOE[1] * cp)


def _ss(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


UPPER = 0.33                 # 肩膀到手肘
POCK = [20, 60, 8, -85, 0]     # 插帽T 口袋：上臂往後、往內轉，手肘彎，袖口塞到口袋兩邊
HIP_Y = 0.915                # 站直時髖關節離地（腿長佔身高一半多一點）
HIP_B, TORSO_B, ARM_B, ELBOW_B, LEG_B, KNEE_B, FOOT_B = 0, 1, 2, 4, 6, 8, 10     # 骨頭編號（左右各一根的 +side）
_SKIN_UV = {}
_LIVE = weakref.WeakSet()
_task = None
# TJ_NOSKIN=1 或 python game/main.py --safe：退回一節一節的舊做法（某些顯示卡驅動畫蒙皮會破圖時用）
SKIN = os.environ.get("TJ_NOSKIN") != "1" and "--safe" not in sys.argv


def _skin_weights(mesh, kind, side):
    """每個點跟哪兩根骨頭、各佔多少：關節上下幾公分內慢慢從上一根換到下一根，彎起來皮膚是連續拉過去的。"""
    key = (getattr(mesh, "shape_key", None), kind, side)
    if key[0] is not None and key in _SKIN_UV:
        return _SKIN_UV[key]
    out = []
    for v in mesh.vertices:
        y = v[1]
        d = -y                       # 從這節的關節往下量多遠
        if kind == "torso":
            x, z = v[0], v[2]
            sd = 0 if x < 0 else 1
            if y < -0.03:            # 下擺、褲子屁股：跟著骨盆，前面和兩側的布被大腿帶著走（坐下時下擺蓋在大腿上）
                a, b = HIP_B, LEG_B + sd
                w = _ss(-0.03, -0.1, y) * _ss(0.01, 0.06, abs(x)) * (0.45 + 0.25 * _ss(-0.02, 0.06, z))
            elif y > 0.42 and abs(x) > 0.13:     # 肩膀：衣服跟著手臂動一點，袖子接上去才順
                a, b = TORSO_B, ARM_B + sd
                w = 0.45 * _ss(0.13, 0.2, abs(x)) * _ss(0.42, 0.53, y)
            else:                    # 腰：越往下越跟著骨盆
                a, b, w = TORSO_B, HIP_B, _ss(0.14, -0.05, y)
        elif kind == "arm":          # 整條袖子／手臂：肩膀 → 手肘
            if d < UPPER / 2:
                a, b, w = ARM_B + side, TORSO_B, 0.85 * (1 - _ss(-0.05, 0.12, d))
            else:
                a, b, w = ARM_B + side, ELBOW_B + side, _ss(UPPER - 0.075, UPPER + 0.075, d)
        elif kind == "elbow":        # 手
            a, b, w = ELBOW_B + side, ARM_B + side, 1 - _ss(-0.055, 0.055, d)
        elif kind == "leg":          # 整條褲管：髖 → 膝蓋 → 腳踝
            if d < THIGH / 2:
                a, b, w = LEG_B + side, HIP_B, 1 - _ss(-0.02, 0.12, d)
            elif d < THIGH + SHIN / 2:
                a, b, w = LEG_B + side, KNEE_B + side, _ss(THIGH - 0.07, THIGH + 0.07, d)
            else:
                a, b, w = KNEE_B + side, FOOT_B + side, _ss(THIGH + SHIN - 0.035, THIGH + SHIN + 0.035, d)
            if w > 0.5 and b != HIP_B:   # 主骨頭換成權重大的那根（只是編碼，結果一樣）
                a, b, w = b, a, 1 - w
        elif kind == "knee":
            a = KNEE_B + side
            if d < SHIN / 2:
                b, w = LEG_B + side, 1 - _ss(-0.06, 0.06, d)
            else:
                b, w = FOOT_B + side, _ss(SHIN - 0.035, SHIN + 0.035, d)
        else:                        # foot：腳踝上面的襪口跟著小腿
            a, b, w = FOOT_B + side, KNEE_B + side, 1 - _ss(-0.035, 0.035, d)
        out.append((a, b + 0.5 * min(w, 0.998)))
    if key[0] is not None:
        _SKIN_UV[key] = out
    return out


LOD_NEAR, LOD_FAR = 6.0, 7.0          # 離鏡頭幾公尺內用細的頭、頭髮、手；超過就換簡化版（中間留一段免得來回跳）
# 遠處的人手腳姿勢隔幾幀才重擺一次（位置還是每幀走）：12 公尺外每 2 幀、25 公尺外每 3 幀。TJ_ANIM_LOD=0 關掉
ANIM_STEPS = () if os.environ.get("TJ_ANIM_LOD") == "0" else ((25.0, 3), (12.0, 2))
_frame = [0]


def _skin_task(task):
    cam = camera.getPos(scene)
    fwd = scene.getRelativeVector(camera, Vec3(0, 0, 1))
    far = camera.clip_plane_far + 2
    _frame[0] += 1
    for p in list(_LIVE):
        if p.skin_np.is_empty() or p.root.is_empty():      # 人被拆掉了（換樓層、遊戲結束）
            _LIVE.discard(p)
        elif p.root.enabled:
            v = p.root.getPos(scene) - cam
            d = v.length()
            # 在鏡頭正後方 2 公尺以外、或比最遠能看到的距離還遠：反正畫不出來，不用算蒙皮（轉回來那一幀就會算）
            p._seen = d < far and v.dot(fwd) > -2.0
            if p._head_dirty:
                p._head_dirty = False
                p._merge_head()
            if p._seen and (p._pose_now or not p._skinned):     # 這一幀關節有重擺過才要重算蒙皮；第一次被看到一定要算
                p._skinned = True
                p.skin_update()
            step = next((k for dist, k in ANIM_STEPS if d > dist), 1)
            p._pose_now = (_frame[0] + p._phase) % step == 0      # 下一幀要不要擺姿勢（每個人錯開）
            if p._lods:
                if p._far != (d > (LOD_NEAR if p._far else LOD_FAR)):
                    p._set_far(not p._far)
    return task.cont


def merge_heads_now():
    """把所有還沒合併的頭一次合好（躲貓貓載入時呼叫）。不然每層的人都等到第一次被看到的那一幀才一起合，
    第一次走到每一層都會頓一下。"""
    for p in list(_LIVE):
        if p._head_dirty and not p.skin_np.is_empty() and not p.root.is_empty():
            p._head_dirty = False
            p._merge_head()


class Person:
    """小人：hip 底下掛身體、頭、手腳（模型在 body.py 捏），動作都是轉關節。
    top：上衣（"jacket" 敞開的外套、"hoodie" 帽T、"tee" T 恤、"shirt" 襯衫）；build："m"／"f" 體型；
    fit：褲型（"loose" 寬褲、"jogger" 縮口棉褲、"slim" 窄管）；style：髮型（body.HAIR_STYLES）。"""
    _seen = True          # 上一幀在不在鏡頭前面（_skin_task 算的）；看不到的人不用擺姿勢
    _pose_now = True      # 這一幀要不要擺姿勢（遠的人隔幀擺，_skin_task 算的）
    _phase = 0
    _skinned = False      # 蒙皮算過了沒

    def __init__(self, shirt, pants, hair, skin=color.rgb32(235, 200, 170), style="short", glasses=True,
                 shoes=(60, 50, 45), top="jacket", build=None, fit="loose", inner=(44, 44, 50), sleeves="long",
                 hood=False, belt=None, shoe_kind="sneaker", sole=None, sock=(236, 236, 236)):
        rgb = lambda c: c if isinstance(c, tuple) else (int(round(c[0] * 255)), int(round(c[1] * 255)), int(round(c[2] * 255)))
        tint = lambda c: color.rgb32(*c) if isinstance(c, tuple) else c
        skin, pants, hair, shoes = rgb(skin), rgb(pants), rgb(hair), rgb(shoes)
        build = build or ("f" if style in ("long", "bun", "ponytail", "bob") else "m")
        if belt is None:
            belt = top == "shirt"
        if sole is None:
            sole = (236, 236, 232) if max(shoes) < 200 else (220, 220, 216)
        B = body.BUILDS[build]
        self.skin, self.style, self.build = skin, style, build
        self.root = Entity()
        self.hip = Entity(parent=self.root, y=HIP_Y)
        self.torso = Entity(parent=self.hip)
        self.parts = []
        self.shirt_parts = [self._part(self.torso, body.top_shape(top, build, hood), tint(shirt))]
        self.inner = self._part(self.torso, body.inner_shape(build), tint(inner)) if top == "jacket" else None
        self._part(self.torso, body.trunk_shape(skin, pants, build, belt))
        self.head = Entity(parent=self.torso, y=B["head_y"], scale=body.HEAD_SCALE)     # 頭（含頭髮）約身高的 1/7
        self._lods, self._far = [], False
        self.head_part = self._part(self.head, body.head_shape(skin, body.shade(hair, 0.8), build), lod=True)
        self.hair_part = self._part(self.head, body.hair_shape(style), tint(hair), lod=True)
        self.glasses = self._part(self.head, body.glasses_shape(build), lod=True)
        self._head_m = None
        self.set_glasses(glasses)
        self.lids = self._part(self.head, body.lid_shape(skin, build))      # 眨眼用的眼皮，平常關著
        self.lids.enabled = False
        self.top = top
        self.arms, self.elbows, self.hands, self.legs, self.knees, self.feet = [], [], [], [], [], []
        self.hand_parts = []
        for side in (-1, 1):
            arm = Entity(parent=self.torso, position=(side * B["arm"][0], B["arm"][1], 0))
            short = sleeves == "short"
            if SKIN:
                self.shirt_parts.append(self._part(arm, body.sleeve_shape(top, build, short), tint(shirt)))
                if short:
                    self._part(arm, body.bare_arm_shape(skin, build))
                elbow = Entity(parent=arm, y=-UPPER)
            else:
                self.shirt_parts.append(self._part(arm, body.upper_sleeve_shape(top, build, short), tint(shirt)))
                if short:
                    self._part(arm, body.arm_skin_shape(skin, build))
                elbow = Entity(parent=arm, y=-UPPER)
                if short:
                    self._part(elbow, body.forearm_skin_shape(skin, build))
                else:
                    self.shirt_parts.append(self._part(elbow, body.fore_sleeve_shape(top, build), tint(shirt)))
            hand = self._part(elbow, body.hand_shape(skin, side, build), lod=True)      # 掌心朝身體
            self.hand_parts += [hand, hand._lod] if hand._lod else [hand]
            self.arms.append(arm)
            self.elbows.append(elbow)
            self.hands.append(Entity(parent=elbow, y=-0.34))           # 手上拿東西就掛在這裡
        for side in (-1, 1):
            leg = Entity(parent=self.hip, position=(side * B["leg"], 0, 0))
            self._part(leg, (body.leg_shape if SKIN else body.thigh_shape)(fit, build), tint(pants))   # 整條褲管掛在髖關節
            knee = Entity(parent=leg, y=-THIGH)
            if not SKIN:
                self._part(knee, body.shin_shape(fit, build), tint(pants))
            foot = Entity(parent=knee, y=-SHIN)
            self._part(foot, body.foot_shape(shoes, shoe_kind, sole, sock, build))
            self.legs.append(leg)
            self.knees.append(knee)
            self.feet.append(foot)
        self.walk_t = 0.0
        self.hat = self.bag = None
        self.habit = None              # 走路的小習慣：None 自然擺手／"pockets" 插口袋／"strap" 抓書包帶／"phone" 滑手機
        self.phone = self.held_book = None
        self._seed = random.uniform(0, 100)            # 每個人呼吸、換腳、眨眼的節奏不一樣
        self._phase = int(self._seed * 7) % 6         # 遠處隔幀擺姿勢時大家錯開（不多抽亂數）
        self._mode, self._anim_t = None, -9.0
        self._blink_at = time.time() + random.uniform(1, 5)
        self._blend = 0.0
        if SKIN:
            self._build_skin()
        self.stand()
        self._head_dirty = SKIN       # 頭的零件等第一次畫之前才合（換帽子、眼鏡連著好幾次只合一次）

    def _build_skin(self):
        """把身體、四肢的零件換成蒙皮：零件搬到 self.skin_np 底下，點的位置交給 shader 照骨頭算。
        頭（含頭髮、眼鏡）和之後才掛上去的東西（書包、領帶、手上拿的）照舊硬硬地跟著關節。"""
        global _task
        self.skin_np = Entity(parent=self.root)
        self._bones = [self.hip, self.torso] + [j for grp in (self.arms, self.elbows, self.legs, self.knees, self.feet)
                                                for j in grp]
        self._unbind = [LMatrix4f.translate_mat(-j.getPos(self.skin_np)) for j in self._bones]
        self._pta = PTA_LMatrix4f.empty_array(len(self._bones))
        # empty_array 不會清成 0，裡面是記憶體剩下的垃圾：還沒算過就被畫出來，整個人會炸成黑白大三角形（使用者 12/26 破圖）
        for i in range(len(self._bones)):
            self._pta[i] = LMatrix4f.ident_mat()
        kinds = {id(self.torso): ("torso", 0)}
        for side in (0, 1):
            for grp, kind in ((self.arms, "arm"), (self.elbows, "elbow"), (self.legs, "leg"), (self.knees, "knee"),
                              (self.feet, "foot")):
                kinds[id(grp[side])] = (kind, side)
        for e in self.parts:
            kind = kinds.get(id(e.parent))
            if kind is None:
                continue
            off = e.parent.getPos(self.skin_np)
            m = e.model
            m.uvs = _skin_weights(m, *kind)
            m.generate()
            e.parent = self.skin_np
            e.shader = person_skin_shader
            e.set_shader_input("bind_off", Vec3(off))
            e._bind_off = Vec3(off)
        self._merge_skin()
        self.skin_np.setShaderInput("bones", self._pta)
        # 點的位置是 shader 算的，引擎看到的範圍不對（近拍時手腳會被當成在畫面外剪掉）→ 整個人給一顆夠大的球，底下不用再檢查
        self.skin_np.node().setBounds(BoundingSphere(Point3(0, 0.9, 0), 1.35))
        self.skin_np.node().setFinal(True)
        _LIVE.add(self)
        if _task is None:
            _task = application.base.taskMgr.add(_skin_task, "person_skin", sort=45)

    def _merge_skin(self):
        """畫的次數減少（使用者 12/13：內顯筆電掉幀）：蒙皮的零件裡，不會換顏色、不會藏起來的（褲子、鞋子、
        內搭、露出來的手臂…）合成一塊；上衣和兩條袖子顏色一樣（換外套時一起換）也合成一塊。
        手會藏（插口袋）、有遠近兩種，照舊分開。點、顏色、骨頭權重原封不動搬過去，畫出來一模一樣。
        環境變數 TJ_MERGE=0 可以關掉（比對用）。"""
        if os.environ.get("TJ_MERGE") == "0":
            return
        skinned = [e for e in self.parts if e.parent is self.skin_np]
        hands = {id(e) for e in self.hand_parts}
        shirt = {id(e) for e in self.shirt_parts}
        static = [e for e in skinned if id(e) not in hands and id(e) not in shirt]
        tops = [e for e in skinned if id(e) in shirt]
        if len(tops) > 1 and len({tuple(e.color) for e in tops}) == 1:
            merged = self._merge_group(tops, bake_color=False)
            merged.color = tops[0].color
            self.shirt_parts = [merged] + [e for e in self.shirt_parts if id(e) not in shirt]
            for e in tops:
                self._drop(e)
        if len(static) > 1:
            plain = self._merge_group(static, bake_color=True)
            # 手也合進身體：做「有近手」「有遠手」兩份，插口袋（藏手）時換成沒有手的那份
            lods = {id(x._lod) for x in self.hand_parts if x._lod}
            near = [e for e in self.hand_parts if id(e) not in lods and e.parent is self.skin_np]
            far = [e._lod for e in near if e._lod]
            if near:
                self._bodies = (plain, self._merge_group(static + near, bake_color=True),
                                self._merge_group(static + far, bake_color=True) if far else None)
                self._apply_hands()
            for e in static:
                self._drop(e)

    _head_dirty = False   # 頭要重新合併（_skin_task 下一幀做）
    _bodies = None        # (沒手, 近手, 遠手) 合併好的身體；None = 沒合併，手照舊分開
    _hands_on = True      # 手現在該不該出現（插口袋時藏起來）

    def _apply_hands(self):
        if not self._bodies:
            for e in self.hand_parts:
                e.enabled = self._hands_on
            return
        for e in self.hand_parts:
            e.enabled = False
        plain, near, far = self._bodies
        use_far = self._far and far is not None
        plain.enabled = not self._hands_on
        near.enabled = self._hands_on and not use_far
        if far is not None:
            far.enabled = self._hands_on and use_far

    def _merge_head(self):
        """頭、頭髮、眼鏡、帽子（不會動的、都掛在頭上）合成一塊，遠近各一份。換帽子、戴拿眼鏡時重新合。"""
        if os.environ.get("TJ_MERGE") == "0" or not SKIN:
            return
        if self._head_m:
            for e in self._head_m:
                self._drop(e)
        on = [self.head_part, self.hair_part] + ([self.glasses] if self._glasses_on else [])
        hat = [self.hat] if self.hat is not None else []
        out = []
        for grp in (on + hat, [e._lod or e for e in on] + hat):
            verts, tris, cols, norms = [], [], [], []
            for e in grp:
                m, t, base = e.model, e.color, len(verts)
                verts += list(m.vertices)
                tris += [(a + base, b + base, c + base) for a, b, c in m.triangles]
                src = m.colors if len(m.colors) == len(m.vertices) else [(1, 1, 1, 1)] * len(m.vertices)
                cols += [(c[0] * t[0], c[1] * t[1], c[2] * t[2], c[3] * t[3]) for c in src]
                norms += list(m.normals)
            o = Entity(parent=self.head, model=Mesh(vertices=verts, triangles=tris, colors=cols, normals=norms),
                       add_to_scene_entities=False)
            o.shader = person_shader
            o._lod = None
            self.parts.append(o)
            out.append(o)
        self._head_m = tuple(out)
        for e in [self.head_part, self.hair_part, self.glasses] + hat:
            e.enabled = False
            if e._lod:
                e._lod.enabled = False
        self._apply_head()

    def _unmerge_head(self):
        """換帽子／眼鏡：先拆回原本的零件（馬上看得到新樣子），下一幀再合。"""
        if self._head_m:
            for e in self._head_m:
                self._drop(e)
            self._head_m = None
            for e in (self.head_part, self.hair_part, self.glasses, self.hat):
                if e is None:
                    continue
                on = self._glasses_on if e is self.glasses else True
                e.enabled = on
                if e._lod:
                    e._lod.enabled = on
        self._head_dirty = SKIN

    def _apply_head(self):
        near, far = self._head_m
        near.enabled = not self._far
        far.enabled = self._far

    def _merge_group(self, group, bake_color):
        verts, tris, cols, norms, uvs = [], [], [], [], []
        for e in group:
            m = e.model
            off = getattr(e, "_bind_off", None) or Vec3(0, 0, 0)
            base = len(verts)
            verts += [Vec3(v[0] + off[0], v[1] + off[1], v[2] + off[2]) for v in m.vertices]
            tris += [(a + base, b + base, c + base) for a, b, c in m.triangles]
            t = e.color
            if bake_color:
                cols += [(c[0] * t[0], c[1] * t[1], c[2] * t[2], c[3] * t[3]) for c in m.colors]
            else:
                cols += list(m.colors)
            norms += list(m.normals)
            uvs += list(m.uvs)
        out = Entity(parent=self.skin_np, model=Mesh(vertices=verts, triangles=tris, colors=cols, normals=norms, uvs=uvs),
                     add_to_scene_entities=False)
        out.shader = person_skin_shader
        out.set_shader_input("bind_off", Vec3(0, 0, 0))
        out._lod = None
        self.parts.append(out)
        return out

    def skin_update(self):
        sk = self.skin_np
        for i, j in enumerate(self._bones):
            self._pta[i] = self._unbind[i] * j.getMat(sk)

    def _part(self, parent, mesh, tint=None, lod=False, **kw):
        """掛一塊人物 mesh 上去，換成人物用的 shader。
        lod=True：另外掛一份簡化版（body.lod）在 e._lod，離鏡頭遠時換那份畫（細的頭、頭髮、手點很多）。"""
        e = Entity(parent=parent, model=mesh, color=tint if tint is not None else color.white,
                   add_to_scene_entities=False, **kw)      # 身體零件不用每幀被引擎掃（跟著關節動就好）
        e.shader = person_shader          # 霧和相機位置從場景根節點繼承（shading.set_fog）
        self.parts.append(e)
        e._lod = None
        if lod and SKIN:
            e._lod = Entity(parent=parent, model=body.lod(mesh), color=e.color, add_to_scene_entities=False, **kw)
            e._lod.shader = person_shader
            e._lod._lod = None
            self.parts.append(e._lod)
            self._lods.append(e)
            (e if self._far else e._lod).hide()
        return e

    def _set_far(self, far):
        """遠近切換：用 hide/show（不是 enabled），跟插口袋藏手、戴不戴眼鏡那些開關互不干擾。"""
        self._far = far
        for e in self._lods:
            (e._lod if far else e).show()
            (e if far else e._lod).hide()
        if self._bodies:
            self._apply_hands()
        if self._head_m:
            self._apply_head()

    def _drop(self, e):
        if e is not None:
            if e in self.parts:
                self.parts.remove(e)
            destroy(e)

    def add_bruise(self):
        """痛扁時臉上多一塊傷（瘀青、黑眼圈、腫包、流鼻血……）。"""
        if not hasattr(self, "bruises"):
            self.bruises = []
        i = len(self.bruises)
        if i < len(body.BRUISES):
            self.bruises.append(self._part(self.head, body.bruise_shape(i)))

    def clear_bruises(self):
        for e in getattr(self, "bruises", []):
            self._drop(e)
        self.bruises = []

    def set_glasses(self, on):
        self._glasses_on = on
        self._unmerge_head()
        self.glasses.enabled = on
        if self.glasses._lod:
            self.glasses._lod.enabled = on

    def hoodie(self):
        """外套加一頂放下來的帽子（帽T 本身已經有帽子）。"""
        if self.top != "hoodie" and not getattr(self, "_hood", None):
            self._hood = self._part(self.torso, body.hood_shape(self.build, self.top if self.top in ("hoodie", "jacket")
                                                                 else "jacket"), self.shirt_parts[0].color)
            self.shirt_parts.append(self._hood)

    def dress(self, jacket=None, hat=None, bag=None):
        """換穿著：外套顏色、帽子（("cap", 顏色) 棒球帽／("beanie", 顏色) 毛帽／None）、書包顏色（None 就不背）。"""
        if jacket is not None:
            for part in self.shirt_parts:
                part.color = color.rgb32(*jacket)
        self._drop(self.hat)
        self._drop(self.bag)
        self.hat = self.bag = None
        self.hair_part.model = body.hair_shape(self.style, hat[0] if hat else None)    # 帽子底下露出來的頭髮
        if self.hair_part._lod:
            self.hair_part._lod.model = body.lod(self.hair_part.model)
        if hat:
            shape = body.cap_shape(hat[1]) if hat[0] == "cap" else body.beanie_shape(hat[1])
            self.hat = self._part(self.head, shape)
        self._unmerge_head()
        if bag:
            self.bag = self._part(self.torso, body.backpack_shape(bag, self.build))
        elif self.habit == "strap":
            self.set_habit(None)

    def set_habit(self, habit):
        """走路／站著的小習慣（沒背書包就不會抓書包帶）。"""
        if habit == "strap" and not self.bag:
            habit = None
        if habit == "pockets" and self.top != "hoodie":     # 插口袋只做帽T 的大口袋（褲子口袋手會浮在胯前）
            habit = None
        self.habit = habit
        self._drop(self.phone)
        self.phone = None
        if habit == "phone":      # 右手拿著，螢幕朝臉
            self.phone = self._part(self.hands[1], body.phone_shape(), position=(-0.02, 0.07, 0.0),
                                    rotation=(0, -90, 0))

    def _props(self, sitting=False, book=False):
        if self.phone:
            self.phone.enabled = not sitting
        if book and self.held_book is None:
            self.held_book = self._part(self.torso, body.open_book_shape((150, 50, 45)), position=(0, 0.33, 0.27),
                                        rotation=(-48, 0, 0))
        if self.held_book is not None:
            self.held_book.enabled = book

    def _habit_arms(self, swing=(0.0, 0.0)):
        """把習慣的手勢蓋在擺手上（swing = 兩手原本的擺幅，習慣的手只留一點點）。"""
        h = self.habit
        hide = h == "pockets"            # 手插進帽T 口袋：手藏起來，只看到袖口塞在口袋邊
        if self._hands_on == hide:
            self._hands_on = not hide
            self._apply_hands()
        if not h:
            return
        for i, arm in enumerate(self.arms):
            out = 1 if i == 0 else -1
            if h == "pockets":       # 上臂往後一點、往內轉，前臂往前插進前面的口袋
                arm.rotation = (POCK[0] - 0.05 * swing[i], out * POCK[1], out * POCK[2])
                self.elbows[i].rotation = (POCK[3], POCK[4] * out, 0)
            elif h == "strap":       # 手肘彎起來，手抓在胸前的書包背帶上
                arm.rotation = (2 - 0.1 * swing[i], out * 30, out * 8)
                self.elbows[i].rotation = (-132, 0, 0)
            elif h == "phone" and i == 1:    # 手肘靠在腰邊、前臂往上，手機在胸口前面
                arm.rotation = (2 - 0.05 * swing[i], -16, -4)
                self.elbows[i].rotation = (-100, 0, 0)
        if h == "phone":
            self.head.rotation_x += 16

    # ------------------------------------------------------------ 動作
    def tick(self):
        """每幀呼叫：眨眼（每 2～6 秒眨一次，0.12 秒）。"""
        now = time.time()
        if now >= self._blink_at:
            self.lids.enabled = True
            if now >= self._blink_at + 0.12:
                self.lids.enabled = False
                self._blink_at = now + random.uniform(2.0, 6.0)

    def rest(self):
        """手自然垂下：稍微離開身體、往前一點、手肘微彎。"""
        for i, arm in enumerate(self.arms):
            arm.rotation_x = -3
            arm.rotation_z = 3 if i == 0 else -3
            self.elbows[i].rotation_x = -16

    def stand(self):
        """站好（馬上換成這個姿勢；劇情動畫先叫這個再擺手）。"""
        self._mode = "stand"
        self.hip.position = (0, HIP_Y, 0)
        self.hip.rotation = (0, 0, 0)
        self.torso.rotation = (0, 0, 0)
        self.head.rotation = (0, 0, 0)
        for i, leg in enumerate(self.legs):
            leg.rotation = (0, 0, 1.0 if i == 0 else -1.0)          # 兩腳稍微打開
            self.knees[i].rotation_x = 0
            self.feet[i].rotation = (0, -7 if i == 0 else 7, 0)     # 腳尖稍微朝外
        self.rest()
        self._props()
        self._habit_arms()

    def _pose(self):
        return [self.hip.y, self.hip.x, self.hip.rotation_y, self.hip.rotation_z, self.torso.rotation_x,
                self.torso.rotation_y, self.torso.rotation_z] + \
               [v for i in (0, 1) for v in (self.legs[i].rotation_x, self.knees[i].rotation_x, self.feet[i].rotation_x,
                                            self.arms[i].rotation_x, self.elbows[i].rotation_x)]

    def _set_pose(self, v):
        self.hip.y, self.hip.x, self.hip.rotation_y, self.hip.rotation_z = v[:4]
        self.torso.rotation_x, self.torso.rotation_y, self.torso.rotation_z = v[4:7]
        for i in (0, 1):
            a, b, c, d, e = v[7 + 5 * i: 12 + 5 * i]
            self.legs[i].rotation_x, self.knees[i].rotation_x, self.feet[i].rotation_x = a, b, c
            self.arms[i].rotation_x, self.elbows[i].rotation_x = d, e

    def idle(self):
        """站著不動時每幀呼叫：慢慢呼吸、偶爾把重心換到另一隻腳；剛停下來的那一下從走路姿勢收回來。"""
        now = time.time()
        if self._mode == "walk" and now - self._anim_t < 0.3:
            self._from, self._blend = self._pose(), 1.0
        elif self._mode not in ("idle", "walk"):
            self._blend = 0.0
            self._props()
        self._mode, self._anim_t = "idle", now
        if not self._seen:
            self._blend = 0.0
            return
        if not self._pose_now:
            return
        self.tick()
        t = now + self._seed
        breathe = math.sin(t * 1.6)
        shift = math.sin(t * 0.42) * 0.7 + math.sin(t * 0.17) * 0.3        # 換腳：慢、不規則
        pose = [HIP_Y - 0.006 * abs(shift), 0.012 * shift, 1.5 * shift, -2.4 * shift, -0.5 * breathe, -1.2 * shift,
                1.6 * shift]
        for i in (0, 1):
            relax = max(0.0, shift if i == 0 else -shift)                   # 沒踩重心那隻腳膝蓋微彎
            pose += [-2 * relax, 5 * relax, -3 * relax, -3 - 0.6 * breathe, -16 - 1.5 * breathe]
        if self._blend > 0:
            self._blend = max(0.0, self._blend - time.dt / 0.28)
            k = self._blend * self._blend * (3 - 2 * self._blend)
            pose = [a + (b - a) * k for a, b in zip(pose, self._from)]
        self._set_pose(pose)
        self.head.rotation = (0.4 * breathe, 0, -0.8 * shift)
        for i, leg in enumerate(self.legs):
            leg.rotation_z = (1.0 if i == 0 else -1.0) + 2.4 * shift
            self.feet[i].rotation_y = -7 if i == 0 else 7
        for i, arm in enumerate(self.arms):
            arm.rotation_z = (3 + 0.5 * breathe) if i == 0 else -(3 + 0.5 * breathe)
            arm.rotation_y = self.elbows[i].rotation_y = self.elbows[i].rotation_z = 0
        self._habit_arms()

    def walk_anim(self, rate):
        """走路／跑步（rate = 每秒走過多少弧度的步伐週期；7 以下是走路，10 以上是跑步）。
        腳照步態曲線擺，髖關節的高度算到「最低的那隻鞋剛好踩在地上」，身體自然一上一下；
        骨盆跟著腳轉、肩膀反方向轉、手跟另一邊的腳一起往前擺。"""
        now = time.time()
        if self._mode != "walk" or now - self._anim_t > 0.3:
            self.walk_t = 0.3 * TAU          # 從兩腳差不多併攏的那一刻開始走，不會一開始就劈腿
            if self._mode not in ("walk", "idle"):
                self._props()
        self._mode, self._anim_t = "walk", now
        if not self._seen or not self._pose_now:   # 看不到／遠處這幀不擺：步伐照走，姿勢等下次再擺
            self.walk_t += time.dt * rate
            return
        self.tick()
        self.walk_t += time.dt * rate
        run = min(1.0, max(0.0, (rate - 7.5) / 2.5))
        u = (self.walk_t / TAU) % 1.0
        hs, low = [], 0.0
        for i in (0, 1):                     # 0 = 左腳（晚半個週期），1 = 右腳
            ui = (u + 0.5 * (i == 0)) % 1.0
            h, k, p = _gait(ui, run)
            hs.append(h)
            self.legs[i].rotation = (-h, 0, 0)
            self.knees[i].rotation_x = k
            self.feet[i].rotation = (-(p - (h - k)), 0, 0)
            low = min(low, _sole_low(h, k, p))
        sway = math.sin(TAU * (u - 0.55))
        self.hip.position = (-0.012 * sway * (1 - 0.5 * run), -low + 0.03 * run * (1 - math.cos(2 * TAU * (u - 0.2))) / 2, 0)
        diff = hs[1] - hs[0]                 # 正的 = 右腳在前
        self.hip.rotation = (0, -0.12 * diff, 3.0 * sway * (1 - 0.4 * run))
        self.torso.rotation = (3 + 8 * run, 0.22 * diff, -2.0 * sway * (1 - 0.4 * run))
        self.head.rotation = (-(3 + 8 * run) * 0.6, -0.1 * diff, 0.5 * sway)
        sw = []
        for i, arm in enumerate(self.arms):
            s = -(0.62 + 0.45 * run) * (hs[i] - (6 + 4 * run))         # 手跟同一邊的腳反著擺
            arm.rotation = (-s, 0, (3.5 if i == 0 else -3.5) * (1 + 0.6 * run))
            self.elbows[i].rotation = (-((14 + 0.5 * max(0.0, s)) * (1 - run) + (85 + 0.25 * s) * run), 0, 0)
            sw.append(s)
        if run < 0.3:
            self._habit_arms(sw)
        else:
            self._show_hands()

    def _show_hands(self):
        if not self._hands_on:
            self._hands_on = True
            self._apply_hands()

    def sit(self, table=True, book=False):
        """坐下：大腿往前微微向下、小腿垂直、腳掌平貼地板；有桌子就前臂放桌上，沒桌子就手放大腿上；
        book=True 就是兩手把書捧在胸前、低頭看。"""
        self._mode = "sit"
        self._show_hands()
        self.hip.position = (0, 0.53, 0)
        self.hip.rotation = (0, 0, 0)
        self.torso.rotation = (0, 0, 0)
        self.head.rotation = (0, 0, 0)
        for i, leg in enumerate(self.legs):
            leg.rotation = (-80, 0, 5 if i == 0 else -5)            # 膝蓋稍微打開
            self.knees[i].rotation_x = 76
            self.feet[i].rotation = (4, -6 if i == 0 else 6, 0)
        for i, arm in enumerate(self.arms):
            if book:
                arm.rotation = (-16, 0, 7 if i == 0 else -7)        # 上臂貼著身體、手肘彎起來捧書
                self.elbows[i].rotation = (-112, 0, 0)
            elif table:
                arm.rotation = (-24, 0, 6 if i == 0 else -6)        # 上臂往前、前臂放在桌上
                self.elbows[i].rotation_x = -62
            else:
                arm.rotation = (-14, 0, 9 if i == 0 else -9)        # 手放在大腿上
                self.elbows[i].rotation_x = -52
        if book:
            self.head.rotation_x = 14
        self._props(sitting=True, book=book)
        if book:          # 書放在兩手中間，手指從下面托著
            a, b = (h.getPos(self.torso) for h in self.hands)
            self.held_book.position = Vec3((a + b) / 2) + Vec3(0, 0.07, 0.01)


class Librarian(Person):
    def __init__(self, game):
        super().__init__(shirt=color.rgb32(240, 240, 236), pants=(50, 52, 60), hair=(70, 68, 66), style="side",
                         skin=(228, 192, 160), shoes=(30, 28, 28), top="shirt", fit="slim", shoe_kind="dress")
        self.game = game
        self._part(self.torso, body.tie_shape((30, 80, 60)))
        self._part(self.torso, body.vest_shape((40, 110, 80)))          # 圖書館的綠色背心、名牌
        self.books = self._part(self.hands[0], body.book_stack(), position=(0.05, 0.03, 0.04), rotation=(80, 0, 90))
        self.shh = Entity(parent=self.root, model="quad", y=2.35, scale=(0.8, 0.4), billboard=True,
                          texture=bubble(L("噓！", "Shh!"), game.font_path, (30, 30, 30)), enabled=False)
        self.target = None
        self.lookout = None      # 聽到聲音要過去看的位置
        self.pause = 0.0
        self.cooldown = 0.0
        self.shh_time = 0.0

    @property
    def position(self):
        return self.root.position

    def reset(self, pos):
        self.root.position = pos
        self.root.rotation_y = random.uniform(0, 360)
        self.target = self.lookout = None
        self.pause, self.cooldown = 1.0, 2.0
        self.shh.enabled = False
        self.stand()

    def investigate(self, pos):
        if to_cell(pos) in self.game.librarian_walkable:
            self.lookout = Vec3(pos.x, 0, pos.z)
            self.pause = 0.0

    def sees_player(self):
        g = self.game
        eye = self.root.position + Vec3(0, 1.6, 0)
        target = g.player.position + Vec3(0, 0.6 if g.hidden else 1.4, 0)
        return can_see(eye, self.root.forward, target, g.cfg["sight"], 55, g.solids, (self.root, g.player))

    def update(self):
        g = self.game
        self.cooldown -= time.dt
        if self.shh_time > 0:
            self.shh_time -= time.dt
            self.shh.enabled = self.shh_time > 0
        if self.pause > 0:          # 站著東張西望
            self.pause -= time.dt
            self.root.rotation_y += math.sin(self.pause * 2) * 40 * time.dt
            self.idle()
        else:
            goal = self.lookout or self.target
            if goal is None:
                cells = [c for c in g.librarian_walkable if (cell_pos(*c) - self.root.position).length() > 8]
                goal = self.target = cell_pos(*random.choice(cells or sorted(g.librarian_walkable)))
            nxt = next_step(g.librarian_walkable, self.root.position, goal, self)
            speed = g.cfg["speed"] * (1.5 if self.lookout else 1.0)
            if nxt == self.root.position or (step_toward(self.root, nxt, speed) and to_cell(nxt) == to_cell(goal)):
                if self.lookout:
                    g.show_hint(L("館員：「嗯？剛剛是誰？」", "Librarian: \"Hm? Who was that?\""), 2)
                self.target = self.lookout = None
                self.pause = random.uniform(1.0, 2.5)
            self.walk_anim(7)
        if g.hidden or self.cooldown > 0:
            return
        bumped = (g.player.position - self.root.position).length() < 1.0 and g.moving
        if (g.running or g.noise >= 1 or bumped) and (bumped or self.sees_player()):
            self.root.look_at_2d(g.player.position, "y")
            self.cooldown, self.pause, self.lookout = 3.0, 1.5, None
            self.shh_time = 1.6
            g.warn()


class Roommate(Person):
    def __init__(self, game):
        super().__init__(shirt=color.rgb32(120, 125, 135), pants=color.rgb32(40, 60, 100), hair=color.rgb32(25, 22, 20))
        self.game = game
        self.dress(bag=(170, 50, 45))    # 書包；每局開始時 game 會照「今天的穿著」重新換
        self.book = Entity(parent=self.hands[1], model="cube", position=(-0.15, 0.0, 0.12), scale=(0.25, 0.04, 0.32),
                           color=color.rgb32(40, 90, 160))
        self.alarm = Entity(parent=self.root, model="quad", y=2.0, scale=(0.5, 0.5), billboard=True,
                            texture=bubble("！", game.font_path, (220, 30, 30), bg=(255, 245, 160)), enabled=False)
        self.root.enabled = False
        self.state = "gone"
        self.spots = []
        self.spot = None
        self.timer = 0.0
        self.face = 0.0
        self.flee_to = None

    @property
    def active(self):
        return self.root.enabled

    @property
    def position(self):
        return self.root.position

    def find_spots(self, world):
        """桌子旁邊真的椅子：(椅子的位置, 起身後站的那格, 面向)。
        使用者：每個人坐下要坐在椅子上 → 不再用桌子位置推算，直接用蓋椅子時記下來的位置。"""
        spots = []
        for pos, rot in getattr(world, "seats", []):
            if not any((pos - t).length() < 1.4 for t in world.hides):     # 只要桌邊的椅子（沙發、躺椅不算）
                continue
            c0, r0 = to_cell(pos)
            # 使用者：5F 窗邊的位子卡在牆裡 → 椅子旁邊是館外（曲面玻璃外）或被圍住走不進去的格子，就不算
            shut = world.walkable - world.reach()
            if any(world.char(*k) == "x" or k in shut
                   for k in (to_cell(pos + Vec3(dx, 0, dz)) for dx, dz in ((0.6, 0), (-0.6, 0), (0, 0.6), (0, -0.6)))):
                continue
            near = [(c, r) for c in range(c0 - 1, c0 + 2) for r in range(r0 - 1, r0 + 2) if (c, r) in world.reach()]
            if not near:
                continue
            cell = min(near, key=lambda k: (cell_pos(*k) - pos).length())
            if any((pos - s[0]).length() < 0.4 for s in spots):
                continue
            spots.append((Vec3(pos.x, 0, pos.z), cell, rot))
        return spots

    def spawn(self, world, avoid):
        self.spots = self.find_spots(world)
        far = [s for s in self.spots if (s[0] - avoid).length() > 12] or self.spots
        self.root.enabled = True
        self.sit_at(random.choice(far))

    def hide(self):
        self.root.enabled = False
        self.state = "gone"

    def sit_at(self, spot):
        self.spot = spot
        self.root.position = spot[0]
        self.face = spot[2]
        self.root.rotation_y = self.face
        self.state = "study"
        self.timer = random.uniform(1.5, 3.0)   # 剛坐下會比較快抬頭
        self.alarm.enabled = False
        self.book.enabled = True
        self.sit()

    def flee(self):
        g = self.game
        here = self.spot
        options = [s for s in self.spots if s is not here]
        if not options:
            return
        self.spot = max(options, key=lambda s: (s[0] - g.player.position).length() - 0.3 * (s[0] - self.root.position).length())
        self.flee_to = cell_pos(*self.spot[1])
        self.state = "flee"
        self.alarm.enabled = True
        self.stand()

    def cower(self):
        """被痛扁完：蹲下來縮成一團、雙手抱頭求饒。"""
        self._mode = "cower"
        self.hip.position = (0, 0.3, 0)
        self.hip.rotation = (0, 0, 0)
        self.torso.rotation = (38, 0, 0)
        self.head.rotation = (22, 0, 0)
        for i, leg in enumerate(self.legs):
            leg.rotation = (-118, 0, 8 if i == 0 else -8)
            self.knees[i].rotation_x = 138
            self.feet[i].rotation = (-20, 0, 0)
        for i, arm in enumerate(self.arms):
            arm.rotation = (-128, 0, 14 if i == 0 else -14)
            self.elbows[i].rotation_x = -105

    def noticed(self):
        """被他看到或聽到了嗎？"""
        g = self.game
        if g.hidden:
            return False
        dist = (g.player.position - self.root.position).length()
        if g.running and dist < 9:
            return True
        if g.moving and not g.sneaking and dist < 2.6:
            return True
        if self.state == "look":
            eye = self.root.position + Vec3(0, 1.3, 0)
            target = g.player.position + Vec3(0, 1.0 if g.sneaking else 1.4, 0)
            return can_see(eye, self.root.forward, target, 12, 60, g.solids, (self.root, g.player))
        return False

    def update(self):
        g = self.game
        if self.state in ("study", "look"):
            self.timer -= time.dt
            if self.timer <= 0:
                if self.state == "study":
                    self.state, self.timer = "look", random.uniform(1.3, 2.0)
                else:
                    self.state, self.timer = "study", random.uniform(3.5, 6.5)
            self.tick()
            if self.state == "study":   # 低頭狂讀
                self.root.rotation_y = self.face
                self.torso.rotation_x = 18
                self.head.rotation = (25 + math.sin(time.time() * 6) * 3, 0, 0)
            else:                       # 抬頭左右張望
                self.torso.rotation_x = 0
                self.head.rotation = (0, 0, 0)
                self.root.rotation_y = self.face + math.sin(self.timer * 3.2) * 70
            if self.noticed():
                g.roommate_spotted()
        elif self.state == "flee":
            if (g.player.position - self.root.position).length() < 1.0:
                g.catch_roommate()
                return
            here = Vec3(self.root.position)
            nxt = next_step(g.world.walkable, here, self.flee_to, self)
            stuck = (Vec3(nxt.x, 0, nxt.z) - Vec3(here.x, 0, here.z)).length() < 1e-4   # 找不到路才直接坐過去
            if stuck and (self.flee_to - Vec3(here.x, 0, here.z)).length() > 0.6:
                nv = nav.lookup(g.world.walkable)        # 從椅子上起身的位置卡在桌椅裡找不到路：先走到旁邊的空地再找
                out = nv.snap(here, g.world.walkable) if nv is not None else here
                if (out - Vec3(here.x, 0, here.z)).length() > 1e-3:
                    nxt, stuck = out, False
            # 使用者：室友才剛起身跑就不見了 → 以前每走到一個轉角點就被當成「到了」，直接瞬移到終點的椅子
            step_toward(self.root, nxt, g.cfg["flee"])
            self.walk_anim(14)
            left = self.flee_to - self.root.position
            left.y = 0
            if stuck or left.length() < 0.15:
                self.sit_at(self.spot)


class Hunter(Person):
    """第二階段（5F、6F）：被打完、頭上包著繃帶的室友在樓層裡巡來巡去。
    被他看到你在偷讀書就完了（隔天重來）；聽到你跑步會走過去看。躲在桌子底下他看不到。"""

    def __init__(self, game):
        super().__init__(shirt=color.rgb32(120, 125, 135), pants=color.rgb32(40, 60, 100), hair=color.rgb32(25, 22, 20))
        self.game = game
        self._part(self.head, body.bandage_shape())      # 繃帶
        self.alarm = Entity(parent=self.root, model="quad", y=2.0, scale=(0.5, 0.5), billboard=True,
                            texture=bubble("！", game.font_path, (220, 30, 30), bg=(255, 245, 160)), enabled=False)
        self.root.enabled = False
        self.target = self.lookout = None
        self.pause = 0.0
        self.cooldown = 0.0

    @property
    def active(self):
        return self.root.enabled

    @property
    def position(self):
        return self.root.position

    def spawn(self, pos):
        self.root.enabled = True
        self.root.position = pos
        self.target = self.lookout = None
        self.pause, self.cooldown = 2.0, 3.0
        self.alarm.enabled = False
        self.stand()

    def hide(self):
        self.root.enabled = False

    def sees_player(self):
        g = self.game
        if g.hidden:
            return False
        dist = 5 if g.sneaking else 10
        eye = self.root.position + Vec3(0, 1.6, 0)
        target = g.player.position + Vec3(0, 1.0 if g.sneaking else 1.4, 0)
        return can_see(eye, self.root.forward, target, dist, 55, g.solids, (self.root, g.player))

    def update(self):
        g = self.game
        self.cooldown -= time.dt
        if self.pause > 0:
            self.pause -= time.dt
            self.root.rotation_y += math.sin(self.pause * 2) * 50 * time.dt
            self.idle()
        else:
            goal = self.lookout or self.target
            if goal is None:
                cells = [c for c in g.librarian_walkable if (cell_pos(*c) - self.root.position).length() > 8]
                goal = self.target = cell_pos(*random.choice(cells or sorted(g.librarian_walkable)))
            nxt = next_step(g.librarian_walkable, self.root.position, goal, self)
            speed = g.cfg["speed"] * (1.4 if self.lookout else 0.9)
            if nxt == self.root.position or (step_toward(self.root, nxt, speed) and to_cell(nxt) == to_cell(goal)):
                if self.lookout:
                    g.show_hint(L("室友：「……是我聽錯了嗎？」", "Roommate: \"...Did I hear something?\""), 2)
                self.target = self.lookout = None
                self.pause = random.uniform(1.5, 3.0)
            self.walk_anim(7)
        if self.cooldown > 0:
            return
        if g.running and (g.player.position - self.root.position).length() < 9 and not self.lookout:
            self.lookout = Vec3(g.player.position.x, 0, g.player.position.z)
            self.pause = 0
        if self.sees_player():
            self.alarm.enabled = True
            self.root.look_at_2d(g.player.position, "y")
            self.cooldown = 5.0
            g.hunter_spotted()
