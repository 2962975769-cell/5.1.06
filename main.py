#!/usr/bin/env python3
"""
记忆网络 - 主程序入口
Memory Network - Main Entry Point

支持原始版本和重构版本
Supports original version and refactored version
"""

import sys
import os
import argparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def run_gui(refactored: bool = False):
    """
    运行GUI
    
    Args:
        refactored: 是否使用重构版本
    """
    if refactored:
        from memory_network.gui_new import main as gui_main
    else:
        from memory_network.gui import main as gui_main
    gui_main()


def run_cli():
    import argparse
    from memory_network.discovery import DiscoveryService
    from memory_network.communication import CommunicationService
    from memory_network.indexer import indexer
    from memory_network.config import config
    from memory_network.utils import logger

    parser = argparse.ArgumentParser(description='记忆网络 - 局域网分布式桌面应用')
    parser.add_argument('--discover', action='store_true', help='仅运行发现服务')
    parser.add_argument('--index', type=str, help='索引指定目录')
    parser.add_argument('--search', type=str, help='搜索关键词')
    parser.add_argument('--stats', action='store_true', help='显示统计信息')
    parser.add_argument('--add-dir', type=str, help='添加同步目录')

    args = parser.parse_args()

    if args.index:
        logger.info(f"索引目录: {args.index}")
        count = indexer.index_directory(args.index, recursive=True)
        logger.info(f"索引完成，共索引 {count} 个文件")
        return

    if args.search:
        logger.info(f"搜索关键词: {args.search}")
        results = indexer.search_files(query=args.search)
        logger.info(f"找到 {len(results)} 个结果:")
        for r in results:
            logger.info(f"  - {r['file_name']} ({r['file_path']})")
        return

    if args.stats:
        stats = indexer.get_statistics()
        logger.info("=== 统计信息 ===")
        logger.info(f"总文件数: {stats['total_files']}")
        logger.info(f"图片数: {stats['total_images']}")
        logger.info(f"文档数: {stats['total_documents']}")
        logger.info(f"总大小: {stats['total_size_mb']} MB")
        return

    if args.add_dir:
        config.add_sync_directory(args.add_dir)
        logger.info(f"已添加同步目录: {args.add_dir}")
        return

    if args.discover:
        discovery = DiscoveryService()
        discovery.start()
        logger.info("发现服务已启动，按 Ctrl+C 停止...")

        try:
            while True:
                import time
                time.sleep(1)
                nodes = discovery.get_online_nodes()
                if nodes:
                    logger.info(f"在线节点: {len(nodes)}")
                    for n in nodes:
                        logger.info(f"  - {n.node_name} ({n.ip})")
        except KeyboardInterrupt:
            logger.info("正在停止...")
            discovery.stop()
        return

    parser.print_help()


def main():
    parser = argparse.ArgumentParser(description='记忆网络 - 局域网分布式桌面应用')
    parser.add_argument('--refactored', action='store_true', help='使用重构版本的GUI（依赖注入、异步执行器）')
    parser.add_argument('--discover', action='store_true', help='仅运行发现服务')
    parser.add_argument('--index', type=str, help='索引指定目录')
    parser.add_argument('--search', type=str, help='搜索关键词')
    parser.add_argument('--stats', action='store_true', help='显示统计信息')
    parser.add_argument('--add-dir', type=str, help='添加同步目录')

    args = parser.parse_args()

    has_cli_args = any([args.discover, args.index, args.search, args.stats, args.add_dir])

    if has_cli_args:
        from memory_network.discovery import DiscoveryService
        from memory_network.indexer import indexer
        from memory_network.config import config
        from memory_network.utils import logger

        if args.index:
            logger.info(f"索引目录: {args.index}")
            count = indexer.index_directory(args.index, recursive=True)
            logger.info(f"索引完成，共索引 {count} 个文件")
            return

        if args.search:
            logger.info(f"搜索关键词: {args.search}")
            results = indexer.search_files(query=args.search)
            logger.info(f"找到 {len(results)} 个结果:")
            for r in results:
                logger.info(f"  - {r['file_name']} ({r['file_path']})")
            return

        if args.stats:
            stats = indexer.get_statistics()
            logger.info("=== 统计信息 ===")
            logger.info(f"总文件数: {stats['total_files']}")
            logger.info(f"图片数: {stats['total_images']}")
            logger.info(f"文档数: {stats['total_documents']}")
            logger.info(f"总大小: {stats['total_size_mb']} MB")
            return

        if args.add_dir:
            config.add_sync_directory(args.add_dir)
            logger.info(f"已添加同步目录: {args.add_dir}")
            return

        if args.discover:
            discovery = DiscoveryService()
            discovery.start()
            logger.info("发现服务已启动，按 Ctrl+C 停止...")

            try:
                import time
                while True:
                    time.sleep(1)
                    nodes = discovery.get_online_nodes()
                    if nodes:
                        logger.info(f"在线节点: {len(nodes)}")
                        for n in nodes:
                            logger.info(f"  - {n.node_name} ({n.ip})")
            except KeyboardInterrupt:
                logger.info("正在停止...")
                discovery.stop()
            return

    else:
        try:
            run_gui(refactored=args.refactored)
        except ImportError as e:
            print(f"无法启动GUI: {e}")
            print("尝试使用命令行模式运行: python main.py --help")
            sys.exit(1)


if __name__ == "__main__":
    main()
