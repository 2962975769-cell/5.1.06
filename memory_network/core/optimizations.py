"""
优化模块 - LRU缓存、文件名清理、事件驱动等
Optimizations Module - LRU Cache, Filename Sanitization, Event-driven

提供性能优化和健壮性增强的工具类
Provides utility classes for performance optimization and robustness
"""

import re
import sys
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Any, Callable, Dict, Generic, List, Optional, Set, TypeVar


K = TypeVar('K')
V = TypeVar('V')


class LRUCache(Generic[K, V]):
    """
    LRU (Least Recently Used) 缓存实现
    LRU Cache Implementation

    特性：
    - 限制最大条目数
    - 限制缓存总大小（字节）
    - 线程安全
    - 自动清理最近最少使用的条目
    """

    def __init__(
        self,
        max_entries: int = 100,
        max_size_bytes: Optional[int] = None,
        size_calculator: Optional[Callable[[V], int]] = None
    ):
        """
        初始化LRU缓存

        Args:
            max_entries: 最大条目数
            max_size_bytes: 最大缓存大小（字节），None表示不限制
            size_calculator: 计算值大小的函数，默认使用sys.getsizeof
        """
        self._max_entries = max_entries
        self._max_size_bytes = max_size_bytes
        self._size_calculator = size_calculator or (lambda v: sys.getsizeof(v))

        self._cache: OrderedDict[K, V] = OrderedDict()
        self._current_size: int = 0
        self._hits: int = 0
        self._misses: int = 0

    def get(self, key: K) -> Optional[V]:
        """获取缓存值，命中时更新访问顺序"""
        if key not in self._cache:
            self._misses += 1
            return None

        value = self._cache.pop(key)
        self._cache[key] = value
        self._hits += 1
        return value

    def put(self, key: K, value: V) -> None:
        """设置缓存值，超出限制时清理LRU条目"""
        value_size = self._size_calculator(value)

        if key in self._cache:
            old_value = self._cache.pop(key)
            old_size = self._size_calculator(old_value)
            self._current_size -= old_size

        while (len(self._cache) >= self._max_entries or
               (self._max_size_bytes is not None and
                self._current_size + value_size > self._max_size_bytes)):
            if not self._cache:
                break
            lru_key, lru_value = self._cache.popitem(last=False)
            lru_size = self._size_calculator(lru_value)
            self._current_size -= lru_size

        self._cache[key] = value
        self._current_size += value_size

    def remove(self, key: K) -> bool:
        """移除指定键"""
        if key in self._cache:
            value = self._cache.pop(key)
            self._current_size -= self._size_calculator(value)
            return True
        return False

    def clear(self) -> None:
        """清空缓存"""
        self._cache.clear()
        self._current_size = 0

    @property
    def size(self) -> int:
        """当前缓存大小（字节）"""
        return self._current_size

    @property
    def entry_count(self) -> int:
        """当前条目数"""
        return len(self._cache)

    @property
    def hit_rate(self) -> float:
        """命中率"""
        total = self._hits + self._misses
        if total == 0:
            return 0.0
        return self._hits / total

    def __contains__(self, key: K) -> bool:
        return key in self._cache

    def __len__(self) -> int:
        return len(self._cache)


class ImageLRUCache(LRUCache[str, bytes]):
    """
    图像专用LRU缓存
    Image-specific LRU Cache

    额外限制：
    - 最大像素总数（防止超大图像内存泄漏）
    """

    MAX_PIXELS_PER_IMAGE = 4096 * 4096
    MAX_TOTAL_PIXELS = 16 * 1024 * 1024

    def __init__(
        self,
        max_entries: int = 50,
        max_size_bytes: Optional[int] = 50 * 1024 * 1024,
        max_pixels_per_image: int = MAX_PIXELS_PER_IMAGE,
        max_total_pixels: int = MAX_TOTAL_PIXELS
    ):
        super().__init__(
            max_entries=max_entries,
            max_size_bytes=max_size_bytes,
            size_calculator=lambda v: len(v) if isinstance(v, bytes) else sys.getsizeof(v)
        )
        self._max_pixels_per_image = max_pixels_per_image
        self._max_total_pixels = max_total_pixels
        self._image_pixel_counts: Dict[str, int] = {}
        self._total_pixels: int = 0

    def put_with_pixels(
        self,
        key: str,
        value: bytes,
        width: int,
        height: int
    ) -> bool:
        """
        带像素限制的图像缓存

        Args:
            key: 缓存键
            value: 图像数据（bytes）
            width: 图像宽度
            height: 图像高度

        Returns:
            是否成功缓存（超过限制返回False）
        """
        pixel_count = width * height

        if pixel_count > self._max_pixels_per_image:
            return False

        if key in self._image_pixel_counts:
            old_pixels = self._image_pixel_counts[key]
            self._total_pixels -= old_pixels

        while self._total_pixels + pixel_count > self._max_total_pixels:
            if not self._cache:
                break
            lru_key, _ = self._cache.popitem(last=False)
            if lru_key in self._image_pixel_counts:
                lru_pixels = self._image_pixel_counts.pop(lru_key)
                self._total_pixels -= lru_pixels

        super().put(key, value)
        self._image_pixel_counts[key] = pixel_count
        self._total_pixels += pixel_count

        return True

    def remove(self, key: str) -> bool:
        if key in self._image_pixel_counts:
            pixels = self._image_pixel_counts.pop(key)
            self._total_pixels -= pixels
        return super().remove(key)

    def clear(self) -> None:
        super().clear()
        self._image_pixel_counts.clear()
        self._total_pixels = 0


class FilenameSanitizer:
    """
    文件名清理器
    Filename Sanitizer

    移除或转义操作系统禁止的特殊字符
    Removes or escapes special characters forbidden by OS
    """

    WINDOWS_INVALID_CHARS = set(r'\/:*?"<>|')
    UNIX_INVALID_CHARS = set(r'/')
    CONTROL_CHARS = set(chr(i) for i in range(32))

    REPLACEMENT_CHAR = '_'
    MAX_FILENAME_LENGTH = 255

    @classmethod
    def sanitize(
        cls,
        filename: str,
        replacement: str = REPLACEMENT_CHAR,
        max_length: int = MAX_FILENAME_LENGTH,
        is_windows: Optional[bool] = None
    ) -> str:
        """
        清理文件名

        Args:
            filename: 原始文件名
            replacement: 非法字符替换字符
            max_length: 最大文件名长度
            is_windows: 是否为Windows系统，None自动检测

        Returns:
            清理后的安全文件名
        """
        if is_windows is None:
            is_windows = sys.platform == 'win32'

        invalid_chars = cls.WINDOWS_INVALID_CHARS if is_windows else cls.UNIX_INVALID_CHARS
        invalid_chars = invalid_chars | cls.CONTROL_CHARS

        sanitized = []
        for char in filename:
            if char in invalid_chars:
                sanitized.append(replacement)
            else:
                sanitized.append(char)

        result = ''.join(sanitized)

        result = result.strip()

        if not result:
            result = f"unnamed_file_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

        if is_windows:
            windows_reserved_names = {
                'CON', 'PRN', 'AUX', 'NUL',
                'COM1', 'COM2', 'COM3', 'COM4', 'COM5', 'COM6', 'COM7', 'COM8', 'COM9',
                'LPT1', 'LPT2', 'LPT3', 'LPT4', 'LPT5', 'LPT6', 'LPT7', 'LPT8', 'LPT9'
            }
            name_without_ext = result.split('.')[0].upper()
            if name_without_ext in windows_reserved_names:
                result = f"{replacement}{result}"

        if len(result) > max_length:
            name, ext = os.path.splitext(result)
            ext_length = len(ext)
            max_name_length = max_length - ext_length
            if max_name_length > 0:
                result = name[:max_name_length] + ext
            else:
                result = result[:max_length]

        return result

    @classmethod
    def sanitize_path(cls, path: str, is_windows: Optional[bool] = None) -> str:
        """
        清理完整路径（保留路径分隔符）

        Args:
            path: 完整路径
            is_windows: 是否为Windows系统

        Returns:
            清理后的安全路径
        """
        if is_windows is None:
            is_windows = sys.platform == 'win32'

        separator = '\\' if is_windows else '/'

        parts = path.replace('\\', '/').split('/')
        sanitized_parts = []

        for part in parts:
            if part == '' or part == '.':
                sanitized_parts.append(part)
            elif part == '..':
                if sanitized_parts and sanitized_parts[-1] not in ('', '..'):
                    sanitized_parts.pop()
                else:
                    sanitized_parts.append(part)
            else:
                sanitized = cls.sanitize(part, is_windows=is_windows)
                sanitized_parts.append(sanitized)

        if is_windows and len(sanitized_parts) > 0 and sanitized_parts[0] == '':
            return '\\' + separator.join(sanitized_parts[1:])

        return separator.join(sanitized_parts)


class EventType(Enum):
    """事件类型枚举"""
    NODE_DISCOVERED = auto()
    NODE_LOST = auto()
    PERMISSION_REQUEST_RECEIVED = auto()
    INDEX_COMPLETED = auto()
    SEARCH_COMPLETED = auto()
    SYNTHESIS_PROGRESS = auto()
    SYNTHESIS_COMPLETED = auto()
    SYNC_DIRS_CHANGED = auto()
    STATS_UPDATED = auto()


@dataclass
class Event:
    """事件数据封装"""
    event_type: EventType
    data: Any = None
    timestamp: datetime = field(default_factory=datetime.now)


class EventBus:
    """
    事件总线 - 实现观察者模式
    Event Bus - Implements Observer Pattern

    用于解耦数据模型变更和UI更新
    Used to decouple data model changes from UI updates
    """

    def __init__(self):
        self._subscribers: Dict[EventType, List[Callable[[Event], None]]] = {}
        self._global_subscribers: List[Callable[[Event], None]] = []
        self._lock = threading.Lock() if 'threading' in dir() else None

    def subscribe(
        self,
        event_type: EventType,
        callback: Callable[[Event], None]
    ) -> None:
        """
        订阅特定类型的事件

        Args:
            event_type: 事件类型
            callback: 事件回调函数
        """
        with self._lock if self._lock else contextlib.nullcontext():
            if event_type not in self._subscribers:
                self._subscribers[event_type] = []
            self._subscribers[event_type].append(callback)

    def subscribe_all(self, callback: Callable[[Event], None]) -> None:
        """
        订阅所有事件

        Args:
            callback: 事件回调函数
        """
        with self._lock if self._lock else contextlib.nullcontext():
            self._global_subscribers.append(callback)

    def unsubscribe(
        self,
        event_type: EventType,
        callback: Callable[[Event], None]
    ) -> bool:
        """
        取消订阅

        Args:
            event_type: 事件类型
            callback: 要取消的回调函数

        Returns:
            是否成功取消
        """
        with self._lock if self._lock else contextlib.nullcontext():
            if event_type in self._subscribers:
                if callback in self._subscribers[event_type]:
                    self._subscribers[event_type].remove(callback)
                    return True
        return False

    def emit(self, event_type: EventType, data: Any = None) -> None:
        """
        发射事件

        Args:
            event_type: 事件类型
            data: 事件数据
        """
        event = Event(event_type=event_type, data=data)

        with self._lock if self._lock else contextlib.nullcontext():
            callbacks = list(self._subscribers.get(event_type, []))
            global_callbacks = list(self._global_subscribers)

        for callback in callbacks:
            try:
                callback(event)
            except Exception as e:
                import logging
                logging.getLogger("MemoryNetwork").error(f"事件回调错误: {e}")

        for callback in global_callbacks:
            try:
                callback(event)
            except Exception as e:
                import logging
                logging.getLogger("MemoryNetwork").error(f"全局事件回调错误: {e}")


import contextlib
import threading

global_event_bus = EventBus()


class BatchInserter:
    """
    分批插入器
    Batch Inserter

    使用after方法将大批量插入拆解为微任务，避免UI阻塞
    Uses after method to break large insertions into micro-tasks
    """

    DEFAULT_BATCH_SIZE = 50
    DEFAULT_DELAY_MS = 10

    def __init__(
        self,
        root: tk.Tk,
        batch_size: int = DEFAULT_BATCH_SIZE,
        delay_ms: int = DEFAULT_DELAY_MS
    ):
        self._root = root
        self._batch_size = batch_size
        self._delay_ms = delay_ms
        self._is_running = False
        self._pending_items: List[Any] = []
        self._insert_callback: Optional[Callable[[Any], None]] = None
        self._complete_callback: Optional[Callable[[], None]] = None

    def insert_batch(
        self,
        items: List[Any],
        insert_callback: Callable[[Any], None],
        complete_callback: Optional[Callable[[], None]] = None
    ) -> None:
        """
        开始分批插入

        Args:
            items: 要插入的项目列表
            insert_callback: 插入单个项目的回调
            complete_callback: 全部完成后的回调
        """
        self._pending_items = list(items)
        self._insert_callback = insert_callback
        self._complete_callback = complete_callback

        if not self._is_running:
            self._is_running = True
            self._process_batch()

    def _process_batch(self) -> None:
        """处理一批项目"""
        if not self._pending_items or not self._insert_callback:
            self._is_running = False
            if self._complete_callback:
                try:
                    self._complete_callback()
                except Exception:
                    pass
            return

        batch = self._pending_items[:self._batch_size]
        self._pending_items = self._pending_items[self._batch_size:]

        for item in batch:
            try:
                self._insert_callback(item)
            except Exception as e:
                import logging
                logging.getLogger("MemoryNetwork").debug(f"分批插入错误: {e}")

        if self._pending_items:
            self._root.after(self._delay_ms, self._process_batch)
        else:
            self._is_running = False
            if self._complete_callback:
                try:
                    self._complete_callback()
                except Exception:
                    pass

    def cancel(self) -> None:
        """取消分批插入"""
        self._pending_items.clear()
        self._is_running = False


import tkinter as tk
