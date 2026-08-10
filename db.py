"""Database helpers for Turizigame.

The database and all tables are created automatically on first run via init_db().
All SQL uses parameterized queries (%s) to prevent SQL injection.
"""

import re

import mysql.connector

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(150) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    phone VARCHAR(20) NOT NULL,
    momo_provider VARCHAR(30) NOT NULL,
    bank_name VARCHAR(50) NOT NULL,
    bank_card_number VARCHAR(20) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS auth_tokens (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    token CHAR(64) NOT NULL UNIQUE,
    expires_at DATETIME NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS savings_plans (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    frequency ENUM('daily','weekly','monthly') NOT NULL,
    day_of_month TINYINT,
    active TINYINT(1) DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS transactions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    amount DECIMAL(10,2) NOT NULL,
    kind ENUM('savings','withdrawal') DEFAULT 'savings',
    status ENUM('pending','completed','failed') DEFAULT 'completed',
    momo_reference VARCHAR(64),
    bank_reference VARCHAR(64),
    message VARCHAR(255),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS api_keys (
    id INT AUTO_INCREMENT PRIMARY KEY,
    partner_name VARCHAR(150) NOT NULL,
    api_key CHAR(64) NOT NULL UNIQUE,
    last_used_at DATETIME,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""


def sanitize_db_name(name: str) -> str:
    """Restrict database names to safe identifier characters (prevents SQL injection)."""
    if not re.fullmatch(r'[A-Za-z0-9_]+', name):
        raise ValueError(f'Invalid database name: {name!r}')
    return name


def db_connect(database=None):
    """Open a MySQL connection, optionally selecting a database."""
    return mysql.connector.connect(
        host=config.DB_HOST,
        user=config.DB_USER,
        password=config.DB_PASSWORD,
        database=database,
    )


def get_db_connection():
    return db_connect(config.DB_NAME)


def init_db() -> None:
    """Create the database and all tables if they do not exist."""
    conn = None
    cursor = None
    try:
        try:
            conn = mysql.connector.connect(
                host=config.DB_HOST, user=config.DB_USER, password=config.DB_PASSWORD,
            )
        except mysql.connector.Error as err:
            config.logger.error('Could not connect to MySQL: %s', err)
            return

        cursor = conn.cursor()
        db_name = sanitize_db_name(config.DB_NAME)
        cursor.execute(f'CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4')
        conn.database = db_name
        for statement in SCHEMA.split(';'):
            statement = statement.strip()
            if statement:
                cursor.execute(statement)
        conn.commit()
        config.logger.info('Database %s is ready', db_name)
    except (ValueError, mysql.connector.Error) as err:
        config.logger.error('Database setup failed: %s', err)
    finally:
        if cursor is not None:
            cursor.close()
        if conn is not None:
            conn.close()