"""Demo 保險（12/18 P0）：遊戲裡哪個物件的 update／按鍵處理出錯，不要整個閃退，
把錯誤寫進遊戲資料夾的 crash_log.txt，畫面右上角提示一下，遊戲繼續跑。

測試（smoke_test 會設 TJ_STRICT=1）照舊直接丟出錯誤，才不會把 bug 藏起來。
"""
import os
import time
import traceback
from pathlib import Path

STRICT = bool(os.environ.get("TJ_STRICT"))
LOG = Path(__file__).resolve().parent.parent / "crash_log.txt"
MAX_LOGGED = 40          # 同一局最多記幾種不同的錯（同一個錯每幀重複只記一次）
on_error = None          # main 設定：出錯時畫面上要做什麼（例如跳提示）
_seen = set()
_last_notice = [-99.0]
count = [0]


def report(where):
    """在 except 裡呼叫：記錄目前這個錯誤。測試模式就直接丟出去。"""
    if STRICT:
        raise
    count[0] += 1
    tb = traceback.format_exc()
    if tb not in _seen and len(_seen) < MAX_LOGGED:
        _seen.add(tb)
        try:
            with open(LOG, "a", encoding="utf-8") as f:
                f.write(f"\n===== {time.strftime('%Y-%m-%d %H:%M:%S')}  {where} =====\n{tb}")
        except OSError:
            pass
    now = time.time()
    if on_error and now - _last_notice[0] > 15:
        _last_notice[0] = now
        try:
            on_error()
        except Exception:
            pass


def guard(fn, where):
    def wrapped(*a, **kw):
        try:
            return fn(*a, **kw)
        except Exception:
            report(where)
    wrapped.__name__ = getattr(fn, "__name__", "guarded")
    return wrapped


def install_input_guards():
    """要在 Ursina() 建立之前呼叫：Ursina 建立時就把自己的按鍵處理函式綁好了。"""
    import ursina.main as um
    for name in ("input", "input_up", "input_hold", "text_input"):
        fn = getattr(um.Ursina, name, None)
        if fn and not getattr(fn, "_guarded", False):
            g = guard(fn, f"按鍵處理（{name}）")
            g._guarded = True
            setattr(um.Ursina, name, g)
