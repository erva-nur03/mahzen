@echo off
rem Mahzen.exe olusturur. Proje klasorunde, sanal ortam (.venv) AKTIFKEN calistir:
rem     build_exe.bat
rem Sonuc: dist\Mahzen\Mahzen.exe  (klasorun TAMAMI birlikte tasinmali)
rem NOT: Bu .exe imzasizdir; Windows Uygulama Denetimi / SmartScreen engelleyebilir.
setlocal
cd /d "%~dp0"

python -m pip install --upgrade pyinstaller || goto :error

rem Onceki derlemeleri temizle
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

rem --onedir : tek dosyalik (onefile) surume gore daha hizli acilir ve antivirus
rem            tarafindan daha az yanlis alarma takilir.
python -m PyInstaller --noconfirm --clean --noconsole --onedir ^
    --name Mahzen ^
    --icon mahzen\assets\mahzen.ico ^
    --add-data "mahzen\assets;mahzen\assets" ^
    --collect-all customtkinter ^
    run_mahzen.py || goto :error

echo.
echo Tamam: dist\Mahzen\Mahzen.exe
goto :eof

:error
echo.
echo Derleme basarisiz oldu. Yukaridaki hata mesajini oku.
exit /b 1
