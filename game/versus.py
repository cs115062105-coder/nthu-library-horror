"""雙人模式（整棟 1F–6F），兩種玩法：

【躲貓貓】偷卷室友 vs 抓人的
· 室友（真人）今天的穿著隨機，每層樓都有幾個同學穿得一模一樣。室友一開始坐在 2F–6F 隨便一層，
  要混在他們裡面偷卷：每層有一份考古題藏在某排書櫃（一格格翻，找到要答對題目），拿到 3 份再從出口溜出去就贏（出口每局隨機在 1F–6F 某處，做完才知道在哪）；
  撐到閉館也算贏。每完成一個任務，抓人的會知道是哪一層。路人也會到任務點前面站一下，當室友的掩護。
· 抓人的從 1F 大門進來，前 10 秒閉眼，之後要一層一層找出「動作怪怪的」真人，靠近按 E 抓住他。抓錯 2 次就輸（抓錯後 5 秒不能再抓）。
· 道具（兩格，1、2 鍵使用）：飲水機裝水倒在地上讓對方滑倒、桌上的腎上腺素加速、書櫃拿書丟人（對方滿畫面都是書）。
  抓人的另外有一次「問館員」（開局 50 秒後才能用）：告訴你室友在哪一層，小地圖標出大概哪一帶。NPC 不會跑、不會丟書，用道具就等於露餡。

【巡館】抓人的 vs 館員
· 室友是 AI，坐在 2F–6F 其中一層讀書；旁邊坐著穿得很像的同學。抓人的照線索一層層找、抓到就贏，但要裝成普通同學。
· 館員（真人）要從人群裡找出抓人的，E 盤查。盤查錯 3 次就輸；閉館前沒被找到，抓人的也沒抓到室友，館員贏。
· 館員可以到 1F 監控室看全館監視器（每層兩支，A/D 切換，E 離開），看的時候本人站在監控室不能動。
· 抓人的可以去廁所換衣服（每層都有廁所，每局 2 次，要 4 秒）；館員如果正在看監視器，會知道有人進了哪層的廁所。

連線分工：開房間的那台（host）負責算路人怎麼走和倒數計時：只算兩個人正在看的那一兩層，
把對方那層的路人每秒傳 10 次過去；兩邊各自傳自己的位置和樓層（每秒 20 次），對方的身體在畫面上平滑地跟過去。
地圖和路人的長相用同一個亂數種子，兩台蓋出來一模一樣。

程式拆成幾塊（12/18）：vs_common 常數、vs_car 電梯陷阱、vs_tasks 考古題、vs_npcs 路人、vs_moves 走位、
vs_catch 抓人、vs_skills 技能、vs_items 道具、vs_sync 連線、vs_hud 畫面、duo_panel 連線大廳；這裡留開局、主迴圈和收尾。
"""
from lang import L
import time as _clock
import fastops
import math
import random
from crowd import Crowd, NPC, dress_outfit, random_outfit
from npc import merge_heads_now
from ursina import Entity, Text, Vec3, camera, color, destroy, held_keys, time
from world import cell_pos
from vs_common import (ATHLETE_FAST, BLOCKED, CHARS, COVER_FAST, CROWD, DRESS_EXTRA, DRESS_FAST, FLOORS, HEADSTART, DEMO_AGAIN, DEMO_BACK, HIDE_WARN_LIMIT, KEYS_TIP, KEYS_TIP_TIME, LAG_WARN, LIFT_EXTRA, LIFT_MAX, LOCK_FAST, LOOK_PER_MATE, LOOK_READERS, LOOK_WALKERS, MAX_SPEEDUP, MODES, NEED, Peer, ROUND, TOILET_USES, TRAP_MAX_CHARGE, TRAP_SLOW, UNDERDOG_CD, UPPER, WARN_LIMIT, _Far, swap_roster)
from vs_car import CarMixin
from vs_tasks import TaskMixin
from vs_npcs import NpcMixin
from vs_moves import MoveMixin
from vs_catch import CatchMixin
from vs_skills import SkillMixin
from vs_items import ItemMixin
from vs_sync import SyncMixin
from vs_hud import HudMixin
from vs_common import *  # noqa: F401,F403  其他檔案（menu、pickroom、測試）照舊 from versus import 常數
from duo_panel import DuoPanel  # noqa: F401


class Versus(CarMixin, TaskMixin, NpcMixin, MoveMixin, CatchMixin, SkillMixin, ItemMixin, SyncMixin, HudMixin):
    def __init__(self, game, net, role, seed, mode="hide", char=None, roster=None, chars=None, need=NEED):
        self.g, self.net, self.role, self.seed, self.mode = game, net, role, seed, mode
        self.me = getattr(net, "pid", 0)
        if not roster:
            other_pid = 1 if self.me == 0 else 0
            a, b = MODES[mode]
            roster = {self.me: role, other_pid: b if role == a else a}
        self.roster = {int(k): v for k, v in roster.items()}
        chars = {int(k): v for k, v in (chars or {}).items()}
        self.peers = {}
        count = {}
        for pid in sorted(self.roster):
            rl = self.roster[pid]
            count[rl] = count.get(rl, 0) + 1
            if pid != self.me:
                self.peers[pid] = Peer(pid, rl, chars.get(pid))
                self.peers[pid].n = count[rl]
        self.need = need if mode == "hide" else NEED
        self.out = False            # 我被抓了／出局了：觀戰
        self.n_tasks = 0            # 我自己拿到幾份（結算畫面用；考古題進度是全隊共用的）
        self.lock_answers = None    # 封鎖：[樓層, 回答了幾個人, 有沒有人在]
        self.char = char if char in CHARS.get(role, {}) else None
        self.skill_cd = 0.0
        self.dash = 0.0
        self.dress_run = 0.0        # 變裝達人換裝後的短暫加速
        self.lie_cd = 0.0           # 騙子學弟被動說謊的冷卻
        self.disguise = 0.0
        self.speedread = 0.0
        self.elim = False          # 書呆子的刪去法：下一題刪掉兩個錯的
        self.refunds = 0           # 書呆子學霸模式答錯退冷卻：一局用了幾次（上限 NERD_REFUNDS）
        self.frame = False         # 騙子學弟的栽贓：下一次通報報成別層
        self.car = "1F"            # 共用電梯停在幾樓（兩台同步；門口樓層燈顯示，看得出上一個人去哪）
        self.car_busy = 0.0        # 對方正在搭：幾秒後才空出來
        self.ride = None           # 我正在搭：{"t": 剩幾秒, "to": 去幾樓}
        self.picking_floor = False # 在電梯前按了 E，等按 1–6 選樓層
        self.dings = []            # [還有幾秒, 樓層]：對方搭的電梯到站時，同一層聽得到「叮」
        self.lift = None           # 工讀生的運書電梯：{"t": 還要等幾秒, "dir": "up"/"down"/None}
        self.cloak = 0.0
        self.clones = []            # 影分身：[{"n": NPC, "f": 樓層, "path": 轉折點, "t": 剩幾秒, "hear": 下一聲腳步}]
        self.puffs = []             # 冒煙特效
        self.stun = 0.0             # 抓到分身：愣住幾秒
        self.locks = {}             # 樓層 → 樓梯還鎖幾秒（糾察隊長）
        self.my_lock = None         # 糾察隊長自己：[樓層, 還鎖幾秒]
        self.relock = {}            # 抓人方：樓層 → 還要幾秒才能再鎖（封鎖時間 + RELOCK）
        self.alarm_cd = 0.0         # 室友這台：關門警鈴多久才能再響一次
        self.traps = []             # 埋伏者的感應器（兩台都有）：{"id", "f", "pos", "t" 剩幾秒, "age", "ent"}
        self.charges = TRAP_MAX_CHARGE if char == "stalker" else 0
        self.charge_t = 0.0
        self.trap_id = 0
        self.outline = 0.0          # 抓人的：室友輪廓穿牆亮幾秒
        self.trap_slow = 0.0        # 室友：踩到感應器變慢幾秒
        self.host = net.is_host
        self.outfit = random_outfit(random.Random(seed))
        self.cur_outfit = self.outfit      # 現在穿的（快速換裝時不一樣）：影分身照這套穿
        self.built = False
        self.floor = self.view = "1F"   # 我在哪層；正在看哪層（看監視器時可以不一樣）
        self.crowds = {}            # 樓層 → Crowd
        self.spots = {}             # 樓層 → 椅子
        self.roots = {}             # 樓層 → 這層道具的根節點（換樓層時整個開關）
        self.seat = None            # 我（室友）坐在哪個位子（這層 spots 的索引）
        self.npc_rows = {}          # 樓層 → 路人位置
        self.ready_me = False
        self.started = False
        self.over = False
        self.winner = None
        self.round = ROUND[mode]
        self.base_warn = HIDE_WARN_LIMIT if mode == "hide" else WARN_LIMIT
        self.warn_limit = self.base_warn          # 我自己的抓錯上限（開局時照人數補，見 go）
        self.time_left = self.round
        self.warnings = 0           # 我抓錯／盤查錯幾次
        self.alerts = []            # [還要等幾秒, 通報文字]
        self.n_skill = self.n_item = self.n_quiz_wrong = 0     # 結算畫面用
        self.again_me = None        # 再來一局：None 還沒按、"same" 同一邊、"swap" 換邊
        self.result = None          # 結算畫面（一張 PIL 畫好的圖）
        self.handed = False         # 再來一局：連線已經交回大廳
        self.hear_t = 0.0           # 方向性腳步聲：下一聲還要等多久
        self.ears = {}
        self.clone_ears = []
        try:
            import sfx
            from ursina import Audio
            paths = {k: v[0] for k, v in sfx.variants().items()}
            self.ears = {k: Audio(paths[k], autoplay=False, volume=0) for k in ("step", "page")}
            self.clone_ears = [Audio(paths["step"], autoplay=False, volume=0) for _ in range(2)]   # 分身也有腳步聲
        except Exception as e:      # 沒有音效卡也能玩
            print("腳步聲載入失敗：", e)
        self.grab_cd = 0.0
        self.send_t = self.npc_t = 0.0
        self.rng = random.Random()
        # 道具
        self.inv = [None, None]
        self.pickups = {}           # 樓層 → [dict]
        self.puddles = {}           # id → Entity
        self.books = []             # 飛行中的書
        self.boost = 0.0            # >0 加速中；<0 喘氣變慢
        self.sprint = 0.0           # 同學罩我的衝刺：>0 加速、跑步沒聲音
        self.slip = 0.0
        self.blind = 0.0
        self.pings = []             # [[樓層, 位置, 剩幾秒], ...]：多人時好幾個標記可以同時在（不會互蓋）
        self.probe_hits = []        # 這次探查收到的樓層（多個室友各回一次）
        self.fx_id = 0
        # 巡館
        self.target = None          # AI 室友：(樓層, 第幾個路人)
        self.cctv = None            # 正在看第幾支監視器
        self.cams = []              # (樓層, 位置, (pitch, yaw))
        self.desk = None
        self.toilets = {}
        self.changing = 0.0
        self.toilet_left = TOILET_USES
        self.props = []
        # 偷卷任務
        self.tasks = []
        self.done = set()
        self.doing = None           # 正在做第幾個任務
        self.do_t = 0.0
        self.lure_cd = 4.0
        self.task_bg = Entity(parent=camera.ui, model="quad", position=(0, -0.2), scale=(0.5, 0.032), z=0.4,
                              color=color.rgba32(0, 0, 0, 160), enabled=False)
        self.task_bar = Entity(parent=camera.ui, model="quad", origin=(-0.5, 0), position=(-0.245, -0.2), z=0.39,
                               scale=(0, 0.024), color=color.rgb32(255, 205, 30), enabled=False)
        self.task_text = Text(parent=camera.ui, position=(0, -0.16), origin=(0, 0), scale=1.0, color=color.white,
                              enabled=False)
        self.cover = Entity(parent=camera.ui, model="quad", scale=(4, 2), z=-1.5,
                            color=color.rgba32(8, 8, 12, 255), enabled=False)
        self.cover_text = Text(parent=camera.ui, z=-1.6, origin=(0, 0), scale=1.6, color=color.rgb32(235, 228, 210),
                               enabled=False)
        self.book_screen = Entity(parent=camera.ui, model="quad", scale=(2.2, 1.2), z=-1.2, enabled=False)
        self.brief = Entity(parent=camera.ui, model="quad", z=-1.7, enabled=False)   # 開局任務卡（新手引導）
        self.brief_t = 0.0
        # 開局前一段時間畫面最下面常駐按鍵說明（12/18 P0：第一次玩的同學看得懂操作）
        self.keys_tip = Text(parent=camera.ui, position=(0, -0.33), origin=(0, 0), scale=0.85, z=-0.5,
                             color=color.rgb32(240, 236, 220), background=True, enabled=False,
                             text=KEYS_TIP.get(role, ""))
        self.run_tip = False      # 室友第一次跑步提示過了沒
        self.beam = None          # 出口光柱（只有室友看得到）
        self.cctv_tint = Entity(parent=camera.ui, model="quad", scale=(4, 2), z=-1.1,
                                color=color.rgba32(20, 60, 30, 90), enabled=False)
        self.cctv_text = Text(parent=camera.ui, z=-1.15, position=(-0.6, 0.44), scale=1.4,
                              color=color.rgb32(190, 255, 190), enabled=False)
        self.skill_text = Text(parent=camera.ui, position=(0.42, -0.43), origin=(0, 0), scale=0.95,
                               color=color.rgb32(255, 220, 120), enabled=False)
        self.skill_bg = Entity(parent=camera.ui, model="quad", position=(0.42, -0.43), scale=(0.34, 0.06),
                               color=color.rgba32(0, 0, 0, 150), z=0.5, enabled=False)
        self.slots = []
        for i in range(2):
            bg = Entity(parent=camera.ui, model="quad", position=(-0.12 + i * 0.24, -0.43), scale=(0.22, 0.06),
                        color=color.rgba32(0, 0, 0, 150), z=0.5, enabled=False)
            t = Text(parent=camera.ui, position=(-0.12 + i * 0.24, -0.43), origin=(0, 0), scale=0.95,
                     color=color.white, enabled=False)
            self.slots.append((bg, t))
        self.hud = game.hud
        self.hud.show(mode == "hide")

    # ---------- 小工具 ----------
    @property
    def crowd(self):
        """我正在看的那層的路人。"""
        return self.crowds[self.view]

    def world_of(self, f):
        return self.g.floor_cache[f]

    # ---------- 開局 ----------
    def build(self):
        """六層都蓋好之後：每層放路人（兩台一模一樣）、道具、對方的身體、自己的位置。"""
        g = self.g
        g.crowd.clear()
        layout = random.Random(self.seed + 3)
        mate_floor = random.Random(self.seed + 11).choice(UPPER)
        for k, f in enumerate(FLOORS):
            w = self.world_of(f)
            self.roots[f] = Entity()
            self.spots[f] = g.roommate.find_spots(w)
            crowd = Crowd(g)
            crowd.world = w
            crowd.rng = random.Random(self.seed + 100 + k)
            walkers, readers = CROWD[f]
            crowd.spawn(w, (), walkers=walkers, readers=min(readers, max(0, len(self.spots[f]) - 3)))
            self.crowds[f] = crowd
            sitting = [n for n in crowd.npcs if n.mode == "read"]
            walking = [n for n in crowd.npcs if n.mode == "walk"]
            if self.mode == "hide":
                more = max(0, self.team("roommate") - 1)
                for n in sitting[:LOOK_READERS + more * LOOK_PER_MATE[0]] + walking[:LOOK_WALKERS + more * LOOK_PER_MATE[1]]:
                    dress_outfit(n, self.outfit)
                    n.twin = True
                    n.outfit = tuple(self.outfit)
                dr = random.Random(self.seed + 51 + k)          # 兩台一樣
                rest = [n for n in crowd.npcs if not getattr(n, "twin", False) and n.who == "學生"]
                for n in dr.sample(rest, min(DRESS_EXTRA, len(rest))):
                    n.outfit = random_outfit(dr, avoid=tuple(self.outfit))
                    dress_outfit(n, n.outfit)
            elif f == mate_floor and sitting:   # 巡館：這層第一個坐著的就是 AI 室友，旁邊幾個穿得很像
                mate = sitting[0]
                dress_outfit(mate, self.outfit)
                mate.timer = None
                self.target = (f, crowd.npcs.index(mate))
                for n in sitting[1:7]:
                    o = random_outfit(layout, avoid=self.outfit)
                    j = layout.randrange(3)
                    o = tuple(self.outfit[i] if i == j else o[i] for i in range(3))
                    if o == self.outfit:
                        o = random_outfit(layout, avoid=self.outfit)
                    dress_outfit(n, o)
                    n.timer = None
            self.place_props(f, w, layout)
        if self.mode != "hide" and self.target is None:      # 抽到的那層沒有人坐著：改放在第一個有人坐的樓層
            for f in UPPER:
                sitting = [n for n in self.crowds[f].npcs if n.mode == "read"]
                if sitting:
                    dress_outfit(sitting[0], self.outfit)
                    sitting[0].timer = None
                    self.target = (f, self.crowds[f].npcs.index(sitting[0]))
                    break
        if self.mode == "hide":
            self.make_tasks()
        self.make_car_signs()
        for pr in self.peers.values():
            av_rng = self.body_rng(pr.pid)
            if pr.role == "librarian":       # 對方是館員：用館員的模型
                pr.avatar = g.librarian
                pr.avatar.shh.enabled = False
            elif pr.role == "roommate":      # 室友：長得跟那些同學一樣
                pr.avatar = NPC("學生", av_rng, g.font_path, outfit=self.outfit)
            else:
                pr.avatar = NPC("學生", av_rng, g.font_path)
            pr.avatar.root.enabled = False
            pr.avatar.net_pose = None
            if pr.role == self.role:         # 隊友頭上一個小牌子（只有自己這邊看得到）
                Text(parent=pr.avatar.root, text=L(f"隊友{pr.n}", f"Teammate {pr.n}") if len(self.mates()) > 1 else L("隊友", "Teammate"),
                     y=2.15, origin=(0, 0), scale=8, billboard=True, color=color.rgb32(120, 230, 140))
        g.place_player()
        if self.role == "roommate":     # 室友一開始就坐在 2F–6F 某一層的空位
            f = self.start_floor()
            self.go_to(f, "up")
            where = self.start_spot(f, self.free_seats())
            if where and where[0] == "seat":
                self.sit(where[1])
            elif where:
                g.player.position = where[1] + Vec3(0, 0.1, 0)
        elif self.role == "librarian" and self.desk:
            g.player.position = g.safe_spot(cell_pos(*self.desk["cell"])) + Vec3(0, 0.1, 0)
        self.set_view(self.floor)
        if self.mode == "hide" and self.role == "catcher":
            self.inv[0] = "ask"
        elif self.mode == "hide" and self.role == "roommate":    # 使用者：室友沒有東西對標問館員 → 同學罩我
            self.inv[0] = "cover"
        merge_heads_now()
        self.built = True
        self.ready_me = True
        self.net.send({"t": "ready"})
        self.cover.enabled = self.cover_text.enabled = True
        self.cover_text.text = L("等大家準備好……", "Waiting for everyone...")
        self.check_go()

    def other_role(self):
        a, b = MODES[self.mode]
        return b if self.role == a else a

    # ---------- 多人：誰是誰 ----------
    def body_rng(self, pid):
        """這個玩家身體的亂數種子（每台算出來一樣：他的分身也用這個，才會一模一樣）。"""
        return random.Random(self.seed + 7 + 101 * pid)

    def underdog(self, role):
        """這一邊比對面少幾個人（1 對 3 的那一個人 → 2）；只有躲貓貓多人有。"""
        if self.mode != "hide":
            return 0
        a, b = MODES[self.mode]
        return max(0, self.team(b if role == a else a) - self.team(role))

    def limit(self, role):
        """這一邊每個人可以抓錯幾次（1 對 3 那一個人多 1 次）。"""
        return self.base_warn + max(0, self.underdog(role) - 1)

    def cd_mult(self):
        return UNDERDOG_CD.get(self.underdog(self.role), 0.75)

    def foes(self, alive=False):
        return [p for p in self.peers.values() if p.role != self.role and not p.left and not (alive and p.out)]

    def mates(self, alive=False):
        return [p for p in self.peers.values() if p.role == self.role and not p.left and not (alive and p.out)]

    def standing(self, role):
        """這一邊還有幾個人在場上（沒被抓、沒出局、沒離開）。"""
        n = sum(1 for p in self.peers.values() if p.role == role and not p.out and not p.left)
        return n + (1 if self.role == role and not self.out else 0)

    def team(self, role):
        return sum(1 for p in self.peers.values() if p.role == role) + (1 if self.role == role else 0)

    def foe_here(self):
        """在我正在看的這層、看得到的對手（抓得到、丟得中的那些人）。"""
        return [p for p in self.foes(alive=True) if p.avatar is not None and p.avatar.root.enabled]

    def check_go(self):
        live = [p for p in self.peers.values() if not p.left]
        if self.host and self.ready_me and all(p.ready for p in live) and not self.started:
            self.net.send({"t": "go"})
            self.go()

    def go(self):
        self.started = True
        self.warn_limit = self.limit(self.role)
        msg = {"roommate": L(f"你在 {self.floor}。先找張椅子坐下，裝成在讀書的樣子。", f"You're on {self.floor}. Find a chair and sit down, act like you're studying."),
               "catcher": L("閉眼 10 秒，室友正在躲……", "Eyes closed for 10 s, the roommate is hiding...") if self.mode == "hide" else L("室友在 2F–6F 某一層。裝成普通同學，去認出他！", "The roommate is on one of 2F-6F. Act like a normal student and spot them!"),
               "librarian": L("開館了。注意哪個同學怪怪的；監控室就在你旁邊。", "The library is open. Watch for odd students; the CCTV room is right next to you.")}[self.role]
        if self.char:
            name, skill, desc, _ = CHARS[self.role][self.char]
            q = SHORT.get(self.char, ("", ""))[1]
            msg += L(f"\n你是{name}：按 Q {skill}", f"\nYou are {name}: press Q for {skill}") + (L(f"（{q}）。", f" ({q}).") if q else L("。", "."))
            names = [CHARS[p.role][p.char][0] for p in self.foes() if p.char in CHARS.get(p.role, {})]
            if names:
                msg += L(f"\n對手是{'、'.join(names)}！", f"\nYour opponent: {', '.join(names)}!")
        if len(self.roster) > 2:
            nr, nc = self.team("roommate"), self.team("catcher")
            msg += (L(f"\n{nc} 鬼對 {nr} 室友：考古題全隊共用 {self.need} 份，任何一個室友溜出去就贏；"
                    f"{'抓光所有室友' if nr > 1 else '抓到室友'}鬼才贏。被抓的人改當觀戰。", f"\n{nc} catcher(s) vs {nr} roommates: {self.need} shared exams, any roommate escaping wins; "
                    f"the catchers win only by {'catching every roommate' if nr > 1 else 'catching the roommate'}. Caught players spectate."))
            k = self.underdog(self.role)
            if k and self.cd_mult() < 1:     # 1v2 不補（使用者 12/16），只有 1v3 有
                msg += L(f"\n你們人比較少：每人可以抓錯 {self.warn_limit} 次，技能冷卻只要 {int(self.cd_mult() * 100)}%。", f"\nYour side is smaller: each of you gets {self.warn_limit} wrong grabs, and skill cooldowns are only {int(self.cd_mult() * 100)}%.")
        if self.mode == "hide":
            self.show_brief()            # 任務卡已經寫了這些，不用再跳一大段提示
            self.g.show_hint(L("開始！", "Go!"), 2, level="info")
        else:
            self.g.show_hint(L("開始！", "Go!") + msg, 5, level="info")

    # ---------- 座位 ----------
    # 使用者（12/16）：室友不能出生在同一個地方；樓層越高（離出口越遠）坐得離那層考古題越近，越低越遠
    # 使用者 12/17：「沒有越高樓層離考古題越近」→ 以前照每層空位的「遠近排名」挑，各層座位分布差很多
    # （3F 最近的位子也要走 70 公尺，2F 最遠才 44），結果 2F 反而比 6F 近。改成照實際走路距離挑：
    START_WALK = {"2F": 60.0, "3F": 48.0, "4F": 36.0, "5F": 24.0, "6F": 14.0}   # 開局離這層考古題大約走幾公尺
    START_SEAT_SLACK = 8.0      # 有位子在目標 ±8 公尺內就坐著開局，不然站在那個距離的走道上

    def input(self, key):
        """雙人模式自己處理的按鍵；回傳 True 表示吃掉了。"""
        if self.brief.enabled and not key.endswith(" up"):     # 開局任務卡：按什麼都先關掉（按鍵照常有作用）
            self.close_brief()
        if key in ("tab", "tab up") and self.hud.on:      # 按住 Tab 看事件紀錄
            self.hud.show_log(key == "tab")
            return True
        if self.cctv is not None:
            if key in ("a", "left arrow"):
                self.cctv = (self.cctv - 1) % len(self.cams)
                self.show_cam()
            elif key in ("d", "right arrow"):
                self.cctv = (self.cctv + 1) % len(self.cams)
                self.show_cam()
            elif key in ("e", "escape"):
                self.close_cctv()
            return key in ("a", "d", "left arrow", "right arrow", "e", "escape")
        if self.picking_floor:            # 共用電梯：1–6 選樓層（要在道具鍵之前，不然按 1、2 會用掉道具）
            if key in "123456" and len(key) == 1:
                self.call_car(FLOORS[int(key) - 1])
                return True
            if key in ("escape", "e", "w", "a", "s", "d"):
                self.picking_floor = False
                return key in ("escape", "e")
        if self.ride is not None:
            if not self.in_car() and key in ("e", "w", "a", "s", "d", "escape"):   # 還在門口等：E 或移動就不搭了
                self.cancel_ride(L("你不等電梯了。", "You stop waiting for the lift."))
                return key in ("e", "escape")
            return key in ("1", "2", "q", "e")
        if key in ("1", "2"):
            self.use(int(key) - 1)
            return True
        if self.lift is not None:          # 運書電梯：W／S 選方向，E 或 Q 取消
            if key in ("w", "up arrow", "s", "down arrow"):
                # 使用者 12/16：可以多按一次跳兩層（W 一下上一層、兩下上兩層；反方向按回來）
                n = self.lift.get("n", 0) + (1 if key in ("w", "up arrow") else -1)
                i = FLOORS.index(self.floor) + n
                if abs(n) > LIFT_MAX:
                    self.g.show_hint(L(f"運書電梯一次最多跑 {LIFT_MAX} 層。", f"The book lift goes at most {LIFT_MAX} floors."), 1.5, level="info")
                elif not 0 <= i < len(FLOORS):
                    self.g.show_hint(BLOCKED.get((FLOORS[0 if i < 0 else -1], "down" if i < 0 else "up"), L("沒有那層。", "No such floor.")),
                                     2, level="info")
                else:
                    lf = self.lift
                    extra = LIFT_EXTRA[lf.get("locked", False)]
                    was2, now2 = abs(lf.get("n", 0)) >= 2, abs(n) >= 2
                    if now2 != was2:               # 跳兩層要多等幾秒（使用者 12/16：防 3F 直接空降 1F）
                        lf["t"] += extra if now2 else -extra
                        lf["full"] += extra if now2 else -extra
                    lf["n"] = n
                    lf["dir"] = None if n == 0 else "up" if n > 0 else "down"
                return True
            if key in ("e", "q"):
                self.lift = None
                self.skill_cd = 10
                self.g.show_hint(L("不搭了，從運書電梯爬出來。（10 秒後才能再用）", "Never mind, you climb out of the book lift. (usable again in 10 s)"), 2, level="info")
                return True
        if key == "q":
            before = self.skill_cd
            self.use_skill()
            if self.skill_cd > max(before, 0) + 0.5:          # 技能真的放出去了（進冷卻）：音效
                self.g.play("skill")
            return True
        return False

    # ---------- 每一幀 ----------
    def update(self):
        g = self.g
        msgs = self.net.poll()
        for i, m in enumerate(msgs):
            self.handle(m)
            if self.handed:          # 再來一局：之後的訊息交給選角大廳處理
                for rest in msgs[i + 1:]:
                    self.net.inbox.put(rest)
                return
        if not self.built:         # 還在蓋樓
            return
        self.lag_check = getattr(self, "lag_check", 0.0) - time.dt
        if self.lag_check <= 0 and self.started and not self.over:
            self.lag_check = 2.0
            worst = max(self.net.pings().values(), default=0)
            if worst >= LAG_WARN and _clock.monotonic() - getattr(self, "lag_told", -99) > 30:
                self.lag_told = _clock.monotonic()      # 使用者 12/18：網路延遲監測 → 太慢時提醒（30 秒最多一次）
                g.show_hint(L(f"網路延遲有點高（{worst} ms），畫面上的人可能慢半拍。按 ` 看連線狀態。", f"High network lag ({worst} ms); people on screen may lag behind. Press ` for connection info."), 3, level="info")
        for pr in self.peers.values():
            self.update_avatar(pr)
        self.hear()
        for a in list(self.alerts):
            a[0] -= time.dt
            if a[0] <= 0:
                self.alerts.remove(a)
                if not self.over:
                    g.show_hint(a[1], 4, level="report")
        if self.over:
            self.update_demo_again()
            return
        dt = time.dt
        self.grab_cd -= dt
        self.update_clones(dt)
        if not self.started:
            g.player.speed = 0
            return
        if self.host:
            self.time_left -= dt
        sec = int(self.time_left) + 1
        if sec <= 10 and sec != getattr(self, "count_sec", None) and self.time_left > 0:
            self.count_sec = sec                 # 最後 10 秒每秒「嗶」（12/18 P2）
            g.play("count", volume=0.35 + 0.05 * (10 - sec))
        if (self.mode == "hide" and not getattr(self, "go_played", False)
                and self.round - self.time_left >= HEADSTART):
            self.go_played = True                # 鬼睜開眼睛：兩邊都「登」一聲
            g.play("go")
        self.update_items(dt)
        self.update_skill(dt)
        blind = self.role == "catcher" and self.mode == "hide" and self.time_left > self.round - HEADSTART
        if self.changing > 0:
            self.changing -= dt
            if self.changing <= 0:
                self.finish_change()
        covered = blind or self.changing > 0
        if self.doing is not None:
            self.do_t += dt * (2 if self.speedread > 0 else 1)
            if self.do_t >= self.task_need():
                self.finish_task()
        self.update_lift(dt)
        self.update_car(dt)
        doing = self.doing is not None
        self.task_bg.enabled = self.task_bar.enabled = self.task_text.enabled = (doing or self.lift is not None
                                                                                  or self.ride is not None)
        if doing:
            self.task_bar.scale_x = 0.49 * min(1.0, self.do_t / self.task_need())
            self.task_text.text = L("翻書找考古題……（E 停下來）", "Searching for the exam... (E to stop)")
        elif self.ride is not None:
            self.task_bar.scale_x = 0.49 * min(1.0, 1 - self.ride["t"] / self.ride["full"])
            self.task_text.text = L(f"搭電梯去 {self.ride['to']}……", f"Taking the lift to {self.ride['to']}...")
        elif self.lift is not None:
            self.task_bar.scale_x = 0.49 * min(1.0, 1 - self.lift["t"] / self.lift["full"])
            n = self.lift.get("n", 0)
            pick = FLOORS[FLOORS.index(self.floor) + n] if n else L("還沒選", "none")
            self.task_text.text = L(f"搭運書電梯……W 往上／S 往下，最多 {LIFT_MAX} 層（現在：{pick}）　E 取消", f"Book lift... W up / S down, max {LIFT_MAX} floors (now: {pick})   E cancel")
        self.cover.enabled = self.cover_text.enabled = covered
        self.cover_text.y = 0.33 if self.brief.enabled else 0       # 任務卡在下面，倒數字移上去
        if self.brief_t > 0:
            self.brief_t -= min(time.dt, 0.1)     # 開局第一幀常常卡好幾秒（電腦慢），別一下就把任務卡關掉
            if self.brief_t <= 0:
                self.close_brief()
        elif self.brief.enabled and getattr(self, "brief_seated", False) and self.seat is None:
            self.close_brief()                  # 室友站起來了
        self.keys_tip.enabled = (self.started and not self.over and not self.out and not self.brief.enabled
                                 and self.round - self.time_left < KEYS_TIP_TIME)
        if blind:
            self.cover_text.text = L(f"閉上眼睛數到 10……　{int(self.time_left - (self.round - HEADSTART)) + 1}\n室友正在找地方躲", f"Eyes closed, counting to 10...   {int(self.time_left - (self.round - HEADSTART)) + 1}\nThe roommate is hiding")
        elif self.changing > 0:
            self.cover_text.text = L(f"在廁所換衣服……　{int(self.changing) + 1}", f"Changing in the toilet...   {int(self.changing) + 1}")
        if self.cctv is not None:
            self.cctv_text.text = (L(f"● REC　{self.cams[self.cctv][0]}　CAM {self.cctv + 1}/{len(self.cams)}"
                                   "　（A／D 切換，E 離開）", f"● REC   {self.cams[self.cctv][0]}   CAM {self.cctv + 1}/{len(self.cams)}"
                                   "   (A/D switch, E leave)"))
        sitting = self.seat is not None
        if self.stun > 0:
            self.stun -= dt
        frozen = (covered or self.stun > 0 or self.cctv is not None or self.slip > 0 or self.doing is not None or g.dialog.active
                  or self.lift is not None or self.ride is not None or g.state == "pause")
        if self.slip > 0:
            self.slip -= dt
            g.player.camera_pivot.rotation_z = math.sin(self.slip * 6) * 12 if self.slip > 0 else 0
        g.sneaking = bool(held_keys["control"] or held_keys["left control"])
        g.moving = any(held_keys[k] for k in "wasd") and not sitting and not frozen
        g.running = g.moving and bool(held_keys["shift"]) and not g.sneaking
        if g.running and self.role == "roommate" and self.mode == "hide" and not self.run_tip and not self.out:
            self.run_tip = True        # 新手引導：第一次跑步提醒一次
            g.show_hint(L("提示：跑步會有腳步聲，而且比路人快很多，鬼一看就知道是你！", "Tip: running makes footsteps and is much faster than NPCs. The catcher will spot you at once!"), 3, level="info")
        speed = 3.2 if g.running else 0.9 if g.sneaking else 1.25     # 走路速度跟路人差不多（1.0–1.45），Shift 是快走
        fast = max(1.7 if self.boost > 0 else 1.0, 1.6 if self.dash > 0 else 1.0,
                   ATHLETE_FAST if self.char == "athlete" else 1.0,
                   COVER_FAST if self.sprint > 0 else 1.0,
                   DRESS_FAST if self.dress_run > 0 else 1.0,
                   LOCK_FAST if g.running and self.my_lock and self.my_lock[0] == self.floor else 1.0)    # 不疊加，取比較快的
        slow = min(0.6 if self.boost < 0 else 1.0, TRAP_SLOW if self.trap_slow > 0 else 1.0)    # 喘氣和踩到感應器不疊加
        speed *= min(MAX_SPEEDUP, fast) * slow
        g.player.speed = 0 if (sitting or frozen) else speed
        g.update_body()
        if sitting:
            g.player.camera_pivot.y = 1.15
        g.update_prompt(off=covered or self.cctv is not None or g.dialog.active)
        if self.cctv is None:
            g.minimap.update(g.player, _Far)
        if self.host:               # 只算有人正在看的樓層，其他層的路人先停著
            for f in self.watched():
                if f in self.crowds:
                    self.crowds[f].update()
            if self.tasks:
                self.lure_npcs(dt)
            self.npc_trips(dt)
        if self.role == "roommate" and self.mode == "hide" and not self.out:
            self.mark_task()
        elif self.out:
            g.bang.enabled = False
        self.apply_npcs()          # 加入的那台（不管哪個角色）都要照房主傳來的位置動路人
        self.send_state()
        self.update_hud()
        if self.host and self.time_left <= 0:
            if self.mode == "hide":
                # 使用者（12/3）：撐到閉館算和局（不然室友整局坐著不動就贏，考古題變得可有可無）
                self.finish("draw", L(f"（叮咚）22:00 閉館了。室友只拿到 {len(self.done)}/{self.need} 份，抓人的也沒抓到人——和局。", f"(Chime) 22:00, closing time. The roommate got only {len(self.done)}/{self.need} exams and the catcher caught no one: draw."))
            else:
                self.finish("librarian", L("（叮咚）22:00 閉館了，抓人的沒抓到室友，也被館員盯到最後。", "(Chime) 22:00, closing time. The catcher didn't catch the roommate, but the librarian watched them till the end."))

    SKILL_ICON = {"senior": "scan", "athlete": "dash", "guard": "lock", "stalker": "trap", "dresser": "dress",
                  "faker": "frame", "nerd": "elim", "shy": "cloak", "twin": "twin", "worker": "lift"}

    def finish(self, winner, why, send=True):
        if self.over:
            return
        self.over = True
        g = self.g
        if self.cctv is not None:
            self.close_cctv()
        if send:
            self.net.send({"t": "end", "w": winner, "why": why})
        self.cover.enabled = self.cover_text.enabled = False
        self.book_screen.enabled = False
        self.close_brief()
        self.doing = None
        g.dialog.reset()
        self.task_bg.enabled = self.task_bar.enabled = self.task_text.enabled = False
        g.bang.enabled = False
        self.skill_text.enabled = self.skill_bg.enabled = False
        self.hud.show(False)
        g.cleared = True
        g.player.speed = 0
        g.player.camera_pivot.rotation_z = 0
        g.update_prompt(off=True)
        self.winner = winner
        head = self.head_for(winner)
        if winner in (None, "draw"):
            g.play("chime")
        else:
            g.play("win" if winner == self.role else "lose")      # 12/18 P2：勝負音樂
        self.head, self.why = head, why
        self.gone = winner is None
        if not self.gone:
            self.net.send({"t": "stats", "s": self.my_stats()})
        self.draw_result()

    def update_demo_again(self):
        """Demo 模式：結算畫面放一段時間沒人按，就自動「同一邊再來」（兩台都會自動按 → 回選角大廳）；
        對方斷線了就回開房畫面。"""
        if not getattr(self.g, "demo", False) or self.handed:
            return
        self.demo_t = getattr(self, "demo_t", 0.0) + min(time.dt, 0.1)
        left = self.gone or any(p.left for p in self.peers.values())
        wait = DEMO_BACK if left else DEMO_AGAIN
        rest = max(0, int(wait - self.demo_t) + 1)
        if getattr(self, "demo_text", None) is None:
            self.demo_text = Text(parent=camera.ui, position=(0, 0.46), origin=(0, 0), scale=0.9, z=-0.9,
                                  color=color.rgb32(255, 220, 140), background=True)
        self.demo_text.text = (L(f"Demo：{rest} 秒後回開房畫面", f"Demo: back to the host screen in {rest} s") if left else
                               L(f"Demo：{rest} 秒後自動回選角大廳（給下一組玩）", f"Demo: back to the character lobby in {rest} s (next group's turn)"))
        if self.demo_t < wait:
            return
        self.demo_text.enabled = False
        if left:
            self.g.to_lobby()
        elif not self.again_me:
            self.want_again(False)

    def want_again(self, swap=False):
        """R：同一邊再來一局；T：換邊再來一局（使用者 12/3）。兩邊選的要一樣才開始，按錯可以再按另一個改。"""
        pick = "swap" if swap else "same"
        if not self.over or self.gone or self.again_me == pick or self.handed or any(p.left for p in self.peers.values()):
            return
        self.again_me = pick
        self.net.send({"t": "again", "swap": swap})
        self.draw_result()
        self.check_again()

    def check_again(self):
        """兩邊都按了 R：房主決定新的種子，叫兩邊回選角大廳（巡館模式直接開始）。"""
        if not (self.again_me and self.host and all(p.again == self.again_me and not p.left for p in self.peers.values())):
            return
        seed = random.randrange(1, 10 ** 9)
        roster = swap_roster(self.roster) if self.again_me == "swap" else dict(self.roster)
        m = {"t": "lobby" if self.mode == "hide" else "start", "seed": seed, "mode": self.mode,
             "roster": {str(k): v for k, v in roster.items()}, "need": self.need}
        for pid in self.peers:
            self.net.send(dict(m, role=roster[pid], to=pid))
        self.hand_back(dict(m, role=roster[self.me]))

    def hand_back(self, m):
        """把連線交還給雙人面板，收掉這局，回選角大廳（或直接開新局）。"""
        duo, net = self.g.duo, self.net
        self.handed = True
        self.g.to_lobby(keep_net=True)
        duo.net = net
        duo.mode = m["mode"]
        duo.roster = {int(k): v for k, v in (m.get("roster") or {}).items()} or None
        duo.need = m.get("need", self.need)
        if m["t"] == "lobby":
            duo.enter_pick(m["role"], m["seed"], m["mode"])
        else:
            duo.begin(m["role"], m["seed"], m["mode"])

    def stop(self, keep_net=False):
        if getattr(self, "demo_text", None) is not None:
            destroy(self.demo_text)
            self.demo_text = None
        for a in self.ears.values():
            try:
                a.stop(destroy=True)
            except Exception:
                pass
        self.ears = {}
        for a in self.clone_ears:
            try:
                a.stop(destroy=True)
            except Exception:
                pass
        self.clone_ears = []
        self.clear_clones()
        for tr in list(self.traps):
            self.remove_trap(tr["id"])
        fastops.bulk_destroy(self.puffs)
        self.puffs = []
        if not keep_net:
            self.net.close()
        if self.result is not None:
            fastops.bulk_destroy([self.result])
            self.result = None
        for b in getattr(self, "btns", None) or []:
            b.on_click = int         # 換成什麼都不做：按鈕記得「按了要叫這一局做什麼」，不清掉的話整局的資料都放不掉
            destroy(b)
        self.btns = None
        if self.cctv is not None:
            self.close_cctv()
        g = self.g
        g.dialog.reset()
        for pr in self.peers.values():
            if pr.avatar and pr.avatar is not g.librarian:
                fastops.bulk_destroy(fastops._descendants(pr.avatar.root) + [pr.avatar.root])
            pr.avatar = None
        for crowd in self.crowds.values():
            crowd.clear()
        self.crowds = {}
        doomed = []
        for e in list(self.roots.values()) + list(self.puddles.values()) + self.books:
            doomed += fastops._descendants(e) + [e]
        fastops.bulk_destroy(doomed)
        self.roots, self.puddles, self.books = {}, {}, []
        if self.beam is not None:
            fastops.bulk_destroy([self.beam])
            self.beam = None
        g.bang.enabled = False
        # 這局的介面拆掉（以前只是關掉，每打一局就多二十幾個留在記憶體裡）
        ui = [self.cover, self.cover_text, self.brief, self.keys_tip, self.book_screen, self.cctv_tint, self.cctv_text,
              self.task_bg, self.task_bar, self.task_text, self.skill_text, self.skill_bg]
        for pair in self.slots:
            ui += pair
        doomed = []
        for e in ui:
            e.enabled = False
            back = getattr(e, "background_entity", None)      # 字的底色是另一個 Entity
            doomed += ([back] if back else []) + fastops._descendants(e) + [e]
        fastops.bulk_destroy(doomed)
        self.hud.show(False)
        for e in (g.clock_text, g.goal_text, g.look_text):
            e.enabled = True
        g.player.camera_pivot.rotation_z = 0
        g.minimap.mark(None)
        g.minimap.mark_more([])
        self.pings = []
        g.librarian.root.enabled = True
        g.hide_note()
