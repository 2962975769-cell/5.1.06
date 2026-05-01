"""
重构后的GUI界面模块
Refactored GUI Interface Module

使用依赖注入、异步执行器、数据模型和UI资源常量
优化：LRU缓存、文件名清理、分批插入、事件驱动
Uses dependency injection, async executor, data models, UI resources
Optimizations: LRU Cache, Filename Sanitization, Batch Insert, Event-driven
"""

import io
import os
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from .config import config
from .constants import NODE_ID, NODE_NAME, LOCAL_IP
from .core import (
    IDiscoveryService,
    ICommunicationService,
    IPermissionService,
    ISemanticPuzzleService,
    IIndexerService,
    IAsyncExecutor,
    TkinterAsyncExecutor,
    NodeInfoModel,
    SearchResultModel,
    SynthesisTaskModel,
    PermissionRequestModel,
    PermissionLevel,
    FileMetadataModel,
    ui_resources,
    ImageLRUCache,
    FilenameSanitizer,
    BatchInserter,
    EventBus,
    EventType,
    Event,
)
from .indexer import indexer
from .utils import logger


@dataclass
class GUIServices:
    """
    GUI服务容器 - 依赖注入
    GUI Services Container - for Dependency Injection
    """
    discovery: IDiscoveryService
    communication: ICommunicationService
    permission: IPermissionService
    semantic_puzzle: ISemanticPuzzleService
    indexer: IIndexerService


@dataclass
class GUIState:
    """
    GUI状态管理
    GUI State Management

    优化：使用ImageLRUCache替代简单Dict，防止内存泄漏
    Optimization: Uses ImageLRUCache instead of simple Dict to prevent memory leaks
    """
    search_results: List[SearchResultModel] = field(default_factory=list)
    synthesis_list: List[Tuple[str, SearchResultModel]] = field(default_factory=list)
    preview_cache: ImageLRUCache = field(default_factory=lambda: ImageLRUCache(
        max_entries=50,
        max_size_bytes=50 * 1024 * 1024
    ))
    selected_result_ids: List[str] = field(default_factory=list)

    _node_list_hash: int = field(default=0)
    _stats_hash: int = field(default=0)
    _sync_dirs_hash: int = field(default=0)
    _permission_requests_hash: int = field(default=0)


class MemoryNetworkGUIRefactored:
    """
    重构后的记忆网络GUI
    Refactored Memory Network GUI

    主要改进：
    - 依赖注入：通过构造函数接收服务接口，降低耦合
    - 异步执行器：使用AsyncExecutor统一处理后台任务
    - 数据模型：使用dataclass替代原始字典
    - UI资源常量：消除硬编码的字符串和尺寸
    """

    def __init__(
        self,
        root: tk.Tk,
        services: GUIServices,
        executor: Optional[IAsyncExecutor] = None
    ):
        self.root = root
        self.services = services
        self.state = GUIState()

        self._executor = executor or TkinterAsyncExecutor(root)

        self._setup_window()
        self._create_menu()
        self._create_main_layout()
        self._setup_event_handlers()

        self._start_services()
        self._start_update_timer()

        logger.info("重构后的GUI初始化完成")

    def _setup_window(self):
        """设置窗口配置"""
        self.root.title(ui_resources.WINDOW.title)
        self.root.geometry(f"{ui_resources.WINDOW.width}x{ui_resources.WINDOW.height}")
        self.root.minsize(ui_resources.WINDOW.min_width, ui_resources.WINDOW.min_height)

        style = ttk.Style()
        style.theme_use(ui_resources.STYLE.theme)

        style.configure('Title.TLabel', font=ui_resources.STYLE.title_font)
        style.configure('Header.TLabel', font=ui_resources.STYLE.header_font)
        style.configure('Status.TLabel', font=ui_resources.STYLE.status_font)
        style.configure('Accent.TButton', font=ui_resources.STYLE.button_font)

    def _create_menu(self):
        """创建菜单栏"""
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=ui_resources.Strings.MENU_FILE, menu=file_menu)
        file_menu.add_command(
            label=ui_resources.Strings.MENU_ADD_SYNC_DIR,
            command=self._on_add_sync_directory
        )
        file_menu.add_separator()
        file_menu.add_command(label=ui_resources.Strings.MENU_EXIT, command=self.root.quit)

        edit_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=ui_resources.Strings.MENU_EDIT, menu=edit_menu)
        edit_menu.add_command(
            label=ui_resources.Strings.MENU_REINDEX,
            command=self._on_reindex_all
        )

        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label=ui_resources.Strings.MENU_HELP, menu=help_menu)
        help_menu.add_command(label=ui_resources.Strings.MENU_ABOUT, command=self._on_show_about)

    def _create_main_layout(self):
        """创建主布局"""
        padx = ui_resources.LAYOUT.padx
        pady = ui_resources.LAYOUT.pady

        self.main_frame = ttk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=padx, pady=pady)

        self._create_top_status()

        self.paned_window = ttk.PanedWindow(self.main_frame, orient=tk.HORIZONTAL)
        self.paned_window.pack(fill=tk.BOTH, expand=True)

        self._create_left_panel()
        self._create_right_panel()

        self._create_bottom_status()

    def _create_top_status(self):
        """创建顶部状态栏"""
        padx = ui_resources.LAYOUT.frame_padx
        pady = ui_resources.LAYOUT.frame_pady

        top_frame = ttk.Frame(self.main_frame)
        top_frame.pack(fill=tk.X, pady=(0, pady))

        node_info_frame = ttk.LabelFrame(top_frame, text=ui_resources.Strings.LABEL_NODE_INFO, padding=5)
        node_info_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Label(
            node_info_frame,
            text=f"节点名称: {NODE_NAME}",
            style='Status.TLabel'
        ).pack(side=tk.LEFT, padx=10)
        ttk.Label(
            node_info_frame,
            text=f"IP地址: {LOCAL_IP}",
            style='Status.TLabel'
        ).pack(side=tk.LEFT, padx=10)
        ttk.Label(
            node_info_frame,
            text=f"节点ID: {NODE_ID[:8]}...",
            style='Status.TLabel'
        ).pack(side=tk.LEFT, padx=10)

        stats_frame = ttk.LabelFrame(top_frame, text=ui_resources.Strings.LABEL_STATS, padding=5)
        stats_frame.pack(side=tk.RIGHT, fill=tk.X)

        self.stats_label = ttk.Label(
            stats_frame,
            text="文件: 0 | 图片: 0 | 文档: 0",
            style='Status.TLabel'
        )
        self.stats_label.pack(side=tk.LEFT, padx=10)

    def _create_treeview(self, parent, columns: List, show_scroll: bool = True):
        """通用Treeview创建方法"""
        frame = ttk.Frame(parent)
        frame.pack(fill=tk.BOTH, expand=True)

        col_names = [c.name for c in columns]
        tree = ttk.Treeview(frame, columns=col_names, show='headings')

        for col in columns:
            tree.heading(col.name, text=col.heading)
            tree.column(col.name, width=col.width)

        if show_scroll:
            scroll = ttk.Scrollbar(frame, orient=tk.VERTICAL, command=tree.yview)
            tree.configure(yscrollcommand=scroll.set)
            tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
            scroll.pack(side=tk.RIGHT, fill=tk.Y)
        else:
            tree.pack(fill=tk.BOTH, expand=True)

        return tree

    def _create_left_panel(self):
        """创建左侧面板"""
        left_frame = ttk.Frame(self.paned_window, width=300)
        self.paned_window.add(left_frame, weight=1)

        nodes_frame = ttk.LabelFrame(left_frame, text=ui_resources.Strings.LABEL_ONLINE_NODES, padding=5)
        nodes_frame.pack(fill=tk.BOTH, expand=True)

        self.nodes_tree = self._create_treeview(
            nodes_frame,
            ui_resources.TreeviewColumns.NODES
        )

        sync_frame = ttk.LabelFrame(left_frame, text=ui_resources.Strings.LABEL_SYNC_DIRS, padding=5)
        sync_frame.pack(fill=tk.X, pady=(10, 0))

        self.sync_listbox = tk.Listbox(sync_frame, height=ui_resources.DefaultValues.SYNC_LIST_HEIGHT)
        self.sync_listbox.pack(fill=tk.X, pady=5)

        btn_frame = ttk.Frame(sync_frame)
        btn_frame.pack(fill=tk.X)
        ttk.Button(btn_frame, text=ui_resources.Strings.BTN_ADD, command=self._on_add_sync_directory).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text=ui_resources.Strings.BTN_REMOVE, command=self._on_remove_sync_directory).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text=ui_resources.Strings.BTN_INDEX, command=self._on_index_selected_directory).pack(side=tk.LEFT, padx=2)

    def _create_right_panel(self):
        """创建右侧面板"""
        right_frame = ttk.Frame(self.paned_window)
        self.paned_window.add(right_frame, weight=3)

        self.notebook = ttk.Notebook(right_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._create_search_tab()
        self._create_synthesis_tab()
        self._create_permissions_tab()
        self._create_settings_tab()

    def _create_search_tab(self):
        """创建搜索标签页"""
        search_frame = ttk.Frame(self.notebook)
        self.notebook.add(search_frame, text=ui_resources.Strings.LABEL_SEARCH_RESULTS)

        search_top = ttk.Frame(search_frame)
        search_top.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(search_top, text=ui_resources.Strings.LABEL_SEARCH).pack(side=tk.LEFT, padx=5)
        self.search_entry = ttk.Entry(search_top, width=40)
        self.search_entry.pack(side=tk.LEFT, padx=5)
        self.search_entry.bind('<Return>', lambda e: self._on_perform_search())

        ttk.Label(search_top, text=ui_resources.Strings.LABEL_FILE_TYPE).pack(side=tk.LEFT, padx=5)
        self.search_type_var = tk.StringVar(value=ui_resources.SearchTypeValues.ALL)
        type_combo = ttk.Combobox(search_top, textvariable=self.search_type_var, width=10, state='readonly')
        type_combo['values'] = ui_resources.FileTypeOptions.OPTIONS
        type_combo.pack(side=tk.LEFT, padx=5)

        self.include_local_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(search_top, text=ui_resources.Strings.LABEL_INCLUDE_LOCAL, variable=self.include_local_var).pack(side=tk.LEFT, padx=5)

        ttk.Button(
            search_top,
            text=ui_resources.Strings.BTN_SEARCH,
            command=self._on_perform_search,
            style='Accent.TButton'
        ).pack(side=tk.LEFT, padx=10)

        results_paned = ttk.PanedWindow(search_frame, orient=tk.VERTICAL)
        results_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        results_frame = ttk.LabelFrame(results_paned, text=ui_resources.Strings.LABEL_SEARCH_RESULTS, padding=5)
        results_paned.add(results_frame, weight=2)

        self.results_tree = self._create_treeview(
            results_frame,
            ui_resources.TreeviewColumns.SEARCH_RESULTS
        )
        self.results_tree.bind('<<TreeviewSelect>>', self._on_result_selected)

        preview_frame = ttk.LabelFrame(results_paned, text=ui_resources.Strings.LABEL_PREVIEW, padding=5)
        results_paned.add(preview_frame, weight=1)

        self.preview_canvas = tk.Canvas(
            preview_frame,
            bg=ui_resources.PREVIEW.canvas_bg,
            width=ui_resources.PREVIEW.canvas_width,
            height=ui_resources.PREVIEW.canvas_height
        )
        self.preview_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        preview_info_frame = ttk.Frame(preview_frame)
        preview_info_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=5)

        self.preview_info_label = ttk.Label(
            preview_info_frame,
            text=ui_resources.Strings.NO_PREVIEW_AVAILABLE,
            justify=tk.LEFT
        )
        self.preview_info_label.pack(anchor=tk.NW)

        btn_frame = ttk.Frame(search_frame)
        btn_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_ADD_TO_SYNTHESIS,
            command=self._on_add_to_synthesis
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_DOWNLOAD,
            command=self._on_download_selected
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_REQUEST_PERMISSION,
            command=self._on_request_permission
        ).pack(side=tk.LEFT, padx=5)

    def _create_synthesis_tab(self):
        """创建语义拼图标签页"""
        synthesis_frame = ttk.Frame(self.notebook)
        self.notebook.add(synthesis_frame, text=ui_resources.Strings.LABEL_SEMANTIC_PUZZLE)

        top_frame = ttk.LabelFrame(synthesis_frame, text=ui_resources.Strings.LABEL_PENDING_FILES, padding=5)
        top_frame.pack(fill=tk.X, pady=5, padx=5)

        self.synthesis_tree = self._create_treeview(
            top_frame,
            ui_resources.TreeviewColumns.SYNTHESIS_LIST
        )

        btn_frame = ttk.Frame(top_frame)
        btn_frame.pack(fill=tk.X)
        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_REMOVE_SELECTED,
            command=self._on_remove_from_synthesis
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_CLEAR_LIST,
            command=self._on_clear_synthesis_list
        ).pack(side=tk.LEFT, padx=5)

        action_frame = ttk.LabelFrame(synthesis_frame, text=ui_resources.Strings.LABEL_SYNTHESIS_ACTION, padding=5)
        action_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(action_frame, text=ui_resources.Strings.LABEL_TASK_NAME).pack(side=tk.LEFT, padx=5)
        self.task_name_entry = ttk.Entry(action_frame, width=30)
        self.task_name_entry.pack(side=tk.LEFT, padx=5)

        ttk.Button(
            action_frame,
            text=ui_resources.Strings.BTN_START_SYNTHESIS,
            command=self._on_start_synthesis,
            style='Accent.TButton'
        ).pack(side=tk.LEFT, padx=20)

    def _create_permissions_tab(self):
        """创建权限管理标签页"""
        permissions_frame = ttk.Frame(self.notebook)
        self.notebook.add(permissions_frame, text=ui_resources.Strings.LABEL_PERMISSION_MANAGEMENT)

        requests_frame = ttk.LabelFrame(permissions_frame, text=ui_resources.Strings.LABEL_PENDING_REQUESTS, padding=5)
        requests_frame.pack(fill=tk.X, pady=5, padx=5)

        self.requests_tree = self._create_treeview(
            requests_frame,
            ui_resources.TreeviewColumns.PERMISSION_REQUESTS
        )

        btn_frame = ttk.Frame(requests_frame)
        btn_frame.pack(fill=tk.X)
        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_APPROVE,
            command=self._on_approve_permission
        ).pack(side=tk.LEFT, padx=5)
        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_DENY,
            command=self._on_deny_permission
        ).pack(side=tk.LEFT, padx=5)

        trusted_frame = ttk.LabelFrame(permissions_frame, text=ui_resources.Strings.LABEL_TRUSTED_NODES, padding=5)
        trusted_frame.pack(fill=tk.BOTH, expand=True, pady=5, padx=5)

        self.trusted_tree = self._create_treeview(
            trusted_frame,
            ui_resources.TreeviewColumns.TRUSTED_NODES
        )

    def _create_settings_tab(self):
        """创建设置标签页"""
        settings_frame = ttk.Frame(self.notebook)
        self.notebook.add(settings_frame, text=ui_resources.Strings.LABEL_SETTINGS)

        network_frame = ttk.LabelFrame(settings_frame, text=ui_resources.Strings.LABEL_NETWORK_SETTINGS, padding=10)
        network_frame.pack(fill=tk.X, pady=10, padx=10)

        ttk.Label(network_frame, text=ui_resources.Strings.LABEL_DISCOVERY_PORT).grid(row=0, column=0, sticky=tk.W, pady=5)
        self.discovery_port_var = tk.IntVar(value=config.get("network.discovery_port", 5555))
        ttk.Spinbox(network_frame, from_=1024, to=65535, textvariable=self.discovery_port_var, width=10).grid(row=0, column=1, sticky=tk.W, pady=5)

        ttk.Label(network_frame, text=ui_resources.Strings.LABEL_COMM_PORT).grid(row=1, column=0, sticky=tk.W, pady=5)
        self.comm_port_var = tk.IntVar(value=config.get("network.comm_port", 5556))
        ttk.Spinbox(network_frame, from_=1024, to=65535, textvariable=self.comm_port_var, width=10).grid(row=1, column=1, sticky=tk.W, pady=5)

        permissions_frame = ttk.LabelFrame(settings_frame, text=ui_resources.Strings.LABEL_PERMISSION_SETTINGS, padding=10)
        permissions_frame.pack(fill=tk.X, pady=10, padx=10)

        self.allow_preview_var = tk.BooleanVar(value=config.get("permissions.allow_preview", True))
        ttk.Checkbutton(permissions_frame, text=ui_resources.Strings.LABEL_ALLOW_PREVIEW, variable=self.allow_preview_var).pack(anchor=tk.W, pady=5)

        self.require_permission_var = tk.BooleanVar(value=config.get("permissions.require_permission_for_download", True))
        ttk.Checkbutton(permissions_frame, text=ui_resources.Strings.LABEL_REQUIRE_PERMISSION, variable=self.require_permission_var).pack(anchor=tk.W, pady=5)

        btn_frame = ttk.Frame(settings_frame)
        btn_frame.pack(fill=tk.X, pady=20, padx=10)
        ttk.Button(
            btn_frame,
            text=ui_resources.Strings.BTN_SAVE_SETTINGS,
            command=self._on_save_settings,
            style='Accent.TButton'
        ).pack(side=tk.RIGHT, padx=5)

    def _create_bottom_status(self):
        """创建底部状态栏"""
        self.status_bar = ttk.Frame(self.main_frame)
        self.status_bar.pack(fill=tk.X, pady=(5, 0))

        self.status_label = ttk.Label(
            self.status_bar,
            text=ui_resources.Strings.STATUS_READY,
            style='Status.TLabel',
            relief=tk.SUNKEN,
            anchor=tk.W
        )
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.online_count_label = ttk.Label(
            self.status_bar,
            text=ui_resources.Strings.STATUS_ONLINE_NODES.format(count=0),
            style='Status.TLabel',
            relief=tk.SUNKEN,
            anchor=tk.E,
            width=15
        )
        self.online_count_label.pack(side=tk.RIGHT)

    def _setup_event_handlers(self):
        """设置事件处理器"""
        self.services.discovery.set_on_node_discovered(self._on_node_discovered)
        self.services.discovery.set_on_node_lost(self._on_node_lost)
        self.services.permission.register_request_handler(self._on_permission_request)

    def _start_services(self):
        """启动服务"""
        try:
            self.services.discovery.start()
            self.services.communication.start()
            self._update_status(ui_resources.Strings.STATUS_SERVICE_STARTED)
        except Exception as e:
            logger.error(f"启动服务失败: {e}")
            messagebox.showerror(ui_resources.Strings.MSG_ERROR, f"启动服务失败: {e}")

    def _start_update_timer(self):
        """启动定时更新"""
        self._update_ui()
        self.root.after(ui_resources.WINDOW.update_interval_ms, self._start_update_timer)

    def _update_ui(self):
        """
        更新UI状态 - 智能哈希检查
        
        优化：
        - 仅在数据模型实际变更时触发UI刷新
        - 消除无效的CPU占用
        - 使用哈希值比较检测变化
        """
        try:
            self._update_node_list_smart()
            self._update_stats_smart()
            self._update_sync_list_smart()
            self._update_permission_requests_smart()
        except Exception as e:
            logger.debug(f"UI更新错误: {e}")

    def _update_status(self, message: str):
        """更新状态栏"""
        self.status_label.config(text=message)

    def _calculate_node_list_hash(self) -> int:
        """计算节点列表的哈希值"""
        online_nodes = self.services.discovery.get_online_nodes()
        if not online_nodes:
            return 0
        
        node_strs = sorted([
            f"{n.node_id}:{n.node_name}:{n.ip}:{n.is_online}" 
            for n in online_nodes
        ])
        return hash(tuple(node_strs))

    def _update_node_list_smart(self):
        """智能更新节点列表 - 仅在变化时更新"""
        current_hash = self._calculate_node_list_hash()
        
        if current_hash == self.state._node_list_hash:
            return
        
        self.state._node_list_hash = current_hash
        self._update_node_list()

    def _update_node_list(self):
        """更新节点列表"""
        for item in self.nodes_tree.get_children():
            self.nodes_tree.delete(item)

        online_nodes = self.services.discovery.get_online_nodes()
        for node in online_nodes:
            self.nodes_tree.insert('', tk.END, values=(
                node.node_name,
                node.ip,
                ui_resources.Strings.NODE_STATUS_ONLINE if node.is_online else ui_resources.Strings.NODE_STATUS_OFFLINE
            ), iid=node.node_id)

        self.online_count_label.config(
            text=ui_resources.Strings.STATUS_ONLINE_NODES.format(count=len(online_nodes))
        )

    def _calculate_stats_hash(self) -> int:
        """计算统计信息的哈希值"""
        stats = self.services.indexer.get_statistics()
        return hash((
            stats['total_files'],
            stats['total_images'],
            stats['total_documents'],
            stats['total_size_bytes']
        ))

    def _update_stats_smart(self):
        """智能更新统计信息"""
        current_hash = self._calculate_stats_hash()
        
        if current_hash == self.state._stats_hash:
            return
        
        self.state._stats_hash = current_hash
        self._update_stats()

    def _update_stats(self):
        """更新统计信息"""
        stats = self.services.indexer.get_statistics()
        self.stats_label.config(
            text=f"文件: {stats['total_files']} | 图片: {stats['total_images']} | 文档: {stats['total_documents']} | 大小: {stats['total_size_mb']} MB"
        )

    def _calculate_sync_dirs_hash(self) -> int:
        """计算同步目录的哈希值"""
        sync_dirs = config.get_sync_directories()
        return hash(tuple(sorted(sync_dirs)))

    def _update_sync_list_smart(self):
        """智能更新同步目录列表"""
        current_hash = self._calculate_sync_dirs_hash()
        
        if current_hash == self.state._sync_dirs_hash:
            return
        
        self.state._sync_dirs_hash = current_hash
        self._update_sync_list()

    def _update_sync_list(self):
        """更新同步目录列表"""
        current_items = self.sync_listbox.get(0, tk.END)
        sync_dirs = config.get_sync_directories()

        if set(current_items) != set(sync_dirs):
            self.sync_listbox.delete(0, tk.END)
            for d in sync_dirs:
                self.sync_listbox.insert(tk.END, d)

    def _calculate_permission_requests_hash(self) -> int:
        """计算权限请求列表的哈希值"""
        requests = self.services.permission.get_pending_requests()
        if not requests:
            return 0
        
        request_strs = sorted([
            f"{r.request_id}:{r.requester_node_id}:{r.status}"
            for r in requests
        ])
        return hash(tuple(request_strs))

    def _update_permission_requests_smart(self):
        """智能更新权限请求列表"""
        current_hash = self._calculate_permission_requests_hash()
        
        if current_hash == self.state._permission_requests_hash:
            return
        
        self.state._permission_requests_hash = current_hash
        self._update_permission_requests()

    def _update_permission_requests(self):
        """更新权限请求列表"""
        for item in self.requests_tree.get_children():
            self.requests_tree.delete(item)

        requests = self.services.permission.get_pending_requests()
        for req in requests:
            self.requests_tree.insert('', tk.END, values=(
                req.requester_node_name,
                req.requester_ip,
                req.requested_level.value,
                len(req.file_hashes),
                req.message[:30],
                req.created_time.isoformat()[:19] if req.created_time else ""
            ), iid=req.request_id)

    def _update_trusted_nodes(self):
        """更新信任节点列表"""
        for item in self.trusted_tree.get_children():
            self.trusted_tree.delete(item)

        trusted_node_ids = self.services.permission.get_trusted_nodes()
        online_nodes = {n.node_id: n for n in self.services.discovery.get_online_nodes()}

        for node_id in trusted_node_ids:
            node = online_nodes.get(node_id)
            self.trusted_tree.insert('', tk.END, values=(
                node.node_name if node else ui_resources.Strings.NODE_UNKNOWN,
                node_id,
                node.ip if node else "N/A"
            ), iid=node_id)

    def _on_node_discovered(self, node: NodeInfoModel):
        """节点发现回调"""
        logger.info(f"发现新节点: {node.node_name} ({node.ip})")
        self._update_status(ui_resources.Strings.STATUS_NODE_DISCOVERED.format(name=node.node_name))

    def _on_node_lost(self, node: NodeInfoModel):
        """节点离线回调"""
        logger.info(f"节点离线: {node.node_name} ({node.ip})")
        self._update_status(ui_resources.Strings.STATUS_NODE_LOST.format(name=node.node_name))

    def _on_permission_request(self, request: PermissionRequestModel):
        """权限请求回调"""
        logger.info(f"收到权限请求: {request.requester_node_name}")
        self._update_status(ui_resources.Strings.STATUS_PERMISSION_REQUEST_RECEIVED.format(name=request.requester_node_name))

    def _on_perform_search(self):
        """执行搜索 - 使用异步执行器"""
        query = self.search_entry.get().strip()
        if not query:
            messagebox.showwarning(ui_resources.Strings.MSG_WARNING, ui_resources.Strings.MSG_ENTER_SEARCH_KEYWORD)
            return

        self._update_status(ui_resources.Strings.STATUS_SEARCHING.format(query=query))

        def search_task() -> List[SearchResultModel]:
            file_type = self.search_type_var.get()
            if file_type == ui_resources.SearchTypeValues.ALL:
                file_type = None

            include_local = self.include_local_var.get()

            return self.services.semantic_puzzle.search_network(
                query=query,
                file_type=file_type,
                include_local=include_local
            )

        def on_search_complete(results: List[SearchResultModel]):
            self._display_search_results(results, query)

        def on_search_error(error: Exception):
            logger.error(f"搜索失败: {error}")
            messagebox.showerror(ui_resources.Strings.MSG_ERROR, f"搜索失败: {error}")

        self._executor.run_async(
            task=search_task,
            callback=on_search_complete,
            error_callback=on_search_error
        )

    def _display_search_results(self, results: List[SearchResultModel], query: str):
        """
        显示搜索结果 - 分批插入策略
        
        优化：
        - 使用BatchInserter将大批量插入拆解为微任务
        - 避免界面因长时间阻塞而失去响应
        - 每批插入50条，间隔10ms
        """
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)

        self.state.search_results = results

        if not results:
            self._update_status(ui_resources.Strings.STATUS_SEARCH_COMPLETE.format(count=0))
            return

        def format_result(result: SearchResultModel) -> Tuple[str, str, str, str, str, str]:
            """格式化单个搜索结果，返回(iid, file_name, file_type, size_str, node_name, node_ip)"""
            if result.is_image:
                file_type = ui_resources.Strings.FILE_TYPE_IMAGE
            elif result.is_document:
                file_type = ui_resources.Strings.FILE_TYPE_DOCUMENT
            else:
                file_type = ui_resources.Strings.FILE_TYPE_OTHER

            size_mb = result.file_size / (1024 * 1024) if result.file_size > 0 else 0
            size_str = f"{size_mb:.2f} MB" if size_mb > 1 else f"{result.file_size / 1024:.2f} KB"

            iid = f"{result.node_id}:{result.file_hash}"
            return (iid, result.file_name, file_type, size_str, result.node_name, result.node_ip)

        formatted_items = [format_result(r) for r in results]

        def insert_single_item(item: Tuple[str, str, str, str, str, str]):
            """插入单个项目到Treeview"""
            iid, file_name, file_type, size_str, node_name, node_ip = item
            try:
                self.results_tree.insert('', tk.END, values=(
                    file_name,
                    file_type,
                    size_str,
                    node_name,
                    node_ip
                ), iid=iid)
            except Exception as e:
                logger.debug(f"插入搜索结果失败: {e}")

        def on_insert_complete():
            """插入完成回调"""
            self._update_status(ui_resources.Strings.STATUS_SEARCH_COMPLETE.format(count=len(results)))

        batch_size = BatchInserter.DEFAULT_BATCH_SIZE
        delay_ms = BatchInserter.DEFAULT_DELAY_MS

        if len(results) <= batch_size:
            for item in formatted_items:
                insert_single_item(item)
            on_insert_complete()
        else:
            inserter = BatchInserter(
                root=self.root,
                batch_size=batch_size,
                delay_ms=delay_ms
            )
            inserter.insert_batch(
                items=formatted_items,
                insert_callback=insert_single_item,
                complete_callback=on_insert_complete
            )

    def _on_result_selected(self, event):
        """搜索结果选中事件"""
        selection = self.results_tree.selection()
        if not selection:
            return

        selected_id = selection[0]
        node_id, file_hash = selected_id.split(':', 1)

        result = None
        for r in self.state.search_results:
            if r.node_id == node_id and r.file_hash == file_hash:
                result = r
                break

        if not result:
            return

        info_text = f"""文件名: {result.file_name}
大小: {result.file_size} 字节
节点: {result.node_name} ({result.node_ip})
文件哈希: {result.file_hash[:16]}..."""

        if result.metadata:
            if result.metadata.get('image_width'):
                info_text += f"\n分辨率: {result.metadata['image_width']}x{result.metadata['image_height']}"
            if result.metadata.get('date_taken'):
                info_text += f"\n拍摄时间: {result.metadata['date_taken']}"
            if result.metadata.get('modified_time'):
                info_text += f"\n修改时间: {result.metadata['modified_time'][:19]}"

        self.preview_info_label.config(text=info_text)

        if result.is_image:
            self._load_preview(result)

    def _load_preview(self, result: SearchResultModel):
        """
        加载预览 - 使用LRU缓存，防止内存泄漏
        
        优化：
        - 使用ImageLRUCache替代简单Dict
        - 缓存命中时直接显示，避免重复请求
        - 限制最大缓存大小和单图像素数
        """
        cache_key = f"{result.node_id}:{result.file_hash}"

        cached_data = self.state.preview_cache.get(cache_key)
        if cached_data is not None:
            self._display_preview_image(cached_data)
            return

        def preview_task() -> Optional[bytes]:
            return self.services.semantic_puzzle.request_preview(result)

        def on_preview_complete(data: Optional[bytes]):
            if data:
                try:
                    if PIL_AVAILABLE:
                        image = Image.open(io.BytesIO(data))
                        orig_width, orig_height = image.size
                        
                        max_canvas_dim = max(
                            ui_resources.PREVIEW.canvas_width,
                            ui_resources.PREVIEW.canvas_height
                        )
                        max_pixels = max_canvas_dim * max_canvas_dim * 4
                        
                        if orig_width * orig_height > max_pixels:
                            image.thumbnail(
                                (max_canvas_dim, max_canvas_dim),
                                Image.Resampling.LANCZOS
                            )
                            buf = io.BytesIO()
                            image.save(buf, format='JPEG', quality=85, optimize=True)
                            data = buf.getvalue()
                        
                        self.state.preview_cache.put_with_pixels(
                            cache_key,
                            data,
                            image.width,
                            image.height
                        )
                    else:
                        self.state.preview_cache.put(cache_key, data)
                    
                    self._display_preview_image(data)
                except Exception as e:
                    logger.error(f"缓存预览图片失败: {e}")
                    self._clear_preview()
            else:
                self._clear_preview()

        self._executor.run_async(
            task=preview_task,
            callback=on_preview_complete
        )

    def _display_preview_image(self, data: bytes):
        """
        显示预览图片 - 严格限制尺寸
        
        优化：
        - 限制显示尺寸，防止超大图片占用过多内存
        - 使用thumbnail而非resize保持比例
        """
        if not PIL_AVAILABLE:
            return

        try:
            image = Image.open(io.BytesIO(data))
            
            max_width = ui_resources.PREVIEW.canvas_width
            max_height = ui_resources.PREVIEW.canvas_height
            
            image.thumbnail((max_width, max_height), Image.Resampling.LANCZOS)

            self._preview_photo = ImageTk.PhotoImage(image)
            self.preview_canvas.delete("all")
            
            canvas_width = self.preview_canvas.winfo_width()
            canvas_height = self.preview_canvas.winfo_height()

            display_width = canvas_width if canvas_width > 1 else max_width
            display_height = canvas_height if canvas_height > 1 else max_height

            x = (display_width - image.width) // 2 if display_width > image.width else 0
            y = (display_height - image.height) // 2 if display_height > image.height else 0

            self.preview_canvas.create_image(x, y, anchor=tk.NW, image=self._preview_photo)
        except Exception as e:
            logger.error(f"显示预览图片失败: {e}")

    def _clear_preview(self):
        """清除预览"""
        self.preview_canvas.delete("all")
        self.preview_info_label.config(text=ui_resources.Strings.NO_PREVIEW_LOAD_FAILED)

    def _on_add_to_synthesis(self):
        """添加到合成列表"""
        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_SELECT_FIRST.format(what=ui_resources.Strings.LABEL_SEARCH_RESULTS)
            )
            return

        added_count = 0
        for selected_id in selection:
            node_id, file_hash = selected_id.split(':', 1)

            existing_ids = [s[0] for s in self.state.synthesis_list]
            if selected_id in existing_ids:
                continue

            result = None
            for r in self.state.search_results:
                if r.node_id == node_id and r.file_hash == file_hash:
                    result = r
                    break

            if result:
                self.state.synthesis_list.append((selected_id, result))
                self.synthesis_tree.insert('', tk.END, values=(
                    result.file_name,
                    result.node_name,
                    result.node_ip
                ), iid=selected_id)
                added_count += 1

        if added_count > 0:
            self._update_status(ui_resources.Strings.STATUS_ADD_TO_SYNTHESIS.format(count=added_count))

    def _on_remove_from_synthesis(self):
        """从合成列表移除"""
        selection = self.synthesis_tree.selection()
        for item in selection:
            self.synthesis_tree.delete(item)
            self.state.synthesis_list = [s for s in self.state.synthesis_list if s[0] != item]

    def _on_clear_synthesis_list(self):
        """清空合成列表"""
        self.synthesis_tree.delete(*self.synthesis_tree.get_children())
        self.state.synthesis_list.clear()

    def _on_start_synthesis(self):
        """
        开始合成 - 使用异步执行器带进度
        
        优化：
        - 添加文件名合法性清洗逻辑
        - 移除或转义操作系统禁止的特殊字符
        - 确保文件系统操作的健壮性
        """
        if not self.state.synthesis_list:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_EMPTY_SYNTHESIS_LIST
            )
            return

        task_name = self.task_name_entry.get().strip()
        if not task_name:
            task_name = f"{ui_resources.DefaultValues.TASK_NAME_PREFIX}_{len(self.state.synthesis_list)}_files"
        
        task_name = FilenameSanitizer.sanitize(task_name)

        results = [s[1] for s in self.state.synthesis_list]
        query = self.search_entry.get() or "手动选择"

        def synthesis_task(progress_callback: Callable) -> str:
            task_id = self.services.semantic_puzzle.create_synthesis_task(
                query=query,
                results=results,
                task_name=task_name
            )

            def task_progress_wrapper(task_status):
                progress_callback(task_status)

            self.services.semantic_puzzle.execute_synthesis_task(task_id, task_progress_wrapper)
            return task_id

        def on_synthesis_complete(task_id: str):
            status = self.services.semantic_puzzle.get_task_status(task_id)
            if status:
                if status.status.value == ui_resources.Strings.SYNTHESIS_STATUS_COMPLETED:
                    messagebox.showinfo(
                        ui_resources.Strings.MSG_INFO,
                        ui_resources.Strings.MSG_SYNTHESIS_COMPLETE.format(
                            dir=status.target_dir,
                            downloaded=status.downloaded_files,
                            total=status.total_files
                        )
                    )
                else:
                    messagebox.showwarning(
                        ui_resources.Strings.MSG_INFO,
                        ui_resources.Strings.MSG_SYNTHESIS_WITH_ERRORS.format(
                            downloaded=status.downloaded_files,
                            total=status.total_files,
                            errors=len(status.error_files)
                        )
                    )
                self._update_status(ui_resources.Strings.STATUS_SYNTHESIS_COMPLETE.format(name=task_name))

        def on_progress_update(task_status):
            self._update_status(ui_resources.Strings.STATUS_SYNTHESIS_PROGRESS.format(
                progress=task_status.progress,
                downloaded=task_status.downloaded_files,
                total=task_status.total_files
            ))

        def on_synthesis_error(error: Exception):
            logger.error(f"合成任务失败: {error}")
            messagebox.showerror(ui_resources.Strings.MSG_ERROR, f"合成任务失败: {error}")

        self._update_status(ui_resources.Strings.STATUS_SYNTHESIS_STARTED.format(name=task_name))

        self._executor.run_async_with_progress(
            task=synthesis_task,
            callback=on_synthesis_complete,
            progress_callback=on_progress_update,
            error_callback=on_synthesis_error
        )

    def _on_download_selected(self):
        """下载选中文件 - 使用异步执行器"""
        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_SELECT_FILES_TO_DOWNLOAD
            )
            return

        save_dir = filedialog.askdirectory(title=ui_resources.Strings.MSG_SAVE_DIR)
        if not save_dir:
            return

        selected_results = []
        for selected_id in selection:
            node_id, file_hash = selected_id.split(':', 1)
            for r in self.state.search_results:
                if r.node_id == node_id and r.file_hash == file_hash:
                    selected_results.append(r)
                    break

        def download_task() -> Tuple[int, int]:
            success_count = 0
            fail_count = 0

            for result in selected_results:
                safe_node_name = FilenameSanitizer.sanitize(result.node_name)
                safe_file_name = FilenameSanitizer.sanitize(result.file_name)
                
                save_name = f"{safe_node_name}_{safe_file_name}"
                save_name = FilenameSanitizer.sanitize(save_name)
                
                save_path = os.path.join(save_dir, save_name)
                
                try:
                    if os.path.exists(save_path):
                        base, ext = os.path.splitext(safe_file_name)
                        counter = 1
                        while os.path.exists(save_path):
                            new_name = f"{safe_node_name}_{base}_{counter}{ext}"
                            save_path = os.path.join(save_dir, new_name)
                            counter += 1
                    
                    if self.services.semantic_puzzle.request_file(result, save_path):
                        success_count += 1
                    else:
                        fail_count += 1
                except Exception as e:
                    logger.error(f"下载文件失败 {result.file_name}: {e}")
                    fail_count += 1

            return success_count, fail_count

        def on_download_complete(result: Tuple[int, int]):
            success_count, fail_count = result
            messagebox.showinfo(
                ui_resources.Strings.MSG_INFO,
                ui_resources.Strings.MSG_DOWNLOAD_COMPLETE.format(
                    success=success_count,
                    fail=fail_count
                )
            )

        self._executor.run_async(
            task=download_task,
            callback=on_download_complete
        )

    def _on_request_permission(self):
        """请求权限"""
        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_SELECT_SEARCH_RESULT
            )
            return

        node_files = {}
        for selected_id in selection:
            node_id, file_hash = selected_id.split(':', 1)
            if node_id not in node_files:
                node_files[node_id] = []
            node_files[node_id].append(file_hash)

        for node_id, file_hashes in node_files.items():
            if node_id == NODE_ID:
                continue

            result = self.services.permission.request_permission(
                target_node_id=node_id,
                requested_level=PermissionLevel.DOWNLOAD,
                file_hashes=file_hashes,
                message="请求下载权限"
            )

            if result.get('success'):
                if result.get('granted'):
                    messagebox.showinfo(
                        ui_resources.Strings.MSG_INFO,
                        ui_resources.Strings.MSG_PERMISSION_GRANTED.format(message=result.get('message'))
                    )
                elif result.get('pending'):
                    messagebox.showinfo(
                        ui_resources.Strings.MSG_INFO,
                        ui_resources.Strings.MSG_PERMISSION_PENDING
                    )
                else:
                    messagebox.showwarning(
                        ui_resources.Strings.MSG_WARNING,
                        ui_resources.Strings.MSG_PERMISSION_DENIED_MSG.format(message=result.get('message'))
                    )
            else:
                messagebox.showerror(
                    ui_resources.Strings.MSG_ERROR,
                    ui_resources.Strings.MSG_PERMISSION_REQUEST_FAILED.format(error=result.get('error'))
                )

    def _on_approve_permission(self):
        """批准权限请求"""
        selection = self.requests_tree.selection()
        if not selection:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_SELECT_PERMISSION_REQUEST
            )
            return

        request_id = selection[0]
        self.services.permission.respond_to_request(
            request_id=request_id,
            granted=True,
            granted_level=PermissionLevel.DOWNLOAD,
            message="已授权"
        )
        self._update_status(ui_resources.Strings.STATUS_PERMISSION_APPROVED)

    def _on_deny_permission(self):
        """拒绝权限请求"""
        selection = self.requests_tree.selection()
        if not selection:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_SELECT_PERMISSION_REQUEST
            )
            return

        request_id = selection[0]
        self.services.permission.respond_to_request(
            request_id=request_id,
            granted=False,
            message="已拒绝"
        )
        self._update_status(ui_resources.Strings.STATUS_PERMISSION_DENIED)

    def _on_add_sync_directory(self):
        """添加同步目录"""
        directory = filedialog.askdirectory(title=ui_resources.Strings.MSG_SELECT_SYNC_DIR)
        if directory:
            config.add_sync_directory(directory)
            self._update_status(ui_resources.Strings.STATUS_SYNC_DIR_ADDED.format(path=directory))

    def _on_remove_sync_directory(self):
        """移除同步目录"""
        selection = self.sync_listbox.curselection()
        if selection:
            directory = self.sync_listbox.get(selection[0])
            config.remove_sync_directory(directory)
            self._update_status(ui_resources.Strings.STATUS_SYNC_DIR_REMOVED.format(path=directory))

    def _on_index_selected_directory(self):
        """索引选中目录 - 使用异步执行器"""
        selection = self.sync_listbox.curselection()
        if not selection:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_SELECT_SYNC_DIR
            )
            return

        directory = self.sync_listbox.get(selection[0])
        self._update_status(ui_resources.Strings.STATUS_INDEXING.format(path=directory))

        def index_task() -> int:
            return self.services.indexer.index_directory(directory, recursive=True)

        def on_index_complete(count: int):
            self._update_status(ui_resources.Strings.STATUS_INDEX_COMPLETE.format(count=count))

        def on_index_error(error: Exception):
            logger.error(f"索引失败: {error}")
            messagebox.showerror(ui_resources.Strings.MSG_ERROR, f"索引失败: {error}")

        self._executor.run_async(
            task=index_task,
            callback=on_index_complete,
            error_callback=on_index_error
        )

    def _on_reindex_all(self):
        """重新索引所有目录"""
        if not messagebox.askyesno(
            ui_resources.Strings.MSG_CONFIRM,
            ui_resources.Strings.MSG_ADD_TRUSTED_CONFIRM
        ):
            return

        sync_dirs = config.get_sync_directories()
        if not sync_dirs:
            messagebox.showwarning(
                ui_resources.Strings.MSG_WARNING,
                ui_resources.Strings.MSG_NO_SYNC_DIRS
            )
            return

        self._update_status("正在重新索引所有目录...")

        def reindex_task() -> int:
            total = 0
            for directory in sync_dirs:
                try:
                    count = self.services.indexer.index_directory(directory, recursive=True)
                    total += count
                except Exception as e:
                    logger.error(f"索引目录失败 {directory}: {e}")
            return total

        def on_reindex_complete(total: int):
            self._update_status(ui_resources.Strings.STATUS_INDEX_COMPLETE.format(count=total))

        self._executor.run_async(
            task=reindex_task,
            callback=on_reindex_complete
        )

    def _on_save_settings(self):
        """保存设置"""
        config.set("network.discovery_port", self.discovery_port_var.get())
        config.set("network.comm_port", self.comm_port_var.get())
        config.set("permissions.allow_preview", self.allow_preview_var.get())
        config.set("permissions.require_permission_for_download", self.require_permission_var.get())

        messagebox.showinfo(
            ui_resources.Strings.MSG_INFO,
            ui_resources.Strings.MSG_SETTINGS_SAVED
        )
        self._update_status(ui_resources.Strings.STATUS_SETTINGS_SAVED)

    def _on_show_about(self):
        """显示关于对话框"""
        messagebox.showinfo(
            ui_resources.Strings.ABOUT_TITLE,
            ui_resources.Strings.ABOUT_MESSAGE.format(
                name=NODE_NAME,
                ip=LOCAL_IP,
                node_id=NODE_ID
            )
        )

    def run(self):
        """运行GUI主循环"""
        self.root.mainloop()

    def cleanup(self):
        """清理资源"""
        self.services.discovery.stop()
        self.services.communication.stop()


def create_gui_services() -> GUIServices:
    """创建GUI服务容器（工厂函数）"""
    from .discovery import DiscoveryService
    from .communication import CommunicationService
    from .permission import PermissionManager
    from .semantic_puzzle import SemanticPuzzle
    from .indexer import Indexer

    discovery = DiscoveryService()
    communication = CommunicationService()
    permission = PermissionManager(communication, discovery)
    semantic_puzzle = SemanticPuzzle(communication, discovery)
    indexer_service = Indexer()

    return GUIServices(
        discovery=discovery,
        communication=communication,
        permission=permission,
        semantic_puzzle=semantic_puzzle,
        indexer=indexer_service
    )


def main():
    """主函数"""
    root = tk.Tk()

    services = create_gui_services()
    executor = TkinterAsyncExecutor(root)

    app = MemoryNetworkGUIRefactored(root, services, executor)

    def on_closing():
        app.cleanup()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    app.run()


if __name__ == "__main__":
    main()
