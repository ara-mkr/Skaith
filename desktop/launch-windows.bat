@echo off
REM Launch quAIntitative as a standalone desktop app window on Windows.
set URL=%HELIX_URL%
if "%URL%"=="" set URL=http://127.0.0.1:3000

where chrome >nul 2>nul && (start "" chrome --app=%URL% & exit /b)
where msedge >nul 2>nul && (start "" msedge --app=%URL% & exit /b)
start "" %URL%
