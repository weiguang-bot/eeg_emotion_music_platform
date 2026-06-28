CREATE DATABASE IF NOT EXISTS eeg_emotion_music CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE eeg_emotion_music;

-- 运行方式一：使用 Flask-SQLAlchemy 自动建表：python reset_db.py
-- 运行方式二：根据 database/models.py 自行迁移。此文件用于说明表结构和数据库名称。
