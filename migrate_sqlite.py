import os
import sqlite3
import shutil
from datetime import datetime


def resolve_db_paths():
    paths = []
    root = os.path.dirname(os.path.abspath(__file__))
    try:
        from config import Config
        uri = Config.SQLALCHEMY_DATABASE_URI
        if uri and uri.startswith("sqlite:///"):
            p = uri.replace("sqlite:///", "", 1)
            if not os.path.isabs(p):
                p = os.path.join(root, p)
            paths.append(p)
    except Exception:
        pass

    paths.extend([
        os.path.join(root, "database.db"),
        os.path.join(root, "instance", "database.db"),
    ])

    seen = set()
    ordered = []
    for p in paths:
        if p not in seen:
            ordered.append(p)
            seen.add(p)
    return ordered


def table_exists(conn, table):
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return bool(row)


def table_columns(conn, table):
    if not table_exists(conn, table):
        return set()
    rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {r[1] for r in rows}


def add_column_if_missing(conn, table, col_def):
    col = col_def.split()[0]
    cols = table_columns(conn, table)
    if not cols or col in cols:
        return False
    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_def}")
    return True


def rebuild_table(conn, table, create_sql, final_cols, select_exprs):
    if not table_exists(conn, table):
        return False
    temp = f"{table}__new"
    conn.execute(f"DROP TABLE IF EXISTS {temp}")
    conn.execute(create_sql.replace(table, temp, 1))
    conn.execute(
        f"INSERT INTO {temp} ({', '.join(final_cols)}) "
        f"SELECT {', '.join(select_exprs)} FROM {table}"
    )
    conn.execute(f"DROP TABLE {table}")
    conn.execute(f"ALTER TABLE {temp} RENAME TO {table}")
    return True


def migrate_job_cards(conn):
    if not table_exists(conn, "job_cards"):
        return False
    cols = table_columns(conn, "job_cards")
    if not cols:
        return False

    final_cols = [
        "id", "job_number",
        "company_name", "contact_person", "telephone", "email", "order_date", "due_date", "po_number",
        "product_name", "product_code", "product_material", "product_dimensions", "product_description",
        "admin_note", "product_quantity", "payment_status", "process_type",
        "client_design_path", "supervisor_design_path", "printing_method", "pixelation_issues",
        "status", "current_stage",
        "created_at", "updated_at", "completed_at",
        "return_to_stage", "return_reason", "returned_at", "returned_by", "supervisor_note", "required_materials",
        "specs_checked", "specs_checked_at", "materials_confirmed", "materials_confirmed_at",
        "priority_level", "coordination_note", "coordination_department",
        "return_acknowledged", "return_acknowledged_at", "blocker_note", "blocker_reported_at",
        "printing_checklist", "printing_task_files", "cmt_checklist", "cmt_task_files",
        "eco_work_option", "dye_work_option", "dye_substage", "paper_work_option",
        "technician_work_option", "technician_checklist", "technician_welding_type",
        "technician_welding_material", "technician_welding_measurements", "technician_other_details",
        "material_cost", "labor_hours", "labor_rate", "wastage_cost", "created_by",
    ]

    # Keep only columns in active model; drop legacy install/delivery fields and requires_sewing.
    if cols.issubset(set(final_cols)):
        return False

    select_exprs = [c if c in cols else "NULL" for c in final_cols]
    create_sql = (
        "CREATE TABLE job_cards ("
        "id INTEGER PRIMARY KEY, "
        "job_number VARCHAR(20) UNIQUE NOT NULL, "
        "company_name VARCHAR(200), contact_person VARCHAR(100), telephone VARCHAR(50), email VARCHAR(120), "
        "order_date DATE, due_date DATE, po_number VARCHAR(100), "
        "product_name VARCHAR(200), product_code VARCHAR(50), product_material VARCHAR(100), product_dimensions VARCHAR(100), "
        "product_description TEXT, admin_note TEXT, product_quantity INTEGER, "
        "payment_status VARCHAR(20), process_type VARCHAR(50), "
        "client_design_path VARCHAR(300), supervisor_design_path VARCHAR(300), printing_method VARCHAR(50), pixelation_issues TEXT, "
        "status VARCHAR(50), current_stage VARCHAR(50), "
        "created_at DATETIME, updated_at DATETIME, completed_at DATETIME, "
        "return_to_stage VARCHAR(50), return_reason TEXT, "
        "returned_at DATETIME, returned_by INTEGER, supervisor_note TEXT, required_materials TEXT, "
        "specs_checked BOOLEAN, specs_checked_at DATETIME, materials_confirmed BOOLEAN, materials_confirmed_at DATETIME, "
        "priority_level VARCHAR(20), coordination_note TEXT, coordination_department VARCHAR(50), "
        "return_acknowledged BOOLEAN, return_acknowledged_at DATETIME, blocker_note TEXT, blocker_reported_at DATETIME, "
        "printing_checklist TEXT, printing_task_files TEXT, cmt_checklist TEXT, cmt_task_files TEXT, "
        "eco_work_option VARCHAR(30), dye_work_option VARCHAR(30), dye_substage VARCHAR(20), paper_work_option VARCHAR(30), "
        "technician_work_option VARCHAR(30), technician_checklist TEXT, technician_welding_type VARCHAR(100), "
        "technician_welding_material VARCHAR(100), technician_welding_measurements VARCHAR(100), technician_other_details TEXT, "
        "material_cost FLOAT, labor_hours FLOAT, labor_rate FLOAT, wastage_cost FLOAT, created_by INTEGER, "
        "FOREIGN KEY(created_by) REFERENCES users(id), "
        "FOREIGN KEY(returned_by) REFERENCES users(id))"
    )
    return rebuild_table(conn, "job_cards", create_sql, final_cols, select_exprs)


def migrate_department_weekly_reports(conn):
    if not table_exists(conn, "department_weekly_reports"):
        return False
    cols = table_columns(conn, "department_weekly_reports")
    final_cols = [
        "id", "created_by", "department", "week_start", "week_end",
        "summary", "blockers", "needs", "signature", "created_at",
        "forwarded_to_admin", "forwarded_at",
    ]
    needs_rebuild = "forwarded_to_manager" in cols or "forwarded_to_admin" not in cols
    if not needs_rebuild:
        return False

    def expr(col):
        if col in cols:
            return col
        if col == "forwarded_to_admin" and "forwarded_to_manager" in cols:
            return "forwarded_to_manager"
        return "NULL"

    select_exprs = [expr(c) for c in final_cols]
    create_sql = (
        "CREATE TABLE department_weekly_reports ("
        "id INTEGER PRIMARY KEY, "
        "created_by INTEGER NOT NULL, "
        "department VARCHAR(50) NOT NULL, "
        "week_start DATE NOT NULL, "
        "week_end DATE NOT NULL, "
        "summary TEXT, blockers TEXT, needs TEXT, signature VARCHAR(100), "
        "created_at DATETIME, forwarded_to_admin BOOLEAN, forwarded_at DATETIME, "
        "FOREIGN KEY(created_by) REFERENCES users(id))"
    )
    return rebuild_table(conn, "department_weekly_reports", create_sql, final_cols, select_exprs)


def migrate_supervisor_weekly_reports(conn):
    if not table_exists(conn, "supervisor_weekly_reports"):
        return False
    cols = table_columns(conn, "supervisor_weekly_reports")
    final_cols = [
        "id", "created_by", "week_start", "week_end", "summary",
        "blockers", "materials_issues", "needs", "signature", "created_at",
    ]
    legacy_cols = {"manager_acknowledged", "manager_acknowledged_at", "manager_note"}
    if not (legacy_cols & cols):
        add_column_if_missing(conn, "supervisor_weekly_reports", "signature VARCHAR(100)")
        return False

    select_exprs = [c if c in cols else "NULL" for c in final_cols]
    create_sql = (
        "CREATE TABLE supervisor_weekly_reports ("
        "id INTEGER PRIMARY KEY, "
        "created_by INTEGER NOT NULL, "
        "week_start DATE NOT NULL, "
        "week_end DATE NOT NULL, "
        "summary TEXT, blockers TEXT, materials_issues TEXT, needs TEXT, "
        "signature VARCHAR(100), created_at DATETIME, "
        "FOREIGN KEY(created_by) REFERENCES users(id))"
    )
    return rebuild_table(conn, "supervisor_weekly_reports", create_sql, final_cols, select_exprs)


def drop_legacy_tables(conn):
    dropped = 0
    for table in ("design_stages", "production_stages", "sewing_stages", "approval_stages", "dispatch_damage_reports"):
        if table_exists(conn, table):
            conn.execute(f"DROP TABLE {table}")
            dropped += 1
    return dropped


def ensure_active_columns(conn):
    updates = 0
    updates += add_column_if_missing(conn, "job_cards", "product_description TEXT")
    updates += add_column_if_missing(conn, "job_cards", "process_type VARCHAR(50)")
    updates += add_column_if_missing(conn, "job_cards", "admin_note TEXT")
    updates += add_column_if_missing(conn, "job_cards", "supervisor_note TEXT")
    updates += add_column_if_missing(conn, "job_cards", "required_materials TEXT")
    updates += add_column_if_missing(conn, "job_cards", "printing_checklist TEXT")
    updates += add_column_if_missing(conn, "job_cards", "printing_task_files TEXT")
    updates += add_column_if_missing(conn, "job_cards", "cmt_checklist TEXT")
    updates += add_column_if_missing(conn, "job_cards", "cmt_task_files TEXT")
    updates += add_column_if_missing(conn, "job_cards", "eco_work_option VARCHAR(30)")
    updates += add_column_if_missing(conn, "job_cards", "dye_work_option VARCHAR(30)")
    updates += add_column_if_missing(conn, "job_cards", "dye_substage VARCHAR(20)")
    updates += add_column_if_missing(conn, "job_cards", "paper_work_option VARCHAR(30)")
    updates += add_column_if_missing(conn, "job_cards", "technician_work_option VARCHAR(30)")
    updates += add_column_if_missing(conn, "job_cards", "technician_checklist TEXT")
    updates += add_column_if_missing(conn, "job_cards", "technician_welding_type VARCHAR(100)")
    updates += add_column_if_missing(conn, "job_cards", "technician_welding_material VARCHAR(100)")
    updates += add_column_if_missing(conn, "job_cards", "technician_welding_measurements VARCHAR(100)")
    updates += add_column_if_missing(conn, "job_cards", "technician_other_details TEXT")

    updates += add_column_if_missing(conn, "users", "full_name VARCHAR(120)")
    updates += add_column_if_missing(conn, "users", "employee_id VARCHAR(50)")
    updates += add_column_if_missing(conn, "users", "id_number VARCHAR(50)")
    updates += add_column_if_missing(conn, "users", "job_title VARCHAR(100)")
    updates += add_column_if_missing(conn, "users", "work_phone VARCHAR(50)")
    updates += add_column_if_missing(conn, "users", "work_location VARCHAR(100)")
    updates += add_column_if_missing(conn, "users", "profile_image VARCHAR(200)")

    updates += add_column_if_missing(conn, "department_messages", "attachment_path VARCHAR(300)")
    updates += add_column_if_missing(conn, "department_messages", "attachment_name VARCHAR(200)")
    updates += add_column_if_missing(conn, "department_messages", "attachment_type VARCHAR(100)")

    return updates


def main():
    paths = resolve_db_paths()
    any_found = False
    for db_path in paths:
        if not os.path.exists(db_path):
            continue
        any_found = True
        backup_path = f"{db_path}.{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.bak"
        shutil.copy2(db_path, backup_path)
        conn = sqlite3.connect(db_path)
        try:
            conn.execute("PRAGMA foreign_keys=OFF")
            updates = ensure_active_columns(conn)
            rebuilt = 0
            rebuilt += 1 if migrate_job_cards(conn) else 0
            rebuilt += 1 if migrate_department_weekly_reports(conn) else 0
            rebuilt += 1 if migrate_supervisor_weekly_reports(conn) else 0
            dropped = drop_legacy_tables(conn)
            conn.commit()
            print(
                f"SQLite migration complete for {db_path}. "
                f"Backup: {backup_path}. "
                f"Columns added: {updates}, tables rebuilt: {rebuilt}, legacy tables dropped: {dropped}"
            )
        finally:
            conn.close()

    if not any_found:
        print("No database file found. Run reset_db.py to create it.")


if __name__ == "__main__":
    main()
