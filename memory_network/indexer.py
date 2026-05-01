"""
元数据索引模块 - SQLite数据库管理
Metadata Index Module - SQLite Database Management
"""

import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any

from .config import config
from .constants import (
    DATABASE_NAME, DATABASE_DIR,
    SUPPORTED_IMAGE_TYPES, SUPPORTED_DOC_TYPES
)
from .utils import logger, get_file_metadata, generate_thumbnail


class DatabaseManager:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if not hasattr(self, '_conn'):
            self._db_path = self._get_db_path()
            self._conn = None
            self._thread_local = threading.local()

    def _get_db_path(self) -> Path:
        app_dir = Path(__file__).parent.parent
        data_dir = app_dir / DATABASE_DIR
        data_dir.mkdir(exist_ok=True)
        return data_dir / DATABASE_NAME

    def _get_connection(self) -> sqlite3.Connection:
        if not hasattr(self._thread_local, 'conn') or self._thread_local.conn is None:
            self._thread_local.conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
            self._thread_local.conn.row_factory = sqlite3.Row
        return self._thread_local.conn

    def close(self):
        if hasattr(self._thread_local, 'conn') and self._thread_local.conn:
            self._thread_local.conn.close()
            self._thread_local.conn = None

    def execute(self, query: str, params: tuple = ()) -> sqlite3.Cursor:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        conn.commit()
        return cursor

    def executemany(self, query: str, params_list: list) -> sqlite3.Cursor:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.executemany(query, params_list)
        conn.commit()
        return cursor

    def fetchone(self, query: str, params: tuple = ()) -> Optional[sqlite3.Row]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchone()

    def fetchall(self, query: str, params: tuple = ()) -> List[sqlite3.Row]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(query, params)
        return cursor.fetchall()


db = DatabaseManager()


class Indexer:
    def __init__(self):
        self._init_database()
        self._indexing = False
        self._index_lock = threading.Lock()

        thumbnail_config = config.get("storage.thumbnail_cache_dir", "cache/thumbnails")
        app_dir = Path(__file__).parent.parent
        self._thumbnail_dir = app_dir / thumbnail_config

        logger.info("索引器初始化完成")

    def _init_database(self):
        db.execute("""
            CREATE TABLE IF NOT EXISTS files (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_path TEXT UNIQUE NOT NULL,
                file_name TEXT NOT NULL,
                file_ext TEXT,
                file_size INTEGER,
                file_hash TEXT,
                created_time TEXT,
                modified_time TEXT,
                is_image INTEGER DEFAULT 0,
                is_document INTEGER DEFAULT 0,
                image_width INTEGER,
                image_height INTEGER,
                image_format TEXT,
                date_taken TEXT,
                has_gps INTEGER DEFAULT 0,
                indexed_time TEXT,
                thumbnail_path TEXT
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_file_hash ON files(file_hash)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_file_name ON files(file_name)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_is_image ON files(is_image)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_is_document ON files(is_document)
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_modified_time ON files(modified_time)
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS tags (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                file_id INTEGER NOT NULL,
                tag TEXT NOT NULL,
                FOREIGN KEY (file_id) REFERENCES files(id),
                UNIQUE(file_id, tag)
            )
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS idx_tags_tag ON tags(tag)
        """)

        logger.info("数据库表初始化完成")

    def _should_index_file(self, file_path: str) -> bool:
        path = Path(file_path)
        ext = path.suffix.lower()

        if ext in SUPPORTED_IMAGE_TYPES:
            return True
        if ext in SUPPORTED_DOC_TYPES:
            return True

        return False

    def index_file(self, file_path: str) -> bool:
        if not self._should_index_file(file_path):
            return False

        try:
            metadata = get_file_metadata(file_path)
            if not metadata:
                return False

            thumbnail_path = None
            if metadata.get("is_image"):
                thumbnail_path = generate_thumbnail(file_path, str(self._thumbnail_dir))

            existing = db.fetchone(
                "SELECT id, file_hash FROM files WHERE file_path = ?",
                (file_path,)
            )

            indexed_time = datetime.now().isoformat()

            if existing:
                if existing["file_hash"] == metadata["file_hash"]:
                    return True

                db.execute("""
                    UPDATE files SET
                        file_name = ?, file_ext = ?, file_size = ?, file_hash = ?,
                        created_time = ?, modified_time = ?, is_image = ?, is_document = ?,
                        image_width = ?, image_height = ?, image_format = ?,
                        date_taken = ?, has_gps = ?, indexed_time = ?, thumbnail_path = ?
                    WHERE file_path = ?
                """, (
                    metadata["file_name"], metadata["file_ext"], metadata["file_size"],
                    metadata["file_hash"], metadata["created_time"], metadata["modified_time"],
                    int(metadata["is_image"]), int(metadata["is_document"]),
                    metadata.get("image_width"), metadata.get("image_height"),
                    metadata.get("image_format"), metadata.get("date_taken"),
                    int(metadata.get("has_gps", 0)), indexed_time, thumbnail_path,
                    file_path
                ))
                logger.debug(f"更新文件索引: {file_path}")
            else:
                db.execute("""
                    INSERT INTO files (
                        file_path, file_name, file_ext, file_size, file_hash,
                        created_time, modified_time, is_image, is_document,
                        image_width, image_height, image_format,
                        date_taken, has_gps, indexed_time, thumbnail_path
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    file_path, metadata["file_name"], metadata["file_ext"],
                    metadata["file_size"], metadata["file_hash"],
                    metadata["created_time"], metadata["modified_time"],
                    int(metadata["is_image"]), int(metadata["is_document"]),
                    metadata.get("image_width"), metadata.get("image_height"),
                    metadata.get("image_format"), metadata.get("date_taken"),
                    int(metadata.get("has_gps", 0)), indexed_time, thumbnail_path
                ))
                logger.debug(f"添加文件索引: {file_path}")

            return True

        except Exception as e:
            logger.error(f"索引文件失败 {file_path}: {e}")
            return False

    def index_directory(self, dir_path: str, recursive: bool = True) -> int:
        with self._index_lock:
            if self._indexing:
                logger.warning("索引任务已在运行中")
                return 0

            self._indexing = True
            indexed_count = 0

            try:
                path = Path(dir_path)
                if not path.exists() or not path.is_dir():
                    logger.error(f"目录不存在: {dir_path}")
                    return 0

                logger.info(f"开始索引目录: {dir_path}")

                if recursive:
                    files = path.rglob("*")
                else:
                    files = path.glob("*")

                for file_path in files:
                    if file_path.is_file():
                        if self.index_file(str(file_path)):
                            indexed_count += 1

                logger.info(f"目录索引完成: {dir_path}, 索引了 {indexed_count} 个文件")
                return indexed_count

            except Exception as e:
                logger.error(f"索引目录失败 {dir_path}: {e}")
                return 0
            finally:
                self._indexing = False

    def search_files(self,
                     query: Optional[str] = None,
                     file_type: Optional[str] = None,
                     start_date: Optional[str] = None,
                     end_date: Optional[str] = None,
                     limit: int = 100,
                     offset: int = 0) -> List[Dict[str, Any]]:
        conditions = []
        params = []

        if query:
            conditions.append("(file_name LIKE ? OR file_path LIKE ?)")
            params.extend([f"%{query}%", f"%{query}%"])

        if file_type == "image":
            conditions.append("is_image = 1")
        elif file_type == "document":
            conditions.append("is_document = 1")

        if start_date:
            conditions.append("date_taken >= ? OR modified_time >= ?")
            params.extend([start_date, start_date])

        if end_date:
            conditions.append("date_taken <= ? OR modified_time <= ?")
            params.extend([end_date, end_date])

        where_clause = " AND ".join(conditions) if conditions else "1=1"

        sql = f"""
            SELECT * FROM files
            WHERE {where_clause}
            ORDER BY modified_time DESC
            LIMIT ? OFFSET ?
        """
        params.extend([limit, offset])

        rows = db.fetchall(sql, tuple(params))

        results = []
        for row in rows:
            results.append({
                "id": row["id"],
                "file_path": row["file_path"],
                "file_name": row["file_name"],
                "file_ext": row["file_ext"],
                "file_size": row["file_size"],
                "file_hash": row["file_hash"],
                "created_time": row["created_time"],
                "modified_time": row["modified_time"],
                "is_image": bool(row["is_image"]),
                "is_document": bool(row["is_document"]),
                "image_width": row["image_width"],
                "image_height": row["image_height"],
                "image_format": row["image_format"],
                "date_taken": row["date_taken"],
                "has_gps": bool(row["has_gps"]),
                "indexed_time": row["indexed_time"],
                "thumbnail_path": row["thumbnail_path"]
            })

        return results

    def get_file_by_path(self, file_path: str) -> Optional[Dict[str, Any]]:
        row = db.fetchone("SELECT * FROM files WHERE file_path = ?", (file_path,))
        if row:
            return {
                "id": row["id"],
                "file_path": row["file_path"],
                "file_name": row["file_name"],
                "file_ext": row["file_ext"],
                "file_size": row["file_size"],
                "file_hash": row["file_hash"],
                "created_time": row["created_time"],
                "modified_time": row["modified_time"],
                "is_image": bool(row["is_image"]),
                "is_document": bool(row["is_document"]),
                "image_width": row["image_width"],
                "image_height": row["image_height"],
                "image_format": row["image_format"],
                "date_taken": row["date_taken"],
                "has_gps": bool(row["has_gps"]),
                "indexed_time": row["indexed_time"],
                "thumbnail_path": row["thumbnail_path"]
            }
        return None

    def get_file_by_hash(self, file_hash: str) -> Optional[Dict[str, Any]]:
        row = db.fetchone("SELECT * FROM files WHERE file_hash = ?", (file_hash,))
        if row:
            return {
                "id": row["id"],
                "file_path": row["file_path"],
                "file_name": row["file_name"],
                "file_ext": row["file_ext"],
                "file_size": row["file_size"],
                "file_hash": row["file_hash"],
                "created_time": row["created_time"],
                "modified_time": row["modified_time"],
                "is_image": bool(row["is_image"]),
                "is_document": bool(row["is_document"]),
                "image_width": row["image_width"],
                "image_height": row["image_height"],
                "image_format": row["image_format"],
                "date_taken": row["date_taken"],
                "has_gps": bool(row["has_gps"]),
                "indexed_time": row["indexed_time"],
                "thumbnail_path": row["thumbnail_path"]
            }
        return None

    def remove_file(self, file_path: str) -> bool:
        try:
            db.execute("DELETE FROM tags WHERE file_id IN (SELECT id FROM files WHERE file_path = ?)", (file_path,))
            db.execute("DELETE FROM files WHERE file_path = ?", (file_path,))
            logger.debug(f"移除文件索引: {file_path}")
            return True
        except Exception as e:
            logger.error(f"移除文件索引失败 {file_path}: {e}")
            return False

    def get_statistics(self) -> Dict[str, Any]:
        total_files = db.fetchone("SELECT COUNT(*) as count FROM files")["count"]
        total_images = db.fetchone("SELECT COUNT(*) as count FROM files WHERE is_image = 1")["count"]
        total_docs = db.fetchone("SELECT COUNT(*) as count FROM files WHERE is_document = 1")["count"]
        total_size = db.fetchone("SELECT SUM(file_size) as size FROM files")["size"] or 0

        return {
            "total_files": total_files,
            "total_images": total_images,
            "total_documents": total_docs,
            "total_size_bytes": total_size,
            "total_size_mb": round(total_size / (1024 * 1024), 2)
        }

    def is_indexing(self) -> bool:
        return self._indexing


indexer = Indexer()
