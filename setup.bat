@echo off
echo Setting up Digital Job Card System...

echo Installing dependencies...
pip install -r requirements.txt

echo Creating database and default users...
python -c "from app import create_app; app = create_app(); print('Setup complete!')"

echo.
echo Setup completed successfully!
echo.
echo To run the application:
echo python run.py
echo.
echo Default users created:
echo - Username: admin, Password: admin123 (Admin)
echo - Username: supervisor, Password: super123 (Production Supervisor)
echo - Username: printing, Password: print123 (Printing)
echo - Username: cmt, Password: cmt123 (CMT)
echo - Username: tech, Password: tech123 (Technician)
echo.
pause
