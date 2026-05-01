"""
常量定义模块
Constants Definition Module
"""

import socket
import uuid

def get_local_ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

NODE_ID = str(uuid.uuid4())
NODE_NAME = socket.gethostname()
LOCAL_IP = get_local_ip()

DISCOVERY_PORT = 5555
DISCOVERY_BROADCAST_IP = "255.255.255.255"
DISCOVERY_INTERVAL = 5
NODE_TIMEOUT = 15

COMM_PORT = 5556
MAX_CONNECTIONS = 10
BUFFER_SIZE = 4096
LARGE_BUFFER_SIZE = 65536

DATABASE_NAME = "memory_network.db"
DATABASE_DIR = "data"

SUPPORTED_IMAGE_TYPES = ['.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp']
SUPPORTED_DOC_TYPES = ['.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.txt']

THUMBNAIL_SIZE = (200, 200)
THUMBNAIL_QUALITY = 85

MSG_TYPE_DISCOVERY = "discovery"
MSG_TYPE_RESPONSE = "response"
MSG_TYPE_HEARTBEAT = "heartbeat"
MSG_TYPE_SEARCH = "search"
MSG_TYPE_SEARCH_RESULT = "search_result"
MSG_TYPE_REQUEST_PREVIEW = "request_preview"
MSG_TYPE_PREVIEW_DATA = "preview_data"
MSG_TYPE_REQUEST_ASSET = "request_asset"
MSG_TYPE_ASSET_DATA = "asset_data"
MSG_TYPE_PERMISSION_REQUEST = "permission_request"
MSG_TYPE_PERMISSION_RESPONSE = "permission_response"
MSG_TYPE_SYNTHESIS_REQUEST = "synthesis_request"
MSG_TYPE_SYNTHESIS_RESPONSE = "synthesis_response"

DEFAULT_SYNC_DIRS = []
DEFAULT_AUTO_INDEX = True
DEFAULT_ALLOW_PREVIEW = True
DEFAULT_REQUIRE_PERMISSION = True

LOG_LEVEL = "INFO"
LOG_FILE = "memory_network.log"
