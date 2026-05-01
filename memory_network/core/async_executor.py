"""
异步执行器
Async Executor

统一处理后台任务与主线程回调，消除样板代码
Unified handling of background tasks and main thread callbacks
"""

import threading
import queue
from typing import Any, Callable, Dict, Generic, Optional, TypeVar, Union
from dataclasses import dataclass, field
from enum import Enum
import functools

from .interfaces import IAsyncExecutor
from .models import SynthesisTaskModel


T = TypeVar('T')
ProgressType = TypeVar('ProgressType')


class TaskStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass
class AsyncTask(Generic[T]):
    """异步任务封装"""
    task_id: str
    status: TaskStatus = TaskStatus.PENDING
    result: Optional[T] = None
    exception: Optional[Exception] = None
    thread: Optional[threading.Thread] = None
    is_cancelled: bool = False

    def cancel(self) -> bool:
        if self.status in [TaskStatus.PENDING, TaskStatus.RUNNING]:
            self.is_cancelled = True
            return True
        return False


class TkinterAsyncExecutor(IAsyncExecutor):
    """
    基于Tkinter的异步执行器
    Tkinter-based Async Executor
    
    利用tkinter的after方法实现主线程回调调度
    Uses tkinter's after method for main thread callback scheduling
    """

    def __init__(self, root, poll_interval: int = 100):
        """
        初始化异步执行器
        
        Args:
            root: Tkinter根窗口
            poll_interval: 轮询间隔（毫秒）
        """
        self._root = root
        self._poll_interval = poll_interval
        self._callback_queue: queue.Queue = queue.Queue()
        self._tasks: Dict[str, AsyncTask] = {}
        self._task_counter: int = 0
        self._lock = threading.Lock()
        self._polling_active = False

    def _generate_task_id(self) -> str:
        with self._lock:
            self._task_counter += 1
            return f"task_{self._task_counter}_{threading.get_ident()}"

    def _ensure_polling(self):
        """确保轮询机制正在运行"""
        if not self._polling_active:
            self._polling_active = True
            self._poll_callbacks()

    def _poll_callbacks(self):
        """轮询回调队列，在主线程执行回调"""
        try:
            while True:
                callback, args, kwargs = self._callback_queue.get_nowait()
                try:
                    callback(*args, **kwargs)
                except Exception as e:
                    import logging
                    logging.getLogger("MemoryNetwork").error(f"回调执行错误: {e}")
        except queue.Empty:
            pass

        if self._polling_active:
            self._root.after(self._poll_interval, self._poll_callbacks)

    def schedule_on_main_thread(self, callback: Callable, *args, **kwargs) -> None:
        """
        安排在主线程执行回调
        
        Args:
            callback: 要执行的回调函数
            *args: 位置参数
            **kwargs: 关键字参数
        """
        self._callback_queue.put((callback, args, kwargs))
        self._ensure_polling()

    def run_async(
        self,
        task: Callable[..., T],
        callback: Optional[Callable[[T], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        *args,
        **kwargs
    ) -> AsyncTask[T]:
        """
        在后台线程执行任务，完成后在主线程调用回调
        
        Args:
            task: 后台执行的任务函数
            callback: 任务成功完成后的回调（在主线程执行）
            error_callback: 任务异常时的回调（在主线程执行）
            *args: 传递给task的位置参数
            **kwargs: 传递给task的关键字参数
            
        Returns:
            AsyncTask对象，可用于取消任务
        """
        task_id = self._generate_task_id()
        async_task = AsyncTask[T](task_id=task_id, status=TaskStatus.PENDING)

        def wrapped_task():
            async_task.status = TaskStatus.RUNNING
            try:
                if async_task.is_cancelled:
                    async_task.status = TaskStatus.CANCELLED
                    return

                result = task(*args, **kwargs)
                async_task.result = result
                async_task.status = TaskStatus.COMPLETED

                if callback:
                    self.schedule_on_main_thread(callback, result)

            except Exception as e:
                async_task.exception = e
                async_task.status = TaskStatus.FAILED

                if error_callback:
                    self.schedule_on_main_thread(error_callback, e)
                else:
                    import logging
                    logging.getLogger("MemoryNetwork").error(f"异步任务错误 [{task_id}]: {e}")

        thread = threading.Thread(target=wrapped_task, daemon=True, name=f"AsyncTask-{task_id}")
        async_task.thread = thread

        with self._lock:
            self._tasks[task_id] = async_task

        thread.start()
        return async_task

    def run_async_with_progress(
        self,
        task: Callable[[Callable[[ProgressType], None], ...], T],
        callback: Optional[Callable[[T], None]] = None,
        progress_callback: Optional[Callable[[ProgressType], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        *args,
        **kwargs
    ) -> AsyncTask[T]:
        """
        在后台线程执行任务，支持进度回调
        
        Args:
            task: 后台执行的任务函数，第一个参数是进度回调函数
            callback: 任务成功完成后的回调
            progress_callback: 进度更新回调
            error_callback: 任务异常时的回调
            *args: 传递给task的位置参数（不包含进度回调）
            **kwargs: 传递给task的关键字参数
            
        Returns:
            AsyncTask对象
        """
        task_id = self._generate_task_id()
        async_task = AsyncTask[T](task_id=task_id, status=TaskStatus.PENDING)

        def thread_safe_progress(progress: ProgressType):
            """线程安全的进度回调包装"""
            if progress_callback:
                self.schedule_on_main_thread(progress_callback, progress)

        def wrapped_task():
            async_task.status = TaskStatus.RUNNING
            try:
                if async_task.is_cancelled:
                    async_task.status = TaskStatus.CANCELLED
                    return

                result = task(thread_safe_progress, *args, **kwargs)
                async_task.result = result
                async_task.status = TaskStatus.COMPLETED

                if callback:
                    self.schedule_on_main_thread(callback, result)

            except Exception as e:
                async_task.exception = e
                async_task.status = TaskStatus.FAILED

                if error_callback:
                    self.schedule_on_main_thread(error_callback, e)

        thread = threading.Thread(target=wrapped_task, daemon=True, name=f"AsyncTask-{task_id}")
        async_task.thread = thread

        with self._lock:
            self._tasks[task_id] = async_task

        thread.start()
        return async_task

    def get_task(self, task_id: str) -> Optional[AsyncTask]:
        """根据ID获取任务"""
        with self._lock:
            return self._tasks.get(task_id)

    def cancel_task(self, task_id: str) -> bool:
        """取消任务"""
        task = self.get_task(task_id)
        if task:
            return task.cancel()
        return False

    def cleanup_completed_tasks(self):
        """清理已完成的任务"""
        with self._lock:
            completed_ids = [
                task_id for task_id, task in self._tasks.items()
                if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]
            ]
            for task_id in completed_ids:
                del self._tasks[task_id]

    def stop(self):
        """停止执行器"""
        self._polling_active = False


def async_callback(main_thread_callback: Callable):
    """
    装饰器：确保回调在主线程执行
    
    使用示例:
        @async_callback
        def on_search_complete(results):
            # 此函数将在主线程执行
            pass
    
    注意：此装饰器需要配合AsyncExecutor的schedule_on_main_thread使用
    或者直接在实现中使用root.after
    """
    @functools.wraps(main_thread_callback)
    def wrapper(*args, **kwargs):
        return main_thread_callback(*args, **kwargs)
    return wrapper


class SimpleAsyncExecutor:
    """
    简单的异步执行器（不依赖tkinter）
    Simple Async Executor (no tkinter dependency)
    
    用于CLI模式或单元测试
    For CLI mode or unit tests
    """

    def __init__(self):
        self._tasks: Dict[str, AsyncTask] = {}
        self._task_counter: int = 0
        self._lock = threading.Lock()

    def _generate_task_id(self) -> str:
        with self._lock:
            self._task_counter += 1
            return f"task_{self._task_counter}"

    def run_async(
        self,
        task: Callable[..., T],
        callback: Optional[Callable[[T], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        *args,
        **kwargs
    ) -> AsyncTask[T]:
        task_id = self._generate_task_id()
        async_task = AsyncTask[T](task_id=task_id, status=TaskStatus.PENDING)

        def wrapped_task():
            async_task.status = TaskStatus.RUNNING
            try:
                result = task(*args, **kwargs)
                async_task.result = result
                async_task.status = TaskStatus.COMPLETED

                if callback:
                    callback(result)

            except Exception as e:
                async_task.exception = e
                async_task.status = TaskStatus.FAILED

                if error_callback:
                    error_callback(e)

        thread = threading.Thread(target=wrapped_task, daemon=True)
        async_task.thread = thread
        thread.start()

        with self._lock:
            self._tasks[task_id] = async_task

        return async_task

    def run_async_with_progress(
        self,
        task: Callable[[Callable[[Any], None], ...], T],
        callback: Optional[Callable[[T], None]] = None,
        progress_callback: Optional[Callable[[Any], None]] = None,
        error_callback: Optional[Callable[[Exception], None]] = None,
        *args,
        **kwargs
    ) -> AsyncTask[T]:
        task_id = self._generate_task_id()
        async_task = AsyncTask[T](task_id=task_id, status=TaskStatus.PENDING)

        def wrapped_task():
            async_task.status = TaskStatus.RUNNING
            try:
                result = task(progress_callback or (lambda p: None), *args, **kwargs)
                async_task.result = result
                async_task.status = TaskStatus.COMPLETED

                if callback:
                    callback(result)

            except Exception as e:
                async_task.exception = e
                async_task.status = TaskStatus.FAILED

                if error_callback:
                    error_callback(e)

        thread = threading.Thread(target=wrapped_task, daemon=True)
        async_task.thread = thread
        thread.start()

        with self._lock:
            self._tasks[task_id] = async_task

        return async_task

    def schedule_on_main_thread(self, callback: Callable, *args, **kwargs) -> None:
        """简单实现：直接在当前线程执行"""
        callback(*args, **kwargs)
