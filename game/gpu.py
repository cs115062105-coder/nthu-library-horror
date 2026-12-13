"""Windows 筆電有內顯＋獨顯時，自動讓遊戲用獨顯（使用者 12/13：給別人玩不想每台都手動設定）。

做法跟「設定 → 系統 → 顯示器 → 圖形 → 高效能」一模一樣：在目前使用者的登錄檔
HKCU\\Software\\Microsoft\\DirectX\\UserGpuPreferences 加一筆「這個 python.exe → GpuPreference=2（高效能）」。
不用管理員權限，只影響這台電腦的這個使用者；之前自己手動設過（例如選了省電）就不動它。
這個設定要在程式「開啟時」才會套用，所以第一次設好之後遊戲會自己重開一次。
"""
import os
import subprocess
import sys

KEY = r"Software\Microsoft\DirectX\UserGpuPreferences"
WANT = "GpuPreference=2;"
FLAG = "TJ_GPU_RELAUNCHED"


def prefer_dgpu():
    """設好了（之前沒有）回傳 True；已經有設定、不是 Windows、或失敗都回傳 False。"""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        exe = os.path.abspath(sys.executable)
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, KEY, 0,
                                winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
            try:
                winreg.QueryValueEx(k, exe)
                return False            # 已經設過（不管是遊戲設的還是玩家自己選的）
            except FileNotFoundError:
                pass
            winreg.SetValueEx(k, exe, 0, winreg.REG_SZ, WANT)
        return True
    except Exception as e:
        print("沒辦法設定用獨顯：", e)
        return False


def relaunch_if_needed():
    """第一次設好用獨顯：用同樣的參數重開自己（新開的那個才會用到獨顯），這個就直接結束。"""
    if os.environ.get(FLAG) or not prefer_dgpu():
        return
    try:
        env = dict(os.environ, **{FLAG: "1"})
        subprocess.Popen([sys.executable] + sys.argv, env=env, cwd=os.getcwd())
    except Exception as e:
        print("重開遊戲失敗，這次先用原本的顯示卡：", e)
        return
    sys.exit(0)
