"""雙人模式：連線：送狀態、對方的身體、聽腳步、收訊息（從 versus.py 拆出來，行為不變）。"""
from lang import L
import fastops
import math
import random
from crowd import dress_outfit
from ursina import Vec3, time
from world import cell_pos
from vs_common import (ALERT_DELAY, CHARS, COVER_SEEN, GRAB_OK, LOCK_NOTASK, LOCK_TIME, PROBE_FUZZ, RELOCK, ROLE_NAME, TRAP_OUTLINE, angle_lerp)


class SyncMixin:
    """Versus 的一部分：連線：送狀態、對方的身體、聽腳步、收訊息。self 就是 Versus。"""

    def send_state(self):
        g, p = self.g, self.g.player
        self.send_t -= time.dt
        if self.send_t <= 0:
            self.send_t = 0.05
            mode = 4 if self.seat is not None else (2 if g.running else 3 if g.sneaking else 1) if g.moving else 0
            hidden = self.changing > 0 or self.cloak > 0 or self.in_car() or self.out
            self.net.send({"t": "s", "x": round(p.x, 2), "z": round(p.z, 2), "y": round(p.rotation_y, 1),
                           "p": round(p.camera_pivot.rotation_x, 1), "m": mode, "h": hidden,
                           "f": self.floor, "v": self.view, "q": self.sprint > 0,
                           "seat": -1 if self.seat is None else self.seat,
                           "d": 1 if self.doing is not None else 0, "j": round(g.jump_y, 2), "o": self.out})
        views = {pr.s.get("v", "1F") for pr in self.peers.values() if pr.s and not pr.left}
        if self.host and views:
            self.npc_t -= time.dt
            if self.npc_t <= 0:
                self.npc_t = 0.05        # 使用者（12/3）：路人跟真人一樣 0.05 秒同步一次，看起來一樣順
                for f in sorted(views):       # 多人：每個有人在看的樓層各傳一份
                    if f not in self.crowds:
                        continue
                    rows = []
                    for n in self.crowds[f].npcs:
                        pose = 3 if n.away else 2 if n.mode == "read" else 0 if n.pause > 0 or n.mode == "talk" or n.at_exit else 1
                        rows.append([round(n.root.x, 2), round(n.root.z, 2), round(n.root.rotation_y), pose])
                    self.net.send({"t": "n", "f": f, "a": rows, "time": round(self.time_left, 1)})

    def update_avatar(self, pr):
        s, a = pr.s, pr.avatar
        if not s or not a:
            return
        here = s.get("f", "1F") == self.view
        was = a.root.enabled
        a.root.enabled = here and not s.get("h") and not pr.out and not pr.left   # 不在這層、換衣服、被抓了都看不到
        if not a.root.enabled:
            return
        k = 1.0 if not was else min(1.0, time.dt * 12)
        spots = self.spots.get(s.get("f", "1F"), [])
        if s["m"] == 4 and 0 <= s["seat"] < len(spots):
            spot = spots[s["seat"]]
            if a.net_pose != 4:
                a.sit()
            a.root.position = spot[0]
            a.root.rotation_y = spot[2]
            if pr.char == "nerd" and hasattr(a, "update_glance"):
                # 書呆子被動（使用者 12/9：還要再強）：坐著埋頭苦讀，頭不跟著真人視線轉，跟路人讀者一模一樣
                a.t += time.dt
                a.update_glance()
                lift = min(1.0, abs(a.look_yaw) / 30)
                a.torso.rotation_x = 15 - 9 * lift
                a.head.rotation = (22 - 24 * lift + math.sin(a.t * 1.3) * 1.5, a.look_yaw * 0.65, 0)
            else:
                look = (s["y"] - spot[2] + 180) % 360 - 180      # 坐著時頭跟著真人的視線轉：這就是破綻
                a.head.rotation = (max(-20, min(35, s["p"] + 10)), max(-70, min(70, look)), 0)
                a.torso.rotation_x = 15 if s["p"] > 5 else 3
        else:
            target = Vec3(s["x"], 0, s["z"])
            d = target - a.root.position
            a.root.position = target if d.length() > 4 else a.root.position + d * k
            a.root.y = s.get("j", 0.0)          # 對方在跳：路人不會跳，看到就知道是真人
            a.root.rotation_y = angle_lerp(a.root.rotation_y, s["y"], k)
            if s["m"] in (1, 2, 3):
                a.walk_anim({1: 6, 2: 11, 3: 4}[s["m"]])
            else:
                a.idle()
            a.head.rotation = (max(-25, min(25, s["p"])), 0, 0)
        a.net_pose = s["m"] if s["m"] in (0, 4) else 1

    def hear(self):
        """方向性聲音（使用者同意做）：同一層的對方在跑步，遠遠就聽得到腳步聲；在翻書櫃，近一點聽得到翻書聲。
        左右聲道照對方在你左邊還右邊，越近越大聲。走路、躡手躡腳不出聲（路人走路也沒聲音，不能變成破綻）。"""
        if self.over or not self.ears:
            return
        self.hear_t -= time.dt
        if self.hear_t > 0:
            return
        ear = self.char == "athlete"                # 體保生被動（使用者 12/9）：腳步聲聽得比較遠，近距離連走路都聽得到
        p = self.g.player
        best = None
        for pr in self.peers.values():              # 多人：聽得到的人裡挑最近的那個
            s = pr.s
            if not s or pr.out or pr.left or s.get("f") != self.floor or s.get("h"):
                continue
            if s.get("m") == 2 and not s.get("q"):      # 同學罩我衝刺中：跑步沒聲音
                kind, reach, gap, loud = "step", 30.0 if ear else 22.0, 0.32, 0.9
            elif ear and s.get("m") == 1:
                kind, reach, gap, loud = "step", 6.0, 0.55, 0.5
            elif s.get("d"):
                kind, reach, gap, loud = "page", 9.0, 1.1, 0.8
            else:
                continue
            to = Vec3(s["x"] - p.x, 0, s["z"] - p.z)
            dist = to.length()
            if dist <= reach and (best is None or dist / reach < best[0]):
                best = (dist / reach, kind, reach, gap, loud, to, dist)
        if best is None:
            self.hear_t = 0.1
            return
        _, kind, reach, gap, loud, to, dist = best
        self.hear_t = gap
        a = self.ears[kind]
        a.volume = (loud * (1 - dist / reach) ** 1.5 + 0.04) * self.g.sfx_volume
        a.balance = max(-0.5, min(0.5, (to.normalized().dot(p.right) if dist > 0.1 else 0) * 0.5))
        a.play()

    # ---------- 收訊息 ----------
    def handle(self, m):
        t = m.get("t")
        g = self.g
        if m.get("to") is not None and m.get("to") != self.me:
            return
        pid = m.get("from")
        pr = self.peers.get(pid)
        if pr is None and t not in ("lost", "bye", "go", "n", "npcswap", "car", "pick", "end"):
            return          # 不認識的人（舊版、或已經不在名單上）
        mate = pr is not None and pr.role == self.role
        if t == "s":
            seat = m.get("seat", -1)
            seat = (m.get("f", "1F"), seat) if seat >= 0 else None
            if seat != pr.seat:
                self.take_seat(pr.seat, False)
                self.take_seat(seat, True)
            pr.seat = seat
            pr.s = m
        elif t == "npcmove":         # 影分身跟路人換位置：開房間那台把路人搬過去
            self.move_npc(m["f"], m["i"], Vec3(m["x"], 0, m["z"]))
        elif t == "npcswap":
            # 房主那邊兩個路人走進樓梯間／電梯、交換了樓層；ia／ib 是交換「前」的編號
            ia = m["ia"]
            ib = m["ib"]
            self.swap_npcs(m["fa"], ia, m["fb"], ib, Vec3(m["ea"][0], 0, m["ea"][1]), Vec3(m["eb"][0], 0, m["eb"][1]))
        elif t == "n":
            self.npc_rows[m.get("f", "1F")] = m["a"]
            self.time_left = m["time"]
        elif t == "ready":
            pr.ready = True
            self.check_go()
        elif t == "go":
            self.go()
        elif t == "warn":
            pr.warn = m["n"]
            f = m.get("f")
            cap = self.limit(pr.role)
            if pr.warn >= cap and self.mode == "hide":
                pr.out = True
            if mate:
                g.show_hint(L(f"隊友在 {f} 抓錯人了（{pr.warn}/{cap}）", f"A teammate grabbed the wrong person on {f} ({pr.warn}/{cap})") +
                            (L("，他出局了！", ", they're out!") if pr.out else ""), 2.5, level="report")
            elif self.role == "roommate":
                g.show_hint(L(f"抓人的在 {f} 抓錯人了！（{pr.warn}/{cap}）", f"The catcher grabbed the wrong person on {f}! ({pr.warn}/{cap})") +
                            (L("他出局了！", " They're out!") if pr.out else ""), 2.5, level="report")
            elif self.role == "librarian":
                g.show_hint(L(f"{f} 有同學被騷擾！（抓人的抓錯 {pr.warn}/{cap}）", f"Someone is harassing students on {f}! (catcher misses {pr.warn}/{cap})"), 3, level="report")
                self.ping(f, Vec3(m.get("x", 0), 0, m.get("z", 0)))
            else:
                g.show_hint(L(f"館員盤查錯人了。（{pr.warn}/{cap}）", f"The librarian questioned the wrong person. ({pr.warn}/{cap})"), 2.5, level="report")
            if pr.out:
                self.after_out()
        elif t == "grab_try":        # 鬼說他抓到我了：用我自己真正的位置判定（使用者 12/18）
            p = g.player.position
            d = (Vec3(m["x"], 0, m["z"]) - Vec3(p.x, 0, p.z)).length()
            ok = (not self.out and not self.over and self.role == "roommate" and m.get("f") == self.floor
                  and not self.in_car() and d <= GRAB_OK)
            if ok:
                self.net.send({"t": "caught", "who": self.me, "by": pid})
                g.play("punch")
                self.become_spectator(L("你被抓到了！改當觀戰：可以自由走動、走樓梯（別人看不到你）。"
                                      "隊友任何一個溜出去，全隊就贏！", "You got caught! Now spectating: walk freely and take the stairs (nobody can see you). "
                                      "If any teammate escapes, the whole team wins!"))
                self.after_out()
            else:
                self.net.send({"t": "grab_miss", "to": pid, "who": self.me})
                if not self.out and not self.over:
                    g.show_hint(L("鬼撲了個空！好險，你剛好不在那裡。", "The catcher grabbed thin air! Close call, you weren't there."), 2.5, level="good")
        elif t == "grab_miss":
            g.show_hint(L("撲了個空！他剛剛已經不在那裡了（不算抓錯）。", "Missed! They had already moved (not a wrong grab)."), 2.5, level="info")
        elif t == "caught":          # 某個室友被抓了（多人：被抓的改當觀戰）
            who = m.get("who")
            if m.get("by") == self.me and who in self.peers:      # 我抓到的（對方確認過）
                pr = self.peers[who]
                pr.out = True
                if pr.avatar is not None:
                    pr.avatar.root.enabled = False
                self.n_caught = getattr(self, "n_caught", 0) + 1
                self.after_out()
                if not self.over:
                    g.play("caught")
                    g.show_hint(L(f"抓到一個室友！他出局了，還剩 {self.standing('roommate')} 個。", f"Caught a roommate! They're out, {self.standing('roommate')} left."), 3, level="good")
                return
            if who == self.me:
                g.play("punch")
                self.become_spectator(L("你被抓到了！改當觀戰：可以自由走動、走樓梯（別人看不到你）。"
                                      "隊友任何一個溜出去，全隊就贏！", "You got caught! Now spectating: walk freely and take the stairs (nobody can see you). "
                                      "If any teammate escapes, the whole team wins!"))
            elif who in self.peers:
                self.peers[who].out = True
                if self.peers[who].avatar is not None:
                    self.peers[who].avatar.root.enabled = False
                if self.role == "roommate":
                    g.show_hint(L(f"隊友被抓到了！還剩 {self.standing('roommate')} 個室友在場上。", f"A teammate got caught! {self.standing('roommate')} roommates still free."), 3, level="danger")
                else:
                    g.show_hint(L(f"隊友抓到一個室友！還剩 {self.standing('roommate')} 個。", f"Your teammate caught a roommate! {self.standing('roommate')} left."), 3, level="good")
            self.after_out()
        elif t == "fx":
            if m["k"] == "puddle":       # 隊友倒的水自己人踩不會滑
                self.add_puddle(m["id"], m.get("f", "1F"), m["x"], m["z"], mine=mate)
            elif m["k"] == "dry" and m["id"] in self.puddles:
                fastops.bulk_destroy([self.puddles.pop(m["id"])])
            elif m["k"] == "book":
                self.throw(m.get("f", "1F"), Vec3(m["x"], m["y"], m["z"]), Vec3(m["dx"], m["dy"], m["dz"]), mine=False)
        elif t == "lock" and mate:
            self.relock[m["f"]] = m["s"] + RELOCK
            g.show_hint(L(f"隊友把 {m['f']} 的樓梯、電梯封鎖了 {m['s']} 秒。", f"Your teammate locked the stairs and lift on {m['f']} for {m['s']} s."), 2.5, level="info")
        elif t == "lock":
            self.locks[m["f"]] = m["s"]
            here = m["f"] == self.floor and not self.in_car() and not self.out
            if here and self.ride is not None:      # 還在門口等電梯就被封鎖：電梯不來了
                self.cancel_ride(L("電梯被糾察隊長封鎖了，不來了！", "The Hall Monitor locked the lift. It's not coming!"))
            self.net.send({"t": "lock_ans", "f": m["f"], "here": here and not self.out, "to": pid})     # 關門警報：只回答在不在這層
            if here:
                g.show_hint(L(f"喀嚓——{m['f']} 的樓梯、電梯被鎖住了（{m['s']} 秒）！糾察隊長知道你在這層，{LOCK_NOTASK} 秒內也不能翻考古題。", f"Click! The stairs and lift on {m['f']} are locked ({m['s']} s)! The Hall Monitor knows you're here, and you can't search for {LOCK_NOTASK} s."), 4, level="danger")
        elif t == "lock_ans":
            la = self.lock_answers
            if la is None or la[0] != m["f"] or la[2]:
                return
            la[1] += 1
            if m.get("here"):
                la[2] = True
                g.play("sting", volume=0.4)
                g.show_hint(L(f"！{m['f']} 有人！室友就在這層，{LOCK_TIME} 秒內他跑不掉，前 {LOCK_NOTASK} 秒也不能翻考古題。", f"! Someone's on {m['f']}! The roommate is here and can't leave for {LOCK_TIME} s, or search for the first {LOCK_NOTASK} s."), 4, level="report")
            elif la[1] < len(self.foes()):      # 多人：等每個室友都回答了才知道是不是空樓層
                return
            else:
                full = CHARS["catcher"]["guard"][3] * self.cd_mult()
                self.skill_cd = min(self.skill_cd, full / 2)     # 使用者 12/16：冷卻 50 秒、空鎖退一半
                g.show_hint(L(f"{m['f']} 沒人。封鎖空樓層，冷卻退一半。", f"Nobody on {m['f']}. Locked an empty floor, half the cooldown refunded."), 3, level="info")
        elif t == "unping" and not mate:      # 變裝達人換裝：之前標的位置作廢
            if self.pings and self.role == "catcher":
                self.pings = []
                g.minimap.mark(None)
                g.minimap.mark_more([])
                g.show_hint(L("小地圖上的驚嘆號突然不見了……有人換了衣服？", "The ! on the map suddenly vanished... did someone change clothes?"), 2.5, level="info")
        elif t == "misread" and not mate:
            g.play("sting", volume=0.35)
            g.show_hint(L(f"！{m['f']} 有人把書櫃翻得亂七八糟（答錯了），偷卷的就在那層！", f"! Someone messed up a shelf on {m['f']} (wrong answer). The roommate is on that floor!"), 4, level="report")
        elif t == "lock_alarm" and not mate:
            g.play("sting", volume=0.5)
            g.show_hint(L(f"警鈴！有人想從 {m['f']} 的樓梯或電梯溜走！", f"Alarm! Someone tried to slip away by the stairs or lift on {m['f']}!"), 4, level="report")
        elif t == "trap":
            self.add_trap(m.get("id", 0), m["f"], m["x"], m["z"])
        elif t == "tripped":
            self.remove_trap(m.get("id"))
            if self.role == "roommate":
                return
            g.play("sting", volume=0.5)
            if m.get("full"):
                pr.outline = TRAP_OUTLINE
                g.show_hint(L(f"感應器響了！室友在 {m['f']} 的埋伏點，輪廓亮 {int(TRAP_OUTLINE)} 秒，他也變慢了！", f"Sensor triggered! The roommate is at your trap on {m['f']}: outline shown for {int(TRAP_OUTLINE)} s, and they're slowed!"), 4, level="report")
            else:
                g.show_hint(L(f"感應器響了！有人經過 {m['f']} 的埋伏點……", f"Sensor triggered! Someone passed your trap on {m['f']}..."), 4, level="report")
            self.ping(m["f"], Vec3(m["x"], 0, m["z"]), 6)
        elif t == "probe":           # 抓人的（學長）探查：回傳自己在哪層、大概哪裡
            if mate or self.out:
                return
            f, p, lied = self.report_spot(PROBE_FUZZ)
            self.net.send({"t": "probed", "f": f, "to": pid, "x": round(p.x, 1), "z": round(p.z, 1), "fake": lied})
            g.show_hint(L(f"學長在探查你……你扯了個謊，他以為你在 {f}。", f"The Senior scanned you... you lied, and they think you're on {f}.") if lied else
                        L("你覺得背後有人在打量你……（剛騙過人，這次沒騙成）", "You feel someone sizing you up... (you just lied, so it didn't work this time)") if self.char == "faker" else L("你覺得背後有人在打量你……", "You feel someone sizing you up..."),
                        2.5, level="good" if lied else "danger")
        elif t == "probed":
            if len(self.foes()) > 1:     # 多人：每個室友各回一次，提示列出全部（之前後到的會蓋掉先到的）
                self.probe_hits.append(m["f"])
                g.show_hint(L(f"探查：室友在 {'、'.join(self.probe_hits)}！（到那層看小地圖的驚嘆號）", f"Scan: roommates on {', '.join(self.probe_hits)}! (go there and check the ! on the map)"), 3, level="report")
            else:
                g.show_hint(L(f"探查：室友現在在 {m['f']}！（到那層看小地圖的驚嘆號）", f"Scan: the roommate is on {m['f']} now! (go there and check the ! on the map)"), 3, level="report")
            self.ping(m["f"], Vec3(m["x"], 0, m["z"]), 3)
            if m.get("fake"):          # 使用者 12/16：被騙子學弟騙到時學長知道這次可能是假的（但不知道真的在哪）
                g.play("beep", volume=0.4)
                g.show_hint(L(f"探查：{m['f']}……訊號異常！這次的位置可能是假的。", f"Scan: {m['f']}... signal glitch! This location may be fake."), 3.5, level="danger")
        elif t == "task":
            k = m["i"]
            if not m.get("fake"):
                self.done.add(k)
            if mate and 0 <= k < len(self.tasks):       # 隊友拿到了：全隊共用進度
                n = len(self.done)
                if n >= self.need:
                    g.show_hint(L(f"隊友拿到最後一份考古題！大家快去 {self.exit_floor()} 的出口，任何一個人溜出去就贏。", f"Your teammate got the last exam! Everyone to the exit on {self.exit_floor()}; anyone who escapes wins."), 5, level="good")
                else:
                    g.show_hint(L(f"隊友在 {self.tasks[k]['floor']} 拿到{self.tasks[k]['label']}！（{n}/{self.need}）", f"Your teammate got the {self.tasks[k]['label']} on {self.tasks[k]['floor']}! ({n}/{self.need})"), 3, level="good")
                if self.doing is not None and self.doing[0] == k:
                    self.doing = None
            elif 0 <= k < len(self.tasks):
                tk = self.tasks[m.get("as", k)]          # 栽贓：通報報成別層
                if m.get("n", 0) >= self.need:
                    # 使用者（12/12）：抓人的知道出口確切位置就直接去堵門 → 只說在幾樓，不標位置
                    g.show_hint(L(f"室友的偷卷任務全做完了！出口在 {self.exit_floor()}，但不知道在那層哪裡，快去把他找出來！", f"The roommate finished every task! The exit is on {self.exit_floor()}, exact spot unknown. Go find them!"), 5,
                                level="danger")
                elif "as" in m:      # 栽贓（使用者 12/10）：一真一假兩個樓層一起報，順序隨機，讓抓人的自己猜
                    pair = [self.tasks[k]["floor"], tk["floor"]]
                    random.shuffle(pair)
                    self.alerts.append([m.get("d", ALERT_DELAY),
                                        L(f"有人翻到了考古題！通報亂掉了：在 {pair[0]} 或 {pair[1]}，其中一個是假的", f"Someone found an exam! The alert is scrambled: {pair[0]} or {pair[1]}, one of them is fake")])
                else:     # 不說進度：栽贓才騙得到人；晚幾秒、只說哪一層，不在小地圖標位置
                    self.alerts.append([m.get("d", ALERT_DELAY), L(f"有人在 {tk['floor']} 翻到了{tk['label']}！", f"Someone found the {tk['label']} on {tk['floor']}!")])
        elif t == "hit":
            self.blind = 1.3
            self.doing = None
            g.play("thud")
            g.show_hint(L("一本書砸在你臉上！", "A book hits you in the face!"), 1.5, level="danger")
        elif t == "pick":
            f = m.get("f", "1F")
            if 0 <= m["i"] < len(self.pickups.get(f, [])):
                self.take_pickup(f, m["i"])
        elif t == "ask":             # 對方（抓人的）問館員：室友這台把自己在哪層、大概哪裡傳回去
            if mate or self.out:
                return
            f, p, lied = self.report_spot(5.0)
            self.net.send({"t": "near", "f": f, "to": pid, "x": round(p.x, 1), "z": round(p.z, 1)})
            if lied:
                g.show_hint(L(f"抓人的去問館員了……館員被你騙過，說你在 {f}。", f"The catcher asked the librarian... you fooled them, they said you're on {f}."), 2.5, level="good")
            elif self.char == "faker":
                g.show_hint(L("抓人的去問館員了……剛騙過人，這次館員說了實話！", "The catcher asked the librarian... you just lied, so this time the librarian told the truth!"), 2.5, level="danger")
        elif t == "car":             # 對方搭了電梯：樓層燈跳到他去的那層，到站時同層聽得到叮
            self.set_car(m["to"])
            self.car_busy = m.get("s", 3)
            self.dings.append([m.get("s", 3), m["to"]])
        elif t == "cover":           # 對方（室友）同學罩我：抓人的這台把自己在哪層、準確位置傳回去
            if mate or self.out:
                return
            p = g.player.position
            self.net.send({"t": "seen", "f": self.floor, "x": round(p.x, 1), "z": round(p.z, 1), "to": pid})
        elif t == "seen":
            f = m.get("f", "1F")
            g.show_hint(L(f"同學：「抓人的現在就在 {f} 這裡！」（小地圖驚嘆號，{int(COVER_SEEN)} 秒）", f"Classmate: \"The catcher is right here on {f}!\" (! on the map for {int(COVER_SEEN)} s)"), COVER_SEEN, level="report")
            self.ping(f, Vec3(m["x"], 0, m["z"]), COVER_SEEN)
        elif t == "near":
            f = m.get("f", "1F")
            g.show_hint(L(f"館員：「穿這樣的同學？好像在 {f} 那一帶。」（到 {f} 看小地圖上的驚嘆號）", f"Librarian: \"Someone dressed like that? Somewhere around {f}.\" (go to {f} and check the ! on the map)"), 5, level="report")
            self.ping(f, Vec3(m["x"], 0, m["z"]), 20)
        elif t == "toilet":
            if self.cctv is not None:
                f = m.get("f", "1F")
                g.show_hint(L(f"（監視器）有人走進 {f} 的廁所了……", f"(CCTV) Someone walked into the toilet on {f}..."), 3, level="report")
                if f in self.toilets:
                    self.ping(f, cell_pos(*self.toilets[f]["cell"]), 6)
        elif t == "clones":         # 對方（影分身）開技：這台也變出兩個分身，照同樣的方向跑
            self.spawn_clones(m["f"], m["x"], m["z"], m["d"], m["o"], owner=pid, mode=m.get("m", "walk"))
        elif t == "clones_gone":    # 抓人的抓到分身：那個人的分身全部散掉
            owner = m.get("owner")
            for c in self.clones:
                if c.get("owner") == owner:
                    self.puff(c["f"], c["n"].root.position)
            self.clear_clones(owner)
            if owner == self.me:
                self.g.show_hint(L("抓人的撲向分身，愣住了！快走。", "The catcher pounced on a clone and froze! Go!"), 2, level="good")
        elif t == "outfit":
            if pr.avatar is not None and pr.avatar is not g.librarian:
                dress_outfit(pr.avatar, tuple(m["o"]))
        elif t == "end":
            if self.over and not self.host and pid == 0 and m["w"] != self.winner and self.winner is not None:
                # 兩台幾乎同時判定結束、結果不一樣（例如室友剛逃出去、同時被抓到）→ 以房主那台為準
                self.winner = m["w"]
                self.head, self.why = self.head_for(m["w"]), m["why"]
                self.draw_result()
            else:
                self.finish(m["w"], m["why"], send=False)
        elif t == "stats":
            pr.stats = m.get("s")
            self.draw_result()
        elif t == "again":
            pr.again = "swap" if m.get("swap") else "same"
            self.draw_result()
            self.check_again()
        elif t in ("lobby", "start") and self.over:       # 房主說：再來一局
            self.hand_back(m)
        elif t in ("lost", "bye"):
            if pid == 0 or pr is None or (self.host and not self.net.connected):     # 跟房主斷線：整局結束
                if not self.over:
                    self.finish(None, L("跟房主斷線了，連線中斷。", "Lost connection to the host.") if len(self.roster) > 2 else L("對方離開了，連線中斷。", "The other player left. Disconnected."), send=False)
                else:
                    self.gone = True
                    self.draw_result()
                return
            pr.left = True
            if pr.avatar is not None:
                pr.avatar.root.enabled = False
            if self.over:
                self.draw_result()
                return
            if not self.foes():
                self.finish(None, L("對手都離開了，連線中斷。", "All opponents left. Disconnected.") if len(self.roster) > 2 else L("對方離開了，連線中斷。", "The other player left. Disconnected."))
                return
            g.show_hint(L(f"{'隊友' if mate else ROLE_NAME.get(pr.role, '')}離開了遊戲。", f"{'A teammate' if mate else ROLE_NAME.get(pr.role, '')} left the game."), 3, level="report")
            pr.out = True
            self.check_go()
            self.after_out()
