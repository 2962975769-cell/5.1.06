"""
权限管理模块
Permission Management Module
"""

import threading
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Callable

from .config import config
from .constants import (
    NODE_ID, MSG_TYPE_PERMISSION_REQUEST, MSG_TYPE_PERMISSION_RESPONSE
)
from .utils import logger, ThreadSafeDict


class PermissionLevel(Enum):
    DENY = "deny"
    VIEW_PREVIEW = "view_preview"
    DOWNLOAD = "download"
    FULL = "full"


class PermissionRequest:
    def __init__(self,
                 request_id: str,
                 requester_node_id: str,
                 requester_node_name: str,
                 requester_ip: str,
                 requested_level: PermissionLevel,
                 file_hashes: List[str],
                 message: str = ""):
        self.request_id = request_id
        self.requester_node_id = requester_node_id
        self.requester_node_name = requester_node_name
        self.requester_ip = requester_ip
        self.requested_level = requested_level
        self.file_hashes = file_hashes
        self.message = message
        self.status = "pending"
        self.created_time = datetime.now()
        self.responded_time: Optional[datetime] = None
        self.granted_level: Optional[PermissionLevel] = None


class PermissionManager:
    def __init__(self, communication_service, discovery_service):
        self.comm = communication_service
        self.discovery = discovery_service

        self._permissions = ThreadSafeDict()
        self._pending_requests = ThreadSafeDict()
        self._request_handlers: List[Callable] = []

        self._lock = threading.Lock()

        self._register_message_handlers()

        self._load_trusted_nodes()

        logger.info("权限管理模块初始化完成")

    def _load_trusted_nodes(self):
        trusted_nodes = config.get("permissions.trusted_nodes", [])
        for node_id in trusted_nodes:
            self._permissions.set(node_id, {
                "level": PermissionLevel.FULL,
                "is_trusted": True,
                "granted_time": datetime.now().isoformat()
            })

    def _register_message_handlers(self):
        self.comm.register_message_handler(MSG_TYPE_PERMISSION_REQUEST, self._handle_permission_request)
        self.comm.register_message_handler(MSG_TYPE_PERMISSION_RESPONSE, self._handle_permission_response)

    def _handle_permission_request(self, msg: Dict, connection) -> Dict:
        requester_node_id = msg.get("requester_node_id")
        requester_node_name = msg.get("requester_node_name", "Unknown")
        requester_ip = msg.get("requester_ip", connection.addr[0])
        requested_level_str = msg.get("requested_level", "view_preview")
        file_hashes = msg.get("file_hashes", [])
        message = msg.get("message", "")

        try:
            requested_level = PermissionLevel(requested_level_str)
        except ValueError:
            requested_level = PermissionLevel.VIEW_PREVIEW

        request_id = msg.get("request_id")
        if not request_id:
            import uuid
            request_id = str(uuid.uuid4())

        logger.info(f"收到权限请求: {requester_node_name} 请求 {requested_level.value} 权限")

        if self.is_trusted(requester_node_id):
            return {
                "type": MSG_TYPE_PERMISSION_RESPONSE,
                "request_id": request_id,
                "granted": True,
                "granted_level": requested_level.value,
                "message": "Trusted node - auto granted"
            }

        if not config.get("permissions.require_permission_for_download", True):
            if requested_level in [PermissionLevel.VIEW_PREVIEW, PermissionLevel.DOWNLOAD]:
                return {
                    "type": MSG_TYPE_PERMISSION_RESPONSE,
                    "request_id": request_id,
                    "granted": True,
                    "granted_level": requested_level.value,
                    "message": "Auto granted by policy"
                }

        request = PermissionRequest(
            request_id=request_id,
            requester_node_id=requester_node_id,
            requester_node_name=requester_node_name,
            requester_ip=requester_ip,
            requested_level=requested_level,
            file_hashes=file_hashes,
            message=message
        )
        self._pending_requests.set(request_id, request)

        for handler in self._request_handlers:
            try:
                handler(request)
            except Exception as e:
                logger.error(f"权限请求处理程序出错: {e}")

        return {
            "type": MSG_TYPE_PERMISSION_RESPONSE,
            "request_id": request_id,
            "granted": False,
            "pending": True,
            "message": "Request pending user approval"
        }

    def _handle_permission_response(self, msg: Dict, connection) -> Optional[Dict]:
        request_id = msg.get("request_id")
        granted = msg.get("granted", False)
        granted_level_str = msg.get("granted_level")
        pending = msg.get("pending", False)
        message = msg.get("message", "")

        logger.info(f"收到权限响应: request_id={request_id}, granted={granted}, pending={pending}")

        return None

    def register_request_handler(self, handler: Callable):
        self._request_handlers.append(handler)

    def unregister_request_handler(self, handler: Callable):
        if handler in self._request_handlers:
            self._request_handlers.remove(handler)

    def request_permission(self,
                           target_node_id: str,
                           requested_level: PermissionLevel,
                           file_hashes: List[str],
                           message: str = "") -> Dict:
        import uuid
        request_id = str(uuid.uuid4())

        node = self.discovery.get_node_info(target_node_id)
        if not node:
            return {
                "success": False,
                "error": "Target node not found or offline"
            }

        request_msg = {
            "type": MSG_TYPE_PERMISSION_REQUEST,
            "request_id": request_id,
            "requester_node_id": NODE_ID,
            "requester_node_name": self.discovery.node_name,
            "requester_ip": self.discovery.local_ip,
            "requested_level": requested_level.value,
            "file_hashes": file_hashes,
            "message": message,
            "timestamp": datetime.now().isoformat()
        }

        try:
            response = self.comm.send_to_node(node.ip, request_msg, node.port)
            if response:
                return {
                    "success": True,
                    "request_id": request_id,
                    "granted": response.get("granted", False),
                    "pending": response.get("pending", False),
                    "granted_level": response.get("granted_level"),
                    "message": response.get("message", "")
                }
        except Exception as e:
            logger.error(f"发送权限请求失败: {e}")

        return {
            "success": False,
            "error": "Failed to send permission request"
        }

    def respond_to_request(self,
                           request_id: str,
                           granted: bool,
                           granted_level: Optional[PermissionLevel] = None,
                           message: str = "") -> bool:
        request = self._pending_requests.get(request_id)
        if not request:
            logger.error(f"请求不存在: {request_id}")
            return False

        request.status = "granted" if granted else "denied"
        request.responded_time = datetime.now()
        request.granted_level = granted_level if granted else None

        if granted and granted_level:
            current_perm = self._permissions.get(request.requester_node_id, {})
            current_level = current_perm.get("level")

            if not current_level or self._is_higher_level(granted_level, current_level):
                self._permissions.set(request.requester_node_id, {
                    "level": granted_level,
                    "is_trusted": False,
                    "granted_time": datetime.now().isoformat()
                })

        self._pending_requests.remove(request_id)

        logger.info(f"已响应权限请求: {request_id}, granted={granted}")
        return True

    def _is_higher_level(self, level1: PermissionLevel, level2: PermissionLevel) -> bool:
        order = [
            PermissionLevel.DENY,
            PermissionLevel.VIEW_PREVIEW,
            PermissionLevel.DOWNLOAD,
            PermissionLevel.FULL
        ]
        return order.index(level1) > order.index(level2)

    def get_permission_level(self, node_id: str) -> PermissionLevel:
        if node_id == NODE_ID:
            return PermissionLevel.FULL

        perm = self._permissions.get(node_id)
        if perm:
            return perm.get("level", PermissionLevel.DENY)

        return PermissionLevel.DENY

    def can_view_preview(self, node_id: str) -> bool:
        if not config.get("permissions.allow_preview", True):
            return False

        level = self.get_permission_level(node_id)
        return level in [PermissionLevel.VIEW_PREVIEW, PermissionLevel.DOWNLOAD, PermissionLevel.FULL]

    def can_download(self, node_id: str) -> bool:
        level = self.get_permission_level(node_id)
        return level in [PermissionLevel.DOWNLOAD, PermissionLevel.FULL]

    def is_trusted(self, node_id: str) -> bool:
        perm = self._permissions.get(node_id)
        return perm and perm.get("is_trusted", False)

    def add_trusted_node(self, node_id: str):
        self._permissions.set(node_id, {
            "level": PermissionLevel.FULL,
            "is_trusted": True,
            "granted_time": datetime.now().isoformat()
        })
        config.add_trusted_node(node_id)
        logger.info(f"添加信任节点: {node_id}")

    def remove_trusted_node(self, node_id: str):
        self._permissions.remove(node_id)
        config.remove_trusted_node(node_id)
        logger.info(f"移除信任节点: {node_id}")

    def get_pending_requests(self) -> List[Dict]:
        requests = []
        for request_id, request in self._pending_requests.items():
            requests.append({
                "request_id": request.request_id,
                "requester_node_id": request.requester_node_id,
                "requester_node_name": request.requester_node_name,
                "requester_ip": request.requester_ip,
                "requested_level": request.requested_level.value,
                "file_hashes": request.file_hashes,
                "message": request.message,
                "status": request.status,
                "created_time": request.created_time.isoformat()
            })
        return requests

    def get_trusted_nodes(self) -> List[str]:
        trusted = []
        for node_id, perm in self._permissions.items():
            if perm.get("is_trusted", False):
                trusted.append(node_id)
        return trusted
