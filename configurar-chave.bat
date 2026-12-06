@echo off
chcp 65001 >nul
echo.
echo  Cole a sua chave da YouTube Data API v3 e aperte Enter.
echo  (Ela fica salva so neste computador, em chave.txt)
echo.
set /p CHAVE=Chave:
if "%CHAVE%"=="" (echo Nada digitado. & pause & exit /b 1)
> "%~dp0chave.txt" echo %CHAVE%
echo.
echo  Chave salva. Testando...
python "%~dp0radar.py" cota
pause
