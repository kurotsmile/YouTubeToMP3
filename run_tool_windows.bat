@echo off
setlocal EnableExtensions EnableDelayedExpansion

cd /d "%~dp0"

set "SCRIPT_DIR=%~dp0"
set "TOOL_FILE=%SCRIPT_DIR%tool.py"
set "VENV_DIR=%SCRIPT_DIR%.venv"
set "BASE_PYTHON_CMD="
set "APP_PYTHON=%VENV_DIR%\Scripts\python.exe"
set "APP_PYTHONW=%VENV_DIR%\Scripts\pythonw.exe"
set "LAUNCH_PYTHON=%APP_PYTHON%"

call :print_header "Starting YouTube Image + MP3 Downloader"
echo Project folder: %SCRIPT_DIR%

if not exist "%TOOL_FILE%" (
    call :fail_and_wait "Could not find %TOOL_FILE%"
)

call :find_base_python
if errorlevel 1 (
    call :fail_and_wait "Python 3 was not found. Please install Python 3 first."
)

if not exist "%APP_PYTHON%" (
    call :print_header "Creating .venv environment"
    call %BASE_PYTHON_CMD% -m venv "%VENV_DIR%"
    if errorlevel 1 (
        call :fail_and_wait "Could not create the .venv environment."
    )
)

if not exist "%APP_PYTHON%" (
    call :fail_and_wait "The virtual environment was created, but python.exe was not found inside .venv."
)

if exist "%APP_PYTHONW%" (
    set "LAUNCH_PYTHON=%APP_PYTHONW%"
)

call :print_header "Checking pip"
"%APP_PYTHON%" -m ensurepip --upgrade >nul 2>&1
"%APP_PYTHON%" -m pip install --upgrade pip
if errorlevel 1 (
    call :fail_and_wait "Could not upgrade pip."
)

call :print_header "Checking Python packages"
set "MISSING_PACKAGES="

call :check_module tkinter
if errorlevel 1 (
    call :fail_and_wait "This Python installation does not include tkinter. Please install a Python build with Tk support."
)

call :check_module PIL
if errorlevel 1 (
    set "MISSING_PACKAGES=!MISSING_PACKAGES! pillow"
)

call :check_module yt_dlp
if errorlevel 1 (
    set "MISSING_PACKAGES=!MISSING_PACKAGES! yt-dlp"
)

call :check_module certifi
if errorlevel 1 (
    set "MISSING_PACKAGES=!MISSING_PACKAGES! certifi"
)

if defined MISSING_PACKAGES (
    call :print_header "Installing missing packages"
    echo Will install:%MISSING_PACKAGES%
    "%APP_PYTHON%" -m pip install %MISSING_PACKAGES%
    if errorlevel 1 (
        call :fail_and_wait "Package installation failed."
    )
) else (
    echo All Python packages are ready.
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
    call :print_header "ffmpeg Warning"
    echo ffmpeg was not found in PATH.
    echo You can still open the GUI and download thumbnails.
    echo To convert to MP3, install ffmpeg and add it to PATH.
) else (
    echo ffmpeg is ready.
)

call :print_header "Opening application"
start "" "%LAUNCH_PYTHON%" "%TOOL_FILE%"
if errorlevel 1 (
    call :fail_and_wait "Could not launch the application."
)

exit /b 0

:find_base_python
where py >nul 2>&1
if not errorlevel 1 (
    set "BASE_PYTHON_CMD=py -3"
    exit /b 0
)

where python >nul 2>&1
if not errorlevel 1 (
    set "BASE_PYTHON_CMD=python"
    exit /b 0
)

exit /b 1

:check_module
"%APP_PYTHON%" -c "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('%~1') else 1)" >nul 2>&1
exit /b %errorlevel%

:print_header
echo.
echo ==================================================
echo %~1
echo ==================================================
exit /b 0

:fail_and_wait
echo.
echo Error: %~1
echo.
pause
exit /b 1
