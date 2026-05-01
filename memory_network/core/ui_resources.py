"""
UI资源常量
UI Resources Constants

提取所有硬编码的UI尺寸、字符串、样式等
Extract all hard-coded UI dimensions, strings, styles
"""

from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass
class WindowConfig:
    """窗口配置"""
    title: str = "记忆网络 - Memory Network"
    width: int = 1200
    height: int = 800
    min_width: int = 1000
    min_height: int = 600
    update_interval_ms: int = 1000


@dataclass
class StyleConfig:
    """样式配置"""
    theme: str = 'clam'
    title_font: Tuple[str, int, str] = ('Microsoft YaHei UI', 14, 'bold')
    header_font: Tuple[str, int, str] = ('Microsoft YaHei UI', 10, 'bold')
    status_font: Tuple[str, int, str] = ('Microsoft YaHei UI', 9)
    button_font: Tuple[str, int, str] = ('Microsoft YaHei UI', 10)


@dataclass
class LayoutConfig:
    """布局配置"""
    padx: int = 5
    pady: int = 5
    frame_padx: int = 5
    frame_pady: int = 5
    button_padx: int = 5
    button_pady: int = 5


@dataclass
class TreeviewColumnConfig:
    """Treeview列配置"""
    name: str
    width: int
    heading: str


@dataclass
class PreviewConfig:
    """预览面板配置"""
    canvas_width: int = 200
    canvas_height: int = 150
    canvas_bg: str = 'white'


class UIResources:
    """UI资源常量集合"""

    WINDOW = WindowConfig()
    STYLE = StyleConfig()
    LAYOUT = LayoutConfig()
    PREVIEW = PreviewConfig()

    class TreeviewColumns:
        """Treeview列定义"""

        NODES = [
            TreeviewColumnConfig(name='name', width=100, heading='节点名称'),
            TreeviewColumnConfig(name='ip', width=120, heading='IP地址'),
            TreeviewColumnConfig(name='status', width=60, heading='状态'),
        ]

        SEARCH_RESULTS = [
            TreeviewColumnConfig(name='name', width=200, heading='文件名'),
            TreeviewColumnConfig(name='type', width=80, heading='类型'),
            TreeviewColumnConfig(name='size', width=80, heading='大小'),
            TreeviewColumnConfig(name='node', width=100, heading='节点'),
            TreeviewColumnConfig(name='ip', width=120, heading='IP'),
        ]

        SYNTHESIS_LIST = [
            TreeviewColumnConfig(name='name', width=300, heading='文件名'),
            TreeviewColumnConfig(name='node', width=150, heading='节点'),
            TreeviewColumnConfig(name='ip', width=150, heading='IP'),
        ]

        SYNTHESIS_HISTORY = [
            TreeviewColumnConfig(name='task', width=200, heading='任务'),
            TreeviewColumnConfig(name='status', width=80, heading='状态'),
            TreeviewColumnConfig(name='progress', width=60, heading='进度'),
            TreeviewColumnConfig(name='total', width=60, heading='总数'),
            TreeviewColumnConfig(name='downloaded', width=60, heading='已下载'),
            TreeviewColumnConfig(name='errors', width=60, heading='错误'),
        ]

        PERMISSION_REQUESTS = [
            TreeviewColumnConfig(name='requester', width=120, heading='请求者'),
            TreeviewColumnConfig(name='ip', width=120, heading='IP'),
            TreeviewColumnConfig(name='level', width=80, heading='请求权限'),
            TreeviewColumnConfig(name='files', width=60, heading='文件数'),
            TreeviewColumnConfig(name='message', width=200, heading='消息'),
            TreeviewColumnConfig(name='time', width=120, heading='时间'),
        ]

        TRUSTED_NODES = [
            TreeviewColumnConfig(name='node_name', width=150, heading='节点名称'),
            TreeviewColumnConfig(name='node_id', width=250, heading='节点ID'),
            TreeviewColumnConfig(name='ip', width=120, heading='IP地址'),
        ]

    class Strings:
        """UI字符串资源"""

        APP_TITLE = "记忆网络 - Memory Network"
        ABOUT_TITLE = "关于记忆网络"

        MENU_FILE = "文件"
        MENU_EDIT = "编辑"
        MENU_VIEW = "视图"
        MENU_HELP = "帮助"

        MENU_ADD_SYNC_DIR = "添加同步目录"
        MENU_EXIT = "退出"
        MENU_REINDEX = "重新索引"
        MENU_ABOUT = "关于"

        LABEL_NODE_INFO = "节点信息"
        LABEL_STATS = "统计"
        LABEL_ONLINE_NODES = "在线节点"
        LABEL_SYNC_DIRS = "同步目录"
        LABEL_SYNTHESIS_TASKS = "合成任务"

        LABEL_SEARCH = "搜索:"
        LABEL_FILE_TYPE = "类型:"
        LABEL_INCLUDE_LOCAL = "包含本地"
        LABEL_SEARCH_RESULTS = "搜索结果"
        LABEL_PREVIEW = "预览"

        LABEL_SEMANTIC_PUZZLE = "语义拼图"
        LABEL_PENDING_FILES = "待合成文件"
        LABEL_SYNTHESIS_ACTION = "合成操作"
        LABEL_TASK_NAME = "任务名称:"
        LABEL_SYNTHESIS_HISTORY = "合成历史"

        LABEL_PERMISSION_MANAGEMENT = "权限管理"
        LABEL_PENDING_REQUESTS = "待处理请求"
        LABEL_TRUSTED_NODES = "信任节点"

        LABEL_SETTINGS = "设置"
        LABEL_NETWORK_SETTINGS = "网络设置"
        LABEL_DISCOVERY_PORT = "发现端口:"
        LABEL_COMM_PORT = "通信端口:"
        LABEL_PERMISSION_SETTINGS = "权限设置"
        LABEL_ALLOW_PREVIEW = "允许其他节点预览图片"
        LABEL_REQUIRE_PERMISSION = "下载需要权限确认"
        LABEL_STORAGE_SETTINGS = "存储设置"
        LABEL_MAX_CACHE_SIZE = "最大缓存大小 (MB):"

        BTN_ADD = "添加"
        BTN_REMOVE = "移除"
        BTN_INDEX = "索引"
        BTN_SEARCH = "搜索"
        BTN_ADD_TO_SYNTHESIS = "添加到合成"
        BTN_DOWNLOAD = "下载"
        BTN_REQUEST_PERMISSION = "请求权限"
        BTN_REMOVE_SELECTED = "移除选中"
        BTN_CLEAR_LIST = "清空列表"
        BTN_START_SYNTHESIS = "开始合成"
        BTN_APPROVE = "允许"
        BTN_DENY = "拒绝"
        BTN_ADD_TRUSTED = "添加信任"
        BTN_REMOVE_TRUSTED = "移除信任"
        BTN_SAVE_SETTINGS = "保存设置"

        STATUS_READY = "就绪"
        STATUS_SERVICE_STARTED = "服务已启动"
        STATUS_NODE_DISCOVERED = "发现新节点: {name}"
        STATUS_NODE_LOST = "节点离线: {name}"
        STATUS_SEARCHING = "正在搜索: {query}..."
        STATUS_SEARCH_COMPLETE = "搜索完成: 找到 {count} 个结果"
        STATUS_INDEXING = "正在索引目录: {path}..."
        STATUS_INDEX_COMPLETE = "索引完成: 索引了 {count} 个文件"
        STATUS_ADD_TO_SYNTHESIS = "已添加 {count} 个文件到合成列表"
        STATUS_SYNTHESIS_STARTED = "开始合成任务: {name}"
        STATUS_SYNTHESIS_PROGRESS = "合成进度: {progress:.1f}% ({downloaded}/{total})"
        STATUS_SYNTHESIS_COMPLETE = "合成任务完成: {name}"
        STATUS_PERMISSION_REQUEST_RECEIVED = "收到权限请求: {name}"
        STATUS_PERMISSION_APPROVED = "已批准权限请求"
        STATUS_PERMISSION_DENIED = "已拒绝权限请求"
        STATUS_TRUSTED_ADDED = "已添加信任节点"
        STATUS_TRUSTED_REMOVED = "已移除信任节点"
        STATUS_SYNC_DIR_ADDED = "已添加同步目录: {path}"
        STATUS_SYNC_DIR_REMOVED = "已移除同步目录: {path}"
        STATUS_SETTINGS_SAVED = "设置已保存"
        STATUS_ONLINE_NODES = "在线节点: {count}"

        MSG_WARNING = "警告"
        MSG_ERROR = "错误"
        MSG_INFO = "信息"
        MSG_CONFIRM = "确认"

        MSG_ENTER_SEARCH_KEYWORD = "请输入搜索关键词"
        MSG_SELECT_FIRST = "请先选择{what}"
        MSG_SELECT_SYNC_DIR = "请先选择同步目录"
        MSG_SELECT_SEARCH_RESULT = "请先选择搜索结果"
        MSG_SELECT_FILES_TO_DOWNLOAD = "请先选择要下载的文件"
        MSG_SELECT_PERMISSION_REQUEST = "请先选择请求"
        MSG_SELECT_TRUSTED_NODE = "请先选择信任节点"
        MSG_SELECT_NODE_FROM_LIST = "请先从节点列表选择节点"

        MSG_NO_ONLINE_NODES = "没有在线节点"
        MSG_NO_SYNC_DIRS = "没有配置同步目录"
        MSG_EMPTY_SYNTHESIS_LIST = "合成列表为空，请先添加文件"

        MSG_SAVE_DIR = "选择保存目录"
        MSG_SELECT_SYNC_DIR = "选择要同步的目录"
        MSG_ADD_TRUSTED_CONFIRM = "确定要重新索引所有同步目录吗？这可能需要一些时间。"

        MSG_DOWNLOAD_COMPLETE = "下载完成\n成功: {success}\n失败: {fail}"
        MSG_SYNTHESIS_COMPLETE = "合成任务完成!\n目标目录: {dir}\n下载: {downloaded}/{total}"
        MSG_SYNTHESIS_WITH_ERRORS = "合成完成但有错误\n下载: {downloaded}/{total}\n错误: {errors}"
        MSG_SETTINGS_SAVED = "设置已保存，部分设置需要重启程序生效"

        MSG_PERMISSION_GRANTED = "节点已授权: {message}"
        MSG_PERMISSION_PENDING = "权限请求已发送，等待对方确认"
        MSG_PERMISSION_DENIED_MSG = "权限被拒绝: {message}"
        MSG_PERMISSION_REQUEST_FAILED = "发送权限请求失败: {error}"

        TYPE_ALL = "all"
        TYPE_IMAGE = "image"
        TYPE_DOCUMENT = "document"

        FILE_TYPE_IMAGE = "图片"
        FILE_TYPE_DOCUMENT = "文档"
        FILE_TYPE_OTHER = "其他"

        NODE_STATUS_ONLINE = "在线"
        NODE_STATUS_OFFLINE = "离线"
        NODE_LOCAL = "本地"
        NODE_UNKNOWN = "Unknown"

        SYNTHESIS_STATUS_PENDING = "pending"
        SYNTHESIS_STATUS_RUNNING = "running"
        SYNTHESIS_STATUS_COMPLETED = "completed"
        SYNTHESIS_STATUS_COMPLETED_WITH_ERRORS = "completed_with_errors"

        PERMISSION_STATUS_PENDING = "pending"
        PERMISSION_STATUS_GRANTED = "granted"
        PERMISSION_STATUS_DENIED = "denied"

        ABOUT_MESSAGE = """记忆网络 - Memory Network v1.0.0\n\n一个基于P2P技术的局域网分布式桌面应用\n用于家庭或小型团队中的照片、文档等数字资产管理\n\n节点名称: {name}\nIP地址: {ip}\n节点ID: {node_id}"

        NO_PREVIEW_AVAILABLE = "选择一个文件查看详情"
        NO_PREVIEW_LOAD_FAILED = "无法加载预览"

    class FileTypeOptions:
        """文件类型选项"""
        OPTIONS = ['all', 'image', 'document']
        DISPLAY_NAMES = {
            'all': '全部',
            'image': '图片',
            'document': '文档'
        }

    class SearchTypeValues:
        """搜索类型值映射"""
        ALL = "all"
        IMAGE = "image"
        DOCUMENT = "document"

    class DefaultValues:
        """默认值"""
        TASK_NAME_PREFIX = "合成任务"
        SEARCH_LIMIT = 50
        SEARCH_TIMEOUT = 10.0
        SYNC_LIST_HEIGHT = 4
        TASK_LIST_HEIGHT = 5
        RESULT_LIST_HEIGHT = 10
        HISTORY_LIST_HEIGHT = 8
        REQUEST_LIST_HEIGHT = 5


ui_resources = UIResources()
