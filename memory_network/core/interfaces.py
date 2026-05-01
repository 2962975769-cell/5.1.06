"""
核心接口定义
Core Interfaces Definition

使用抽象基类定义服务契约，实现依赖注入和架构解耦
Using ABC to define service contracts for dependency injection and decoupling
"""

from abc import ABC, abstractmethod
from typing import Any, Callable, Dict, List, Optional, Protocol, TypeVar, Union

from .models import (
    NodeInfoModel,
    SearchResultModel,
    SynthesisTaskModel,
    PermissionRequestModel,
    PermissionLevel,
    FileMetadataModel
)


T = TypeVar('T')


class IDiscoveryService(ABC):
    """
    设备发现服务接口
    Device Discovery Service Interface
    """

    @property
    @abstractmethod
    def node_id(self) -> str:
        """获取当前节点ID"""
        ...

    @property
    @abstractmethod
    def node_name(self) -> str:
        """获取当前节点名称"""
        ...

    @property
    @abstractmethod
    def local_ip(self) -> str:
        """获取当前节点IP地址"""
        ...

    @abstractmethod
    def start(self) -> None:
        """启动发现服务"""
        ...

    @abstractmethod
    def stop(self) -> None:
        """停止发现服务"""
        ...

    @abstractmethod
    def is_running(self) -> bool:
        """检查服务是否运行中"""
        ...

    @abstractmethod
    def get_online_nodes(self) -> List[NodeInfoModel]:
        """获取所有在线节点"""
        ...

    @abstractmethod
    def get_node_info(self, node_id: str) -> Optional[NodeInfoModel]:
        """根据节点ID获取节点信息"""
        ...

    @abstractmethod
    def set_on_node_discovered(self, callback: Callable[[NodeInfoModel], None]) -> None:
        """设置节点发现回调"""
        ...

    @abstractmethod
    def set_on_node_lost(self, callback: Callable[[NodeInfoModel], None]) -> None:
        """设置节点离线回调"""
        ...


class ICommunicationService(ABC):
    """
    通信服务接口
    Communication Service Interface
    """

    @abstractmethod
    def start(self) -> None:
        """启动通信服务"""
        ...

    @abstractmethod
    def stop(self) -> None:
        """停止通信服务"""
        ...

    @abstractmethod
    def is_running(self) -> bool:
        """检查服务是否运行中"""
        ...

    @abstractmethod
    def register_message_handler(self, msg_type: str, handler: Callable) -> None:
        """注册消息处理器"""
        ...

    @abstractmethod
    def unregister_message_handler(self, msg_type: str) -> None:
        """注销消息处理器"""
        ...

    @abstractmethod
    def send_to_node(self, ip: str, msg: Dict, port: Optional[int] = None) -> Optional[Dict]:
        """向指定节点发送消息并等待响应"""
        ...

    @abstractmethod
    def broadcast_message(self, nodes: List[NodeInfoModel], msg: Dict) -> Dict[str, Any]:
        """向多个节点广播消息"""
        ...

    @abstractmethod
    def get_connections_count(self) -> int:
        """获取当前连接数"""
        ...


class IIndexerService(ABC):
    """
    索引服务接口
    Indexer Service Interface
    """

    @abstractmethod
    def index_file(self, file_path: str) -> bool:
        """索引单个文件"""
        ...

    @abstractmethod
    def index_directory(self, dir_path: str, recursive: bool = True) -> int:
        """索引整个目录"""
        ...

    @abstractmethod
    def search_files(
        self,
        query: Optional[str] = None,
        file_type: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        limit: int = 100,
        offset: int = 0
    ) -> List[FileMetadataModel]:
        """搜索文件"""
        ...

    @abstractmethod
    def get_file_by_path(self, file_path: str) -> Optional[FileMetadataModel]:
        """根据路径获取文件信息"""
        ...

    @abstractmethod
    def get_file_by_hash(self, file_hash: str) -> Optional[FileMetadataModel]:
        """根据哈希获取文件信息"""
        ...

    @abstractmethod
    def remove_file(self, file_path: str) -> bool:
        """移除文件索引"""
        ...

    @abstractmethod
    def get_statistics(self) -> Dict[str, Any]:
        """获取统计信息"""
        ...

    @abstractmethod
    def is_indexing(self) -> bool:
        """检查是否正在索引"""
        ...


class IPermissionService(ABC):
    """
    权限服务接口
    Permission Service Interface
    """

    @abstractmethod
    def get_permission_level(self, node_id: str) -> PermissionLevel:
        """获取节点的权限级别"""
        ...

    @abstractmethod
    def can_view_preview(self, node_id: str) -> bool:
        """检查节点是否有预览权限"""
        ...

    @abstractmethod
    def can_download(self, node_id: str) -> bool:
        """检查节点是否有下载权限"""
        ...

    @abstractmethod
    def is_trusted(self, node_id: str) -> bool:
        """检查节点是否为信任节点"""
        ...

    @abstractmethod
    def add_trusted_node(self, node_id: str) -> None:
        """添加信任节点"""
        ...

    @abstractmethod
    def remove_trusted_node(self, node_id: str) -> None:
        """移除信任节点"""
        ...

    @abstractmethod
    def get_trusted_nodes(self) -> List[str]:
        """获取所有信任节点ID"""
        ...

    @abstractmethod
    def request_permission(
        self,
        target_node_id: str,
        requested_level: PermissionLevel,
        file_hashes: List[str],
        message: str = ""
    ) -> Dict[str, Any]:
        """向目标节点请求权限"""
        ...

    @abstractmethod
    def respond_to_request(
        self,
        request_id: str,
        granted: bool,
        granted_level: Optional[PermissionLevel] = None,
        message: str = ""
    ) -> bool:
        """响应权限请求"""
        ...

    @abstractmethod
    def get_pending_requests(self) -> List[PermissionRequestModel]:
        """获取所有待处理的权限请求"""
        ...

    @abstractmethod
    def register_request_handler(self, handler: Callable[[PermissionRequestModel], None]) -> None:
        """注册权限请求处理器"""
        ...


class ISemanticPuzzleService(ABC):
    """
    语义拼图服务接口
    Semantic Puzzle Service Interface
    """

    @abstractmethod
    def search_network(
        self,
        query: str,
        file_type: Optional[str] = None,
        include_local: bool = True,
        timeout: float = 10.0
    ) -> List[SearchResultModel]:
        """搜索整个网络"""
        ...

    @abstractmethod
    def request_preview(self, result: SearchResultModel) -> Optional[bytes]:
        """请求图片预览"""
        ...

    @abstractmethod
    def request_file(self, result: SearchResultModel, output_path: str) -> bool:
        """请求完整文件"""
        ...

    @abstractmethod
    def create_synthesis_task(
        self,
        query: str,
        results: List[SearchResultModel],
        task_name: Optional[str] = None
    ) -> str:
        """创建合成任务"""
        ...

    @abstractmethod
    def execute_synthesis_task(
        self,
        task_id: str,
        callback: Optional[Callable[[SynthesisTaskModel], None]] = None
    ) -> bool:
        """执行合成任务"""
        ...

    @abstractmethod
    def get_task_status(self, task_id: str) -> Optional[SynthesisTaskModel]:
        """获取任务状态"""
        ...

    @abstractmethod
    def list_active_tasks(self) -> List[SynthesisTaskModel]:
        """列出所有活动任务"""
        ...


class IAsyncExecutor(ABC):
    """
    异步执行器接口
    Async Executor Interface
    """

    @abstractmethod
    def run_async(
        self,
        task: Callable[..., T],
        callback: Optional[Callable[[T], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        *args,
        **kwargs
    ) -> None:
        """
        在后台线程执行任务，完成后在主线程调用回调
        
        Args:
            task: 后台执行的任务函数
            callback: 任务成功完成后的回调（在主线程执行）
            error_callback: 任务异常时的回调（在主线程执行）
            *args: 传递给task的位置参数
            **kwargs: 传递给task的关键字参数
        """
        ...

    @abstractmethod
    def run_async_with_progress(
        self,
        task: Callable[[Callable[[Any], None], ...], T],
        callback: Optional[Callable[[T], None]] = None,
        progress_callback: Optional[Callable[[Any], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        *args,
        **kwargs
    ) -> None:
        """
        在后台线程执行任务，支持进度回调
        
        Args:
            task: 后台执行的任务函数，第一个参数是进度回调函数
            callback: 任务成功完成后的回调
            progress_callback: 进度更新回调
            error_callback: 任务异常时的回调
        """
        ...

    @abstractmethod
    def schedule_on_main_thread(self, callback: Callable, *args, **kwargs) -> None:
        """
        安排在主线程执行回调
        
        Args:
            callback: 要执行的回调函数
            *args: 位置参数
            **kwargs: 关键字参数
        """
        ...
