from flask import Blueprint, session
from mysql.connector import IntegrityError

from database import connection, execute, fetch_one
from routes.common import APIError, email_value, error, protected, request_data, required_text, success


settings_bp = Blueprint("settings", __name__, url_prefix="/api/settings")
SETTING_KEYS = (
    "email_notifications",
    "task_notifications",
    "activity_notifications",
    "compact_mode",
)


def _settings():
    admin_id = session["admin_id"]
    admin = fetch_one(
        "SELECT id, name, email, role FROM admins WHERE id = %s AND is_active = 1",
        (admin_id,),
    )
    if not admin:
        return None
    settings = fetch_one(
        "SELECT timezone, email_notifications, task_notifications, activity_notifications, compact_mode FROM admin_settings WHERE admin_id = %s",
        (admin_id,),
    )
    if not settings:
        execute(
            "INSERT INTO admin_settings (admin_id) VALUES (%s)",
            (admin_id,),
        )
        settings = fetch_one(
            "SELECT timezone, email_notifications, task_notifications, activity_notifications, compact_mode FROM admin_settings WHERE admin_id = %s",
            (admin_id,),
        )
    for key in SETTING_KEYS:
        settings[key] = bool(settings[key])
    return {"profile": admin, "preferences": settings}


@settings_bp.get("")
@protected
def get_settings():
    data = _settings()
    if not data:
        return error("Your admin account is unavailable. Sign in again.", 401)
    return success(data)


@settings_bp.put("")
@protected
def update_settings():
    data = request_data()
    admin_id = session["admin_id"]
    profile_fields = "name" in data or "email" in data or "timezone" in data
    preferences_fields = any(key in data for key in SETTING_KEYS)
    if not profile_fields and not preferences_fields:
        raise APIError("Provide at least one profile or preference field.")

    profile_values = {}
    if "name" in data:
        profile_values["name"] = required_text(data, "name", "Full name", 120)
    if "email" in data:
        profile_values["email"] = email_value(data)
    timezone = required_text(data, "timezone", "Timezone", 64) if "timezone" in data else None
    preference_values = {}
    for key in SETTING_KEYS:
        if key in data:
            if not isinstance(data[key], bool):
                raise APIError(f"{key.replace('_', ' ').capitalize()} must be true or false.")
            preference_values[key] = data[key]

    try:
        with connection() as conn:
            cursor = conn.cursor()
            try:
                if profile_values:
                    assignments = ", ".join(f"{key} = %s" for key in profile_values)
                    cursor.execute(
                        f"UPDATE admins SET {assignments} WHERE id = %s",
                        tuple(profile_values.values()) + (admin_id,),
                    )
                if timezone is not None or preference_values:
                    cursor.execute(
                        "INSERT IGNORE INTO admin_settings (admin_id) VALUES (%s)",
                        (admin_id,),
                    )
                    setting_values = dict(preference_values)
                    if timezone is not None:
                        setting_values["timezone"] = timezone
                    if setting_values:
                        assignments = ", ".join(f"{key} = %s" for key in setting_values)
                        cursor.execute(
                            f"UPDATE admin_settings SET {assignments} WHERE admin_id = %s",
                            tuple(setting_values.values()) + (admin_id,),
                        )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
            finally:
                cursor.close()
    except IntegrityError:
        return error("An admin with that email address already exists.", 409)
    if "email" in profile_values:
        session["admin_email"] = profile_values["email"]
    return success(_settings(), "Settings saved.")
