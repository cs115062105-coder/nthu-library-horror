"""多人連線（2–4 人）：一台開房間（host），其他台加入（client），大家連同一個 Wi-Fi 或手機熱點就好。

· 用 TCP 傳一行一行的 JSON，收和送都在背景執行緒，遊戲每一幀從 poll() 拿、send() 只是排進佇列，不會因為網路慢而卡畫面。
· 開房間的那台每秒用 UDP 廣播一次「這裡有房間」，加入的那台按「自動找房間」就收得到，不用打 IP。
  （有些校園 Wi-Fi 會擋廣播，這時候改用 IP 加入。）
"""
from lang import L
import hashlib
import json
import queue
import socket
import threading
import time
from collections import deque
from pathlib import Path

PORT = 50517          # 遊戲連線
BEACON = 50518        # 找房間的廣播
MAGIC = b"TOUJUAN1"
HEARTBEAT = 1.0       # 每秒送一次「我還在」
TIMEOUT = 8.0         # 對方超過這麼久都沒有任何資料（Wi-Fi 斷掉、電腦睡著）→ 當作斷線，不要卡在那裡


def code_version():
    """這台的遊戲版本：game/ 底下所有 .py 的雜湊（使用者 12/18：版本不同連線會出怪問題 → 加入時檢查）。"""
    h = hashlib.sha1()
    for f in sorted(Path(__file__).resolve().parent.glob("*.py")):
        h.update(f.name.encode())
        h.update(f.read_bytes().replace(b"\r\n", b"\n"))      # Windows 換行不算不同版本
    return h.hexdigest()[:8]


VERSION = code_version()


def local_ip():
    """這台電腦在區網裡的 IP（給對方加入用）。不會真的送封包出去。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class Conn:
    """一條 TCP 連線（房主那台每個加入的人各一條；加入的那台只有一條連到房主）。"""

    def __init__(self, sock, pid):
        self.sock, self.pid = sock, pid
        self.alive = True
        self.last_rx = time.monotonic()
        self.peer_hb = False          # 對方的版本有送心跳才開始算逾時（舊版不會送，免得誤判斷線）
        self.rtt = None               # 來回延遲（秒，平滑過），心跳順便量
        self.out = deque()            # 等著送的 (key, 資料)
        self.wake = threading.Condition()
        self.closing = False          # True：把剩下的送完就關

    def send_raw(self, data, key=None):
        """排進佇列，馬上返回；真的送出去是 write_loop 的事。
        以前直接在這裡 sendall：對方的 Wi-Fi 一斷，系統緩衝塞滿後整個遊戲畫面就卡死在這一行，
        心跳也在等同一把鎖，連「斷線了」都判斷不出來。
        key：位置這類「只有最新的有用」的訊息。前一則還沒送出去就直接換成新的，網路恢復後不會補播一長串舊位置。"""
        with self.wake:
            if not self.alive or self.closing:
                return False
            if key is not None:
                for item in self.out:
                    if item[0] == key:
                        self.out.remove(item)
                        break
            self.out.append((key, data))
            self.wake.notify()
        return True

    def write_loop(self, on_fail):
        while True:
            with self.wake:
                while self.alive and not self.out and not self.closing:
                    self.wake.wait()
                if not self.alive:
                    return
                if not self.out:              # closing，而且都送完了
                    break
                data = self.out.popleft()[1]
            try:
                self.sock.sendall(data)
            except OSError:
                on_fail(self)
                return
        self.close()

    def finish(self):
        """送完佇列裡剩下的（例如「我離開了」）再關。"""
        with self.wake:
            self.closing = True
            self.wake.notify_all()

    def close(self):
        with self.wake:
            self.alive = False
            self.wake.notify_all()
        try:
            self.sock.shutdown(socket.SHUT_RDWR)      # 叫醒還卡在收／送的背景執行緒
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass


def state_key(m):
    """只有最新一則有用的訊息（玩家位置、某層路人的位置、選角大廳的位置）→ 給一個 key；其他訊息一則都不能少。"""
    t = m.get("t")
    return (t, m.get("from"), m.get("f") if t == "n" else None) if t in ("s", "n", "lp") else None


class Net:
    """多人連線（使用者 12/13：雙人改多人，最多 4 人）：開房間那台是中心，加入的人都連到它。
    每則訊息帶 "from"（誰送的，房主是 0），房主收到加入者的訊息會轉給其他加入者；
    帶 "to" 的訊息只送給那一個人。"""

    def __init__(self):
        self.inbox = queue.Queue()
        self.server = None
        self.conns = {}               # 編號 → Conn（房主：每個加入的人；加入者：{0: 房主}）
        self.closed = False
        self.is_host = False
        self.pid = 0                  # 我的編號：房主 0，加入的人等房主發 welcome
        self.max_peers = 1
        self.next_pid = 1
        self.lock = threading.Lock()

    @property
    def connected(self):
        return any(c.alive for c in list(self.conns.values()))

    def peers(self):
        """房主這台：現在連著的加入者編號。"""
        return sorted(k for k, c in list(self.conns.items()) if c.alive)

    # ---------- 開房間 ----------
    def host(self, info=None, max_peers=1):
        self.is_host = True
        self.info = info or {}
        self.max_peers = max_peers
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("", PORT))
        self.server.listen(4)
        self.server.settimeout(0.5)
        threading.Thread(target=self._accept, daemon=True).start()
        threading.Thread(target=self._beacon, daemon=True).start()

    def is_full(self):
        return len(self.peers()) >= self.max_peers

    def _accept(self):
        """人數滿了之後再有人連進來，就回「房間滿了」再關掉，不會卡在那邊等。"""
        while not self.closed:
            try:
                conn, addr = self.server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            with self.lock:
                full = self.is_full() or getattr(self, "sealed", False)
                pid = None if full else self.next_pid
                if not full:
                    self.next_pid += 1
            if full:
                try:
                    conn.sendall(b'{"t":"full"}\n')
                    conn.close()
                except OSError:
                    pass
                continue
            c = self._attach(conn, pid)
            c.send_raw((json.dumps({"t": "welcome", "pid": pid, "from": 0, "ver": VERSION}) + "\n").encode())
            self.inbox.put({"t": "joined", "ip": addr[0], "from": pid})

    def seal(self, on=True):
        """開始遊戲之後不再收新的人（有人中途斷線也不會有陌生人補進來）。"""
        self.sealed = on

    def _beacon(self):
        b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        b.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while not self.closed:
            if not self.is_full() and not getattr(self, "sealed", False):
                info = dict(getattr(self, "info", {}), n=len(self.peers()) + 1, ver=VERSION)
                data = MAGIC + json.dumps(info, ensure_ascii=False).encode()[:400]
                for addr in ("<broadcast>", "255.255.255.255"):
                    try:
                        b.sendto(data, (addr, BEACON))
                        break
                    except OSError:
                        continue
            time.sleep(0.8)
        b.close()

    # ---------- 加入 ----------
    def join(self, ip):
        """在背景連線，連上或失敗都會放一則訊息到 inbox。"""
        def go():
            try:
                s = socket.create_connection((ip, PORT), timeout=4)
            except OSError as e:
                self.inbox.put({"t": "fail", "why": L(f"連不上 {ip}（{e.strerror or e}）", f"Can't connect to {ip} ({e.strerror or e})")})
                return
            self._attach(s, 0)
            self.inbox.put({"t": "connected", "ip": ip})
        threading.Thread(target=go, daemon=True).start()

    def search(self, seconds=6):
        """聽開房間那台的廣播，找到就直接加入。"""
        def go():
            u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            if hasattr(socket, "SO_REUSEPORT"):
                try:
                    u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
                except OSError:
                    pass
            try:
                u.bind(("", BEACON))
            except OSError as e:
                self.inbox.put({"t": "fail", "why": L(f"沒辦法找房間（{e.strerror or e}），請改用 IP 加入", f"Can't search for rooms ({e.strerror or e}); join by IP instead")})
                return
            u.settimeout(0.5)
            end = time.time() + seconds
            while time.time() < end and not self.closed:
                try:
                    data, addr = u.recvfrom(512)
                except socket.timeout:
                    continue
                except OSError:
                    break
                if data.startswith(MAGIC):
                    u.close()
                    self.inbox.put({"t": "found", "ip": addr[0]})
                    self.join(addr[0])
                    return
            u.close()
            if not self.closed:
                self.inbox.put({"t": "fail", "why": L("找不到房間。確定對方按了「開房間」、兩台連同一個網路，或改用 IP 加入", "No room found. Make sure the other player pressed \"Host\" and both are on the same network, or join by IP")})
        threading.Thread(target=go, daemon=True).start()

    # ---------- 收送 ----------
    def _attach(self, s, pid):
        s.settimeout(None)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)    # 小封包馬上送，不要等
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except OSError:
            pass
        c = Conn(s, pid)
        self.conns[pid] = c
        threading.Thread(target=self._read, args=(c,), daemon=True).start()
        threading.Thread(target=c.write_loop, args=(self._drop,), daemon=True).start()
        threading.Thread(target=self._heartbeat, args=(c,), daemon=True).start()
        return c

    def _drop(self, c):
        """一條連線斷了：房主這台告訴其他人「某某離開了」；加入的那台就是跟房主斷線。"""
        with self.lock:               # 收、送、心跳三個執行緒都可能發現斷線，只算一次
            if not c.alive:
                return
            c.close()
        if self.closed:
            return
        if self.is_host:
            self.inbox.put({"t": "lost", "from": c.pid})
            self._fan({"t": "bye", "from": c.pid}, skip=c.pid)
        else:
            self.inbox.put({"t": "lost", "from": 0})

    def _heartbeat(self, c):
        while not self.closed and c.alive:
            before = time.monotonic()
            time.sleep(HEARTBEAT)
            now = time.monotonic()
            if now - before > HEARTBEAT + 2:      # 是這台自己停住了（睡著、整台卡住），收資料的執行緒也停了：
                c.last_rx = max(c.last_rx, now - TIMEOUT + 3)      # 先給 3 秒收一下，不要一醒來就說對方斷線
            c.send_raw(b'{"t":"hb","s":%.4f}\n' % now, key="hb")
            if c.peer_hb and now - c.last_rx > TIMEOUT:
                self._drop(c)
                return

    def _read(self, c):
        buf = b""
        while not self.closed:
            try:
                data = c.sock.recv(65536)
            except OSError:
                data = b""
            if not data:
                self._drop(c)
                return
            c.last_rx = time.monotonic()
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                t = m.get("t")
                if t == "hb":
                    c.peer_hb = True
                    if "s" in m:                     # 量延遲：原封不動丟回去
                        c.send_raw(b'{"t":"hbr","s":%s}\n' % json.dumps(m["s"]).encode())
                    continue
                if t == "hbr":
                    try:
                        r = max(0.0, time.monotonic() - float(m["s"]))
                    except (KeyError, TypeError, ValueError):
                        continue
                    c.rtt = r if c.rtt is None else c.rtt * 0.7 + r * 0.3
                    continue
                if t == "full":
                    self.inbox.put({"t": "fail", "why": L("這個房間人數滿了（或已經開始了），請另外開房間", "This room is full (or already started); please host a new room")})
                    self.closed = True
                    c.close()
                    return
                if t == "welcome" and not self.is_host:
                    if m.get("ver") != VERSION:      # 兩台程式不一樣：直接擋下來，不要玩到一半出怪問題
                        self.inbox.put({"t": "fail", "why": L(f"兩台遊戲版本不同（房主 {m.get('ver') or '舊版'}，你 {VERSION}），"
                                                           "請兩台都先 git pull 更新再連", f"Game versions differ (host {m.get('ver') or 'old'}, you {VERSION}). Run git pull on both computers first")})
                        self.closed = True
                        c.close()
                        return
                    self.pid = m["pid"]
                if self.is_host:
                    m["from"] = c.pid            # 不相信對方自己填的
                    to = m.get("to")
                    if t == "bye":
                        self._drop(c)
                        return
                    if to is not None and to != 0:      # 指定給別人：轉過去就好
                        self._send_to(to, m)
                        continue
                    if to is None:
                        self._fan(m, skip=c.pid)
                self.inbox.put(m)

    def _fan(self, m, skip=None):
        data = (json.dumps(m, separators=(",", ":")) + "\n").encode()
        key = state_key(m)
        for k, c in list(self.conns.items()):
            if k != skip:
                c.send_raw(data, key)

    def _send_to(self, pid, m):
        c = self.conns.get(pid)
        if c:
            c.send_raw((json.dumps(m, separators=(",", ":")) + "\n").encode(), state_key(m))

    def send(self, msg):
        """送給大家（房主：所有加入者；加入者：房主會再轉給其他人）。msg 有 "to" 就只給那個人。"""
        msg = dict(msg)
        msg["from"] = self.pid
        to = msg.get("to")
        if to == self.pid:
            return
        if self.is_host:
            if to is not None:
                self._send_to(to, msg)
            else:
                self._fan(msg)
        else:
            self._send_to(0, msg)

    def pings(self):
        """每條連線的延遲（毫秒）：房主這台是每個加入的人，加入的那台只有房主（編號 0）。"""
        return {k: int(c.rtt * 1000) for k, c in list(self.conns.items()) if c.alive and c.rtt is not None}

    def kick(self, pid):
        c = self.conns.get(pid)
        if c:
            c.send_raw(b'{"t":"bye"}\n')
            c.finish()

    def poll(self):
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        self.closed = True
        for c in list(self.conns.values()):
            c.send_raw(b'{"t":"bye","from":%d}\n' % self.pid)
            c.finish()
        if self.server:
            try:
                self.server.close()
            except OSError:
                pass


def host_name():
    """給房間列表看的名字（電腦名稱，去掉 .local）。"""
    try:
        n = socket.gethostname().split(".")[0]
    except OSError:
        n = ""
    return (n or L("房間", "Room"))[:18]


class Scanner:
    """一直聽「這裡有房間」的廣播，把找到的房間列出來（加入畫面用）。超過 3 秒沒聽到就從列表拿掉。"""

    def __init__(self):
        self.rooms = {}
        self.closed = False
        self.error = None
        self.lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            try:
                u.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
            except OSError:
                pass
        try:
            u.bind(("", BEACON))
        except OSError as e:
            self.error = L(f"沒辦法自動找房間（{e.strerror or e}），請輸入 IP", f"Can't search for rooms automatically ({e.strerror or e}); please type the IP")
            return
        u.settimeout(0.5)
        while not self.closed:
            try:
                data, addr = u.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data.startswith(MAGIC):
                continue
            try:
                info = json.loads(data[len(MAGIC):].decode() or "{}")
            except ValueError:
                info = {}
            with self.lock:
                self.rooms[addr[0]] = (info, time.time())
        u.close()

    def list(self):
        now = time.time()
        with self.lock:
            return sorted((ip, info) for ip, (info, t) in self.rooms.items() if now - t < 3.0)

    def close(self):
        self.closed = True
