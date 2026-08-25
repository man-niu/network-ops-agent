"""
NetCmd 知识库文档入库脚本

用法:
    # 灌入 knowledge_base 目录下所有文档
    python ingest.py

    # 灌入指定厂商文档
    python ingest.py --vendor cisco

    # 灌入单个文件
    python ingest.py --file ./cisco_ios_command_ref.pdf --vendor cisco
"""
import argparse
import logging
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


def main():
    parser = argparse.ArgumentParser(description="NetCmd 知识库文档入库")
    parser.add_argument("--vendor", type=str, default=None, help="厂商名称（如 cisco, huawei, h3c）")
    parser.add_argument("--file", type=str, default=None, help="单个文件路径")
    parser.add_argument("--kb-path", type=str, default=None, help="知识库根目录，默认 app/knowledge_base")

    args = parser.parse_args()

    # 确保路径正确
    script_dir = Path(__file__).resolve().parent
    kb_path = args.kb_path or str(script_dir / "app" / "knowledge_base")

    # 导入 RAG 组件
    sys.path.insert(0, str(script_dir))
    from app.knowledge_base_loader import load_documents_from_directory, load_single_document
    from app.rag_engine import add_documents

    if args.file:
        file_path = Path(args.file)
        if not file_path.exists():
            logger.error(f"文件不存在: {file_path}")
            sys.exit(1)
        docs = load_single_document(str(file_path), vendor=args.vendor or "unknown")
    else:
        docs = load_documents_from_directory(kb_path, vendor=args.vendor)

    if not docs:
        logger.warning("未找到可导入的文档。请将网络设备文档放入 knowledge_base 目录。")
        logger.info("目录结构建议:")
        logger.info("  app/knowledge_base/")
        logger.info("    ├── cisco/")
        logger.info("    │   ├── cisco_ios_command_ref.txt")
        logger.info("    │   └── ...")
        logger.info("    ├── huawei/")
        logger.info("    │   └── ...")
        logger.info("    └── h3c/")
        logger.info("        └── ...")
        sys.exit(0)

    add_documents(docs)
    logger.info(f"✅ 完成！共导入 {len(docs)} 个文档片段")


if __name__ == "__main__":
    main()
