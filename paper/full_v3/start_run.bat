@echo off
REM Starts (or resumes) the full-corpus run. Finished monographs are skipped.
REM Also starts a helper that keeps Windows awake until the run ends.
cd /d "%~dp0"
set PHARMA_EXTRACTOR_MODEL=llama3.1-8b-ctx32k
set PYTHONIOENCODING=utf-8
echo ==== start %date% %time% ==== >> run_log.txt
start "" /min powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "Start-Sleep 30; & '%~dp0keep_awake.ps1'"
python run_full_v3.py >> run_log.txt 2>&1
echo ==== stopped %date% %time% (exit code %errorlevel%) ==== >> run_log.txt
