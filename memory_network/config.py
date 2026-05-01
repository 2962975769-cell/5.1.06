"""
配置管理模块
Configuration Management Module
"""

import json
import os
from pathlib import Path
from typing import List, Dict, Any

from .constants import (
    DEFAULT_SYNC_DIRS, DEFAULT_AUTO_INDEX, DEFAULT_ALLOW_PREVIEW,
    DEFAULT_REQUIRE_PERMISSION, LOG_LEVEL, LOG_FILE
)


class ConfigManager:
    _instance = None
    _config = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        if self._config is None:
            self._config_file = self._get_config_path()
            self._load_config()

    def _get_config_path(self) -> Path:
        app_dir = Path(__file__).parent.parent
        config_dir = app_dir / "config"
        config_dir.mkdir(exist_ok=True)
        return config_dir / "settings.json"

    def _get_default_config(self) -> Dict[str, Any]:
        return {
            "node": {
                "name": "",
                "description": "记忆网络节点"
            },
            "sync": {
                "directories": DEFAULT_SYNC_DIRS,
                "auto_index": DEFAULT_AUTO_INDEX,
                "scan_interval": 3600
            },
            "network": {
                "discovery_port": 5555,
                "comm_port": 5556,
                "heartbeat_interval": 5
            },
            "permissions": {
                "allow_preview": DEFAULT_ALLOW_PREVIEW,
                "require_permission_for_download": DEFAULT_REQUIRE_PERMISSION,
                "trusted_nodes": []
            },
            "storage": {
                "thumbnail_cache_dir": "cache/thumbnails",
                "synthesis_temp_dir": "cache/synthesis",
                "max_cache_size": 1024
            },
            "logging": {
                "level": LOG_LEVEL,
                "file": LOG_FILE,
                "max_size_mb": 10,
                "backup_count": 5
            },
            "ui": {
                "theme": "light",
                "language": "zh-CN"
            }
        }

    def _load_config(self):
        if self._config_file.exists():
            try:
                with open(self._config_file, 'r', encoding='utf-8') as f:
                    self._config = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._config = self._get_default_config()
                self._save_config()
        else:
            self._config = self._get_default_config()
            self._save_config()

    def _save_config(self):
        try:
            self._config_file.parent.mkdir(exist_ok=True)
            with open(self._config_file, 'w', encoding='utf-8') as f:
                json.dump(self._config, f, ensure_ascii=False, indent=2)
        except IOError as e:
            print(f"保存配置文件失败: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        return value

    def set(self, key: str, value: Any):
        keys = key.split('.')
        config = self._config
        for k in keys[:-1]:
            if k not in config:
                config[k] = {}
            config = config[k]
        config[keys[-1]] = value
        self._save_config()

    def add_sync_directory(self, path: str):
        dirs = self.get("sync.directories", [])
        if path not in dirs:
            dirs.append(path)
            self.set("sync.directories", dirs)

    def remove_sync_directory(self, path: str):
        dirs = self.get("sync.directories", [])
        if path in dirs:
            dirs.remove(path)
            self.set("sync.directories", dirs)

    def get_sync_directories(self) -> List[str]:
        return self.get("sync.directories", [])

    def add_trusted_node(self, node_id: str):
        trusted = self.get("permissions.trusted_nodes", [])
        if node_id not in trusted:
            trusted.append(node_id)
            self.set("permissions.trusted_nodes", trusted)

    def remove_trusted_node(self, node_id: str):
        trusted = self.get("permissions.trusted_nodes", [])
        if node_id in trusted:
            trusted.remove(node_id)
            self.set("permissions.trusted_nodes", trusted)

    def is_trusted_node(self, node_id: str) -> bool:
        return node_id in self.get("permissions.trusted_nodes", [])


config = ConfigManager()
