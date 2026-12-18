"""連線小測試（不用開遊戲畫面）：python3 tools/test_net.py
1. 兩個 Net 在本機連起來，心跳量得到延遲（Net.pings）。
2. 房主版本不同時，加入的那台會收到「版本不同」並斷線。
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


if __name__ == "__main__":
    test_ping()
    time.sleep(1)
    test_version_mismatch()
    print("全部通過")
