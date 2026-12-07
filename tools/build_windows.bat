@echo off
REM 打包成 Windows 版：在專案資料夾（有 game\ 的那層）雙擊這個檔案，或在命令提示字元執行 tools\build_windows.bat
REM 做好之後在 dist\TouJuan\ 裡，雙擊 TouJuan.exe 就能玩；整個 TouJuan 資料夾壓縮成 zip 就能給別人
cd /d "%~dp0.."
python -m pip install -r requirements.txt pyinstaller
python -m PyInstaller --noconfirm --clean --onedir --windowed --name TouJuan ^
  --paths game ^
  --collect-all ursina ^
  --collect-submodules panda3d --collect-data panda3d --collect-binaries panda3d ^
  --exclude-module panda3d.rocket --exclude-module panda3d.awesomium ^
  --add-data "game/photos:photos" --add-data "game/music:music" ^
  game/main.py
if errorlevel 1 (
  echo.
  echo 打包失敗，把上面的錯誤訊息截圖給 Claude
  pause
  exit /b 1
)
echo.
echo 完成！遊戲在 dist\TouJuan\TouJuan.exe
pause
