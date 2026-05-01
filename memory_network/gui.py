"""
GUI界面模块
GUI Interface Module
"""

import io
import os
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
from typing import List, Optional, Dict, Any
from pathlib import Path

try:
    from PIL import Image, ImageTk
    PIL_AVAILABLE = True
except ImportError:
    PIL_AVAILABLE = False

from .config import config
from .constants import NODE_NAME, LOCAL_IP, NODE_ID
from .utils import logger
from .indexer import indexer
from .discovery import DiscoveryService, NodeInfo
from .communication import CommunicationService
from .semantic_puzzle import SemanticPuzzle, SearchResult, SynthesisTask
from .permission import PermissionManager, PermissionLevel, PermissionRequest


class MemoryNetworkGUI:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("记忆网络 - Memory Network")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 600)

        self._init_services()
        self._create_menu()
        self._create_main_layout()
        self._setup_styles()

        self._selected_results: List[SearchResult] = []
        self._preview_cache: Dict[str, Any] = {}

        self._start_services()
        self._start_update_timer()

        logger.info("GUI初始化完成")

    def _init_services(self):
        self.discovery = DiscoveryService(
            on_node_discovered=self._on_node_discovered,
            on_node_lost=self._on_node_lost
        )

        self.communication = CommunicationService()

        self.permission_manager = PermissionManager(
            self.communication, self.discovery
        )
        self.permission_manager.register_request_handler(self._on_permission_request)

        self.semantic_puzzle = SemanticPuzzle(
            self.communication, self.discovery
        )

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use('clam')

        style.configure('Title.TLabel', font=('Microsoft YaHei UI', 14, 'bold'))
        style.configure('Header.TLabel', font=('Microsoft YaHei UI', 10, 'bold'))
        style.configure('Status.TLabel', font=('Microsoft YaHei UI', 9))

        style.configure('Accent.TButton', font=('Microsoft YaHei UI', 10))
        style.configure('Danger.TButton', foreground='red', font=('Microsoft YaHei UI', 10))

    def _create_menu(self):
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="文件", menu=file_menu)
        file_menu.add_command(label="添加同步目录", command=self._add_sync_directory)
        file_menu.add_separator()
        file_menu.add_command(label="退出", command=self.root.quit)

        edit_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="编辑", menu=edit_menu)
        edit_menu.add_command(label="重新索引", command=self._reindex_all)

        view_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="视图", menu=view_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="帮助", menu=help_menu)
        help_menu.add_command(label="关于", command=self._show_about)

    def _create_main_layout(self):
        self.main_frame = ttk.Frame(self.root)
        self.main_frame.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        self._create_top_status()

        self.paned_window = ttk.PanedWindow(self.main_frame, orient=tk.HORIZONTAL)
        self.paned_window.pack(fill=tk.BOTH, expand=True)

        self._create_left_panel()
        self._create_right_panel()

        self._create_bottom_status()

    def _create_top_status(self):
        top_frame = ttk.Frame(self.main_frame)
        top_frame.pack(fill=tk.X, pady=(0, 5))

        node_info_frame = ttk.LabelFrame(top_frame, text="节点信息", padding=5)
        node_info_frame.pack(side=tk.LEFT, fill=tk.X, expand=True)

        ttk.Label(node_info_frame, text=f"节点名称: {NODE_NAME}", style='Status.TLabel').pack(side=tk.LEFT, padx=10)
        ttk.Label(node_info_frame, text=f"IP地址: {LOCAL_IP}", style='Status.TLabel').pack(side=tk.LEFT, padx=10)
        ttk.Label(node_info_frame, text=f"节点ID: {NODE_ID[:8]}...", style='Status.TLabel').pack(side=tk.LEFT, padx=10)

        stats_frame = ttk.LabelFrame(top_frame, text="统计", padding=5)
        stats_frame.pack(side=tk.RIGHT, fill=tk.X)

        self.stats_label = ttk.Label(stats_frame, text="文件: 0 | 图片: 0 | 文档: 0", style='Status.TLabel')
        self.stats_label.pack(side=tk.LEFT, padx=10)

    def _create_left_panel(self):
        left_frame = ttk.Frame(self.paned_window, width=300)
        self.paned_window.add(left_frame, weight=1)

        nodes_frame = ttk.LabelFrame(left_frame, text="在线节点", padding=5)
        nodes_frame.pack(fill=tk.BOTH, expand=True)

        columns = ('name', 'ip', 'status')
        self.nodes_tree = ttk.Treeview(nodes_frame, columns=columns, show='headings', height=10)
        self.nodes_tree.heading('name', text='节点名称')
        self.nodes_tree.heading('ip', text='IP地址')
        self.nodes_tree.heading('status', text='状态')
        self.nodes_tree.column('name', width=100)
        self.nodes_tree.column('ip', width=120)
        self.nodes_tree.column('status', width=60)

        nodes_scroll = ttk.Scrollbar(nodes_frame, orient=tk.VERTICAL, command=self.nodes_tree.yview)
        self.nodes_tree.configure(yscrollcommand=nodes_scroll.set)

        self.nodes_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        nodes_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        sync_frame = ttk.LabelFrame(left_frame, text="同步目录", padding=5)
        sync_frame.pack(fill=tk.X, pady=(10, 0))

        self.sync_listbox = tk.Listbox(sync_frame, height=4)
        self.sync_listbox.pack(fill=tk.X, pady=5)

        btn_frame = ttk.Frame(sync_frame)
        btn_frame.pack(fill=tk.X)
        ttk.Button(btn_frame, text="添加", command=self._add_sync_directory).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="移除", command=self._remove_sync_directory).pack(side=tk.LEFT, padx=2)
        ttk.Button(btn_frame, text="索引", command=self._index_selected_directory).pack(side=tk.LEFT, padx=2)

        tasks_frame = ttk.LabelFrame(left_frame, text="合成任务", padding=5)
        tasks_frame.pack(fill=tk.BOTH, expand=True, pady=(10, 0))

        columns = ('query', 'status', 'progress')
        self.tasks_tree = ttk.Treeview(tasks_frame, columns=columns, show='headings', height=5)
        self.tasks_tree.heading('query', text='查询')
        self.tasks_tree.heading('status', text='状态')
        self.tasks_tree.heading('progress', text='进度')
        self.tasks_tree.column('query', width=100)
        self.tasks_tree.column('status', width=60)
        self.tasks_tree.column('progress', width=60)
        self.tasks_tree.pack(fill=tk.BOTH, expand=True)

    def _create_right_panel(self):
        right_frame = ttk.Frame(self.paned_window)
        self.paned_window.add(right_frame, weight=3)

        self.notebook = ttk.Notebook(right_frame)
        self.notebook.pack(fill=tk.BOTH, expand=True)

        self._create_search_tab()
        self._create_synthesis_tab()
        self._create_permissions_tab()
        self._create_settings_tab()

    def _create_search_tab(self):
        search_frame = ttk.Frame(self.notebook)
        self.notebook.add(search_frame, text="搜索")

        search_top = ttk.Frame(search_frame)
        search_top.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(search_top, text="搜索:").pack(side=tk.LEFT, padx=5)
        self.search_entry = ttk.Entry(search_top, width=40)
        self.search_entry.pack(side=tk.LEFT, padx=5)
        self.search_entry.bind('<Return>', lambda e: self._perform_search())

        ttk.Label(search_top, text="类型:").pack(side=tk.LEFT, padx=5)
        self.search_type_var = tk.StringVar(value="all")
        type_combo = ttk.Combobox(search_top, textvariable=self.search_type_var, width=10, state='readonly')
        type_combo['values'] = ('all', 'image', 'document')
        type_combo.pack(side=tk.LEFT, padx=5)

        self.include_local_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(search_top, text="包含本地", variable=self.include_local_var).pack(side=tk.LEFT, padx=5)

        ttk.Button(search_top, text="搜索", command=self._perform_search, style='Accent.TButton').pack(side=tk.LEFT, padx=10)

        results_paned = ttk.PanedWindow(search_frame, orient=tk.VERTICAL)
        results_paned.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        results_frame = ttk.LabelFrame(results_paned, text="搜索结果", padding=5)
        results_paned.add(results_frame, weight=2)

        columns = ('name', 'type', 'size', 'node', 'ip')
        self.results_tree = ttk.Treeview(results_frame, columns=columns, show='headings', height=10)
        self.results_tree.heading('name', text='文件名')
        self.results_tree.heading('type', text='类型')
        self.results_tree.heading('size', text='大小')
        self.results_tree.heading('node', text='节点')
        self.results_tree.heading('ip', text='IP')
        self.results_tree.column('name', width=200)
        self.results_tree.column('type', width=80)
        self.results_tree.column('size', width=80)
        self.results_tree.column('node', width=100)
        self.results_tree.column('ip', width=120)

        results_scroll = ttk.Scrollbar(results_frame, orient=tk.VERTICAL, command=self.results_tree.yview)
        self.results_tree.configure(yscrollcommand=results_scroll.set)

        self.results_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        results_scroll.pack(side=tk.RIGHT, fill=tk.Y)

        self.results_tree.bind('<<TreeviewSelect>>', self._on_result_selected)
        self.results_tree.bind('<Double-1>', self._on_result_double_click)

        preview_frame = ttk.LabelFrame(results_paned, text="预览", padding=5)
        results_paned.add(preview_frame, weight=1)

        self.preview_canvas = tk.Canvas(preview_frame, bg='white', width=200, height=150)
        self.preview_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=5, pady=5)

        preview_info_frame = ttk.Frame(preview_frame)
        preview_info_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=5)

        self.preview_info_label = ttk.Label(preview_info_frame, text="选择一个文件查看详情", justify=tk.LEFT)
        self.preview_info_label.pack(anchor=tk.NW)

        btn_frame = ttk.Frame(search_frame)
        btn_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Button(btn_frame, text="添加到合成", command=self._add_to_synthesis).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="下载", command=self._download_selected).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="请求权限", command=self._request_permission).pack(side=tk.LEFT, padx=5)

    def _create_synthesis_tab(self):
        synthesis_frame = ttk.Frame(self.notebook)
        self.notebook.add(synthesis_frame, text="语义拼图")

        top_frame = ttk.LabelFrame(synthesis_frame, text="待合成文件", padding=5)
        top_frame.pack(fill=tk.X, pady=5, padx=5)

        columns = ('name', 'node', 'ip')
        self.synthesis_tree = ttk.Treeview(top_frame, columns=columns, show='headings', height=6)
        self.synthesis_tree.heading('name', text='文件名')
        self.synthesis_tree.heading('node', text='节点')
        self.synthesis_tree.heading('ip', text='IP')
        self.synthesis_tree.column('name', width=300)
        self.synthesis_tree.column('node', width=150)
        self.synthesis_tree.column('ip', width=150)
        self.synthesis_tree.pack(fill=tk.X, pady=5)

        btn_frame = ttk.Frame(top_frame)
        btn_frame.pack(fill=tk.X)
        ttk.Button(btn_frame, text="移除选中", command=self._remove_from_synthesis).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="清空列表", command=self._clear_synthesis_list).pack(side=tk.LEFT, padx=5)

        action_frame = ttk.LabelFrame(synthesis_frame, text="合成操作", padding=5)
        action_frame.pack(fill=tk.X, pady=5, padx=5)

        ttk.Label(action_frame, text="任务名称:").pack(side=tk.LEFT, padx=5)
        self.task_name_entry = ttk.Entry(action_frame, width=30)
        self.task_name_entry.pack(side=tk.LEFT, padx=5)

        ttk.Button(action_frame, text="开始合成", command=self._start_synthesis, style='Accent.TButton').pack(side=tk.LEFT, padx=20)

        history_frame = ttk.LabelFrame(synthesis_frame, text="合成历史", padding=5)
        history_frame.pack(fill=tk.BOTH, expand=True, pady=5, padx=5)

        columns = ('task', 'status', 'progress', 'total', 'downloaded', 'errors')
        self.history_tree = ttk.Treeview(history_frame, columns=columns, show='headings', height=8)
        self.history_tree.heading('task', text='任务')
        self.history_tree.heading('status', text='状态')
        self.history_tree.heading('progress', text='进度')
        self.history_tree.heading('total', text='总数')
        self.history_tree.heading('downloaded', text='已下载')
        self.history_tree.heading('errors', text='错误')
        self.history_tree.column('task', width=200)
        self.history_tree.column('status', width=80)
        self.history_tree.column('progress', width=60)
        self.history_tree.column('total', width=60)
        self.history_tree.column('downloaded', width=60)
        self.history_tree.column('errors', width=60)
        self.history_tree.pack(fill=tk.BOTH, expand=True)

    def _create_permissions_tab(self):
        permissions_frame = ttk.Frame(self.notebook)
        self.notebook.add(permissions_frame, text="权限管理")

        requests_frame = ttk.LabelFrame(permissions_frame, text="待处理请求", padding=5)
        requests_frame.pack(fill=tk.X, pady=5, padx=5)

        columns = ('requester', 'ip', 'level', 'files', 'message', 'time')
        self.requests_tree = ttk.Treeview(requests_frame, columns=columns, show='headings', height=5)
        self.requests_tree.heading('requester', text='请求者')
        self.requests_tree.heading('ip', text='IP')
        self.requests_tree.heading('level', text='请求权限')
        self.requests_tree.heading('files', text='文件数')
        self.requests_tree.heading('message', text='消息')
        self.requests_tree.heading('time', text='时间')
        self.requests_tree.column('requester', width=120)
        self.requests_tree.column('ip', width=120)
        self.requests_tree.column('level', width=80)
        self.requests_tree.column('files', width=60)
        self.requests_tree.column('message', width=200)
        self.requests_tree.column('time', width=120)
        self.requests_tree.pack(fill=tk.X, pady=5)

        btn_frame = ttk.Frame(requests_frame)
        btn_frame.pack(fill=tk.X)
        ttk.Button(btn_frame, text="允许", command=self._approve_permission).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame, text="拒绝", command=self._deny_permission, style='Danger.TButton').pack(side=tk.LEFT, padx=5)

        trusted_frame = ttk.LabelFrame(permissions_frame, text="信任节点", padding=5)
        trusted_frame.pack(fill=tk.BOTH, expand=True, pady=5, padx=5)

        columns = ('node_name', 'node_id', 'ip')
        self.trusted_tree = ttk.Treeview(trusted_frame, columns=columns, show='headings', height=8)
        self.trusted_tree.heading('node_name', text='节点名称')
        self.trusted_tree.heading('node_id', text='节点ID')
        self.trusted_tree.heading('ip', text='IP地址')
        self.trusted_tree.column('node_name', width=150)
        self.trusted_tree.column('node_id', width=250)
        self.trusted_tree.column('ip', width=120)
        self.trusted_tree.pack(fill=tk.BOTH, expand=True)

        btn_frame2 = ttk.Frame(trusted_frame)
        btn_frame2.pack(fill=tk.X)
        ttk.Button(btn_frame2, text="添加信任", command=self._add_trusted_node).pack(side=tk.LEFT, padx=5)
        ttk.Button(btn_frame2, text="移除信任", command=self._remove_trusted_node, style='Danger.TButton').pack(side=tk.LEFT, padx=5)

    def _create_settings_tab(self):
        settings_frame = ttk.Frame(self.notebook)
        self.notebook.add(settings_frame, text="设置")

        network_frame = ttk.LabelFrame(settings_frame, text="网络设置", padding=10)
        network_frame.pack(fill=tk.X, pady=10, padx=10)

        ttk.Label(network_frame, text="发现端口:").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.discovery_port_var = tk.IntVar(value=config.get("network.discovery_port", 5555))
        ttk.Spinbox(network_frame, from_=1024, to=65535, textvariable=self.discovery_port_var, width=10).grid(row=0, column=1, sticky=tk.W, pady=5)

        ttk.Label(network_frame, text="通信端口:").grid(row=1, column=0, sticky=tk.W, pady=5)
        self.comm_port_var = tk.IntVar(value=config.get("network.comm_port", 5556))
        ttk.Spinbox(network_frame, from_=1024, to=65535, textvariable=self.comm_port_var, width=10).grid(row=1, column=1, sticky=tk.W, pady=5)

        permissions_frame = ttk.LabelFrame(settings_frame, text="权限设置", padding=10)
        permissions_frame.pack(fill=tk.X, pady=10, padx=10)

        self.allow_preview_var = tk.BooleanVar(value=config.get("permissions.allow_preview", True))
        ttk.Checkbutton(permissions_frame, text="允许其他节点预览图片", variable=self.allow_preview_var).pack(anchor=tk.W, pady=5)

        self.require_permission_var = tk.BooleanVar(value=config.get("permissions.require_permission_for_download", True))
        ttk.Checkbutton(permissions_frame, text="下载需要权限确认", variable=self.require_permission_var).pack(anchor=tk.W, pady=5)

        storage_frame = ttk.LabelFrame(settings_frame, text="存储设置", padding=10)
        storage_frame.pack(fill=tk.X, pady=10, padx=10)

        ttk.Label(storage_frame, text="最大缓存大小 (MB):").grid(row=0, column=0, sticky=tk.W, pady=5)
        self.cache_size_var = tk.IntVar(value=config.get("storage.max_cache_size", 1024))
        ttk.Spinbox(storage_frame, from_=100, to=10000, textvariable=self.cache_size_var, width=10).grid(row=0, column=1, sticky=tk.W, pady=5)

        btn_frame = ttk.Frame(settings_frame)
        btn_frame.pack(fill=tk.X, pady=20, padx=10)
        ttk.Button(btn_frame, text="保存设置", command=self._save_settings, style='Accent.TButton').pack(side=tk.RIGHT, padx=5)

    def _create_bottom_status(self):
        self.status_bar = ttk.Frame(self.main_frame)
        self.status_bar.pack(fill=tk.X, pady=(5, 0))

        self.status_label = ttk.Label(self.status_bar, text="就绪", style='Status.TLabel', relief=tk.SUNKEN, anchor=tk.W)
        self.status_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

        self.online_count_label = ttk.Label(self.status_bar, text="在线节点: 0", style='Status.TLabel', relief=tk.SUNKEN, anchor=tk.E, width=15)
        self.online_count_label.pack(side=tk.RIGHT)

    def _start_services(self):
        try:
            self.discovery.start()
            self.communication.start()
            self._update_status("服务已启动")
        except Exception as e:
            logger.error(f"启动服务失败: {e}")
            messagebox.showerror("错误", f"启动服务失败: {e}")

    def _stop_services(self):
        self.discovery.stop()
        self.communication.stop()

    def _start_update_timer(self):
        self._update_ui()
        self.root.after(1000, self._start_update_timer)

    def _update_ui(self):
        try:
            self._update_node_list()
            self._update_stats()
            self._update_sync_list()
            self._update_permission_requests()
            self._update_tasks()
        except Exception as e:
            logger.debug(f"UI更新错误: {e}")

    def _update_node_list(self):
        for item in self.nodes_tree.get_children():
            self.nodes_tree.delete(item)

        online_nodes = self.discovery.get_online_nodes()
        for node in online_nodes:
            self.nodes_tree.insert('', tk.END, values=(
                node.node_name,
                node.ip,
                "在线" if node.is_online else "离线"
            ), iid=node.node_id)

        self.online_count_label.config(text=f"在线节点: {len(online_nodes)}")

    def _update_stats(self):
        stats = indexer.get_statistics()
        self.stats_label.config(
            text=f"文件: {stats['total_files']} | 图片: {stats['total_images']} | 文档: {stats['total_documents']} | 大小: {stats['total_size_mb']} MB"
        )

    def _update_sync_list(self):
        current_items = self.sync_listbox.get(0, tk.END)
        sync_dirs = config.get_sync_directories()

        if set(current_items) != set(sync_dirs):
            self.sync_listbox.delete(0, tk.END)
            for d in sync_dirs:
                self.sync_listbox.insert(tk.END, d)

    def _update_permission_requests(self):
        for item in self.requests_tree.get_children():
            self.requests_tree.delete(item)

        requests = self.permission_manager.get_pending_requests()
        for req in requests:
            self.requests_tree.insert('', tk.END, values=(
                req['requester_node_name'],
                req['requester_ip'],
                req['requested_level'],
                len(req['file_hashes']),
                req['message'][:30],
                req['created_time'][:19]
            ), iid=req['request_id'])

    def _update_tasks(self):
        for item in self.history_tree.get_children():
            self.history_tree.delete(item)

        tasks = self.semantic_puzzle.list_active_tasks()
        for task in tasks:
            self.history_tree.insert('', tk.END, values=(
                task['query'][:30],
                task['status'],
                f"{task['progress']:.1f}%",
                task['total_files'],
                task.get('downloaded_files', 0),
                len(task.get('error_files', []))
            ), iid=task['task_id'])

    def _update_status(self, message: str):
        self.status_label.config(text=message)

    def _on_node_discovered(self, node: NodeInfo):
        logger.info(f"发现新节点: {node.node_name} ({node.ip})")
        self._update_status(f"发现新节点: {node.node_name}")

    def _on_node_lost(self, node: NodeInfo):
        logger.info(f"节点离线: {node.node_name} ({node.ip})")
        self._update_status(f"节点离线: {node.node_name}")

    def _on_permission_request(self, request: PermissionRequest):
        logger.info(f"收到权限请求: {request.requester_node_name}")
        self._update_status(f"收到权限请求: {request.requester_node_name}")

    def _perform_search(self):
        query = self.search_entry.get().strip()
        if not query:
            messagebox.showwarning("警告", "请输入搜索关键词")
            return

        self._update_status(f"正在搜索: {query}...")

        def search_thread():
            try:
                file_type = self.search_type_var.get()
                if file_type == "all":
                    file_type = None

                include_local = self.include_local_var.get()

                results = self.semantic_puzzle.search_network(
                    query=query,
                    file_type=file_type,
                    include_local=include_local
                )

                self._search_results = results

                self.root.after(0, lambda: self._display_search_results(results, query))
            except Exception as e:
                logger.error(f"搜索失败: {e}")
                self.root.after(0, lambda: messagebox.showerror("错误", f"搜索失败: {e}"))

        threading.Thread(target=search_thread, daemon=True).start()

    def _display_search_results(self, results: List[SearchResult], query: str):
        for item in self.results_tree.get_children():
            self.results_tree.delete(item)

        self._search_results = results

        for result in results:
            file_type = "图片" if result.is_image else ("文档" if result.is_document else "其他")
            size_mb = result.file_size / (1024 * 1024) if result.file_size > 0 else 0
            size_str = f"{size_mb:.2f} MB" if size_mb > 1 else f"{result.file_size / 1024:.2f} KB"

            self.results_tree.insert('', tk.END, values=(
                result.file_name,
                file_type,
                size_str,
                result.node_name,
                result.node_ip
            ), iid=f"{result.node_id}:{result.file_hash}")

        self._update_status(f"搜索完成: 找到 {len(results)} 个结果")

    def _on_result_selected(self, event):
        selection = self.results_tree.selection()
        if not selection:
            return

        selected_id = selection[0]
        node_id, file_hash = selected_id.split(':', 1)

        result = None
        for r in getattr(self, '_search_results', []):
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

    def _load_preview(self, result: SearchResult):
        cache_key = f"{result.node_id}:{result.file_hash}"

        if cache_key in self._preview_cache:
            self._display_preview_image(self._preview_cache[cache_key])
            return

        def load_thread():
            try:
                preview_data = self.semantic_puzzle.request_preview(result)
                if preview_data:
                    self._preview_cache[cache_key] = preview_data
                    self.root.after(0, lambda: self._display_preview_image(preview_data))
                else:
                    self.root.after(0, lambda: self._clear_preview())
            except Exception as e:
                logger.error(f"加载预览失败: {e}")

        threading.Thread(target=load_thread, daemon=True).start()

    def _display_preview_image(self, data: bytes):
        if not PIL_AVAILABLE:
            return

        try:
            image = Image.open(io.BytesIO(data))
            image.thumbnail((200, 150), Image.Resampling.LANCZOS)

            self._preview_photo = ImageTk.PhotoImage(image)
            self.preview_canvas.delete("all")
            canvas_width = self.preview_canvas.winfo_width()
            canvas_height = self.preview_canvas.winfo_height()

            x = (canvas_width - image.width) // 2 if canvas_width > image.width else 0
            y = (canvas_height - image.height) // 2 if canvas_height > image.height else 0

            self.preview_canvas.create_image(x, y, anchor=tk.NW, image=self._preview_photo)
        except Exception as e:
            logger.error(f"显示预览图片失败: {e}")

    def _clear_preview(self):
        self.preview_canvas.delete("all")
        self.preview_info_label.config(text="无法加载预览")

    def _on_result_double_click(self, event):
        pass

    def _add_to_synthesis(self):
        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择搜索结果")
            return

        added_count = 0
        for selected_id in selection:
            node_id, file_hash = selected_id.split(':', 1)

            if selected_id in [s[0] for s in getattr(self, '_synthesis_list', [])]:
                continue

            result = None
            for r in getattr(self, '_search_results', []):
                if r.node_id == node_id and r.file_hash == file_hash:
                    result = r
                    break

            if result:
                if not hasattr(self, '_synthesis_list'):
                    self._synthesis_list = []
                self._synthesis_list.append((selected_id, result))

                self.synthesis_tree.insert('', tk.END, values=(
                    result.file_name,
                    result.node_name,
                    result.node_ip
                ), iid=selected_id)
                added_count += 1

        if added_count > 0:
            self._update_status(f"已添加 {added_count} 个文件到合成列表")

    def _remove_from_synthesis(self):
        selection = self.synthesis_tree.selection()
        for item in selection:
            self.synthesis_tree.delete(item)
            if hasattr(self, '_synthesis_list'):
                self._synthesis_list = [s for s in self._synthesis_list if s[0] != item]

    def _clear_synthesis_list(self):
        self.synthesis_tree.delete(*self.synthesis_tree.get_children())
        if hasattr(self, '_synthesis_list'):
            self._synthesis_list.clear()

    def _start_synthesis(self):
        if not hasattr(self, '_synthesis_list') or not self._synthesis_list:
            messagebox.showwarning("警告", "合成列表为空，请先添加文件")
            return

        task_name = self.task_name_entry.get().strip()
        if not task_name:
            task_name = f"合成任务_{len(self._synthesis_list)}_files"

        results = [s[1] for s in self._synthesis_list]
        query = self.search_entry.get() or "手动选择"

        def task_callback(task_status):
            self.root.after(0, lambda: self._update_status(
                f"合成进度: {task_status.progress:.1f}% ({task_status.downloaded_files}/{task_status.total_files})"
            ))

        def synthesis_thread():
            try:
                task_id = self.semantic_puzzle.create_synthesis_task(
                    query=query,
                    results=results,
                    task_name=task_name
                )

                self.root.after(0, lambda: self._update_status(f"开始合成任务: {task_name}"))

                self.semantic_puzzle.execute_synthesis_task(task_id, task_callback)

                status = self.semantic_puzzle.get_task_status(task_id)
                if status:
                    if status['status'] == 'completed':
                        self.root.after(0, lambda: messagebox.showinfo(
                            "完成",
                            f"合成任务完成!\n目标目录: {status['target_dir']}\n下载: {status['downloaded_files']}/{status['total_files']}"
                        ))
                    else:
                        self.root.after(0, lambda: messagebox.showwarning(
                            "完成（有错误）",
                            f"合成完成但有错误\n下载: {status['downloaded_files']}/{status['total_files']}\n错误: {len(status['error_files'])}"
                        ))

                    self.root.after(0, lambda: self._update_status(f"合成任务完成: {task_name}"))

            except Exception as e:
                logger.error(f"合成任务失败: {e}")
                self.root.after(0, lambda: messagebox.showerror("错误", f"合成任务失败: {e}"))

        threading.Thread(target=synthesis_thread, daemon=True).start()

    def _download_selected(self):
        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择要下载的文件")
            return

        save_dir = filedialog.askdirectory(title="选择保存目录")
        if not save_dir:
            return

        def download_thread():
            success_count = 0
            fail_count = 0

            for selected_id in selection:
                node_id, file_hash = selected_id.split(':', 1)

                result = None
                for r in getattr(self, '_search_results', []):
                    if r.node_id == node_id and r.file_hash == file_hash:
                        result = r
                        break

                if result:
                    save_path = os.path.join(save_dir, f"{result.node_name}_{result.file_name}")
                    if self.semantic_puzzle.request_file(result, save_path):
                        success_count += 1
                    else:
                        fail_count += 1

            self.root.after(0, lambda: messagebox.showinfo(
                "下载完成",
                f"成功: {success_count}\n失败: {fail_count}"
            ))

        threading.Thread(target=download_thread, daemon=True).start()

    def _request_permission(self):
        selection = self.results_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择文件")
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

            result = self.permission_manager.request_permission(
                target_node_id=node_id,
                requested_level=PermissionLevel.DOWNLOAD,
                file_hashes=file_hashes,
                message="请求下载权限"
            )

            if result.get('success'):
                if result.get('granted'):
                    messagebox.showinfo("权限", f"节点已授权: {result.get('message')}")
                elif result.get('pending'):
                    messagebox.showinfo("权限", "权限请求已发送，等待对方确认")
                else:
                    messagebox.showwarning("权限", f"权限被拒绝: {result.get('message')}")
            else:
                messagebox.showerror("错误", f"发送权限请求失败: {result.get('error')}")

    def _approve_permission(self):
        selection = self.requests_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择请求")
            return

        request_id = selection[0]
        self.permission_manager.respond_to_request(
            request_id=request_id,
            granted=True,
            granted_level=PermissionLevel.DOWNLOAD,
            message="已授权"
        )
        self._update_status("已批准权限请求")

    def _deny_permission(self):
        selection = self.requests_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择请求")
            return

        request_id = selection[0]
        self.permission_manager.respond_to_request(
            request_id=request_id,
            granted=False,
            message="已拒绝"
        )
        self._update_status("已拒绝权限请求")

    def _add_trusted_node(self):
        selection = self.nodes_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先从节点列表选择节点")
            return

        node_id = selection[0]
        self.permission_manager.add_trusted_node(node_id)
        self._update_trusted_nodes()
        self._update_status(f"已添加信任节点")

    def _remove_trusted_node(self):
        selection = self.trusted_tree.selection()
        if not selection:
            messagebox.showwarning("警告", "请先选择信任节点")
            return

        node_id = selection[0]
        self.permission_manager.remove_trusted_node(node_id)
        self._update_trusted_nodes()
        self._update_status(f"已移除信任节点")

    def _update_trusted_nodes(self):
        for item in self.trusted_tree.get_children():
            self.trusted_tree.delete(item)

        trusted_node_ids = self.permission_manager.get_trusted_nodes()
        online_nodes = {n.node_id: n for n in self.discovery.get_online_nodes()}

        for node_id in trusted_node_ids:
            node = online_nodes.get(node_id)
            self.trusted_tree.insert('', tk.END, values=(
                node.node_name if node else "Unknown",
                node_id,
                node.ip if node else "N/A"
            ), iid=node_id)

    def _add_sync_directory(self):
        directory = filedialog.askdirectory(title="选择要同步的目录")
        if directory:
            config.add_sync_directory(directory)
            self._update_status(f"已添加同步目录: {directory}")

    def _remove_sync_directory(self):
        selection = self.sync_listbox.curselection()
        if selection:
            directory = self.sync_listbox.get(selection[0])
            config.remove_sync_directory(directory)
            self._update_status(f"已移除同步目录: {directory}")

    def _index_selected_directory(self):
        selection = self.sync_listbox.curselection()
        if not selection:
            messagebox.showwarning("警告", "请先选择同步目录")
            return

        directory = self.sync_listbox.get(selection[0])
        self._update_status(f"正在索引目录: {directory}...")

        def index_thread():
            try:
                count = indexer.index_directory(directory, recursive=True)
                self.root.after(0, lambda: self._update_status(f"索引完成: 索引了 {count} 个文件"))
            except Exception as e:
                logger.error(f"索引失败: {e}")
                self.root.after(0, lambda: messagebox.showerror("错误", f"索引失败: {e}"))

        threading.Thread(target=index_thread, daemon=True).start()

    def _reindex_all(self):
        if not messagebox.askyesno("确认", "确定要重新索引所有同步目录吗？这可能需要一些时间。"):
            return

        sync_dirs = config.get_sync_directories()
        if not sync_dirs:
            messagebox.showwarning("警告", "没有配置同步目录")
            return

        self._update_status("正在重新索引所有目录...")

        def reindex_thread():
            total = 0
            for directory in sync_dirs:
                try:
                    count = indexer.index_directory(directory, recursive=True)
                    total += count
                except Exception as e:
                    logger.error(f"索引目录失败 {directory}: {e}")

            self.root.after(0, lambda: self._update_status(f"重新索引完成: 共索引 {total} 个文件"))

        threading.Thread(target=reindex_thread, daemon=True).start()

    def _save_settings(self):
        config.set("network.discovery_port", self.discovery_port_var.get())
        config.set("network.comm_port", self.comm_port_var.get())
        config.set("permissions.allow_preview", self.allow_preview_var.get())
        config.set("permissions.require_permission_for_download", self.require_permission_var.get())
        config.set("storage.max_cache_size", self.cache_size_var.get())

        messagebox.showinfo("保存", "设置已保存，部分设置需要重启程序生效")
        self._update_status("设置已保存")

    def _show_about(self):
        messagebox.showinfo(
            "关于记忆网络",
            f"记忆网络 - Memory Network v1.0.0\n\n"
            f"一个基于P2P技术的局域网分布式桌面应用\n"
            f"用于家庭或小型团队中的照片、文档等数字资产管理\n\n"
            f"节点名称: {NODE_NAME}\n"
            f"IP地址: {LOCAL_IP}\n"
            f"节点ID: {NODE_ID}"
        )

    def run(self):
        self.root.mainloop()

    def cleanup(self):
        self._stop_services()


def main():
    root = tk.Tk()
    app = MemoryNetworkGUI(root)

    def on_closing():
        app.cleanup()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_closing)
    app.run()


if __name__ == "__main__":
    main()
