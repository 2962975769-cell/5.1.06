"""
数据模型定义
Data Models Definition

使用dataclass和TypedDict增强类型安全性
Using dataclass and TypedDict for type safety
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, TypedDict


class PermissionLevel(Enum):
    """权限级别枚举"""
    DENY = "deny"
    VIEW_PREVIEW = "view_preview"
    DOWNLOAD = "download"
    FULL = "full"

    @classmethod
    def from_string(cls, value: str) -> 'PermissionLevel':
        try:
            return cls(value)
        except ValueError:
            return cls.DENY


class SynthesisTaskStatus(Enum):
    """合成任务状态枚举"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"


@dataclass
class NodeInfoModel:
    """
    节点信息数据模型
    Node Info Data Model
    """
    node_id: str
    node_name: str
    ip: str
    port: int = 5555
    is_online: bool = True
    last_seen: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_name": self.node_name,
            "ip": self.ip,
            "port": self.port,
            "is_online": self.is_online,
            "last_seen": self.last_seen.isoformat() if self.last_seen else None
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'NodeInfoModel':
        last_seen = data.get("last_seen")
        if isinstance(last_seen, str):
            try:
                last_seen = datetime.fromisoformat(last_seen)
            except ValueError:
                last_seen = datetime.now()
        elif last_seen is None:
            last_seen = datetime.now()

        return cls(
            node_id=data.get("node_id", ""),
            node_name=data.get("node_name", "Unknown"),
            ip=data.get("ip", ""),
            port=data.get("port", 5555),
            is_online=data.get("is_online", True),
            last_seen=last_seen
        )


@dataclass
class FileMetadataModel:
    """
    文件元数据模型
    File Metadata Model
    """
    id: int
    file_path: str
    file_name: str
    file_ext: str
    file_size: int
    file_hash: str
    created_time: str
    modified_time: str
    is_image: bool = False
    is_document: bool = False
    image_width: Optional[int] = None
    image_height: Optional[int] = None
    image_format: Optional[str] = None
    date_taken: Optional[str] = None
    has_gps: bool = False
    indexed_time: Optional[str] = None
    thumbnail_path: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "file_path": self.file_path,
            "file_name": self.file_name,
            "file_ext": self.file_ext,
            "file_size": self.file_size,
            "file_hash": self.file_hash,
            "created_time": self.created_time,
            "modified_time": self.modified_time,
            "is_image": self.is_image,
            "is_document": self.is_document,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "image_format": self.image_format,
            "date_taken": self.date_taken,
            "has_gps": self.has_gps,
            "indexed_time": self.indexed_time,
            "thumbnail_path": self.thumbnail_path
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'FileMetadataModel':
        return cls(
            id=data.get("id", 0),
            file_path=data.get("file_path", ""),
            file_name=data.get("file_name", ""),
            file_ext=data.get("file_ext", ""),
            file_size=data.get("file_size", 0),
            file_hash=data.get("file_hash", ""),
            created_time=data.get("created_time", ""),
            modified_time=data.get("modified_time", ""),
            is_image=bool(data.get("is_image", False)),
            is_document=bool(data.get("is_document", False)),
            image_width=data.get("image_width"),
            image_height=data.get("image_height"),
            image_format=data.get("image_format"),
            date_taken=data.get("date_taken"),
            has_gps=bool(data.get("has_gps", False)),
            indexed_time=data.get("indexed_time"),
            thumbnail_path=data.get("thumbnail_path")
        )


@dataclass
class SearchResultModel:
    """
    搜索结果模型
    Search Result Model
    """
    file_id: str
    file_name: str
    file_path: str
    file_size: int
    file_hash: str
    is_image: bool
    is_document: bool
    node_id: str
    node_name: str
    node_ip: str
    thumbnail_data: Optional[bytes] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    has_preview: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "file_id": self.file_id,
            "file_name": self.file_name,
            "file_path": self.file_path,
            "file_size": self.file_size,
            "file_hash": self.file_hash,
            "is_image": self.is_image,
            "is_document": self.is_document,
            "node_id": self.node_id,
            "node_name": self.node_name,
            "node_ip": self.node_ip,
            "has_preview": self.has_preview,
            "metadata": self.metadata
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SearchResultModel':
        return cls(
            file_id=data.get("file_id", ""),
            file_name=data.get("file_name", ""),
            file_path=data.get("file_path", ""),
            file_size=data.get("file_size", 0),
            file_hash=data.get("file_hash", ""),
            is_image=bool(data.get("is_image", False)),
            is_document=bool(data.get("is_document", False)),
            node_id=data.get("node_id", ""),
            node_name=data.get("node_name", "Unknown"),
            node_ip=data.get("node_ip", ""),
            thumbnail_data=data.get("thumbnail_data"),
            metadata=data.get("metadata", {}),
            has_preview=bool(data.get("has_preview", False))
        )


@dataclass
class SynthesisTaskModel:
    """
    合成任务模型
    Synthesis Task Model
    """
    task_id: str
    query: str
    total_files: int
    target_dir: str
    status: SynthesisTaskStatus = SynthesisTaskStatus.PENDING
    progress: float = 0.0
    downloaded_files: int = 0
    error_files: List[Dict[str, Any]] = field(default_factory=list)
    results: List[SearchResultModel] = field(default_factory=list)
    created_time: datetime = field(default_factory=datetime.now)
    completed_time: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "query": self.query,
            "status": self.status.value,
            "progress": self.progress,
            "total_files": self.total_files,
            "downloaded_files": self.downloaded_files,
            "error_files": self.error_files,
            "target_dir": self.target_dir,
            "created_time": self.created_time.isoformat() if self.created_time else None,
            "completed_time": self.completed_time.isoformat() if self.completed_time else None
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'SynthesisTaskModel':
        status = SynthesisTaskStatus.PENDING
        if "status" in data:
            try:
                status = SynthesisTaskStatus(data["status"])
            except ValueError:
                pass

        created_time = data.get("created_time")
        if isinstance(created_time, str):
            try:
                created_time = datetime.fromisoformat(created_time)
            except ValueError:
                created_time = datetime.now()

        completed_time = data.get("completed_time")
        if isinstance(completed_time, str):
            try:
                completed_time = datetime.fromisoformat(completed_time)
            except ValueError:
                completed_time = None

        return cls(
            task_id=data.get("task_id", ""),
            query=data.get("query", ""),
            total_files=data.get("total_files", 0),
            target_dir=data.get("target_dir", ""),
            status=status,
            progress=data.get("progress", 0.0),
            downloaded_files=data.get("downloaded_files", 0),
            error_files=data.get("error_files", []),
            results=[SearchResultModel.from_dict(r) for r in data.get("results", [])],
            created_time=created_time or datetime.now(),
            completed_time=completed_time
        )


@dataclass
class PermissionRequestModel:
    """
    权限请求模型
    Permission Request Model
    """
    request_id: str
    requester_node_id: str
    requester_node_name: str
    requester_ip: str
    requested_level: PermissionLevel
    file_hashes: List[str]
    message: str = ""
    status: str = "pending"
    created_time: datetime = field(default_factory=datetime.now)
    responded_time: Optional[datetime] = None
    granted_level: Optional[PermissionLevel] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "request_id": self.request_id,
            "requester_node_id": self.requester_node_id,
            "requester_node_name": self.requester_node_name,
            "requester_ip": self.requester_ip,
            "requested_level": self.requested_level.value,
            "file_hashes": self.file_hashes,
            "message": self.message,
            "status": self.status,
            "created_time": self.created_time.isoformat() if self.created_time else None,
            "responded_time": self.responded_time.isoformat() if self.responded_time else None,
            "granted_level": self.granted_level.value if self.granted_level else None
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PermissionRequestModel':
        requested_level = PermissionLevel.from_string(data.get("requested_level", "deny"))
        granted_level = data.get("granted_level")
        if granted_level:
            granted_level = PermissionLevel.from_string(granted_level)

        created_time = data.get("created_time")
        if isinstance(created_time, str):
            try:
                created_time = datetime.fromisoformat(created_time)
            except ValueError:
                created_time = datetime.now()

        responded_time = data.get("responded_time")
        if isinstance(responded_time, str):
            try:
                responded_time = datetime.fromisoformat(responded_time)
            except ValueError:
                responded_time = None

        return cls(
            request_id=data.get("request_id", ""),
            requester_node_id=data.get("requester_node_id", ""),
            requester_node_name=data.get("requester_node_name", "Unknown"),
            requester_ip=data.get("requester_ip", ""),
            requested_level=requested_level,
            file_hashes=data.get("file_hashes", []),
            message=data.get("message", ""),
            status=data.get("status", "pending"),
            created_time=created_time or datetime.now(),
            responded_time=responded_time,
            granted_level=granted_level
        )


class StatisticsDict(TypedDict):
    """统计信息TypedDict"""
    total_files: int
    total_images: int
    total_documents: int
    total_size_bytes: int
    total_size_mb: float


class SearchResultDict(TypedDict):
    """搜索结果TypedDict（用于UI显示）"""
    file_name: str
    file_type: str
    file_size: str
    node_name: str
    node_ip: str


class NodeInfoDict(TypedDict):
    """节点信息TypedDict"""
    node_name: str
    ip: str
    status: str
