"""
设备发现模块 - P2P自动发现
Device Discovery Module - P2P Auto Discovery

重构版本：实现IDiscoveryService接口，使用NodeInfoModel
Refactored version: Implements IDiscoveryService interface, uses NodeInfoModel
"""

import socket
import threading
import time
from datetime import datetime
from typing import Dict, List, Optional, Callable

from .constants import (
    NODE_ID, NODE_NAME, LOCAL_IP,
    DISCOVERY_PORT, DISCOVERY_INTERVAL, NODE_TIMEOUT,
    MSG_TYPE_DISCOVERY, MSG_TYPE_RESPONSE, MSG_TYPE_HEARTBEAT
)
from .core import IDiscoveryService, NodeInfoModel
from .utils import logger, ThreadSafeDict, serialize_message, deserialize_message, get_broadcast_address


class _InternalNodeInfo:
    """
    内部节点信息类（用于兼容现有实现）
    Internal Node Info class (for backward compatibility)
    """

    def __init__(self, node_id: str, node_name: str, ip: str, port: int = None):
        self.node_id = node_id
        self.node_name = node_name
        self.ip = ip
        self.port = port or DISCOVERY_PORT
        self.last_seen = datetime.now()
        self.is_online = True

    def update_last_seen(self):
        self.last_seen = datetime.now()
        self.is_online = True

    def is_timeout(self) -> bool:
        return (datetime.now() - self.last_seen).total_seconds() > NODE_TIMEOUT

    def to_model(self) -> NodeInfoModel:
        """转换为NodeInfoModel"""
        return NodeInfoModel(
            node_id=self.node_id,
            node_name=self.node_name,
            ip=self.ip,
            port=self.port,
            is_online=self.is_online,
            last_seen=self.last_seen
        )

    @classmethod
    def from_model(cls, model: NodeInfoModel) -> '_InternalNodeInfo':
        """从NodeInfoModel创建"""
        info = cls(
            node_id=model.node_id,
            node_name=model.node_name,
            ip=model.ip,
            port=model.port
        )
        info.last_seen = model.last_seen
        info.is_online = model.is_online
        return info


class DiscoveryService(IDiscoveryService):
    """
    设备发现服务
    Device Discovery Service

    实现IDiscoveryService接口
    Implements IDiscoveryService interface
    """

    def __init__(self):
        self._node_id = NODE_ID
        self._node_name = NODE_NAME
        self._local_ip = LOCAL_IP

        self._nodes: ThreadSafeDict[str, _InternalNodeInfo] = ThreadSafeDict()

        self._on_node_discovered: Optional[Callable[[NodeInfoModel], None]] = None
        self._on_node_lost: Optional[Callable[[NodeInfoModel], None]] = None

        self._running = False
        self._broadcast_thread: Optional[threading.Thread] = None
        self._listen_thread: Optional[threading.Thread] = None
        self._cleanup_thread: Optional[threading.Thread] = None

        self._broadcast_socket: Optional[socket.socket] = None
        self._listen_socket: Optional[socket.socket] = None

        logger.info(f"发现服务初始化 - 节点ID: {self._node_id}, 节点名称: {self._node_name}, IP: {self._local_ip}")

    @property
    def node_id(self) -> str:
        """获取当前节点ID"""
        return self._node_id

    @property
    def node_name(self) -> str:
        """获取当前节点名称"""
        return self._node_name

    @property
    def local_ip(self) -> str:
        """获取当前节点IP地址"""
        return self._local_ip

    def set_on_node_discovered(self, callback: Callable[[NodeInfoModel], None]) -> None:
        """设置节点发现回调"""
        self._on_node_discovered = callback

    def set_on_node_lost(self, callback: Callable[[NodeInfoModel], None]) -> None:
        """设置节点离线回调"""
        self._on_node_lost = callback

    def _create_broadcast_socket(self) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return sock

    def _create_listen_socket(self) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        except AttributeError:
            pass
        sock.bind(("0.0.0.0", DISCOVERY_PORT))
        sock.settimeout(1.0)
        return sock

    def _build_message(self, msg_type: str) -> Dict:
        return {
            "type": msg_type,
            "node_id": self._node_id,
            "node_name": self._node_name,
            "ip": self._local_ip,
            "port": DISCOVERY_PORT,
            "timestamp": time.time()
        }

    def _broadcast_loop(self):
        broadcast_addr = get_broadcast_address()
        logger.info(f"广播地址: {broadcast_addr}")

        while self._running:
            try:
                msg = self._build_message(MSG_TYPE_DISCOVERY)
                data = serialize_message(msg)

                if self._broadcast_socket:
                    self._broadcast_socket.sendto(data, (broadcast_addr, DISCOVERY_PORT))
                    logger.debug(f"发送发现广播到 {broadcast_addr}:{DISCOVERY_PORT}")

            except Exception as e:
                logger.error(f"广播发现消息失败: {e}")

            time.sleep(DISCOVERY_INTERVAL)

    def _listen_loop(self):
        while self._running:
            try:
                if self._listen_socket:
                    data, addr = self._listen_socket.recvfrom(1024)
                    msg = deserialize_message(data)

                    if msg and "type" in msg and "node_id" in msg:
                        sender_node_id = msg["node_id"]

                        if sender_node_id == self._node_id:
                            continue

                        msg_type = msg["type"]
                        sender_ip = msg.get("ip", addr[0])
                        sender_name = msg.get("node_name", "Unknown")
                        sender_port = msg.get("port", DISCOVERY_PORT)

                        logger.debug(f"收到 {msg_type} 消息来自 {sender_name} ({sender_ip})")

                        if msg_type == MSG_TYPE_DISCOVERY:
                            self._handle_discovery(msg, addr)
                        elif msg_type == MSG_TYPE_RESPONSE:
                            self._handle_response(msg, addr)
                        elif msg_type == MSG_TYPE_HEARTBEAT:
                            self._handle_heartbeat(msg, addr)

            except socket.timeout:
                continue
            except Exception as e:
                logger.error(f"监听发现消息失败: {e}")

    def _handle_discovery(self, msg: Dict, addr: tuple):
        sender_node_id = msg["node_id"]
        sender_name = msg["node_name"]
        sender_ip = msg.get("ip", addr[0])
        sender_port = msg.get("port", DISCOVERY_PORT)

        is_new_node = sender_node_id not in self._nodes

        if is_new_node:
            node_info = _InternalNodeInfo(sender_node_id, sender_name, sender_ip, sender_port)
            self._nodes.set(sender_node_id, node_info)
            logger.info(f"发现新节点: {sender_name} ({sender_ip})")
        else:
            node_info = self._nodes.get(sender_node_id)
            node_info.update_last_seen()

        response_msg = self._build_message(MSG_TYPE_RESPONSE)
        response_data = serialize_message(response_msg)

        try:
            if self._broadcast_socket:
                self._broadcast_socket.sendto(response_data, (sender_ip, sender_port))
                logger.debug(f"发送响应到 {sender_name} ({sender_ip})")
        except Exception as e:
            logger.error(f"发送响应失败: {e}")

        if is_new_node and self._on_node_discovered:
            self._on_node_discovered(node_info.to_model())

    def _handle_response(self, msg: Dict, addr: tuple):
        sender_node_id = msg["node_id"]
        sender_name = msg["node_name"]
        sender_ip = msg.get("ip", addr[0])
        sender_port = msg.get("port", DISCOVERY_PORT)

        is_new_node = sender_node_id not in self._nodes

        if is_new_node:
            node_info = _InternalNodeInfo(sender_node_id, sender_name, sender_ip, sender_port)
            self._nodes.set(sender_node_id, node_info)
            logger.info(f"发现新节点 (响应): {sender_name} ({sender_ip})")

            if self._on_node_discovered:
                self._on_node_discovered(node_info.to_model())
        else:
            node_info = self._nodes.get(sender_node_id)
            node_info.update_last_seen()

    def _handle_heartbeat(self, msg: Dict, addr: tuple):
        sender_node_id = msg["node_id"]

        if sender_node_id in self._nodes:
            node_info = self._nodes.get(sender_node_id)
            node_info.update_last_seen()
            logger.debug(f"收到节点心跳: {node_info.node_name}")

    def _cleanup_loop(self):
        while self._running:
            try:
                nodes_to_remove = []

                for node_id, node_info in self._nodes.items():
                    if node_info.is_timeout() and node_info.is_online:
                        node_info.is_online = False
                        logger.info(f"节点离线: {node_info.node_name} ({node_info.ip})")

                        if self._on_node_lost:
                            self._on_node_lost(node_info.to_model())

                        nodes_to_remove.append(node_id)

                for node_id in nodes_to_remove:
                    self._nodes.remove(node_id)

            except Exception as e:
                logger.error(f"清理超时节点失败: {e}")

            time.sleep(NODE_TIMEOUT / 2)

    def start(self) -> None:
        """启动发现服务"""
        if self._running:
            logger.warning("发现服务已经在运行")
            return

        logger.info("启动发现服务...")

        try:
            self._broadcast_socket = self._create_broadcast_socket()
            self._listen_socket = self._create_listen_socket()

            self._running = True

            self._broadcast_thread = threading.Thread(target=self._broadcast_loop, daemon=True)
            self._listen_thread = threading.Thread(target=self._listen_loop, daemon=True)
            self._cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)

            self._broadcast_thread.start()
            self._listen_thread.start()
            self._cleanup_thread.start()

            logger.info("发现服务启动成功")
        except Exception as e:
            logger.error(f"启动发现服务失败: {e}")
            self.stop()
            raise

    def stop(self) -> None:
        """停止发现服务"""
        logger.info("停止发现服务...")

        self._running = False

        if self._broadcast_socket:
            try:
                self._broadcast_socket.close()
            except Exception:
                pass
            self._broadcast_socket = None

        if self._listen_socket:
            try:
                self._listen_socket.close()
            except Exception:
                pass
            self._listen_socket = None

        if self._broadcast_thread and self._broadcast_thread.is_alive():
            self._broadcast_thread.join(timeout=2)

        if self._listen_thread and self._listen_thread.is_alive():
            self._listen_thread.join(timeout=2)

        if self._cleanup_thread and self._cleanup_thread.is_alive():
            self._cleanup_thread.join(timeout=2)

        logger.info("发现服务已停止")

    def get_online_nodes(self) -> List[NodeInfoModel]:
        """获取所有在线节点"""
        return [node.to_model() for node in self._nodes.values() if node.is_online]

    def get_node_info(self, node_id: str) -> Optional[NodeInfoModel]:
        """根据节点ID获取节点信息"""
        node = self._nodes.get(node_id)
        return node.to_model() if node else None

    def is_running(self) -> bool:
        """检查服务是否运行中"""
        return self._running
