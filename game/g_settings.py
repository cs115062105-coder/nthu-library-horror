"""畫質、霧、FPS 欄、聲音、各種設定（從 main.py 拆出來，行為不變）。"""
from lang import L
import fastops
import random
import sfx
from pathlib import Path
from shading import light_scene, set_fog
from ursina import Audio, Entity, application, camera, scene, time, window
from game_data import (QUALITY, RENDER_SCALES, SKY, load_setting, save_setting)


class SettingsMixin:
    """Game 的一部分：畫質、霧、FPS 欄、聲音、各種設定。self 就是 Game。"""

    # ---------- 場景 ----------
    def apply_view(self, built=True):
        """白天：燈全亮，只留一層很淡的霧讓遠處柔和一點。"""
        if built:
            if self.q["lit"]:
                light_scene(self.world.owned if getattr(self, "_lit_once", False) else None)   # 新蓋的這層換成有光影的 shader
                self._lit_once = True
            fastops.unlist_static(self.world.owned)   # 靜態的東西不用每一幀被引擎掃
        self.apply_fog()                  # 霧設在場景根節點，大家一起繼承（不用逐個物件設）

    @property
    def q(self):
        return QUALITY[self.quality]

    def apply_fog(self):
        start, end = self.q["fog"]
        set_fog(SKY, start, end)
        camera.clip_plane_far = end + 8       # 霧完全蓋住之後的東西不用畫

    def set_render_scale(self, i):
        self.render_scale = int(i) % len(RENDER_SCALES)
        save_setting("render_scale", self.render_scale)
        self.apply_render_scale()

    def apply_render_scale(self):
        """3D 場景先畫在比較小的畫面上再放大到整個視窗（內顯／高解析度螢幕會快很多）。
        介面（小地圖、對話、提示）是另一台相機，維持原本解析度，字不會糊。100% 就跟原本一模一樣。"""
        if self._fm is not None:
            self._fm.cleanup()
            self._fm = None
        k = RENDER_SCALES[self.render_scale]
        if k >= 1.0:
            return
        from direct.filter.FilterManager import FilterManager
        from panda3d.core import Texture as PTexture, SamplerState

        class Scaled(FilterManager):
            def getScaledSize(self, mul, div, align):
                x, y = FilterManager.getScaledSize(self, mul, div, align)
                return max(1, int(x * k)), max(1, int(y * k))

        tex = PTexture()
        tex.setMinfilter(SamplerState.FT_linear)
        tex.setMagfilter(SamplerState.FT_linear)
        self._fm = Scaled(application.base.win, application.base.cam)
        quad = self._fm.renderSceneInto(colortex=tex)
        if quad is None:          # 顯示卡不支援另開畫面：就照原本畫
            self._fm.cleanup()
            self._fm = None
            return
        quad.setColor(1, 1, 1, 1)     # FilterManager 預設把這片染成粉紅色（等人自己加 shader），改回白的

    def set_quality(self, i):
        self.quality = int(i) % len(QUALITY)
        save_setting("quality", self.quality)

    def update_fps(self):
        if not self.fps_text.enabled:
            return
        dt = max(time.dt, 1e-4)
        self.fps_avg += (1.0 / dt - self.fps_avg) * min(1.0, dt * 4)
        self.fps_worst = max(self.fps_worst * (1 - min(1.0, dt * 0.5)), dt * 1000)
        self.fps_t -= dt
        if self.fps_t <= 0:
            self.fps_t = 0.25
            dg = self.diag
            if dg["gpu"] is None:
                dg["gpu"] = self.gpu_name()
            dg["n_t"] -= 0.25
            if dg["n_t"] <= 0:           # 場景裡有幾個要畫的物件（每 5 秒數一次，數一次要幾毫秒）
                dg["n_t"] = 5.0
                nodes = scene.findAllMatches("**/+GeomNode")      # 不算隱形的（碰撞牆之類，本來就不畫）
                dg["n"] = sum(1 for k in range(nodes.getNumPaths()) if not nodes.getPath(k).isHidden())
            frame = 1000.0 / max(self.fps_avg, 1e-3)
            py = dg["py"]
            win = application.base.win
            k = RENDER_SCALES[self.render_scale]
            res = f"{int(win.getXSize() * k)}x{int(win.getYSize() * k)}" if win else "?"
            soft = any(w in dg["gpu"].lower() for w in ("gdi generic", "llvmpipe", "softpipe", "basic render", "swiftshader"))
            self.fps_text.text = (L(f"FPS {self.fps_avg:4.0f}   最慢 {self.fps_worst:4.0f} ms   畫質 {self.q['name']}\n"
                                  f"顯示卡：{dg['gpu']}", f"FPS {self.fps_avg:4.0f}   worst {self.fps_worst:4.0f} ms   quality {self.q['name']}\n" f"GPU: {dg['gpu']}") + (L("（軟體繪圖！沒用到顯示卡）", " (software rendering! GPU not used)") if soft else "") + L("\n"
                                  f"每幀 {frame:4.1f} ms = Python {py:4.1f} ms + 繪圖 {max(0.0, frame - py):4.1f} ms"
                                  f"   物件 {dg['n']}   解析度 {res}", "\n" f"frame {frame:4.1f} ms = Python {py:4.1f} ms + draw {max(0.0, frame - py):4.1f} ms" f"   nodes {dg['n']}   res {res}") + self.net_line())
            self.fps_bg.scale = (self.fps_text.width + 0.03, self.fps_text.height + 0.015)

    def net_line(self):
        """連線中：每個人的延遲（使用者 12/18：Ping 顯示）。"""
        v = getattr(self, "versus", None)
        net = getattr(v, "net", None) if v else None
        if not net or not net.connected:
            return ""
        from net import VERSION
        ps = net.pings()
        if not ps:
            return L(f"\n網路：量測中……   版本 {VERSION}", f"\nNetwork: measuring...   version {VERSION}")
        if net.is_host:
            txt = "　".join(L(f"{k} 號 {ms} ms", f"#{k} {ms} ms") for k, ms in sorted(ps.items()))
        else:
            txt = L(f"房主 {ps.get(0, '?')} ms", f"host {ps.get(0, '?')} ms")
        return L(f"\n網路延遲：{txt}   版本 {VERSION}", f"\nPing: {txt}   version {VERSION}")

    def gpu_name(self):
        try:
            gsg = application.base.win.getGsg()
            return L(f"{gsg.getDriverRenderer()[:60]}（驅動 {gsg.getDriverVersion()[:40]}）", f"{gsg.getDriverRenderer()[:60]} (driver {gsg.getDriverVersion()[:40]})")
        except Exception as e:
            return L(f"讀不到（{e}）", f"unreadable ({e})")

    def diag_start(self, task):
        """每幀最前面：記下開始時間。"""
        import time as _t
        self.diag["t0"] = _t.perf_counter()
        return task.cont

    def diag_end(self, task):
        """畫圖之前（Panda3D 畫圖的工作排在 50）：這一段就是這幀 Python 花的時間。"""
        import time as _t
        if self.fps_text.enabled:
            ms = (_t.perf_counter() - self.diag["t0"]) * 1000
            self.diag["py"] += (ms - self.diag["py"]) * 0.1
        return task.cont

    def toggle_fps(self):
        self.fps_text.enabled = not self.fps_text.enabled
        self.fps_bg.enabled = self.fps_text.enabled
        self.fps_avg, self.fps_worst, self.fps_t = 60.0, 0.0, 0.0
        self.diag["n_t"] = 0.0

    def setup_audio(self):
        self.sounds = {}
        self.sfx_base = {}
        self.sfx_volume = load_setting("sfx_volume", 1.0)
        self.mouse_sens = load_setting("mouse_sens", 0.5)     # 0.5 = 原本的靈敏度
        self.show_guide = load_setting("show_guide", True)
        self.tutorial_on = load_setting("tutorial", True)
        import player as _pl
        _pl.SENS = 0.25 + 1.5 * self.mouse_sens
        try:
            paths = sfx.variants()
            volumes = dict(step=0.35, sting=0.5, page=0.6, rumble=0.7, beep=0.6, chime=0.7, ring=0.5,
                           thud=0.8, shh=0.8, punch=0.9, tick=0.35, click=0.5,
                           win=0.8, lose=0.7, caught=0.7, title=0.7, go=0.6, skill=0.5, count=0.5)
            self.sfx_base = dict(volumes, hum=0.06)
            # 同一個音效有好幾個版本（真實錄音）：每次隨機挑一個
            self.sound_sets = {name: [Audio(f, autoplay=False, volume=v * self.sfx_volume) for f in paths[name]]
                               for name, v in volumes.items() if name in paths}
            self.sounds = {name: vs[0] for name, vs in self.sound_sets.items()}
            self.sounds["hum"] = Audio(paths["hum"][0], loop=True, autoplay=True,
                                       volume=0.06 * self.sfx_volume)   # 冷氣和日光燈
        except Exception as e:   # 沒有音效卡也能玩
            print("音效載入失敗：", e)
        # 背景音樂（使用者給的 the_mountain-retro-game）：一直重複播；有重要音效時（走路聲除外）自動調小
        self.bgm_volume = load_setting("bgm_volume", 0.5)
        self.head_bob = load_setting("head_bob", True)
        self.bgm_duck_until = 0.0
        self.bgm_level = 1.0
        self.bgm = None
        self.bgm_next = 0.0          # 下一次開始放音樂的時間（使用者：偶爾也要有沒音樂的時候）
        try:
            self.bgm = Audio(Path(__file__).parent / "music" / "bgm.ogg", loop=True, autoplay=False,
                             volume=self.bgm_volume)
        except Exception as e:
            print("背景音樂載入失敗：", e)
        Entity(update=self.update_bgm, ignore_paused=True)

    def play(self, name, volume=None):
        vs = getattr(self, "sound_sets", {}).get(name)
        s = random.choice(vs) if vs else self.sounds.get(name)
        if s:
            s.volume = (volume if volume is not None else self.sfx_base.get(name, 1.0)) * self.sfx_volume
            s.play()
            if name not in ("step", "hum", "tick", "click", "count"):          # 重要音效：背景音樂先讓開
                try:
                    length = float(s.length) or 1.0
                except Exception:
                    length = 1.0
                import time as _t
                self.bgm_duck_until = max(self.bgm_duck_until, _t.time() + min(length, 4.0) + 0.5)

    def update_bgm(self):
        """背景音樂音量：重要音效播放時降到 25%，播完再慢慢回來。"""
        if not self.bgm:
            return
        import time as _t
        now = _t.time()
        if self.bgm_next == 0.0:     # 使用者：音樂一直重複播，不要中間安靜
            self.bgm.play()
            self.bgm_next = now
        target = 0.25 if _t.time() < self.bgm_duck_until else 1.0
        rate = 6.0 if target < self.bgm_level else 1.2          # 壓下去快、回來慢
        self.bgm_level += (target - self.bgm_level) * min(1.0, time.dt * rate)
        self.bgm.volume = self.bgm_volume * self.bgm_level

    def set_sfx_volume(self, v):
        self.sfx_volume = max(0.0, min(1.0, round(v, 2)))
        save_setting("sfx_volume", self.sfx_volume)
        if "hum" in self.sounds:
            self.sounds["hum"].volume = 0.06 * self.sfx_volume

    def set_mouse_sens(self, v):
        """0–1；0.5 是原本的靈敏度，最小 0.25 倍、最大 1.75 倍。"""
        import player as _pl
        self.mouse_sens = max(0.0, min(1.0, round(v, 2)))
        _pl.SENS = 0.25 + 1.5 * self.mouse_sens
        save_setting("mouse_sens", self.mouse_sens)

    def set_tutorial(self, on):
        self.tutorial_on = bool(on)
        save_setting("tutorial", self.tutorial_on)

    def set_show_guide(self, on):
        self.show_guide = bool(on)
        save_setting("show_guide", self.show_guide)

    def set_fullscreen(self, on):
        window.fullscreen = bool(on)
        save_setting("fullscreen", bool(on))

    def set_head_bob(self, on):
        self.head_bob = bool(on)
        save_setting("head_bob", self.head_bob)

    def set_bgm_volume(self, v, show=False):
        self.bgm_volume = max(0.0, min(1.0, round(v, 2)))
        save_setting("bgm_volume", self.bgm_volume)
        if show:
            self.show_hint(L(f"音樂音量 {int(self.bgm_volume * 100)}%（- / = 調整）", f"Music volume {int(self.bgm_volume * 100)}% (- / = to adjust)"), 1.5)
