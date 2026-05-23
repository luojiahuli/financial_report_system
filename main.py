#!/usr/bin/env python3
"""
财报分析多智能体系统 - 主程序
"""
import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from core.orchestrator import orchestrator
from agents import (
    ReportCrawlerAgent,
    FactorExtractorAgent,
    QuantModelAgent,
    KnowledgeBaseAgent,
    VisualizationAgent,
    PushAgent,
    GitHubAgent,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


def init_agents():
    """初始化所有Agent"""
    base_dir = Path(__file__).parent

    orchestrator.register_agent("report_crawler", ReportCrawlerAgent(
        cache_dir=str(base_dir / "data" / "reports_cache")
    ))
    orchestrator.register_agent("factor_extractor", FactorExtractorAgent(
        cache_dir=str(base_dir / "data" / "reports_cache")
    ))
    orchestrator.register_agent("quant_model", QuantModelAgent(
        cache_dir=str(base_dir / "data" / "reports_cache"),
        model_dir=str(base_dir / "models")
    ))
    orchestrator.register_agent("knowledge_base", KnowledgeBaseAgent(
        kb_dir=str(base_dir / "data" / "knowledge_base")
    ))
    orchestrator.register_agent("visualization", VisualizationAgent(
        output_dir=str(base_dir / "reports"),
        cache_dir=str(base_dir / "data" / "reports_cache")
    ))
    orchestrator.register_agent("push", PushAgent())
    orchestrator.register_agent("github", GitHubAgent(repo_path=str(base_dir)))

    logger.info("所有Agent初始化完成")


async def run_full_analysis(stock_codes: list = None):
    """运行完整分析"""
    logger.info("=" * 60)
    logger.info("启动 完整分析 工作流")
    logger.info("=" * 60)
    params = {"stock_codes": stock_codes} if stock_codes else {}
    result = await orchestrator.run_workflow("full_analysis", params)
    return result


async def run_daily_report():
    """运行每日快报"""
    logger.info("=" * 60)
    logger.info("启动 每日快报 工作流")
    logger.info("=" * 60)
    result = await orchestrator.run_workflow("daily_report")
    return result


async def run_github_push(message: str = "", repo_url: str = ""):
    """推送代码到GitHub"""
    logger.info("=" * 60)
    logger.info("启动 GitHub推送")
    logger.info("=" * 60)
    github = orchestrator.agents.get("github")
    if not github:
        return {"error": "GitHub Agent未注册"}
    params = {"action": "push", "message": message, "repo_url": repo_url}
    return await github.execute(params)


def print_result(result: dict):
    """打印结果"""
    print("\n" + "=" * 60)
    print("执行结果")
    print("=" * 60)
    print(f"状态: {result.get('status', 'unknown')}")
    print(f"耗时: {result.get('duration', 'N/A')}秒")
    if "error" in result:
        print(f"错误: {result['error']}")
    if "data" in result:
        data = result["data"]
        if isinstance(data, dict):
            for step, info in data.get("steps", {}).items():
                status = "✅" if "error" not in info else "❌"
                print(f"  {status} {step}: {info.get('count', info.get('status', ''))}")
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="财报分析多智能体系统")
    parser.add_argument("--workflow", "-w", choices=["full_analysis", "daily_report", "backfill"],
                       default="full_analysis", help="工作流类型")
    parser.add_argument("--stocks", "-s", nargs="+", help="股票代码列表")
    parser.add_argument("--github-push", "-g", action="store_true", help="同时推送GitHub")
    parser.add_argument("--github-msg", "-m", default="", help="GitHub提交信息")
    parser.add_argument("--repo-url", "-r", default="", help="GitHub仓库URL")
    parser.add_argument("--init-github", action="store_true", help="初始化Git仓库")
    args = parser.parse_args()

    # 初始化Agent
    init_agents()

    # 执行工作流
    if args.workflow == "full_analysis":
        result = asyncio.run(run_full_analysis(args.stocks))
    elif args.workflow == "daily_report":
        result = asyncio.run(run_daily_report())
    elif args.workflow == "backfill":
        result = asyncio.run(orchestrator.run_workflow("backfill"))
    else:
        result = {"status": "error", "error": "未知工作流"}

    print_result(result)

    # GitHub推送
    if args.github_push and result.get("status") == "success":
        print("\n开始GitHub推送...")
        gh_result = asyncio.run(run_github_push(args.github_msg, args.repo_url))
        if gh_result.get("status") == "success":
            print("✅ GitHub推送成功")
        elif gh_result.get("status") == "no_changes":
            print("ℹ️ 没有新文件需要推送")
        elif gh_result.get("status") == "auth_error":
            print("❌ GitHub认证失败:", gh_result.get("reason"))
            print("提示:", gh_result.get("hint"))
        else:
            print("❌ GitHub推送失败:", gh_result.get("reason"))

    # 仅初始化Git
    if args.init_github:
        gh_result = asyncio.run(run_github_push("Initial commit", args.repo_url))
        print(f"Git初始化: {gh_result.get('status')}")


if __name__ == "__main__":
    main()
