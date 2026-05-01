"""
核心模块 - 接口定义、数据模型、异步执行器
Core Module - Interfaces, Data Models, Async Executor
"""

from .interfaces import (
    IDiscoveryService,
    ICommunicationService,
    IIndexerService,
    IPermissionService,
    ISemanticPuzzleService,
    IAsyncExecutor,
)

from .models import (
    PermissionLevel,
    SynthesisTaskStatus,
    NodeInfoModel,
    FileMetadataModel,
    SearchResultModel,
    SynthesisTaskModel,
    PermissionRequestModel,
    StatisticsDict,
    SearchResultDict,
    NodeInfoDict,
)

from .async_executor import (
    AsyncTask,
    TaskStatus,
    TkinterAsyncExecutor,
    SimpleAsyncExecutor,
    async_callback,
)

from .ui_resources import (
    UIResources,
    ui_resources,
    WindowConfig,
    StyleConfig,
    LayoutConfig,
    PreviewConfig,
    TreeviewColumnConfig,
)

from .optimizations import (
    LRUCache,
    ImageLRUCache,
    FilenameSanitizer,
    EventBus,
    EventType,
    Event,
    BatchInserter,
    global_event_bus,
)

__all__ = [
    'IDiscoveryService',
    'ICommunicationService',
    'IIndexerService',
    'IPermissionService',
    'ISemanticPuzzleService',
    'IAsyncExecutor',
    'PermissionLevel',
    'SynthesisTaskStatus',
    'NodeInfoModel',
    'FileMetadataModel',
    'SearchResultModel',
    'SynthesisTaskModel',
    'PermissionRequestModel',
    'StatisticsDict',
    'SearchResultDict',
    'NodeInfoDict',
    'AsyncTask',
    'TaskStatus',
    'TkinterAsyncExecutor',
    'SimpleAsyncExecutor',
    'async_callback',
    'UIResources',
    'ui_resources',
    'WindowConfig',
    'StyleConfig',
    'LayoutConfig',
    'PreviewConfig',
    'TreeviewColumnConfig',
    'LRUCache',
    'ImageLRUCache',
    'FilenameSanitizer',
    'EventBus',
    'EventType',
    'Event',
    'BatchInserter',
    'global_event_bus',
]
