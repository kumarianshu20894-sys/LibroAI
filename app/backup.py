import os
import subprocess
from datetime import datetime

from flask import Blueprint, render_template, request, redirect, url_for, flash, send_from_directory, Response

from app import db
from app import dbtools
from app.dbtools import BACKUP_DIR, is_valid_backup, list_backups
from app.routes import role_required

backup_bp = Blueprint("backup_bp", __name__, url_prefix="/backup")


def _export_postgres_sql():
    """pg_dump se PostgreSQL ka SQL text banata hai."""
    url = db.engine.url
    env = os.environ.copy()
    env["PGPASSWORD"] = url.password or ""
    cmd = [
        "pg_dump",
        "-h", url.host,
        "-p", str(url.port or 5432),
        "-U", url.username,
        "-d", url.database,
        "--no-owner",
        "--no-privileges",
    ]
    result = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "pg_dump fail hua")
    return result.stdout


@backup_bp.route("/")
@role_required("admin")
def backup_list():
    return render_template("backup.html", backups=list_backups())


@backup_bp.route("/create", methods=["POST"])
@role_required("admin")
def create():
    name = dbtools.create_backup()
    flash(f"Backup ban gaya: {name}")
    return redirect(url_for("backup_bp.backup_list"))


@backup_bp.route("/download/<name>")
@role_required("admin")
def download(name):
    if not is_valid_backup(name):
        flash("Backup file nahi mili.")
        return redirect(url_for("backup_bp.backup_list"))
    return send_from_directory(BACKUP_DIR, name, as_attachment=True)


@backup_bp.route("/restore/<name>", methods=["POST"])
@role_required("admin")
def restore(name):
    if not is_valid_backup(name):
        flash("Backup file nahi mili.")
        return redirect(url_for("backup_bp.backup_list"))

    if request.form.get("confirm") != "RESTORE":
        flash("Restore ke liye box mein RESTORE likhna zaroori hai.")
        return redirect(url_for("backup_bp.backup_list"))

    safety = dbtools.restore_backup(name)
    flash(f"Restore ho gaya: {name}. Pehle ka data safety file mein hai: {safety}")
    return redirect(url_for("backup_bp.backup_list"))


@backup_bp.route("/export-sql")
@role_required("admin")
def export_sql():
    if not db.engine.url.drivername.startswith("postgresql"):
        flash("Ye option sirf PostgreSQL (live) par chalta hai.")
        return redirect(url_for("backup_bp.backup_list"))

    try:
        sql = _export_postgres_sql()
    except FileNotFoundError:
        flash("Server par pg_dump available nahi hai.")
        return redirect(url_for("backup_bp.backup_list"))
    except Exception as e:
        flash(f"SQL backup fail hua: {e}")
        return redirect(url_for("backup_bp.backup_list"))

    name = f"library_{datetime.now().strftime('%Y%m%d_%H%M%S')}.sql"
    return Response(
        sql,
        mimetype="application/sql",
        headers={"Content-Disposition": f"attachment; filename={name}"},
    )