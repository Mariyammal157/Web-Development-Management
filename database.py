from contextlib import contextmanager
from threading import Lock

import mysql.connector
from mysql.connector import pooling


_pool_lock = Lock()


def _get_pool():
    from flask import current_app

    pool = current_app.extensions.get("mysql_connection_pool")
    if pool is None:
        with _pool_lock:
            pool = current_app.extensions.get("mysql_connection_pool")
            if pool is None:
                pool = pooling.MySQLConnectionPool(
                    pool_name=current_app.config["MYSQL_POOL_NAME"],
                    pool_size=current_app.config["MYSQL_POOL_SIZE"],
                    pool_reset_session=True,
                    host=current_app.config["MYSQL_HOST"],
                    port=current_app.config["MYSQL_PORT"],
                    user=current_app.config["MYSQL_USER"],
                    password=current_app.config["MYSQL_PASSWORD"],
                    database=current_app.config["MYSQL_DATABASE"],
                    charset="utf8mb4",
                    collation="utf8mb4_unicode_ci",
                    autocommit=False,
                )
                current_app.extensions["mysql_connection_pool"] = pool
    return pool


@contextmanager
def connection():
    conn = _get_pool().get_connection()
    try:
        yield conn
    finally:
        conn.close()


def fetch_one(sql, params=()):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            return cursor.fetchone()
        finally:
            cursor.close()


def fetch_all(sql, params=()):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            return cursor.fetchall()
        finally:
            cursor.close()


def execute(sql, params=()):
    with connection() as conn:
        cursor = conn.cursor()
        try:
            cursor.execute(sql, params)
            conn.commit()
            return {"lastrowid": cursor.lastrowid, "rowcount": cursor.rowcount}
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()


def execute_returning(sql, params=()):
    with connection() as conn:
        cursor = conn.cursor(dictionary=True)
        try:
            cursor.execute(sql, params)
            conn.commit()
            return cursor.lastrowid, cursor.rowcount
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()
