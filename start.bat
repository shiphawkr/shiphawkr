@echo off
REM ShipHawkr Quick-Start Script for Windows
REM Run this from the project root: start.bat
REM NOTE: Run as Administrator if you want subdomain routing (hosts file write)

echo.
echo ==========================================
echo        ShipHawkr Flask AppBuilder
echo ==========================================
echo.

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Rebuild database (drop + create all tables + create FAB admin user)
echo [1/3] Rebuilding database...
python rebuild_db.py

REM Seed sample data (tenants, carriers, shipments, wallets, recharge offers)
echo [2/3] Seeding sample data...
python seed.py

REM Start the server
echo [3/3] Starting Flask development server...
echo.
echo  Master admin : http://127.0.0.1:5000/        (user: admin  pass: admin123)
echo  ABC tenant   : http://127.0.0.1:5000/abc/    (user: admin@abc.shiphawkr.com  pass: admin123)
echo  XYZ tenant   : http://127.0.0.1:5000/xyz/    (user: admin@xyz.shiphawkr.com  pass: admin123)
echo.
echo  Subdomain mode (add to hosts file first):
echo    http://shiphawkr.com:5000/
echo    http://abc.shiphawkr.com:5000/
echo    http://xyz.shiphawkr.com:5000/
echo.
python run.py
echo  Docs: http://localhost:5000/swagger/v1
echo.
python run.py
