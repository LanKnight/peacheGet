@echo off
setlocal
cd /d "%~dp0"
if not exist "logs" mkdir "logs"
set "LOG=%~dp0logs\launcher.log"
echo [%date% %time%] run_gui.bat start >> "%LOG%"

rem --- locate a Python install that has the required packages (run from source) ---
set "PYCMD="
py -3 -c "import PyQt6, cv2, windows_capture" >nul 2>&1
if not errorlevel 1 set "PYCMD=pyw -3"
if defined PYCMD goto found_python
for %%V in (313 312 311 310) do if not defined PYCMD if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\pythonw.exe" call :probe "%LOCALAPPDATA%\Programs\Python\Python%%V\pythonw.exe"
if defined PYCMD goto found_python
for /f "delims=" %%P in ('where pythonw 2^>nul') do if not defined PYCMD call :probe "%%P"
if defined PYCMD goto found_python
goto nopython
:probe
"%~1" -c "import PyQt6, cv2, windows_capture" >nul 2>&1
if not errorlevel 1 set "PYCMD=%~1"
exit /b
:found_python

rem Debug hook: set RUN_GUI_NO_ELEVATE=1 to launch without UAC
if defined RUN_GUI_NO_ELEVATE goto launch

net session >nul 2>&1
if errorlevel 1 goto elevate
echo [%date% %time%] already admin, launching GUI >> "%LOG%"
goto launch

:elevate
echo [%date% %time%] requesting UAC elevation... >> "%LOG%"
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~f0' -Verb RunAs -WindowStyle Hidden"
if errorlevel 1 goto fallback
exit /b

:fallback
echo [%date% %time%] elevation cancelled or failed, launching GUI as normal user >> "%LOG%"
goto launch

:launch
start "" %PYCMD% "%~dp0gui.py" %*
echo [%date% %time%] launched GUI (%PYCMD%) >> "%LOG%"
exit /b

:nopython
echo Python 3 was not found on this PC.
echo Please download the ready-to-use PeachGet.exe from:
echo   https://github.com/LanKnight/peacheGet/releases
echo Or install Python 3.10+ and run: pip install -r requirements.txt
pause
exit /b 1
