"""比 Ursina 內建版本快很多的「合併模型」和「一次拆掉很多東西」。

Ursina 的 Entity.combine() 每合併一組都會把整個場景的幾千個物件掃一遍，
destroy() 每拆一個也要在場景清單裡從頭找一次。一層樓有幾十組、上萬個小方塊，
換樓層就要等好幾十秒。這裡改成：
· combine：只走那一組自己底下的物件
· bulk_destroy：先標記，最後整理場景清單一次
結果和原本一模一樣，只是快。
"""
from array import array
from itertools import chain
from numbers import Real

import numpy as np
from ursina import Mesh, Vec3, destroy, scene
from ursina.mesh_importer import load_model


def _descendants(parent):
    out, stack = [], list(parent.children)
    while stack:
        e = stack.pop()
        out.append(e)
        stack.extend(e.children)
    return out


def _mergeable(e):
    if not e.enabled or e.model is None or e.scripts or e.eternal:
        return False
    if not getattr(e.model, "vertices", None):
        e.model = load_model(e.model.name, use_deepcopy=True)
        e.origin = e.origin
        if not e.model:
            return False
    return True


def combine(parent):
    """把 parent 底下所有有模型的物件合併成 parent 自己的一個 mesh（跟 Ursina 的 combine 一樣，不含法線）。"""
    done = [e for e in _descendants(parent) if _mergeable(e)]
    tex = parent.texture
    parent.model = _merge(done, parent)
    bulk_destroy(done)
    parent.texture = tex
    return parent.model


def _destroy_steps(entities):
    for k in range(0, len(entities), 400):
        bulk_destroy(entities[k:k + 400])
        yield


def combine_tiled_steps(parent, tile=16.0):
    """跟 combine 一樣，但按地面位置每 tile 公尺切成一塊一個 mesh（掛在 parent 底下）。
    整層樓合成一個 mesh 的話，鏡頭背後的東西也要整塊畫；切塊後看不到的塊會被自動跳過，
    畫出來的東西完全一樣。每合一塊 yield 一次（可以分很多幀做）。"""
    from ursina import Entity
    buckets = {}
    for k, e in enumerate(_descendants(parent)):
        if k % 40 == 39:
            yield
        if _mergeable(e):
            p = e.getPos(scene)
            buckets.setdefault((int(p[0] // tile), int(p[2] // tile)), []).append(e)
    done = []
    tex = parent.texture
    for es in buckets.values():
        t = Entity(parent=parent)
        t.model = _merge(es, t)
        t.texture = tex
        done += es
        yield
    yield from _destroy_steps(done)


def _flat(data):
    """[(x, y, z)…] → 一長串數字；已經是一長串的（合併過的）原樣回傳。"""
    return data if isinstance(data[0], Real) else list(chain.from_iterable(data))


def _triangles(m, n):
    """模型的三角形（攤平的點編號）；沒寫的話就是照順序。四邊形拆成兩個三角形。"""
    tri = m.triangles
    if not tri:
        return range(n)
    if not isinstance(tri[0], int) and set(map(len, tri)) == {3}:
        return list(chain.from_iterable(tri))
    flat = []
    for t in tri:
        if isinstance(t, int):
            flat.append(t)
        elif len(t) == 3:
            flat.extend(t)
        elif len(t) == 4:
            flat.extend((t[0], t[1], t[2], t[2], t[3], t[0]))
    return flat


def _merge(entities, target, tint=True, scales=None):
    """很多小模型 → 一個大模型（點搬到 target 的座標、貼圖座標乘上重複次數、顏色乘上物件的顏色）。
    一層樓有幾十萬個點，用 numpy 整批算；以前一個點一個點算，佔蓋樓時間的三分之一。"""
    verts, tris, uvs, cols = [], [], [], []
    counts, tcounts, mats, tex, tints = [], [], [], [], []
    for i, e in enumerate(entities):
        m = e.model
        v = _flat(m.vertices)
        n = len(v) // 3
        verts.extend(v)
        counts.append(n)
        mat = m.getTransform(target).getMat()
        mats.append([tuple(mat.getRow3(k)) for k in range(4)])
        t = _triangles(m, n)
        tris.extend(t)
        tcounts.append(len(t))
        if m.uvs:
            ts, to = scales[i] if scales else (e.texture_scale, e.texture_offset)
            uvs.extend(_flat(m.uvs))
            tex.append((ts[0], ts[1], to[0], to[1]))
        else:
            uvs.extend((0.0, 0.0) * n)
            tex.append((1.0, 1.0, 0.0, 0.0))
        cols.extend(_flat(m.colors) if m.colors else (1.0, 1.0, 1.0, 1.0) * n)
        tints.append(tuple(e.color) if tint else (1.0, 1.0, 1.0, 1.0))
    V = np.array(verts, np.float64).reshape(-1, 3)
    M = np.repeat(np.array(mats, np.float64), counts, axis=0)
    V = V[:, :1] * M[:, 0] + V[:, 1:2] * M[:, 1] + V[:, 2:3] * M[:, 2] + M[:, 3]
    S = np.repeat(np.array(tex, np.float64), counts, axis=0)
    UV = np.array(uvs, np.float64).reshape(-1, 2) * S[:, :2] + S[:, 2:]
    C = np.array(cols, np.float64).reshape(-1, 4) * np.repeat(np.array(tints, np.float64), counts, axis=0)
    first = np.cumsum([0] + counts[:-1])
    T = np.array(tris, np.uint32) + np.repeat(first, tcounts).astype(np.uint32)
    return Mesh(vertices=_arr("f", V), triangles=_arr("I", T[:len(T) // 3 * 3]), uvs=_arr("f", UV),
                colors=_arr("f", C), mode="triangle")


def _arr(kind, a):
    """numpy → array.array：Ursina 的 Mesh 可以整塊搬進顯示資料，又跟一般清單一樣能用。"""
    out = array(kind)
    out.frombytes(np.ascontiguousarray(a, np.float32 if kind == "f" else np.uint32).tobytes())
    return out


def _special(e):
    """有聲音、動畫、提示框之類的東西，交給 Ursina 原本的 destroy 比較保險。"""
    return (hasattr(e, "on_destroy") or hasattr(e, "clip") or getattr(e, "animations", None)
            or getattr(e, "loose_children", None) or hasattr(e, "tooltip"))


def bulk_destroy(entities):
    """一次拆掉很多物件。場景清單只整理一次，不用每拆一個就從頭找。"""
    gone = set()
    slow = []
    parents = {}
    for e in entities:
        if not e or e.eternal or id(e) in gone:
            continue
        if _special(e):
            slow.append(e)
            continue
        gone.add(id(e))
        if e.collider and hasattr(e.collider, "remove"):
            e.collider.remove()
        scene.collidables.discard(e)
        p = getattr(e, "_parent", None)
        if p is not None and hasattr(p, "_children"):
            parents[id(p)] = p
        if e.hasPythonTag("Entity"):
            e.clearPythonTag("Entity")
        e.removeNode()
    for p in parents.values():
        if id(p) not in gone:
            p._children = [c for c in p._children if id(c) not in gone]
    if gone:
        scene.entities = [e for e in scene.entities if id(e) not in gone]
    for e in slow:
        destroy(e)


_cylinders = {}


def cylinder(**kw):
    """Ursina 的 Cylinder 每做一個都會偷偷生出幾十個隱形物件留在場景裡（一層樓上千個，每一幀都要被掃）。
    同樣尺寸的圓柱只做一次、把漏出來的物件清掉，之後直接用算好的頂點。"""
    from ursina.models.procedural.cylinder import Cylinder
    key = tuple(sorted((k, tuple(v) if isinstance(v, (list, tuple)) else v) for k, v in kw.items()))
    if key not in _cylinders:
        before = set(map(id, scene.entities))
        m = Cylinder(**kw)
        bulk_destroy([e for e in scene.entities if id(e) not in before])
        _cylinders[key] = (list(m.vertices), list(m.triangles) if m.triangles else None,
                           list(m.uvs) if m.uvs else None, list(m.normals) if m.normals else None, m.mode)
    v, t, u, n, mode = _cylinders[key]
    return Mesh(vertices=v, triangles=t, uvs=u, normals=n, mode=mode)


def unlist_static(entities):
    """不會自己動的東西（牆、書架、合併好的模型、碰撞箱）從 Ursina 的每幀清單拿掉。
    它們照樣會畫出來、照樣擋路（碰撞另外記在 scene.collidables），只是引擎每一幀不用再一個一個檢查。
    換樓層時由 World.unload 用 bulk_destroy 拆掉。"""
    drop = set()
    for e in entities:
        if not e or hasattr(e, "update") or getattr(e, "scripts", None):
            continue
        sh = e.shader
        if sh is not None and getattr(sh, "continuous_input", None):
            continue
        drop.add(id(e))
    if drop:
        scene.entities = [e for e in scene.entities if id(e) not in drop]


def install_fast_mesh():
    """Ursina 的 Mesh 把 [(x, y, z)…] 攤平成一長串數字時是用迴圈一點一點接；蓋一棟樓要攤平一千多萬個點。
    換成 itertools.chain（結果一樣，載入快一截）。"""
    from ursina.mesh import Mesh
    old = Mesh.indices.fget

    def _ravel(self, data):
        return data if isinstance(data[0], Real) else list(chain.from_iterable(data))

    def indices(self):
        t = self.triangles
        if t and not isinstance(t[0], Real) and set(map(len, t)) == {3}:      # 全部都是三角形（絕大多數）
            return list(chain.from_iterable(t))
        return old(self)

    Mesh._ravel = _ravel
    Mesh.indices = property(indices)


def install_fast_update(app):
    """Ursina 每一幀會把場景裡每個物件都檢查一次「祖先有沒有被關掉」（一層樓好幾百個人物零件、文字），
    但真正有 update() 要跑的只有十幾個。這裡把順序換一下：先看它有沒有事要做，有才去檢查祖先。
    做的事和原本完全一樣，只是不用每幀白跑幾百次檢查（雲端量 1F 每幀省約 6 ms）。
    在 Ursina() 建立後馬上呼叫（換掉引擎的每幀工作）。"""
    import crashguard
    import ursina.main as um
    from panda3d.core import ClockObject

    def _update(self, task=None):
        application = um.application
        if application.calculate_dt:
            um.time.dt_unscaled = ClockObject.getGlobalClock().getDt()
            um.time.dt = um.time.dt_unscaled * application.time_scale
        um.mouse.update()
        if hasattr(um.__main__, 'update') and um.__main__.update and not application.paused:
            try:
                um.__main__.update()
            except Exception:
                crashguard.report("__main__.update")
        for seq in application.sequences:
            try:
                seq.update()
            except Exception:
                crashguard.report("Sequence")
        if scene._entities_marked_for_removal:
            scene.entities = [e for e in scene.entities if e not in scene._entities_marked_for_removal]
            scene._entities_marked_for_removal.clear()
        paused = application.paused
        # 場景裡幾千個物件，真的有事要做的只有幾十個：把「有事要做的」名單記起來，
        # 物件數量變了、或每 0.5 秒才重新掃一次（使用者 12/13：內顯筆電 Python 每幀 16 ms）
        ents = scene.entities
        now = ClockObject.getGlobalClock().getFrameTime()
        c = _busy_cache
        if c[0] is not ents or c[1] != len(ents) or now - c[2] > 0.5:
            busy = []
            for e in ents:
                upd = getattr(e, 'update', None)
                scripts = getattr(e, 'scripts', None)
                sh = e.shader
                cont = sh.continuous_input if sh and getattr(sh, 'continuous_input', None) else None
                if callable(upd) or scripts or cont:
                    busy.append(e)
            c[:] = [ents, len(ents), now, busy]
        for e in list(c[3]):
            try:
                _one(e, paused)
            except Exception:            # 一個物件出錯不要讓整個遊戲閃退（crashguard：記下來、繼續跑）
                crashguard.report(f"{type(e).__name__}.update")
        um._audio_manager.update()
        return um.Task.cont

    def _one(e, paused):
        upd = getattr(e, 'update', None)
        scripts = getattr(e, 'scripts', None)
        if e in scene._entities_marked_for_removal:
            return
        if not e.enabled or e.ignore:
            return
        if paused and e.ignore_paused is False:
            return
        if e.has_disabled_ancestor():
            return
        if callable(upd):
            upd()
        if not e:
            return
        if scripts:
            for script in e.scripts:
                if script.enabled and hasattr(script, 'update') and callable(script.update):
                    script.update()
        if not e:
            return
        if e.shader and hasattr(e.shader, "continuous_input"):
            for key, value in e.shader.continuous_input.items():
                e.set_shader_input(key, value())

    _busy_cache = [None, -1, -99.0, []]
    import types
    app._update_task.remove()
    app._update_task = app.taskMgr.add(types.MethodType(_update, app), "update")


def merge_loose_steps(entities, shader, keep_ids=(), tile=16.0):
    """把直接放在場景上、不會動的零散物件（天花板燈條、地上光暈、螢幕…）按「畫法完全一樣」分組，
    每 tile 公尺合成一個 mesh。顏色、貼圖、shader、透明、雙面這些畫法設定原封不動搬到合併後的物件上，
    所以畫面一樣，只是顯示卡少畫幾百次。有碰撞、有 update、有子物件、被程式記住的都不動。"""
    from ursina import Entity, Vec2
    from panda3d.core import NodePath, TexMatrixAttrib
    buckets = {}
    for k, e in enumerate(entities):
        if k % 100 == 99:
            yield
        if (not e or id(e) in keep_ids or e.parent is not scene or e.children or e.collider
                or not e.visible or callable(getattr(e, "update", None)) or e.shader is not shader
                or not _mergeable(e)):
            continue
        ts, to = Vec2(*e.texture_scale), Vec2(*e.texture_offset)
        NodePath.set_shader_input(e, "texture_scale", Vec2(1, 1))      # 重複次數直接烤進 uv
        NodePath.set_shader_input(e, "texture_offset", Vec2(0, 0))
        st = e.node().getState()
        ms = e.model.node().getState().removeAttrib(TexMatrixAttrib)     # 貼圖、顏色掛在 model 那層（重複次數已烤進 uv）
        e._fo_ts = (ts, to)
        p = e.getPos(scene)
        buckets.setdefault((st, ms, int(p[0] // tile), int(p[2] // tile)), []).append(e)
    done = []
    for (st, ms, _, _), es in buckets.items():
        if len(es) < 2:
            for e in es:
                NodePath.set_shader_input(e, "texture_scale", e._fo_ts[0])
                NodePath.set_shader_input(e, "texture_offset", e._fo_ts[1])
            continue
        t = Entity(shader=shader)
        t.model = _merge(es, t, tint=False, scales=[e._fo_ts for e in es])
        t.node().setState(st)
        t.model.node().setState(ms)
        done += es
        yield
    yield from _destroy_steps(done)


def install_text_skip():
    """HUD 的文字（時間、目標、聲音條、[E] 提示……）每幀都重新指定一次，Ursina 每次都整串拆掉重排字，
    就算內容一模一樣（1F 每幀 5 次，F3 量起來約 0.7 ms）。這裡改成：遊戲程式（game 資料夾）指定的內容跟現在一樣就跳過。
    Ursina 自己（字型、大小、換行改了要重排）一定會照常重排，因為那些呼叫來自 ursina/text.py。"""
    import sys
    from pathlib import Path
    from ursina import Text
    here = str(Path(__file__).resolve().parent)
    prop = Text.text
    setter = prop.fset

    def fset(self, value):
        if value == getattr(self, "raw_text", None) and sys._getframe(1).f_code.co_filename.startswith(here):
            return
        setter(self, value)

    Text.text = property(prop.fget, fset)


def install_fast_rotation():
    """Ursina 的 rotation / rotation_x/y/z 每次設定都要先讀回整個角度、組 Vec3、再乘方向（人物每幀擺幾百個關節）。
    換成直接呼叫 Panda3D 的 setH/setP/setR，換算跟 Ursina 一模一樣：rotation (x, y, z) = HPR (-y, -x, z)。
    環境變數 TJ_FASTROT=0 可以關掉（比對用）。"""
    import os
    from ursina import Entity
    if os.environ.get("TJ_FASTROT") == "0":
        return
    old = Entity.rotation

    def rot_get(self):
        h, p, r = self.getHpr()
        return Vec3(-p, -h, r)

    def rot_set(self, v):
        if isinstance(v, Vec3) or (isinstance(v, (tuple, list)) and len(v) == 3):
            self.setHpr(-v[1], -v[0], v[2])
        else:
            old.fset(self, v)

    Entity.rotation = property(rot_get, rot_set)
    Entity.rotation_x = property(lambda self: -self.getP(), lambda self, v: self.setP(-v))
    Entity.rotation_y = property(lambda self: -self.getH(), lambda self, v: self.setH(-v))
    Entity.rotation_z = property(lambda self: self.getR(), lambda self, v: self.setR(v))

