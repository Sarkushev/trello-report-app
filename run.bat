@echo off
echo Installing dependencies...
python -m pip install --upgrade pip
if errorlevel 1 (
    echo Ошибка при обновлении pip. Проверьте, установлен ли Python и добавлен в PATH.
    pause
    exit /b
)

python -m pip install -r requirements.txt
if errorlevel 1 (
    echo Ошибка при установке зависимостей. См. вывод выше.
    pause
    exit /b
)

echo Starting Flask app...
python app.py

pause