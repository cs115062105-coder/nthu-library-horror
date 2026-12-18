"""Demo 前的開機檢查（12/18 P0）：兩台電腦各跑一次，全部 OK 再開遊戲。

    python3 tools/check_demo.py                 # 基本檢查
    python3 tools/check_demo.py --listen        # A 台：等對方連進來（測防火牆／同一個網路）
    python3 tools/check_demo.py --peer 192.168.x.x   # B 台：連 A 台

兩台印出來的「遊戲版本」要一樣，不一樣就兩台都 git pull。
"""
import argparse
import os
import platform
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = ROOT / "game"
sys.path.insert(0, str(GAME))
bad = []


def ok(msg):
    print(f"  OK      {msg}")


def fail(msg, fix):
    bad.append(msg)
    print(f"  有問題  {msg}\n          → {fix}")


def check_python():
    v = sys.version_info
    if v >= (3, 10):
        ok(f"Python {v.major}.{v.minor}.{v.micro}（{platform.system()}）")
    else:
        fail(f"Python 版本太舊（{v.major}.{v.minor}）", "安裝 Python 3.10 以上")


def check_packages():
    for mod, pip in (("ursina", "ursina"), ("panda3d", "panda3d"), ("numpy", "numpy"), ("PIL", "pillow")):
        try:
            m = __import__(mod)
            ok(f"{mod} {getattr(m, '__version__', '')}".rstrip())
        except Exception as e:
            fail(f"缺套件 {mod}（{e.__class__.__name__}）", f"pip install -r requirements.txt（或 pip install {pip}）")


def check_font():
    try:
        from game_data import find_font
    except Exception:
        try:
            from main import find_font      # 還沒拆檔的舊版
        except Exception as e:
            fail(f"讀不到字型設定（{e}）", "確認 game 資料夾完整")
            return
    p = find_font()
    if p:
        ok(f"中文字型：{p}")
    else:
        fail("找不到中文字型（畫面上的字會變方塊）", "Windows 要有微軟正黑體，Mac 要有蘋方")


def check_version():
    try:
        from net import VERSION
        ok(f"遊戲版本：{VERSION}　← 兩台要一樣")
    except Exception as e:
        fail(f"讀不到遊戲版本（{e}）", "確認 game 資料夾完整")
    try:
        head = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h %cd", "--date=format:%m/%d %H:%M"],
                              capture_output=True, text=True, timeout=5).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"],
                               capture_output=True, text=True, timeout=5).stdout.strip()
        if head:
            ok(f"git 最新一筆：{head}")
        if dirty:
            fail("這台有改過遊戲檔案（版本會跟另一台不同）", "git stash 或 git checkout . 之後再 git pull")
        subprocess.run(["git", "-C", str(ROOT), "fetch", "-q"], capture_output=True, timeout=15)
        behind = subprocess.run(["git", "-C", str(ROOT), "rev-list", "--count", "HEAD..@{u}"],
                                capture_output=True, text=True, timeout=5).stdout.strip()
        if behind and behind != "0":
            fail(f"GitHub 上有 {behind} 筆更新還沒拉", "git pull")
        elif behind == "0":
            ok("已經是 GitHub 上最新版")
    except Exception:
        print("  （沒有 git，略過版本比對：請手動確認兩台的「遊戲版本」一樣）")


def check_files():
    try:
        p = ROOT / "crash_log.txt"
        with open(p, "a", encoding="utf-8"):
            pass
        ok("遊戲資料夾可以寫入（錯誤記錄用）")
    except OSError:
        fail("遊戲資料夾不能寫入", "把遊戲放在自己的資料夾（不要放在唯讀的地方）")


def check_network():
    from net import PORT, local_ip
    ip = local_ip()
    if ip.startswith("127."):
        fail("沒有連上網路（雙人模式連不到對方）", "兩台連同一個 Wi-Fi 或手機熱點")
    else:
        ok(f"這台的 IP：{ip}")
    s = socket.socket()
    try:
        s.bind(("", PORT))
        ok(f"連線埠 {PORT} 可以用")
    except OSError:
        fail(f"連線埠 {PORT} 被佔用（可能遊戲已經開著）", "把其他開著的遊戲關掉")
    finally:
        s.close()
    return ip


def listen(ip):
    from net import PORT
    print(f"\n等另一台連進來……另一台請執行：python3 tools/check_demo.py --peer {ip}（60 秒）")
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("", PORT))
    s.listen(1)
    s.settimeout(60)
    try:
        c, addr = s.accept()
        c.sendall(b"tou-juan-ok")
        c.close()
        ok(f"{addr[0]} 連進來了：兩台可以連線")
    except socket.timeout:
        fail("60 秒內沒有人連進來", "兩台要在同一個網路；Windows 第一次開遊戲時防火牆要按「允許」")
    finally:
        s.close()


def peer(ip):
    from net import PORT
    try:
        t = time.time()
        c = socket.create_connection((ip, PORT), timeout=5)
        data = c.recv(32)
        c.close()
        if data == b"tou-juan-ok":
            ok(f"連到 {ip} 了（{(time.time() - t) * 1000:.0f} ms）：兩台可以連線")
        else:
            fail(f"{ip} 有回應但不是這個遊戲", "確認 IP 對不對")
    except OSError as e:
        fail(f"連不到 {ip}（{e.__class__.__name__}）", "對方要先跑 --listen；兩台同一個網路；對方防火牆允許 Python")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--listen", action="store_true", help="等另一台連進來")
    ap.add_argument("--peer", metavar="IP", help="連到另一台")
    a = ap.parse_args()
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    print("痛扁偷卷室友：Demo 開機檢查\n")
    check_python()
    check_packages()
    check_font()
    check_version()
    check_files()
    ip = check_network()
    if a.listen:
        listen(ip)
    elif a.peer:
        peer(a.peer)
    print()
    if bad:
        print(f"有 {len(bad)} 個問題，先處理再開遊戲。")
        sys.exit(1)
    print("全部 OK，可以開遊戲：python3 game/main.py")


if __name__ == "__main__":
    main()
