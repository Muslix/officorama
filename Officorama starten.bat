@echo off
rem Doppelklick: richtet beim ersten Mal ein und oeffnet das Buero. Laeuft es schon, kommt nur das Fenster.
rem Nur ASCII in dieser Datei: cmd liest sie in der Zeichentabelle des PCs. Der Pfad darf Umlaute haben.
setlocal
cd /d "%~dp0"

rem Den Ordner von frueher gibt es nur, wo das Programm schon vor der Umbenennung lief. Dort bleibt es
rem (docs/adr/0085-name-officorama.md). Dieselbe Regel hat own_folder() in src/officorama/__main__.py.
set "DATEN=%LOCALAPPDATA%\Officorama"
if exist "%LOCALAPPDATA%\Teambuero\" set "DATEN=%LOCALAPPDATA%\Teambuero"

rem Welche Fassung gilt, steht nach einem Update in fassung.txt (docs/adr/0058-fassungen.md). Ein Strich ist dieser Ordner.
set "FASSUNG="
if exist "%DATEN%\fassung.txt" set /p FASSUNG=<"%DATEN%\fassung.txt"
if not defined FASSUNG goto hier
set "ORDNER=%DATEN%\fassungen\%FASSUNG%"
if not exist "%ORDNER%\.venv\Scripts\pythonw.exe" goto hier
rem Eine Fassung von vor der Umbenennung kennt nur den alten Namen (docs/adr/0088-bruecke-vom-alten-namen.md).
set "PAKET=officorama"
if not exist "%ORDNER%\src\officorama\main.py" set "PAKET=teambuero"
start "" /d "%ORDNER%" "%ORDNER%\.venv\Scripts\pythonw.exe" -m %PAKET% start --fenster %*
exit /b 0

:hier
rem Frisch installiert kennt der Explorer den Pfad zu uv oft erst nach dem naechsten Anmelden.
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links;%USERPROFILE%\.local\bin"
where uv >nul 2>nul
if errorlevel 1 goto kein_uv

if exist ".venv\Scripts\pythonw.exe" goto abgleichen
call :sprache
if "%SPRACHE%"=="de" echo Das Programm wird eingerichtet, das dauert beim ersten Mal etwa eine Minute ...
if "%SPRACHE%"=="en" echo Setting up the program. The first time, this takes about a minute ...

:abgleichen
uv sync --locked --no-dev --inexact
if errorlevel 1 goto fehler

start "" ".venv\Scripts\pythonw.exe" -m officorama start --fenster %*
exit /b 0

:kein_uv
call :sprache
if "%SPRACHE%"=="de" echo Es fehlt das Programm uv. So kommt es auf den PC, danach noch einmal doppelklicken:
if "%SPRACHE%"=="en" echo The program uv is missing. This installs it, then double-click again:
echo.
echo     winget install astral-sh.uv
echo.
goto ende

:fehler
call :sprache
echo.
if "%SPRACHE%"=="de" echo Das Einrichten hat nicht geklappt, der Grund steht oben.
if "%SPRACHE%"=="de" echo Ist das Fenster noch offen? Dann dort zuerst das Programm beenden und noch einmal doppelklicken.
if "%SPRACHE%"=="en" echo The setup did not work, the reason is above.
if "%SPRACHE%"=="en" echo Is the window still open? Then close the program there first and double-click again.
echo.

:ende
pause
exit /b 1

:sprache
rem de oder en, wie im Programm: was der Nutzer gewaehlt hat, sonst die Anzeigesprache von Windows.
rem Nur wer etwas zu sagen hat, fragt danach: PowerShell braucht dafuer einen Moment.
set "SPRACHE=en"
set "FRAGE=$s = ''; try { $s = (Get-Content -Raw -Encoding UTF8 -LiteralPath ($env:DATEN + '\einstellungen.json') -ErrorAction Stop | ConvertFrom-Json).sprache } catch { }"
set "FRAGE=%FRAGE%; if (@('de', 'en') -cnotcontains $s) { $s = (Get-UICulture).TwoLetterISOLanguageName }; if ($s -eq 'de') { 'de' } else { 'en' }"
for /f "usebackq delims=" %%s in (`powershell -NoProfile -Command "%FRAGE%"`) do set "SPRACHE=%%s"
exit /b 0
