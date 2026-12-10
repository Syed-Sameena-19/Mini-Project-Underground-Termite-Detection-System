@echo off
title Piezo Vibration Monitor
cd /d "%~dp0"
echo Starting piezo_audio_final.py ...
echo (Close the graph window to stop and save the recordings.)
echo.
python piezo_audio_final.py
echo.
echo ---- Finished. If you see an error above, copy it and send it to Claude. ----
pause
