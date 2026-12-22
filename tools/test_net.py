"""連線小測試（不用開遊戲畫面）：python3 tools/test_net.py
1. 兩個 Net 在本機連起來，心跳量得到延遲（Net.pings）。
2. 房主版本不同時，加入的那台會收到「版本不同」並斷線。
3. 對方網路突然斷（連著但不收資料）：這台的 send() 不能卡住，而且 TIMEOUT 左右要判定斷線。
4. 網路塞住再恢復：重要訊息一則不少、順序不變，位置只補最新的。
5. 正常離開：對方馬上收到「離開了」。
（跟 smoke_test 一樣用 50517 port，別跟 smoke_test 同時跑。）"""
import json
import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "game"))
import net  # noqa: E402


def wait(cond, secs, what):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return
        time.sleep(0.05)
    raise AssertionError(f"等太久：{what}")


def test_ping():
    h, j = net.Net(), net.Net()
    h.host({"name": "t"}, max_peers=1)
    j.join("127.0.0.1")
    wait(lambda: j.pid == 1 or any(m.get("t") == "welcome" for m in j.poll()), 5, "加入")
    wait(lambda: h.pings() and j.pings(), 5, "量到延遲")
    assert 0 <= j.pings()[0] < 500 and 0 <= h.pings()[1] < 500, (h.pings(), j.pings())
    j.close()
    h.close()


def test_version_mismatch():
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("", net.PORT))
    srv.listen(1)

    def fake_host():
        c, _ = srv.accept()
        c.sendall((json.dumps({"t": "welcome", "pid": 1, "from": 0, "ver": "oldoldol"}) + "\n").encode())
        time.sleep(1)
        c.close()
    threading.Thread(target=fake_host, daemon=True).start()
    j = net.Net()
    j.join("127.0.0.1")
    got = []
    wait(lambda: got.extend(j.poll()) or any(m.get("t") == "fail" and "版本不同" in m.get("why", "") for m in got),
         5, "版本不同的提示")
    assert j.pid == 0, "版本不同不該拿到編號"
    j.close()
    srv.close()


def raw_join(h):
    """不跑 Net、只有一條 socket 的加入者（可以故意不收資料）；緩衝弄小，跟 Windows 預設差不多。"""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32768)
    s.connect(("127.0.0.1", net.PORT))
    s.sendall(b'{"t":"hb","s":1}\n')
    wait(lambda: 1 in h.conns and h.conns[1].peer_hb, 3, "加入")
    h.conns[1].sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 65536)
    return s


ROWS = [[12.34 + i, -45.67 - i, 123, 1] for i in range(80)]


def flood(h):
    """送一次位置（玩家＋路人），回傳這次 send 花了幾秒。"""
    a = time.monotonic()
    h.send({"t": "s", "x": 1.0, "z": 2.0, "stamp": a})
    h.send({"t": "n", "f": "1F", "a": ROWS, "time": 100.0})
    return time.monotonic() - a


def test_stall():
    h = net.Net()
    h.host({}, max_peers=1)
    s = raw_join(h)
    t0, worst, lost = time.monotonic(), 0.0, None
    while lost is None and time.monotonic() - t0 < net.TIMEOUT + 5:
        for _ in range(4):
            worst = max(worst, flood(h))
        if any(m.get("t") == "lost" for m in h.poll()):
            lost = time.monotonic() - t0
        time.sleep(0.02)
    s.close()
    h.close()
    assert lost is not None, "對方斷線了卻沒發現"
    assert worst < 0.1, f"send 卡住主執行緒 {worst:.1f} 秒"
    print(f"對方不收資料：send 最久 {worst * 1000:.1f} ms，{lost:.1f} 秒後判定斷線")


def test_backlog():
    h = net.Net()
    h.host({}, max_peers=1)
    s = raw_join(h)
    for i in range(200):              # 塞住的期間照樣一直送
        for _ in range(4):
            flood(h)
        h.send({"t": "task", "i": i})
    last = time.monotonic()
    h.send({"t": "s", "stamp": last})
    buf, end = b"", time.time() + 5
    s.settimeout(1)
    while time.time() < end and f'"stamp":{last}'.encode() not in buf:
        buf += s.recv(65536)
    got = [json.loads(x) for x in buf.split(b"\n")[:-1]]
    assert [m["i"] for m in got if m["t"] == "task"] == list(range(200)), "重要訊息掉了或順序亂了"
    n = sum(1 for m in got if m["t"] == "n")
    assert n < 400, f"舊的路人位置沒有丟掉（{n} 則）"
    s.close()
    h.close()


def test_bye():
    h, j = net.Net(), net.Net()
    h.host({}, max_peers=1)
    j.join("127.0.0.1")
    wait(lambda: j.pid == 1, 5, "加入")
    j.send({"t": "again", "swap": False})
    j.close()
    got = []
    wait(lambda: got.extend(h.poll()) or any(m["t"] == "lost" for m in got), 2, "收到離開")
    ts = [m["t"] for m in got]
    assert ts.index("again") < ts.index("lost") and ts.count("lost") == 1, ts
    h.close()


if __name__ == "__main__":
    test_ping()
    time.sleep(1)
    test_version_mismatch()
    for t in (test_stall, test_backlog, test_bye):
        time.sleep(1)
        t()
    print("全部通過")
