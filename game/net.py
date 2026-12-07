"""兩人連線：一台開房間（host），另一台加入（client），兩台連同一個 Wi-Fi 或手機熱點就好。

· 用 TCP 傳一行一行的 JSON，收資料放在背景執行緒，遊戲每一幀從 poll() 拿，不會因為網路慢而卡畫面。
· 開房間的那台每秒用 UDP 廣播一次「這裡有房間」，加入的那台按「自動找房間」就收得到，不用打 IP。
  （有些校園 Wi-Fi 會擋廣播，這時候改用 IP 加入。）
"""
import json
import queue
import socket
import threading
import time

PORT = 50517          # 遊戲連線
BEACON = 50518        # 找房間的廣播
MAGIC = b"TOUJUAN1"
HEARTBEAT = 1.0       # 每秒送一次「我還在」
TIMEOUT = 8.0         # 對方超過這麼久都沒有任何資料（Wi-Fi 斷掉、電腦睡著）→ 當作斷線，不要卡在那裡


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


class Net:
    def __init__(self):
        self.inbox = queue.Queue()
        self.sock = None
        self.server = None
        self.connected = False
        self.closed = False
        self.is_host = False
        self.lock = threading.Lock()

    # ---------- 開房間 ----------
    def host(self, info=None):
        self.is_host = True
        self.info = info or {}
        self.server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("", PORT))
        self.server.listen(1)
        self.server.settimeout(0.5)
        threading.Thread(target=self._accept, daemon=True).start()
        threading.Thread(target=self._beacon, daemon=True).start()

    def _accept(self):
        """第一台進來的就是對手；之後再有人連進來（第三台）就回「房間滿了」再關掉，不會卡在那邊等。"""
        while not self.closed:
            try:
                conn, addr = self.server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            if self.sock is None:
                self._attach(conn)
                self.inbox.put({"t": "joined", "ip": addr[0]})
                continue
            try:
                conn.sendall(b'{"t":"full"}\n')
                conn.close()
            except OSError:
                pass

    def _beacon(self):
        b = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        b.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        data = MAGIC + json.dumps(getattr(self, "info", {}), ensure_ascii=False).encode()[:400]
        while not self.closed and not self.connected:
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
                self.inbox.put({"t": "fail", "why": f"連不上 {ip}（{e.strerror or e}）"})
                return
            self._attach(s)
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
                self.inbox.put({"t": "fail", "why": f"沒辦法找房間（{e.strerror or e}），請改用 IP 加入"})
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
                self.inbox.put({"t": "fail", "why": "找不到房間。確定對方按了「開房間」、兩台連同一個網路，或改用 IP 加入"})
        threading.Thread(target=go, daemon=True).start()

    # ---------- 收送 ----------
    def _attach(self, s):
        s.settimeout(None)
        s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)    # 小封包馬上送，不要等
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except OSError:
            pass
        self.sock = s
        self.connected = True
        self.last_rx = time.time()
        self.peer_hb = False          # 對方的版本有送心跳才開始算逾時（舊版不會送，免得誤判斷線）
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._heartbeat, daemon=True).start()

    def _heartbeat(self):
        while not self.closed and self.connected:
            time.sleep(HEARTBEAT)
            self.send({"t": "hb"})
            if self.peer_hb and time.time() - self.last_rx > TIMEOUT and self.connected:
                self.connected = False
                self.inbox.put({"t": "lost"})
                try:
                    self.sock.close()
                except OSError:
                    pass
                return

    def _read(self):
        buf = b""
        while not self.closed:
            try:
                data = self.sock.recv(65536)
            except OSError:
                data = b""
            if not data:
                if not self.closed:
                    self.inbox.put({"t": "lost"})
                self.connected = False
                return
            self.last_rx = time.time()
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("t") == "hb":
                    self.peer_hb = True
                    continue
                if m.get("t") == "full":
                    self.inbox.put({"t": "fail", "why": "這個房間已經有兩個人在玩了，請另外開房間"})
                    self.closed = True
                    self.connected = False
                    return
                self.inbox.put(m)

    def send(self, msg):
        if not self.connected:
            return
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode()
        try:
            with self.lock:
                self.sock.sendall(data)
        except OSError:
            self.connected = False
            self.inbox.put({"t": "lost"})

    def poll(self):
        out = []
        while True:
            try:
                out.append(self.inbox.get_nowait())
            except queue.Empty:
                return out

    def close(self):
        if self.connected:
            self.send({"t": "bye"})
        self.closed = True
        self.connected = False
        for s in (self.sock, self.server):
            if s:
                try:
                    s.close()
                except OSError:
                    pass


def host_name():
    """給房間列表看的名字（電腦名稱，去掉 .local）。"""
    try:
        n = socket.gethostname().split(".")[0]
    except OSError:
        n = ""
    return (n or "房間")[:18]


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
            self.error = f"沒辦法自動找房間（{e.strerror or e}），請輸入 IP"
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
