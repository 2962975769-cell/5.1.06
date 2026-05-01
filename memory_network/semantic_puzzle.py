"""
语义拼图核心模块 - 分布式搜索与碎片合成
Semantic Puzzle Core Module - Distributed Search & Fragment Synthesis
"""

import base64
import os
import shutil
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Any, Callable

from .config import config
from .constants import (
    NODE_ID, MSG_TYPE_SEARCH, MSG_TYPE_SEARCH_RESULT,
    MSG_TYPE_REQUEST_PREVIEW, MSG_TYPE_PREVIEW_DATA,
    MSG_TYPE_REQUEST_ASSET, MSG_TYPE_ASSET_DATA,
    MSG_TYPE_SYNTHESIS_REQUEST, MSG_TYPE_SYNTHESIS_RESPONSE,
    THUMBNAIL_SIZE
)
from .utils import logger, ThreadSafeDict
from .indexer import indexer, db


class SearchResult:
    def __init__(self,
                 file_id: str,
                 file_name: str,
                 file_path: str,
                 file_size: int,
                 file_hash: str,
                 is_image: bool,
                 is_document: bool,
                 node_id: str,
                 node_name: str,
                 node_ip: str,
                 thumbnail_data: Optional[bytes] = None,
                 metadata: Optional[Dict] = None):
        self.file_id = file_id
        self.file_name = file_name
        self.file_path = file_path
        self.file_size = file_size
        self.file_hash = file_hash
        self.is_image = is_image
        self.is_document = is_document
        self.node_id = node_id
        self.node_name = node_name
        self.node_ip = node_ip
        self.thumbnail_data = thumbnail_data
        self.metadata = metadata or {}
        self.has_preview = thumbnail_data is not None


class SynthesisTask:
    def __init__(self,
                 task_id: str,
                 query: str,
                 results: List[SearchResult],
                 target_dir: str):
        self.task_id = task_id
        self.query = query
        self.results = results
        self.target_dir = target_dir
        self.status = "pending"
        self.progress = 0
        self.total_files = len(results)
        self.downloaded_files = 0
        self.error_files = []
        self.created_time = datetime.now()
        self.completed_time: Optional[datetime] = None


class SemanticPuzzle:
    def __init__(self, communication_service, discovery_service):
        self.comm = communication_service
        self.discovery = discovery_service

        synthesis_config = config.get("storage.synthesis_temp_dir", "cache/synthesis")
        app_dir = Path(__file__).parent.parent
        self._synthesis_dir = app_dir / synthesis_config
        self._synthesis_dir.mkdir(parents=True, exist_ok=True)

        self._active_tasks = ThreadSafeDict()
        self._preview_cache = ThreadSafeDict()

        self._register_message_handlers()

        logger.info("语义拼图模块初始化完成")

    def _register_message_handlers(self):
        self.comm.register_message_handler(MSG_TYPE_SEARCH, self._handle_search)
        self.comm.register_message_handler(MSG_TYPE_REQUEST_PREVIEW, self._handle_preview_request)
        self.comm.register_message_handler(MSG_TYPE_REQUEST_ASSET, self._handle_asset_request)
        self.comm.register_message_handler(MSG_TYPE_SYNTHESIS_REQUEST, self._handle_synthesis_request)

    def _handle_search(self, msg: Dict, connection) -> Dict:
        query = msg.get("query", "")
        file_type = msg.get("file_type")
        limit = msg.get("limit", 50)

        logger.info(f"收到搜索请求: query='{query}', file_type={file_type}")

        local_results = indexer.search_files(
            query=query,
            file_type=file_type,
            limit=limit
        )

        results_data = []
        for result in local_results:
            results_data.append({
                "file_id": str(result["id"]),
                "file_name": result["file_name"],
                "file_path": result["file_path"],
                "file_size": result["file_size"],
                "file_hash": result["file_hash"],
                "is_image": result["is_image"],
                "is_document": result["is_document"],
                "image_width": result.get("image_width"),
                "image_height": result.get("image_height"),
                "date_taken": result.get("date_taken"),
                "modified_time": result.get("modified_time")
            })

        return {
            "type": MSG_TYPE_SEARCH_RESULT,
            "node_id": NODE_ID,
            "success": True,
            "count": len(results_data),
            "results": results_data
        }

    def _handle_preview_request(self, msg: Dict, connection) -> Dict:
        file_hash = msg.get("file_hash")
        file_path = msg.get("file_path")

        logger.info(f"收到预览请求: file_hash={file_hash}")

        if not file_hash and not file_path:
            return {
                "type": MSG_TYPE_PREVIEW_DATA,
                "success": False,
                "error": "Missing file identifier"
            }

        file_info = None
        if file_hash:
            file_info = indexer.get_file_by_hash(file_hash)
        elif file_path:
            file_info = indexer.get_file_by_path(file_path)

        if not file_info:
            return {
                "type": MSG_TYPE_PREVIEW_DATA,
                "success": False,
                "error": "File not found"
            }

        if not file_info.get("is_image"):
            return {
                "type": MSG_TYPE_PREVIEW_DATA,
                "success": False,
                "error": "Preview only available for images"
            }

        thumbnail_path = file_info.get("thumbnail_path")
        if thumbnail_path and os.path.exists(thumbnail_path):
            try:
                with open(thumbnail_path, "rb") as f:
                    thumbnail_data = base64.b64encode(f.read()).decode("utf-8")

                return {
                    "type": MSG_TYPE_PREVIEW_DATA,
                    "success": True,
                    "file_hash": file_info["file_hash"],
                    "file_name": file_info["file_name"],
                    "thumbnail_data": thumbnail_data,
                    "thumbnail_format": "JPEG",
                    "thumbnail_size": THUMBNAIL_SIZE
                }
            except Exception as e:
                logger.error(f"读取缩略图失败: {e}")

        return {
            "type": MSG_TYPE_PREVIEW_DATA,
            "success": False,
            "error": "Thumbnail not available"
        }

    def _handle_asset_request(self, msg: Dict, connection) -> Dict:
        file_hash = msg.get("file_hash")
        file_path = msg.get("file_path")

        logger.info(f"收到文件请求: file_hash={file_hash}")

        if not file_hash and not file_path:
            return {
                "type": MSG_TYPE_ASSET_DATA,
                "success": False,
                "error": "Missing file identifier"
            }

        file_info = None
        if file_hash:
            file_info = indexer.get_file_by_hash(file_hash)
        elif file_path:
            file_info = indexer.get_file_by_path(file_path)

        if not file_info:
            return {
                "type": MSG_TYPE_ASSET_DATA,
                "success": False,
                "error": "File not found"
            }

        actual_path = file_info["file_path"]
        if not os.path.exists(actual_path):
            return {
                "type": MSG_TYPE_ASSET_DATA,
                "success": False,
                "error": "File no longer exists"
            }

        try:
            with open(actual_path, "rb") as f:
                file_data = base64.b64encode(f.read()).decode("utf-8")

            return {
                "type": MSG_TYPE_ASSET_DATA,
                "success": True,
                "file_hash": file_info["file_hash"],
                "file_name": file_info["file_name"],
                "file_size": file_info["file_size"],
                "file_data": file_data
            }
        except Exception as e:
            logger.error(f"读取文件失败: {e}")
            return {
                "type": MSG_TYPE_ASSET_DATA,
                "success": False,
                "error": f"Failed to read file: {str(e)}"
            }

    def _handle_synthesis_request(self, msg: Dict, connection) -> Dict:
        file_hashes = msg.get("file_hashes", [])
        request_id = msg.get("request_id")

        logger.info(f"收到合成请求: request_id={request_id}, files={len(file_hashes)}")

        available_files = []
        for file_hash in file_hashes:
            file_info = indexer.get_file_by_hash(file_hash)
            if file_info:
                available_files.append({
                    "file_hash": file_hash,
                    "file_name": file_info["file_name"],
                    "file_path": file_info["file_path"],
                    "available": True
                })

        return {
            "type": MSG_TYPE_SYNTHESIS_RESPONSE,
            "request_id": request_id,
            "node_id": NODE_ID,
            "success": True,
            "available_files": available_files,
            "total_available": len(available_files)
        }

    def search_network(self,
                       query: str,
                       file_type: Optional[str] = None,
                       include_local: bool = True,
                       timeout: float = 10.0) -> List[SearchResult]:
        logger.info(f"开始网络搜索: query='{query}', file_type={file_type}")

        all_results = []

        if include_local:
            local_results = indexer.search_files(query=query, file_type=file_type)
            for result in local_results:
                search_result = SearchResult(
                    file_id=str(result["id"]),
                    file_name=result["file_name"],
                    file_path=result["file_path"],
                    file_size=result["file_size"],
                    file_hash=result["file_hash"],
                    is_image=result["is_image"],
                    is_document=result["is_document"],
                    node_id=NODE_ID,
                    node_name="本地",
                    node_ip="127.0.0.1",
                    metadata={
                        "image_width": result.get("image_width"),
                        "image_height": result.get("image_height"),
                        "date_taken": result.get("date_taken"),
                        "modified_time": result.get("modified_time")
                    }
                )
                all_results.append(search_result)

        online_nodes = self.discovery.get_online_nodes()
        if not online_nodes:
            logger.info("没有在线节点")
            return all_results

        search_msg = {
            "type": MSG_TYPE_SEARCH,
            "node_id": NODE_ID,
            "query": query,
            "file_type": file_type,
            "limit": 50,
            "timestamp": datetime.now().isoformat()
        }

        def search_node(node):
            try:
                response = self.comm.send_to_node(node.ip, search_msg, node.port)
                if response and response.get("success"):
                    results = response.get("results", [])
                    for result_data in results:
                        search_result = SearchResult(
                            file_id=result_data.get("file_id", ""),
                            file_name=result_data.get("file_name", ""),
                            file_path=result_data.get("file_path", ""),
                            file_size=result_data.get("file_size", 0),
                            file_hash=result_data.get("file_hash", ""),
                            is_image=result_data.get("is_image", False),
                            is_document=result_data.get("is_document", False),
                            node_id=node.node_id,
                            node_name=node.node_name,
                            node_ip=node.ip,
                            metadata={
                                "image_width": result_data.get("image_width"),
                                "image_height": result_data.get("image_height"),
                                "date_taken": result_data.get("date_taken"),
                                "modified_time": result_data.get("modified_time")
                            }
                        )
                        all_results.append(search_result)
            except Exception as e:
                logger.error(f"搜索节点 {node.node_name} 失败: {e}")

        threads = []
        for node in online_nodes:
            t = threading.Thread(target=search_node, args=(node,))
            t.start()
            threads.append(t)

        for t in threads:
            t.join(timeout=timeout)

        logger.info(f"搜索完成，共找到 {len(all_results)} 个结果")
        return all_results

    def request_preview(self, result: SearchResult) -> Optional[bytes]:
        cache_key = f"{result.node_id}:{result.file_hash}"
        cached = self._preview_cache.get(cache_key)
        if cached:
            return cached

        if result.node_id == NODE_ID:
            file_info = indexer.get_file_by_hash(result.file_hash)
            if file_info and file_info.get("thumbnail_path"):
                thumbnail_path = file_info["thumbnail_path"]
                if os.path.exists(thumbnail_path):
                    with open(thumbnail_path, "rb") as f:
                        data = f.read()
                    self._preview_cache.set(cache_key, data)
                    return data
            return None

        preview_msg = {
            "type": MSG_TYPE_REQUEST_PREVIEW,
            "node_id": NODE_ID,
            "file_hash": result.file_hash,
            "file_path": result.file_path,
            "timestamp": datetime.now().isoformat()
        }

        try:
            node = self.discovery.get_node_info(result.node_id)
            if not node:
                return None

            response = self.comm.send_to_node(node.ip, preview_msg, node.port)
            if response and response.get("success"):
                thumbnail_b64 = response.get("thumbnail_data")
                if thumbnail_b64:
                    thumbnail_data = base64.b64decode(thumbnail_b64)
                    self._preview_cache.set(cache_key, thumbnail_data)
                    return thumbnail_data
        except Exception as e:
            logger.error(f"请求预览失败: {e}")

        return None

    def request_file(self, result: SearchResult, output_path: str) -> bool:
        if result.node_id == NODE_ID:
            file_info = indexer.get_file_by_hash(result.file_hash)
            if file_info and os.path.exists(file_info["file_path"]):
                shutil.copy2(file_info["file_path"], output_path)
                return True
            return False

        asset_msg = {
            "type": MSG_TYPE_REQUEST_ASSET,
            "node_id": NODE_ID,
            "file_hash": result.file_hash,
            "file_path": result.file_path,
            "timestamp": datetime.now().isoformat()
        }

        try:
            node = self.discovery.get_node_info(result.node_id)
            if not node:
                return False

            response = self.comm.send_to_node(node.ip, asset_msg, node.port)
            if response and response.get("success"):
                file_b64 = response.get("file_data")
                if file_b64:
                    file_data = base64.b64decode(file_b64)
                    with open(output_path, "wb") as f:
                        f.write(file_data)
                    return True
        except Exception as e:
            logger.error(f"请求文件失败: {e}")

        return False

    def create_synthesis_task(self,
                               query: str,
                               results: List[SearchResult],
                               task_name: Optional[str] = None) -> str:
        task_id = str(uuid.uuid4())

        if task_name:
            task_dir = self._synthesis_dir / task_name
        else:
            task_dir = self._synthesis_dir / task_id

        task_dir.mkdir(parents=True, exist_ok=True)

        task = SynthesisTask(
            task_id=task_id,
            query=query,
            results=results,
            target_dir=str(task_dir)
        )

        self._active_tasks.set(task_id, task)
        logger.info(f"创建合成任务: {task_id}")

        return task_id

    def execute_synthesis_task(self, task_id: str, callback: Optional[Callable] = None) -> bool:
        task = self._active_tasks.get(task_id)
        if not task:
            logger.error(f"任务不存在: {task_id}")
            return False

        task.status = "running"
        logger.info(f"开始执行合成任务: {task_id}")

        def download_file(result: SearchResult, target_path: str):
            try:
                success = self.request_file(result, target_path)
                if success:
                    task.downloaded_files += 1
                else:
                    task.error_files.append({
                        "file_name": result.file_name,
                        "node_name": result.node_name,
                        "error": "Download failed"
                    })
            except Exception as e:
                task.error_files.append({
                    "file_name": result.file_name,
                    "node_name": result.node_name,
                    "error": str(e)
                })
            finally:
                task.progress = (task.downloaded_files / task.total_files) * 100
                if callback:
                    callback(task)

        threads = []
        for result in task.results:
            target_path = os.path.join(task.target_dir, f"{result.node_name}_{result.file_name}")
            t = threading.Thread(target=download_file, args=(result, target_path))
            t.start()
            threads.append(t)

        for t in threads:
            t.join()

        task.status = "completed" if len(task.error_files) == 0 else "completed_with_errors"
        task.completed_time = datetime.now()

        logger.info(f"合成任务完成: {task_id}, 成功: {task.downloaded_files}, 失败: {len(task.error_files)}")

        if callback:
            callback(task)

        return True

    def get_task_status(self, task_id: str) -> Optional[Dict]:
        task = self._active_tasks.get(task_id)
        if not task:
            return None

        return {
            "task_id": task.task_id,
            "query": task.query,
            "status": task.status,
            "progress": task.progress,
            "total_files": task.total_files,
            "downloaded_files": task.downloaded_files,
            "error_files": task.error_files,
            "target_dir": task.target_dir,
            "created_time": task.created_time.isoformat() if task.created_time else None,
            "completed_time": task.completed_time.isoformat() if task.completed_time else None
        }

    def list_active_tasks(self) -> List[Dict]:
        tasks = []
        for task_id, task in self._active_tasks.items():
            tasks.append({
                "task_id": task.task_id,
                "query": task.query,
                "status": task.status,
                "progress": task.progress,
                "total_files": task.total_files,
                "target_dir": task.target_dir
            })
        return tasks
