"""
工具函数模块
Utility Functions Module
"""

import hashlib
import json
import logging
import os
import socket
import struct
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from .config import config
from .constants import (
    SUPPORTED_IMAGE_TYPES, SUPPORTED_DOC_TYPES, THUMBNAIL_SIZE
)


def setup_logging():
    log_config = config.get("logging", {})
    log_level = getattr(logging, log_config.get("level", "INFO").upper(), logging.INFO)
    log_file = log_config.get("file", "memory_network.log")

    logging.basicConfig(
        level=log_level,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, encoding='utf-8'),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger("MemoryNetwork")


logger = setup_logging()


def calculate_file_hash(file_path: str, algorithm: str = 'sha256') -> str:
    hash_func = hashlib.new(algorithm)
    with open(file_path, 'rb') as f:
        while chunk := f.read(8192):
            hash_func.update(chunk)
    return hash_func.hexdigest()


def get_file_metadata(file_path: str) -> Dict[str, Any]:
    path = Path(file_path)
    if not path.exists():
        return {}

    stat = path.stat()
    file_ext = path.suffix.lower()

    is_image = file_ext in SUPPORTED_IMAGE_TYPES
    is_document = file_ext in SUPPORTED_DOC_TYPES

    metadata = {
        "file_path": str(path.absolute()),
        "file_name": path.name,
        "file_ext": file_ext,
        "file_size": stat.st_size,
        "created_time": datetime.fromtimestamp(stat.st_ctime).isoformat(),
        "modified_time": datetime.fromtimestamp(stat.st_mtime).isoformat(),
        "is_image": is_image,
        "is_document": is_document,
        "file_hash": calculate_file_hash(file_path)
    }

    if is_image:
        try:
            from PIL import Image, ExifTags
            with Image.open(file_path) as img:
                metadata["image_width"] = img.width
                metadata["image_height"] = img.height
                metadata["image_format"] = img.format

                if hasattr(img, '_getexif') and img._getexif():
                    exif = {
                        ExifTags.TAGS[k]: v
                        for k, v in img._getexif().items()
                        if k in ExifTags.TAGS
                    }
                    if "DateTimeOriginal" in exif:
                        metadata["date_taken"] = exif["DateTimeOriginal"]
                    if "GPSInfo" in exif:
                        metadata["has_gps"] = True
        except Exception as e:
            logger.debug(f"无法读取图片EXIF信息 {file_path}: {e}")

    return metadata


def generate_thumbnail(file_path: str, output_dir: str) -> Optional[str]:
    try:
        from PIL import Image

        path = Path(file_path)
        if path.suffix.lower() not in SUPPORTED_IMAGE_TYPES:
            return None

        output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)

        thumbnail_name = f"{calculate_file_hash(file_path)}_{THUMBNAIL_SIZE[0]}x{THUMBNAIL_SIZE[1]}{path.suffix}"
        thumbnail_path = output_path / thumbnail_name

        if thumbnail_path.exists():
            return str(thumbnail_path)

        with Image.open(file_path) as img:
            img.thumbnail(THUMBNAIL_SIZE)
            if img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')
            img.save(thumbnail_path, quality=THUMBNAIL_SIZE[1] if THUMBNAIL_SIZE[1] <= 100 else 85)

        return str(thumbnail_path)
    except Exception as e:
        logger.error(f"生成缩略图失败 {file_path}: {e}")
        return None


def serialize_message(msg: Dict[str, Any]) -> bytes:
    return json.dumps(msg, ensure_ascii=False).encode('utf-8')


def deserialize_message(data: bytes) -> Dict[str, Any]:
    try:
        return json.loads(data.decode('utf-8'))
    except json.JSONDecodeError:
        return {}


def send_message(sock: socket.socket, msg: Dict[str, Any]) -> bool:
    try:
        data = serialize_message(msg)
        length = len(data)
        sock.sendall(struct.pack('!I', length))
        sock.sendall(data)
        return True
    except Exception as e:
        logger.error(f"发送消息失败: {e}")
        return False


def receive_message(sock: socket.socket, timeout: Optional[float] = None) -> Optional[Dict[str, Any]]:
    try:
        if timeout is not None:
            sock.settimeout(timeout)

        length_data = sock.recv(4)
        if not length_data:
            return None

        length = struct.unpack('!I', length_data)[0]

        data = b''
        while len(data) < length:
            chunk = sock.recv(min(length - len(data), 4096))
            if not chunk:
                break
            data += chunk

        if len(data) == length:
            return deserialize_message(data)
        return None
    except socket.timeout:
        return None
    except Exception as e:
        logger.error(f"接收消息失败: {e}")
        return None
    finally:
        if timeout is not None:
            sock.settimeout(None)


def get_broadcast_address() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        local_ip = s.getsockname()[0]
        s.close()

        ip_parts = local_ip.split('.')
        ip_parts[-1] = '255'
        return '.'.join(ip_parts)
    except Exception:
        return "255.255.255.255"


class ThreadSafeDict:
    def __init__(self):
        self._data: Dict[Any, Any] = {}
        self._lock = threading.Lock()

    def get(self, key: Any, default: Any = None) -> Any:
        with self._lock:
            return self._data.get(key, default)

    def set(self, key: Any, value: Any):
        with self._lock:
            self._data[key] = value

    def remove(self, key: Any) -> bool:
        with self._lock:
            if key in self._data:
                del self._data[key]
                return True
            return False

    def keys(self):
        with self._lock:
            return list(self._data.keys())

    def values(self):
        with self._lock:
            return list(self._data.values())

    def items(self):
        with self._lock:
            return list(self._data.items())

    def __len__(self):
        with self._lock:
            return len(self._data)

    def __contains__(self, key: Any):
        with self._lock:
            return key in self._data
