"""
通信模块 - Socket多线程通信
Communication Module - Socket Multi-thread Communication
"""

import socket
import threading
import time
from typing import Dict, Optional, Callable, Any

from .constants import (
    NODE_ID, NODE_NAME, LOCAL_IP,
    COMM_PORT, MAX_CONNECTIONS, BUFFER_SIZE,
    MSG_TYPE_SEARCH, MSG_TYPE_SEARCH_RESULT,
    MSG_TYPE_REQUEST_PREVIEW, MSG_TYPE_PREVIEW_DATA,
    MSG_TYPE_REQUEST_ASSET, MSG_TYPE_ASSET_DATA,
    MSG_TYPE_PERMISSION_REQUEST, MSG_TYPE_PERMISSION_RESPONSE,
    MSG_TYPE_SYNTHESIS_REQUEST, MSG_TYPE_SYNTHESIS_RESPONSE
)
from .utils import logger, ThreadSafeDict, send_message, receive_message


class Connection:
    def __init__(self, sock: socket.socket, addr: tuple, node_id: Optional[str] = None):
        self.sock = sock
        self.addr = addr
        self.node_id = node_id
        self.connected_time = time.time()
        self.last_activity = time.time()

    def update_activity(self):
        self.last_activity = time.time()

    def close(self):
        try:
            self.sock.close()
        except Exception:
            pass


class MessageHandler:
    def __init__(self):
        self._handlers: Dict[str, Callable] = {}

    def register_handler(self, msg_type: str, handler: Callable):
        self._handlers[msg_type] = handler

    def unregister_handler(self, msg_type: str):
        if msg_type in self._handlers:
            del self._handlers[msg_type]

    def handle(self, msg: Dict, connection: Connection) -> Optional[Dict]:
        msg_type = msg.get("type")
        if msg_type in self._handlers:
            try:
                return self._handlers[msg_type](msg, connection)
            except Exception as e:
                logger.error(f"处理消息类型 {msg_type} 时出错: {e}")
        return None


class CommunicationService:
    def __init__(self):
        self.node_id = NODE_ID
        self.node_name = NODE_NAME
        self.local_ip = LOCAL_IP

        self.message_handler = MessageHandler()

        self._connections = ThreadSafeDict()
        self._running = False

        self._server_socket: Optional[socket.socket] = None
        self._server_thread: Optional[threading.Thread] = None
        self._cleanup_thread: Optional[threading.Thread] = None

        self._connection_lock = threading.Lock()

        logger.info(f"通信服务初始化 - 端口: {COMM_PORT}")

    def _create_server_socket(self) -> socket.socket:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("0.0.0.0", COMM_PORT))
        sock.listen(MAX_CONNECTIONS)
        sock.settimeout(1.0)
        return sock

    def _server_loop(self):
        logger.info(f"通信服务器监听端口: {COMM_PORT}")

        while self._running:
            try:
                if self._server_socket:
                    client_sock, client_addr = self._server_socket.accept()
                    client_sock.settimeout(30.0)

                    logger.info(f"接受来自 {client_addr} 的连接")

                    conn = Connection(client_sock, client_addr)
                    self._connections.set(id(client_sock), conn)

                    handler_thread = threading.Thread(
                        target=self._handle_connection,
                        args=(conn,),
                        daemon=True
                    )
                    handler_thread.start()

            except socket.timeout:
                continue
            except Exception as e:
                if self._running:
                    logger.error(f"接受连接时出错: {e}")

    def _handle_connection(self, connection: Connection):
        sock = connection.sock
        addr = connection.addr

        try:
            while self._running:
                msg = receive_message(sock, timeout=30.0)

                if msg is None:
                    break

                connection.update_activity()

                if "node_id" in msg:
                    connection.node_id = msg["node_id"]

                response = self.message_handler.handle(msg, connection)

                if response is not None:
                    send_message(sock, response)

        except Exception as e:
            logger.debug(f"处理连接 {addr} 时出错: {e}")
        finally:
            logger.info(f"关闭连接: {addr}")
            connection.close()
            self._connections.remove(id(sock))

    def _cleanup_loop(self):
        while self._running:
            try:
                idle_timeout = 300
                current_time = time.time()

                connections_to_remove = []

                for conn_id, conn in self._connections.items():
                    if current_time - conn.last_activity > idle_timeout:
                        connections_to_remove.append(conn_id)

                for conn_id in connections_to_remove:
                    conn = self._connections.get(conn_id)
                    if conn:
                        logger.info(f"清理空闲连接: {conn.addr}")
                        conn.close()
                        self._connections.remove(conn_id)

            except Exception as e:
                logger.error(f"连接清理出错: {e}")

            time.sleep(60)

    def connect_to_node(self, ip: str, port: int = None) -> Optional[Connection]:
        port = port or COMM_PORT

        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            sock.settimeout(10.0)
            sock.connect((ip, port))
            sock.settimeout(30.0)

            connection = Connection(sock, (ip, port))
            self._connections.set(id(sock), connection)

            logger.info(f"成功连接到节点: {ip}:{port}")
            return connection

        except Exception as e:
            logger.error(f"连接到节点 {ip}:{port} 失败: {e}")
            return None

    def send_to_node(self, ip: str, msg: Dict, port: int = None) -> Optional[Dict]:
        port = port or COMM_PORT

        connection = self.connect_to_node(ip, port)
        if not connection:
            return None

        try:
            if not send_message(connection.sock, msg):
                return None

            response = receive_message(connection.sock, timeout=30.0)
            return response

        except Exception as e:
            logger.error(f"发送消息到 {ip}:{port} 失败: {e}")
            return None
        finally:
            connection.close()
            self._connections.remove(id(connection.sock))

    def broadcast_message(self, nodes: list, msg: Dict) -> Dict[str, Any]:
        results = {}

        def send_to_single_node(node):
            try:
                response = self.send_to_node(node.ip, msg, node.port)
                results[node.node_id] = {
                    "success": response is not None,
                    "response": response,
                    "node": node
                }
            except Exception as e:
                results[node.node_id] = {
                    "success": False,
                    "error": str(e),
                    "node": node
                }

        threads = []
        for node in nodes:
            t = threading.Thread(target=send_to_single_node, args=(node,))
            t.start()
            threads.append(t)

        for t in threads:
            t.join()

        return results

    def register_message_handler(self, msg_type: str, handler: Callable):
        self.message_handler.register_handler(msg_type, handler)

    def unregister_message_handler(self, msg_type: str):
        self.message_handler.unregister_handler(msg_type)

    def start(self):
        if self._running:
            logger.warning("通信服务已经在运行")
            return

        logger.info("启动通信服务...")

        try:
            self._server_socket = self._create_server_socket()

            self._running = True

            self._server_thread = threading.Thread(target=self._server_loop, daemon=True)
            self._cleanup_thread = threading.Thread(target=self._cleanup_loop, daemon=True)

            self._server_thread.start()
            self._cleanup_thread.start()

            logger.info("通信服务启动成功")
        except Exception as e:
            logger.error(f"启动通信服务失败: {e}")
            self.stop()
            raise

    def stop(self):
        logger.info("停止通信服务...")

        self._running = False

        for conn_id, conn in self._connections.items():
            try:
                conn.close()
            except Exception:
                pass

        if self._server_socket:
            try:
                self._server_socket.close()
            except Exception:
                pass
            self._server_socket = None

        if self._server_thread and self._server_thread.is_alive():
            self._server_thread.join(timeout=2)

        if self._cleanup_thread and self._cleanup_thread.is_alive():
            self._cleanup_thread.join(timeout=2)

        logger.info("通信服务已停止")

    def get_connections_count(self) -> int:
        return len(self._connections)

    def is_running(self) -> bool:
        return self._running
