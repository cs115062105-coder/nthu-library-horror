"""連線大廳的流程（從 versus.py 拆出來）。"""
from lang import L
import random
from net import Net, Scanner, host_name, local_ip
from ursina import Entity
from vs_common import (CHARS, COMBOS, MODES, NEED, NEED_CHOICES, ROLE_NAME, roster_roles)


class DuoPanel:
    """連線的流程：選模式 → 開房間（選邊、幾對幾、幾份考古題）／加入（自動找到的房間或輸入 IP）→ 等人到齊 → 選角大廳 → 開始。
    畫面由 menu.Lobby 畫（duo_mode／duo_room／duo_wait），這裡只管連線和狀態。
    多人（使用者 12/13）：躲貓貓最多 4 人（1 對 1、1 鬼對 2／3 室友、2 鬼對 2 室友）；巡館還是 2 人。"""

    def __init__(self, lobby, game):
        self.lobby, self.game = lobby, game
        self.net = None
        self.scanner = None
        self.mode = "hide"
        self.my_role = "catcher"
        self.host_pick = 0           # 開房間時要當哪一邊（MODES[mode] 的第幾個）
        self.combo_i = 0             # COMBOS 的第幾個
        self.need = NEED
        self.roster = None           # 編號 → 角色
        self.joined = []             # 房主：已經加入的人（編號）
        self.size = 2
        self.ip_text = "192.168."
        self.status = ""
        self.waiting = None          # "host"：開好房間等人；"join"：連線中
        self.join_ip = None
        self._ip = None
        self.picking = False
        self.picks = {}              # 編號 → {"c": 角色, "ready", "chosen"}
        self.char = None
        self.ready_me = False
        self.root = Entity(enabled=False)       # 舊程式（測試腳本）會碰到：留一個空的
        from pickroom import PickRoom
        self.room = PickRoom(game)      # 3D 選角大廳（使用者：做成真的大廳，走到角色前按 E）
        self.driver = Entity(update=self.update)

    # 舊名字（選角大廳、測試用）
    @property
    def ready_them(self):
        return bool(self.picks) and all(v["ready"] for v in self.picks.values())

    @property
    def their_chosen(self):
        return bool(self.picks) and all(v["chosen"] for v in self.picks.values())

    @property
    def combo(self):
        return COMBOS[self.combo_i] if self.mode == "hide" else (1, 1)

    def my_ip(self):
        if self._ip is None:
            self._ip = local_ip()
        return self._ip

    def room_list(self):
        if not self.scanner:
            return []
        return [r for r in self.scanner.list() if r[0] != self.my_ip()] or \
            [r for r in self.scanner.list()]

    def type_ip(self, ch):
        if ch is None:
            self.ip_text = self.ip_text[:-1]
        elif len(self.ip_text) < 15:
            self.ip_text += ch
        self.lobby.dirty = True

    def pick(self, mode):
        if self.net and mode != self.mode:      # 換模式：已經開好的房間關掉，重新開
            self.net.close()
            self.net = None
            self.waiting = None
        self.mode = mode
        self.status = ""

    def cycle_combo(self, step):
        self.combo_i = (self.combo_i + step) % len(COMBOS)
        self.lobby.dirty = True

    def cycle_need(self, step):
        k = NEED_CHOICES.index(self.need) if self.need in NEED_CHOICES else 1
        self.need = NEED_CHOICES[(k + step) % len(NEED_CHOICES)]
        self.lobby.dirty = True

    def open(self, status=""):
        """從主選單進來：先選模式。"""
        self.status = status
        self.lobby.sel["duo_mode"] = 0 if self.mode == "hide" else 1
        self.lobby.go("duo_mode")

    def cancel(self):
        if self.net:
            self.net.close()
            self.net = None
        self.waiting = None
        self.picking = False
        self.joined = []
        self.status = ""

    def stop_scan(self):
        if self.scanner:
            self.scanner.close()
            self.scanner = None

    # ---------- 選角大廳 ----------
    def enter_pick(self, role, seed, mode):
        self.picking = True
        self.waiting = None
        self.stop_scan()
        self.pick_role, self.pick_seed, self.pick_mode = role, seed, mode
        self.keys = list(CHARS[role])
        self.char = self.keys[0]
        self.ready_me = False
        me = self.net.pid if self.net else 0
        if not self.roster:
            a, b = MODES[mode]
            self.roster = {me: role, 1 - me if me in (0, 1) else 0: b if role == a else a}
        self.picks = {pid: {"c": None, "ready": False, "chosen": False} for pid in self.roster if pid != me}
        self.lobby.hide()
        self.room.enter(self)
        self.refresh_pick()

    def peer_rows(self):
        """選角大廳上方：其他每個人的狀態 [(名字, 選好了沒, 準備好了沒)]。"""
        me = self.net.pid if self.net else 0
        out = []
        count = {}
        for pid in sorted(self.picks):
            role = self.roster.get(pid, "?")
            count[role] = count.get(role, 0) + 1
            many = sum(1 for k, v in self.roster.items() if v == role and k != me) > 1
            name = (L("隊友", "Teammate") if role == self.pick_role else ROLE_NAME.get(role, L("對方", "Opponent"))) + (str(count[role]) if many else "")
            v = self.picks[pid]
            out.append((name, v["chosen"], v["ready"]))
        return out

    def back_to_room(self, status):
        self.game.to_lobby()
        self.lobby.show("duo_room")
        self.status = status
        self.lobby.dirty = True

    def leave_room(self):
        """在 3D 選角大廳按 Esc：斷線、回到雙人連線的開房／加入畫面。"""
        self.room.exit()
        if self.net:
            self.net.close()
            self.net = None
        self.picking = False
        self.back_to_room(L("你離開了選角大廳。", "You left the character lobby."))

    def refresh_pick(self):
        self.room.refresh()

    def choose(self, i):
        if self.ready_me:
            return
        self.char = self.keys[i]
        self.send_pick()

    def toggle_ready(self):
        self.ready_me = not self.ready_me
        self.send_pick()
        self.check_both()

    def send_pick(self):
        if self.net:
            self.net.send({"t": "char", "c": self.char, "ready": self.ready_me, "chosen": self.room.chosen})
        self.refresh_pick()

    def check_both(self):
        if self.net and self.net.is_host and self.ready_me and self.ready_them:
            chars = {str(k): v["c"] for k, v in self.picks.items()}
            chars[str(self.net.pid)] = self.char
            m = {"t": "start", "seed": self.pick_seed, "mode": self.pick_mode, "need": self.need,
                 "roster": {str(k): v for k, v in self.roster.items()}, "chars": chars}
            for pid in self.picks:
                self.net.send(dict(m, role=self.roster[pid], to=pid))
            self.begin(self.pick_role, self.pick_seed, self.pick_mode, chars)

    def fresh(self):
        if self.net:
            self.net.close()
        self.net = Net()
        return self.net

    def host(self, k):
        role = MODES[self.mode][k]
        self.my_role = role
        self.stop_scan()
        nc, nr = self.combo
        self.size = nc + nr
        self.joined = []
        self.roster = None
        info = {"name": host_name(), "mode": self.mode, "role": role, "size": self.size,
                "combo": [nc, nr], "need": self.need}
        try:
            self.fresh().host(info, max_peers=self.size - 1)
        except OSError as e:
            self.net = None
            self.status = L(f"開不了房間：{e.strerror or e}", f"Can't host a room: {e.strerror or e}")
            self.lobby.dirty = True
            return
        self.waiting = "host"
        self.status = ""
        if self.lobby.root.enabled:
            self.lobby.go("duo_wait")

    def search(self):
        """自動找第一個房間直接加入（測試腳本用；畫面上是列出房間讓人點）。"""
        self.fresh().search()
        self.status = L("找房間中……（最多 6 秒）", "Looking for rooms... (up to 6 s)")

    def join(self, ip=None):
        ip = (ip or self.ip_text).strip()
        if ip.count(".") != 3 or not all(p.isdigit() for p in ip.split(".")):
            self.status = L("IP 格式不對，例如 192.168.0.12", "Invalid IP, e.g. 192.168.0.12")
            self.lobby.dirty = True
            return
        self.stop_scan()
        self.roster = None
        self.fresh().join(ip)
        self.waiting = "join"
        self.join_ip = ip
        self.status = L(f"連線到 {ip} 中……", f"Connecting to {ip}...")
        if self.lobby.root.enabled:
            self.lobby.go("duo_wait")

    def all_in(self):
        """房主：人到齊了 → 分配角色，大家一起進選角大廳（巡館直接開始）。"""
        net = self.net
        net.seal()
        seed = random.randrange(1, 10 ** 9)
        others = sorted(self.joined)
        base = roster_roles(self.my_role, self.combo, len(others) + 1)
        self.roster = {0: self.my_role, **{pid: base[k + 1] for k, pid in enumerate(others)}}
        m = {"seed": seed, "mode": self.mode, "need": self.need,
             "roster": {str(k): v for k, v in self.roster.items()}}
        if self.mode == "hide":     # 躲貓貓：先進選角大廳
            for pid in others:
                net.send(dict(m, t="lobby", role=self.roster[pid], to=pid))
            self.enter_pick(self.my_role, seed, self.mode)
        else:
            for pid in others:
                net.send(dict(m, t="start", role=self.roster[pid], to=pid))
            self.begin(self.my_role, seed, self.mode)

    def update(self):
        # 停在「開房間／加入」畫面時一直找房間
        on_room = self.lobby.root.enabled and self.lobby.screen == "duo_room"
        if on_room and not self.scanner and not self.net:
            self.scanner = Scanner()
        elif not on_room and self.scanner:
            self.stop_scan()
        if self.scanner and self.scanner.error and not self.status:
            self.status = self.scanner.error
        while self.net:
            try:
                m = self.net.inbox.get_nowait()
            except Exception:
                return
            t = m.get("t")
            src = m.get("from")
            if t == "joined":           # 我是房主：有人進來了
                if src not in self.joined:
                    self.joined.append(src)
                n = len(self.joined) + 1
                self.net.send({"t": "count", "n": n, "size": self.size})
                self.status = L(f"{n}/{self.size} 人", f"{n}/{self.size} players")
                self.lobby.dirty = True
                if n >= self.size:
                    self.all_in()
            elif t == "count":
                self.status = L(f"連上了！房間 {m['n']}/{m['size']} 人，等其他人加入……", f"Connected! Room {m['n']}/{m['size']} players, waiting for others...")
                self.lobby.dirty = True
            elif t == "welcome":
                self.status = L("連上了！等其他人加入……", "Connected! Waiting for others...")
                self.lobby.dirty = True
            elif t == "lobby":
                self.roster = {int(k): v for k, v in (m.get("roster") or {}).items()} or None
                self.need = m.get("need", NEED)
                self.enter_pick(m["role"], m["seed"], m["mode"])
            elif t == "char":
                if src in self.picks:
                    self.picks[src] = {"c": m.get("c"), "ready": bool(m.get("ready")), "chosen": bool(m.get("chosen"))}
                if self.picking:
                    self.refresh_pick()
                    self.check_both()
            elif t == "lp":
                self.room.remote(m)
            elif t == "found":
                self.waiting, self.join_ip = "join", m["ip"]
                self.status = L(f"找到房間 {m['ip']}，連線中……", f"Found room {m['ip']}, connecting...")
            elif t == "connected":
                self.status = L("連上了！等房主開始……", "Connected! Waiting for the host to start...")
            elif t == "start":
                if m.get("roster"):
                    self.roster = {int(k): v for k, v in m["roster"].items()}
                self.need = m.get("need", self.need)
                self.begin(m["role"], m["seed"], m.get("mode", "hide"), m.get("chars"))
            elif t == "fail":
                self.net.close()
                self.net = None
                self.waiting = None
                if self.lobby.root.enabled and self.lobby.screen == "duo_wait":
                    self.lobby.go("duo_room", sound=False)
                self.status = m["why"]
                self.lobby.dirty = True
            elif t in ("lost", "bye"):
                host_gone = not self.net.is_host and (src in (None, 0) or t == "lost")
                if self.net.is_host and self.waiting == "host" and not self.picking:     # 還在等人：有人走了就少一個
                    if src in self.joined:
                        self.joined.remove(src)
                    n = len(self.joined) + 1
                    self.net.send({"t": "count", "n": n, "size": self.size})
                    self.status = L(f"{n}/{self.size} 人", f"{n}/{self.size} players")
                    self.lobby.dirty = True
                    continue
                if not host_gone and not self.picking:     # 加入的人：等人時別人走了，房主會更新人數
                    continue
                self.net.close()
                self.net = None
                self.waiting = None
                why = L("房主離開了。", "The host left.") if host_gone else L("有人斷線了，回到開房間畫面。", "Someone disconnected; back to the host screen.")
                if self.picking:
                    self.picking = False
                    self.room.exit()
                    self.back_to_room(why if len(self.roster or {}) > 2 else L("對方斷線了。", "The other player disconnected."))
                else:
                    if self.lobby.root.enabled and self.lobby.screen == "duo_wait":
                        self.lobby.go("duo_room", sound=False)
                    self.status = L("對方斷線了。", "The other player disconnected.") if len(self.roster or {}) <= 2 else why
                    self.lobby.dirty = True

    def begin(self, role, seed, mode, chars=None):
        net, self.net = self.net, None       # 連線交給遊戲，大廳不再收訊息
        char = self.char if self.picking else None
        if chars is None:
            chars = {str(k): v["c"] for k, v in self.picks.items()}
        self.picking = False
        self.room.exit()
        self.waiting = None
        self.stop_scan()
        self.lobby.hide()
        self.game.start_versus(net, role, seed, mode, char, roster=self.roster, chars=chars, need=self.need)
