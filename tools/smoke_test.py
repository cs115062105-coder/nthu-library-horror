"""自動冒煙測試：合併前跑一次，確定「開遊戲 → 單人破關 → 回主選單」和「雙人兩台連線 → 室友拿齊逃出去 → 結算」都不會當掉。

用法（在專案資料夾）：
    python tools/smoke_test.py            # 全部跑（單人＋雙人），會開幾個遊戲視窗，跑完自己關
    python tools/smoke_test.py single     # 只跑單人
    python tools/smoke_test.py duo        # 只跑雙人（同一台電腦開兩個遊戲，自己連自己）
    python tools/smoke_test.py multi      # 只跑多人（開 4 個遊戲：1 鬼對 3 室友）
Linux 雲端沒有螢幕時會自動用 xvfb-run。設定檔和排行榜寫在暫存資料夾，不會動到你自己的紀錄。
最後一行印「全部通過」才算過；任何一步出錯會印出錯誤並回傳失敗。
"""
import os
os.environ.setdefault("TJ_STRICT", "1")   # 測試時出錯要直接丟出來（遊戲本身會吞掉錯誤、記到 crash_log.txt）
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = ROOT / "game"


# ---------------- 在遊戲程序裡面跑的部分 ----------------
def _boot():
    sys.path.insert(0, str(GAME))
    os.chdir(GAME)
    import main
    main.game.intro_seen = True
    return main


def _steps(app, n):
    for _ in range(n):
        app.step()


def _wait(app, cond, secs, what):
    t = time.time()
    while not cond():
        if time.time() - t > secs:
            raise RuntimeError(f"等太久：{what}")
        app.step()


def child_single():
    m = _boot()
    g, app, lobby = m.game, m.app, m.lobby
    _steps(app, 10)
    for scr in ("title", "main", "diff", "help", "settings", "board", "duo_room"):
        lobby.show(scr) if scr == "title" else lobby.go(scr, sound=False)
        _steps(app, 3)
    # 設定頁：真的用「滑鼠點」畫質按鈕和拉音量滑桿（之前整列的空白點擊區蓋在按鈕上面，點不動）
    lobby.go("settings", sound=False)
    _steps(app, 3)
    rows = [r[0] for r in lobby.setting_rows()]
    qi = next(i for i, n in enumerate(rows) if n.startswith("畫質"))
    btns = sorted([b for b, fn, k in lobby.hits if k == ("settings", qi) and b[2] - b[0] == 80], key=lambda b: b[0])
    for j in (0, 1, 2):
        b = btns[j]
        lobby.mouse_base = lambda b=b: ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
        lobby.input("left mouse down")
        lobby.input("left mouse up")
        _steps(app, 2)
        assert g.quality == j, f"點畫質第 {j} 個按鈕沒反應"
    si = rows.index("音效音量")
    bar = [b for b, fn, k in lobby.hits if k == ("settings", si) and b[2] - b[0] < 400][0]
    lobby.mouse_base = lambda: (bar[0] + 14 + (bar[2] - bar[0] - 28) * 0.3, (bar[1] + bar[3]) / 2)
    lobby.input("left mouse down")
    from ursina import mouse
    mouse.left = True
    _steps(app, 3)
    mouse.left = False
    _steps(app, 2)
    assert abs(g.sfx_volume - 0.3) < 0.06, f"拉音效滑桿沒反應（{g.sfx_volume}）"
    del lobby.mouse_base
    g.set_sfx_volume(1.0)
    lobby.go("main", sound=False)
    for quality in (0, 2):                     # 低畫質、高畫質各開一局
        g.set_quality(quality)
        lobby.start()
        _wait(app, lambda: g.state == "play", 600, "單人開局")
        _steps(app, 30)
        m.handle_input("v")                     # 第三人稱開、關一次
        _steps(app, 20)
        assert g.view3p.on and g.view3p.body is not None, "第三人稱沒有開"
        assert g.view3p.mode == 2, "沒有切到前面看自己"
        m.handle_input("v")
        _steps(app, 5)
        assert not g.view3p.on, "第三人稱沒有關"
        for fl in ("2F", "3F", "4F"):
            g.load_floor(fl, came="up")
            g.spawn_roommate()
            _steps(app, 20)
        g.items.add("phase2")
        for fl in ("5F", "6F"):
            g.load_floor(fl, came="up")
            g.spawn_roommate()
            _steps(app, 20)
        g.play_time = 300
        g.items.add("notes")
        g.ending()
        _steps(app, 10)
        m.handle_input("enter")                 # 看評分
        _steps(app, 5)
        assert g.results.active, "結算畫面沒有出現"
        for ch in "runner":                      # 名字裡有 r 不能被當成「再玩一次」（使用者 12/13）
            m.handle_input(ch)
        assert g.results.active and g.results.name == "Runner", f"打名字被打斷了（{g.results.name}）"
        m.handle_input("enter")                 # 存名字
        _steps(app, 5)
        m.handle_input("escape")                # 回主選單
        _steps(app, 10)
        if g.state != "menu":
            g.to_lobby()
            _steps(app, 5)
        assert g.state == "menu", f"沒有回到主選單（{g.state}）"
    m.handle_input("f3")
    _steps(app, 5)
    print("SMOKE-OK single", flush=True)


def child_duo(side):
    m = _boot()
    g, app, lobby = m.game, m.app, m.lobby
    import versus
    from pickroom import BASE
    from ursina import Vec3
    _steps(app, 10)
    lobby.input("space")
    d = lobby.duo
    d.open()
    assert lobby.screen == "duo_room", "多人連線應該直接到開房間／加入"
    lobby.input("escape")
    assert lobby.screen == "main", "開房間畫面按 Esc 應該回主選單"
    d.open()
    _steps(app, 5)
    if side == "host":
        lobby.input("enter")
        lobby.input("enter")                     # 我當偷卷室友，開房間
    else:
        _steps(app, 20)
        t = time.time()
        while not d.room_list() and time.time() - t < 15:
            app.step()
        rooms = d.room_list()
        lobby.room_join(rooms[0][0] if rooms else "127.0.0.1")
    _wait(app, lambda: d.picking, 90, "進選角大廳")
    r = d.room
    _steps(app, 20)
    shots = os.environ.get("TJ_SHOT_DIR")
    r.show_tut(0)                                 # 12/16 小教學：空白鍵翻 3 頁就關
    _steps(app, 3)
    if shots:
        app.win.saveScreenshot(os.path.join(shots, f"tut_{side}.png"))
    for _ in range(3):
        r.input("space")
    assert r.tut_page is None and not r.tut.enabled, "小教學翻完沒關掉"
    if shots:                                     # 門邊的「怎麼玩」看板
        g.player.position = BASE + r.howto["pos"] + Vec3(-1.2, 0, -2.2)
        g.player.rotation_y = 25
        _steps(app, 5)
        app.win.saveScreenshot(os.path.join(shots, f"board_{side}.png"))
    st = r.stands[0]                              # 走到第一個角色前面，E 看卡、E 選他，站到門口
    g.player.position = BASE + st["pos"] + Vec3(-1.4 if st["pos"].x > 0 else 1.4, 0, 0)
    g.player.rotation_y = 90 if st["pos"].x > 0 else -90
    _steps(app, 10)
    r.input("e")
    _steps(app, 5)
    r.input("e")
    _steps(app, 5)
    g.player.position = BASE + r.mat_pos
    _wait(app, lambda: g.versus and g.versus.started, 600, "雙人開局")
    v = g.versus
    assert v.brief.enabled, "開局任務卡沒出來"                 # 12/16 新手引導
    _steps(app, 5)
    _wait(app, lambda: v.net.pings(), 30, "量到網路延遲")          # 使用者 12/18：Ping 顯示
    assert any(w in g.net_line() for w in ("網路延遲", "Ping")), f"連線狀態沒有延遲：{g.net_line()!r}"
    if shots:
        app.win.saveScreenshot(os.path.join(shots, f"brief_{side}.png"))
    _steps(app, 55)
    if shots:
        v.close_brief()
        _steps(app, 5)
        app.win.saveScreenshot(os.path.join(shots, f"hud_{side}.png"))
    m.handle_input("v")                          # 雙人也能開第三人稱（身體要跟對方螢幕上的自己一樣）
    _steps(app, 20)
    assert g.view3p.body is not None, "雙人第三人稱沒有身體"
    m.handle_input("v")
    _steps(app, 5)
    g.dialog.talk([("旁白", "答題中被抓")], quiz=("1+1=?", ["1", "2", "3", "4"], 1))   # 12/8：答題時回合結束，答題卡卡到下一場
    g.dialog.ask()
    _steps(app, 3)
    old_char = v.char                            # 12/16 角色平衡：騙子假樓層、影分身走路、工讀生兩層、糾察解封保護
    if v.role == "roommate":
        v.char = "faker"
        f, _p, lied = v.report_spot(5.0)
        assert lied and f != v.floor and f in versus.FLOORS, f"騙子學弟被探查應該報假樓層（{f}）"
        assert not v.report_spot(5.0)[2], "騙子學弟說謊冷卻中應該報真的"
        v.lie_cd = 0
        v.char = "dresser"
        o = v.nearest_outfit()
        assert o != tuple(v.cur_outfit) and len(o) == 3, f"變裝達人換到的衣服不對 {o}"
        v.char = "twin"
        p0 = Vec3(g.player.position)
        v.spawn_clones(v.floor, p0.x, p0.z, v.clone_dirs(), list(v.cur_outfit), owner=-7)
        assert len(v.clones) == 2, "影分身沒有兩個"
        moved = []
        for _ in range(120):                     # 電腦忙的時候一幀很久，分身可能已經走到散掉：邊走邊量
            _steps(app, 1)
            now = [(c["n"].root.position - p0).length() for c in v.clones if c["owner"] == -7]
            if not now:
                break
            moved = now
            if all(k > 0.3 for k in moved):
                break
        assert moved and all(k > 0.3 for k in moved), f"分身沒有走：{moved}"
        v.clear_clones(-7)
        from npc import to_cell as to_cell_fn
        g.player.position = p0
        swapped = v.swap_with_lookalike(p0)          # 跟整層穿一樣的路人換位置（坐著的就坐他的位子）
        if v.seat is not None:
            v.stand_up()
        assert swapped, "影分身這層找不到穿一樣的路人"
        assert to_cell_fn(g.player.position) in v.world_of(v.floor).walkable, "影分身換位置換到牆裡"
        g.player.position = p0
        v.char = "worker"
        v.lift = {"t": 99.0, "dir": None, "n": 0, "full": 99.0, "locked": False}
        for _ in range(4):
            v.input("w" if v.floor not in ("5F", "6F") else "s")
        i = versus.FLOORS.index(v.floor) + v.lift["n"]
        assert abs(v.lift["n"]) == versus.LIFT_MAX and 0 <= i < 6, f"運書電梯層數不對 {v.lift}"
        assert v.lift["t"] == 102.0, f"跳兩層要多等 3 秒 {v.lift}"
        v.lift = None
    else:
        v.char, keep = "guard", (v.time_left, v.skill_cd)
        v.time_left, v.skill_cd = v.round - versus.HEADSTART - 1, 0
        v.relock[v.floor] = 5.0
        v.use_skill()
        assert v.my_lock is None and v.skill_cd == 0, "糾察隊長剛解封的樓層不該能再鎖"
        v.relock.clear()
        v.time_left, v.skill_cd = keep
    v.char = old_char
    if v.role == "roommate":
        v.done = set(range(versus.NEED))        # 假裝考古題都拿齊了：出口那層要出現「從出口溜出去」
        for _ in range(30):
            g.targets()
            g.update_prompt()
            app.step()
        f, k = v.exit_floor(), v.exit_spot()    # 這個以前被同名函式蓋掉過（#128）；出口每局隨機在 1F–6F
        assert f in versus.FLOORS and k in v.world_of(f).reach(), f"出口不在走得到的地方：{f} {k}"
        v.escape()
    _wait(app, lambda: v.over, 60, "這局結束")
    _steps(app, 60)
    assert v.winner == "roommate", f"室友逃出去應該是室友贏（{v.winner}）"
    assert not g.dialog.panel.enabled and not g.dialog.asking, "回合結束了答題卡還在"
    assert v.btns and all(b.enabled for b in v.btns), "結算畫面沒有按鈕"          # 12/10：再來一局改成用點的
    if os.environ.get("TJ_SHOT_DIR"):
        app.win.saveScreenshot(os.path.join(os.environ["TJ_SHOT_DIR"], f"result_{side}.png"))
    # Demo 模式（12/18）：結算畫面沒人按，幾秒後兩台自動「同一邊再來」回選角大廳（換邊按鈕在多人測試點）
    g.demo = True
    versus.DEMO_AGAIN = 2.0
    _wait(app, lambda: v.handed, 60, "Demo 自動再來一局")
    _wait(app, lambda: d.picking, 60, "Demo 自動回選角大廳")
    assert d.pick_role == ("roommate" if side == "host" else "catcher"), f"同一邊再來卻換邊了（{d.pick_role}）"
    assert v.btns is None, "回選角大廳了結算按鈕還在"
    g.to_lobby()
    _steps(app, 5)
    assert m.lobby.screen == "duo_room", f"Demo 模式回大廳應該停在開房畫面（{m.lobby.screen}）"
    g.demo = False
    assert not g.dialog.panel.enabled and not g.dialog.active, "回大廳了答題卡還在"
    print(f"SMOKE-OK duo {side}", flush=True)


def child_multi(idx):
    """多人（使用者 12/13）：4 台＝1 鬼對 3 室友。鬼抓到 1 號室友（他改觀戰），2 號室友拿齊溜出去 → 室友方贏；
    大家點「換邊再來」：鬼輪到 1 號。"""
    m = _boot()
    g, app, lobby = m.game, m.app, m.lobby
    import versus
    from pickroom import BASE
    from ursina import Vec3
    _steps(app, 10)
    d = lobby.duo
    d.open()
    assert lobby.screen == "duo_room", "多人連線應該直接到開房間／加入"
    _steps(app, 5)
    if idx == 0:
        d.combo_i = versus.COMBOS.index((1, 3))
        d.host_pick = 1                           # 房主當抓人的
        lobby.room_host()
        _steps(app, 5)
        assert d.net and d.net.max_peers == 3, "開房間沒有開 4 人房"
    else:
        _steps(app, 20)
        t = time.time()
        while not d.room_list() and time.time() - t < 15:
            app.step()
        rooms = d.room_list()
        if rooms:
            assert rooms[0][1].get("size") == 4, f"房間列表沒有顯示 4 人（{rooms[0][1]}）"
        lobby.room_join(rooms[0][0] if rooms else "127.0.0.1")
    _wait(app, lambda: d.picking, 300, "4 個人到齊進選角大廳")
    assert len(d.roster) == 4 and sum(1 for r in d.roster.values() if r == "catcher") == 1, f"角色分配不對 {d.roster}"
    r = d.room
    _steps(app, 20)
    st = r.stands[0]
    g.player.position = BASE + st["pos"] + Vec3(-1.4 if st["pos"].x > 0 else 1.4, 0, 0)
    g.player.rotation_y = 90 if st["pos"].x > 0 else -90
    _steps(app, 10)
    r.input("e")
    _steps(app, 5)
    r.input("e")
    _steps(app, 5)
    g.player.position = BASE + r.mat_pos
    _wait(app, lambda: g.versus and g.versus.started, 900, "多人開局")
    v = g.versus
    me = v.me
    assert len(v.peers) == 3, f"應該看到 3 個其他玩家（{len(v.peers)}）"
    assert all(p.avatar is not None for p in v.peers.values()), "有玩家沒有身體"
    assert v.role == ("catcher" if idx == 0 else "roommate"), f"{idx} 號角色不對：{v.role}"
    twins = max(sum(1 for n in c.npcs if getattr(n, "twin", False)) for c in v.crowds.values())
    assert twins >= 7, f"1 對 3 每層穿一樣的路人應該變多（最多才 {twins} 個）"     # 使用者 12/16：鬼勝率太高
    if v.role == "catcher":      # 1 對 3：少人的鬼抓錯上限 +1、技能冷卻 75%
        assert v.warn_limit == versus.HIDE_WARN_LIMIT + 1 and v.cd_mult() == 0.75, f"少人補強不對 {v.warn_limit} {v.cd_mult()}"
    else:
        assert v.warn_limit == versus.HIDE_WARN_LIMIT and v.cd_mult() == 1.0, f"多人那邊不該補強 {v.warn_limit}"
        mates = sorted(k for k, r in v.roster.items() if r == "roommate")
        me0, fl = v.me, []
        for k in mates:
            v.me = k
            fl.append(v.start_floor())
        v.me = me0
        assert len(set(fl)) == len(fl), f"室友出生在同一層 {fl}"
    assert v.brief.enabled, "開局任務卡沒出來"                 # 12/16 新手引導
    _steps(app, 60)
    _wait(app, lambda: all(p.s for p in v.peers.values()), 120, "收到每個人的位置")
    if v.role == "roommate":
        assert g.hud.team_t.text.count("隊友") + g.hud.team_t.text.count("Teammate") == 2, f"隊友狀態列不對：{g.hud.team_t.text!r}"
        # 使用者 12/17：越高樓層開局離考古題越近（照走路距離）
        task = next(t for t in v.tasks if t["floor"] == v.floor)
        dist = v.walk_map(v.floor, task["pos"])
        p = g.player.position
        here = min(dist, key=lambda k: (versus.cell_pos(*k) - p).length())
        want = v.START_WALK[v.floor]
        assert abs(dist[here] - want) <= 14, f"{v.floor} 開局離考古題走 {dist[here]:.0f} 公尺（應該約 {want:.0f}）"
        if os.environ.get("TJ_SHOT_DIR") and idx == 1:
            v.close_brief()
            _steps(app, 2)
            app.win.saveScreenshot(os.path.join(os.environ["TJ_SHOT_DIR"], "team_1.png"))
    if v.role == "catcher":
        # 學長探查（使用者 12/16 回報多人有時不顯示驚嘆號）：好幾個室友回報不能互蓋
        here = v.floor
        other = next(f for f in versus.FLOORS if f != here)
        for pid in (1, 2):
            v.handle({"t": "probed", "from": pid, "to": v.me, "f": here, "x": 1.0 + pid, "z": 1.0, "fake": False})
        v.handle({"t": "probed", "from": 3, "to": v.me, "f": other, "x": 0.0, "z": 0.0, "fake": False})
        _steps(app, 3)
        assert g.minimap.bang_pos is not None and len(g.minimap.more_pos) == 1, \
            f"同層兩個探查驚嘆號應該都在（{g.minimap.bang_pos} {g.minimap.more_pos}）"
        assert any(pg[0] == other for pg in v.pings), "別層的探查標記被同層的蓋掉了"
        v.pings = []
        if os.environ.get("TJ_SHOT_DIR"):
            _steps(app, 90)                       # 等室友那邊先拍隊友名單，不然這局已經結束了
        # 使用者 12/18：抓人改成被抓的那台用自己真正的位置判定 → 離很遠「抓」要撲空、不算抓錯
        misses = []
        orig_show = g.show_hint
        g.show_hint = lambda msg, *a, **k: (misses.append(msg), orig_show(msg, *a, **k))[1]
        g.player.position = Vec3(9999, 0.1, 9999)
        v.grab(None, 1)
        _wait(app, lambda: any("撲了個空" in x or "grabbed thin air" in x or "Missed!" in x for x in misses), 60, "離很遠抓 1 號要撲空")
        assert not v.peers[1].out and v.warnings == 0, "撲空不該算抓到、也不該算抓錯"
        g.show_hint = orig_show
        _wait(app, lambda: v.peers[1].s and v.peers[1].s.get("f"), 60, "收到 1 號的位置")
        s1 = v.peers[1].s
        if s1["f"] != v.floor:
            v.go_to(s1["f"], "up")
        g.player.position = Vec3(s1["x"], 0.1, s1["z"])
        v.grab_cd = 0
        v.grab(None, 1)                           # 站在 1 號旁邊抓：他那台確認後才算
        _wait(app, lambda: v.peers[1].out, 60, "1 號確認被抓")
        assert not (v.over and v.winner == "catcher"), "抓到一個室友就結束了（應該還有 2 個）"   # 2 號可能已經馬上溜出去
    elif me == 1:
        _wait(app, lambda: v.out, 120, "1 號被抓、改觀戰")
        assert not v.targets() or all(lbl in ("上樓", "下樓", "Go up", "Go down") for _, _, lbl, _ in v.targets()), "觀戰的人還能做事"
    elif me == 2:
        _wait(app, lambda: v.peers[1].out, 120, "2 號知道 1 號被抓了")
        v.done = set(range(v.need))
        v.escape()
    _wait(app, lambda: v.over, 120, "這局結束")
    _steps(app, 60)
    assert v.winner == "roommate", f"室友溜出去應該是室友方贏（{v.winner}）"
    if v.role == "roommate":
        assert "你們贏了" in v.head or "Your team wins" in v.head, f"室友方標題不對（{v.head}）"
    _wait(app, lambda: all(p.stats for p in v.peers.values()), 60, "收到每個人的結算資料")
    if os.environ.get("TJ_SHOT_DIR"):
        app.win.saveScreenshot(os.path.join(os.environ["TJ_SHOT_DIR"], f"multi_result_{idx}.png"))
    v.btns[1].on_click()                          # 大家都點「換邊再來」：鬼輪到下一個人
    _wait(app, lambda: v.handed, 120, "換邊再來")
    _wait(app, lambda: d.picking, 120, "換邊後回選角大廳")
    want = "catcher" if me == 1 else "roommate"
    assert d.pick_role == want, f"{me} 號換邊後應該是 {want}（{d.pick_role}）"
    g.to_lobby()
    _steps(app, 5)
    print(f"SMOKE-OK multi {idx}", flush=True)


# ---------------- 外面負責開程序、看結果 ----------------
def _cmd(args):
    base = [sys.executable, str(Path(__file__).resolve())] + args
    if sys.platform.startswith("linux") and not os.environ.get("DISPLAY") and shutil.which("xvfb-run"):
        return ["xvfb-run", "-a", "-s", "-screen 0 1280x720x24"] + base
    return base


def _run(name, procs):
    ok = True
    for tag, p, log in procs:
        try:
            p.wait(timeout=1500)
        except subprocess.TimeoutExpired:
            p.kill()
        out = Path(log).read_text(errors="replace")
        good = f"SMOKE-OK {tag}" in out
        ok &= good
        print(f"{'通過' if good else '失敗'}：{tag}")
        if not good:
            tail = [ln for ln in out.splitlines() if "ALSA" not in ln and "AL lib" not in ln][-25:]
            print("\n".join("    " + ln for ln in tail))
    return ok


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what.startswith("child-"):
        os.environ["HOME"] = os.environ.get("SMOKE_HOME", os.environ.get("HOME", ""))
        os.environ["USERPROFILE"] = os.environ["HOME"]
        kind = what[len("child-"):]
        if kind == "single":
            child_single()
        elif kind.startswith("multi"):
            child_multi(int(kind[5:]))
        else:
            child_duo(kind)
        sys.exit(0)
    tmp = tempfile.mkdtemp(prefix="toujuan_smoke_")
    ok = True
    if what in ("all", "single"):
        env = dict(os.environ, SMOKE_HOME=os.path.join(tmp, "s"))
        os.makedirs(env["SMOKE_HOME"], exist_ok=True)
        log = os.path.join(tmp, "single.log")
        p = subprocess.Popen(_cmd(["child-single"]), stdout=open(log, "w"), stderr=subprocess.STDOUT, env=env)
        ok &= _run("single", [("single", p, log)])
    if what in ("all", "duo"):
        procs = []
        for side in ("host", "client"):
            env = dict(os.environ, SMOKE_HOME=os.path.join(tmp, side))
            os.makedirs(env["SMOKE_HOME"], exist_ok=True)
            log = os.path.join(tmp, f"{side}.log")
            procs.append((f"duo {side}", subprocess.Popen(_cmd([f"child-{side}"]), stdout=open(log, "w"),
                                                          stderr=subprocess.STDOUT, env=env), log))
            time.sleep(8)
        ok &= _run("duo", procs)
    if what in ("all", "multi"):
        procs = []
        for k in range(4):
            env = dict(os.environ, SMOKE_HOME=os.path.join(tmp, f"m{k}"))
            os.makedirs(env["SMOKE_HOME"], exist_ok=True)
            log = os.path.join(tmp, f"multi{k}.log")
            procs.append((f"multi {k}", subprocess.Popen(_cmd([f"child-multi{k}"]), stdout=open(log, "w"),
                                                         stderr=subprocess.STDOUT, env=env), log))
            time.sleep(10)
        ok &= _run("multi", procs)
    print("全部通過" if ok else "有測試失敗，看上面的錯誤")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
