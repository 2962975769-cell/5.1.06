"""
设备发现模块 - P2P自动发现
Device Discovery Module - P2P Auto Discovery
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
from .utils import logger, ThreadSafeDict, serialize_message, deserialize_message, get_broadcast_address


class NodeInfo:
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

    def to_dict(self) -> Dict:
        return {
            "node_id": self.node_id,
            "node_name": self.node_name,
            "ip": self.ip,
            "port": self.port,
            "last_seen": self.last_seen.isoformat(),
            "is_online": self.is_online
        }


class DiscoveryService:
    def __init__(self, on_node_discovered: Optional[Callable] = None,
                 on_node_lost: Optional[Callable] = None):
        self.node_id = NODE_ID
        self.node_name = NODE_NAME
        self.local_ip = LOCAL_IP

        self.nodes = ThreadSafeDict()
        self.on_node_discovered = on_node_discovered
        self.on_node_lost = on_node_lost

        self._running = False
        self._broadcast_thread: Optional[threading.Thread] = None
        self._listen_thread: Optional[threading.Thread] = None
        self._cleanup_thread: Optional[threading.Thread] = None

        self._broadcast_socket: Optional[socket.socket] = None
        self._listen_socket: Optional[socket.socket] = None

        logger.info(f"发现服务初始化 - 节点ID: {self.node_id}, 节点名称: {self.node_name}, IP: {self.local_ip}")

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
            "node_id": self.node_id,
            "node_name": self.node_name,
            "ip": self.local_ip,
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

                        if sender_node_id == self.node_id:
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

        is_new_node = sender_node_id not in self.nodes

        if is_new_node:
            node_info = NodeInfo(sender_node_id, sender_name, sender_ip, sender_port)
            self.nodes.set(sender_node_id, node_info)
            logger.info(f"发现新节点: {sender_name} ({sender_ip})")
        else:
            node_info = self.nodes.get(sender_node_id)
            node_info.update_last_seen()

        response_msg = self._build_message(MSG_TYPE_RESPONSE)
        response_data = serialize_message(response_msg)

        try:
            if self._broadcast_socket:
                self._broadcast_socket.sendto(response_data, (sender_ip, sender_port))
                logger.debug(f"发送响应到 {sender_name} ({sender_ip})")
        except Exception as e:
            logger.error(f"发送响应失败: {e}")

        if is_new_node and self.on_node_discovered:
            self.on_node_discovered(node_info)

    def _handle_response(self, msg: Dict, addr: tuple):
        sender_node_id = msg["node_id"]
        sender_name = msg["node_name"]
        sender_ip = msg.get("ip", addr[0])
        sender_port = msg.get("port", DISCOVERY_PORT)

        is_new_node = sender_node_id not in self.nodes

        if is_new_node:
            node_info = NodeInfo(sender_node_id, sender_name, sender_ip, sender_port)
            self.nodes.set(sender_node_id, node_info)
            logger.info(f"发现新节点 (响应): {sender_name} ({sender_ip})")

            if self.on_node_discovered:
                self.on_node_discovered(node_info)
        else:
            node_info = self.nodes.get(sender_node_id)
            node_info.update_last_seen()

    def _handle_heartbeat(self, msg: Dict, addr: tuple):
        sender_node_id = msg["node_id"]

        if sender_node_id in self.nodes:
            node_info = self.nodes.get(sender_node_id)
            node_info.update_last_seen()
            logger.debug(f"收到节点心跳: {node_info.node_name}")

    def _cleanup_loop(self):
        while self._running:
            try:
                nodes_to_remove = []

                for node_id, node_info in self.nodes.items():
                    if node_info.is_timeout() and node_info.is_online:
                        node_info.is_online = False
                        logger.info(f"节点离线: {node_info.node_name} ({node_info.ip})")

                        if self.on_node_lost:
                            self.on_node_lost(node_info)

                        nodes_to_remove.append(node_id)

                for node_id in nodes_to_remove:
                    self.nodes.remove(node_id)

            except Exception as e:
                logger.error(f"清理超时节点失败: {e}")

            time.sleep(NODE_TIMEOUT / 2)

    def start(self):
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

    def stop(self):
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

    def get_online_nodes(self) -> List[NodeInfo]:
        return [node for node in self.nodes.values() if node.is_online]

    def get_node_info(self, node_id: str) -> Optional[NodeInfo]:
        return self.nodes.get(node_id)

    def is_running(self) -> bool:
        return self._running
