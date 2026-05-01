"""Quick rebuild helper — run with venv python."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as _app_module
from app import create_app, db

flask_app = create_app()
with flask_app.app_context():
    db.drop_all()
    db.create_all()
    print("DB rebuilt OK")

    # Re-create master FAB admin user automatically after every rebuild
    ab = _app_module.appbuilder
    role = ab.sm.find_role("Admin")
    if not ab.sm.find_user("admin"):
        ab.sm.add_user(
            "admin", "Admin", "User", "admin@shiphawkr.local", role, "admin123"
        )
        print("Master admin user created: admin / admin123")
    else:
        print("Master admin user already exists")
