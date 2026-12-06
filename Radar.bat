@echo off
chcp 65001 >nul
cd /d "%~dp0"
:menu
cls
echo.
echo   ===== RADAR YT =====
echo   1  Atualizar tudo (canais + nicho) e abrir o painel
echo   2  So atualizar meu canal e concorrentes (rapido, quase sem cota)
echo   3  Ideias de palavra-chave
echo   4  Ver tags de um video
echo   5  Abrir o painel
echo   6  Cota usada hoje
echo   7  Baixar os dados do GitHub (troca a coleta local pela da nuvem)
echo   0  Sair
echo.
set "OP="
set /p OP=Escolha:
if "%OP%"=="" exit /b
if "%OP%"=="0" exit /b
if "%OP%"=="1" goto tudo
if "%OP%"=="2" goto coletar
if "%OP%"=="3" goto palavras
if "%OP%"=="4" goto tags
if "%OP%"=="5" goto painel
if "%OP%"=="6" goto cota
if "%OP%"=="7" goto sync
goto menu

:sync
git checkout -- dados/radar.db
git pull --ff-only
python radar.py painel
goto fim

:tudo
python radar.py tudo
goto fim
:coletar
python radar.py coletar
goto fim
:palavras
set "SEM="
set "AN=0"
set /p SEM=Palavra-semente, ex. ragnarok latam:
set /p AN=Analisar quantas das melhores? 0 = nenhuma, cada uma gasta ~100 de cota:
python radar.py palavras "%SEM%" --analisar %AN%
goto fim
:tags
set "URL="
set /p URL=Link do video:
python radar.py tags "%URL%"
goto fim
:painel
python radar.py painel
goto fim
:cota
python radar.py cota
goto fim

:fim
echo.
pause
goto menu
