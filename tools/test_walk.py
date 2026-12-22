"""撞牆判定比對：python3 tools/test_walk.py（Linux 沒螢幕時前面加 xvfb-run -a）
走路的撞牆判定改成「一次打完所有射線」之後，在六層樓各挑一堆位置（走道、牆邊、桌椅旁），
跟「一條一條打」的舊算法比：會不會被擋住的答案要一模一樣，順便印出兩種各花多少時間。"""
import os
import random
import sys
import time
from pathlib import Path

os.environ.setdefault("TJ_STRICT", "1")
os.environ.setdefault("TJ_LANG", "zh")
GAME = Path(__file__).resolve().parent.parent / "game"
sys.path.insert(0, str(GAME))
os.chdir(GAME)
import main  # noqa: E402
from player import RADIAL, RADIUS  # noqa: E402
from ursina import Vec3  # noqa: E402
from world import cell_pos  # noqa: E402


def old_clearance(p, pos):
    best = RADIUS
    for h in (0.3, 1.0):
        for k in range(8):
            hit = p.ray.cast(pos + Vec3(0, h, 0), RADIAL[k], RADIUS, p.ignore_list)
            if hit is not None:
                best = min(best, hit)
    return best


def old_blocked(p, along, dist):
    side = Vec3(along.z, 0, -along.x) * (RADIUS * 0.8)
    for h in (0.3, 1.0, 1.7):
        for off in (side, -side, Vec3(0, 0, 0)):
            if p.ray.cast(p.position + Vec3(0, h, 0) + off, along, dist + RADIUS, p.ignore_list) is not None:
                return True
    after = old_clearance(p, p.position + along * dist)
    return after < RADIUS * 0.95 and after < old_clearance(p, p.position) - 1e-3


def run(per_floor=120):
    g = main.game
    g.intro_seen = True
    main.lobby.start()
    while g.state != "play":
        main.app.step()
    p, rng = g.player, random.Random(7)
    t_old = t_new = n = blocked = 0
    bad = []
    for f in ("1F", "2F", "3F", "4F", "5F", "6F"):
        g.items.add("phase2")
        g.load_floor(f, came="up")
        main.app.step()
        cells = sorted(g.world.reach())
        for _ in range(per_floor):
            c = cell_pos(*rng.choice(cells))
            p.position = Vec3(c.x + rng.uniform(-1.4, 1.4), 0, c.z + rng.uniform(-1.4, 1.4))
            along = rng.choice((Vec3(1, 0, 0), Vec3(-1, 0, 0), Vec3(0, 0, 1), Vec3(0, 0, -1)))
            dist = rng.choice((0.02, 0.05, 0.1, 0.3))
            a = time.perf_counter()
            old = old_blocked(p, along, dist)
            b = time.perf_counter()
            new = p.blocked(along, dist)
            t_new += time.perf_counter() - b
            t_old += b - a
            n += 1
            blocked += old
            if old != new:
                bad.append((f, tuple(p.position), tuple(along), dist, old, new))
    print(f"比對 {n} 次（{blocked} 次被擋住）：不一樣 {len(bad)} 次；每次判定 舊 {t_old / n * 1000:.2f} ms → 新 {t_new / n * 1000:.2f} ms")
    assert not bad, bad[:5]
    assert n * 0.05 < blocked < n * 0.95, "挑的位置太偏，比對沒意義"
    print("全部通過")


run()
