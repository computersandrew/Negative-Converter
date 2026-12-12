@echo off
REM Builds the app and the Setup wizard into .\dist  (run on Windows)
REM The Setup wizard needs Inno Setup 6.3+:  winget install JRSoftware.InnoSetup
cd /d "%~dp0"
py -3 -m venv .venv || python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt pyinstaller pillow
pyinstaller --noconfirm --windowed ^
  --name "Negative Converter" ^
  --icon installer\windows\icon.ico ^
  --add-data "icon.png;." ^
  --add-data "installer\LICENSE.txt;." ^
  --add-data "CHANGELOG.md;." ^
  --collect-all rawpy --exclude-module pkg_resources ^
  negconvert.py
if errorlevel 1 goto :fail

REM write the version for the installer from APP_VERSION in negconvert.py
python -c "import re;v=re.search(r'APP_VERSION = .([0-9A-Za-z.+-]+)',open('negconvert.py').read()).group(1);open('installer/windows/version.iss','w').write('#define AppVersion \x22'+v+'\x22\n')"

set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" goto :noinno
"%ISCC%" installer\windows\NegativeConverter.iss
if errorlevel 1 goto :fail
echo.
echo Done: dist\NegativeConverter-*-Windows-Setup.exe
goto :end

:noinno
echo.
echo App built in dist\Negative Converter\ but Inno Setup 6 wasn't found,
echo so no Setup wizard was made. Install it with:
echo     winget install JRSoftware.InnoSetup
echo then run this script again.
goto :end

:fail
echo.
echo Build failed - see the messages above.

:end
pause
