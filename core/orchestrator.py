"""
财报分析多智能体系统 - 编排器
负责协调各Agent的工作流程
"""
import asyncio
import logging
from typing import Dict, Any, Optional, List
from datetime import datetime

from core.message_bus import Message, MessageType, Priority, message_bus

logger = logging.getLogger(__name__)


class Orchestrator:
    """
    工作流编排器
    负责管理整个多智能体系统的工作流程
    """

    def __init__(self):
        self.agents: Dict[str, Any] = {}
        self.workflow_results: Dict[str, Any] = {}
        self._running = False

    def register_agent(self, agent_id: str, agent: Any):
        """注册Agent"""
        self.agents[agent_id] = agent
        message_bus.subscribe(agent_id, agent.handle_message)
        logger.info(f"[Orchestrator] 注册Agent: {agent_id}")

    async def run_workflow(self, workflow_name: str, params: Dict = None) -> Dict[str, Any]:
        """
        执行工作流
        workflow_name: full_analysis | daily_report | backfill
        """
        if params is None:
            params = {}
        self._running = True
        logger.info(f"[Orchestrator] 启动工作流: {workflow_name}")

        start = datetime.now()
        result = {"workflow": workflow_name, "start": start.isoformat()}

        try:
            if workflow_name == "full_analysis":
                result["data"] = await self._workflow_full_analysis(params)
            elif workflow_name == "daily_report":
                result["data"] = await self._workflow_daily_report(params)
            elif workflow_name == "backfill":
                result["data"] = await self._workflow_backfill(params)
            else:
                result["error"] = f"未知工作流: {workflow_name}"

            result["status"] = "success"
        except Exception as e:
            logger.error(f"[Orchestrator] 工作流执行失败: {e}")
            result["status"] = "error"
            result["error"] = str(e)

        result["duration"] = (datetime.now() - start).total_seconds()
        logger.info(f"[Orchestrator] 工作流完成: {workflow_name}, 耗时: {result['duration']:.1f}s")
        self._running = False
        return result

    async def _workflow_full_analysis(self, params: Dict) -> Dict[str, Any]:
        """
        完整分析工作流：
        1. 爬虫Agent -> 抓取财报
        2. 因子提取Agent -> 提取财务因子
        3. 知识库Agent -> 更新知识库
        4. 量化模型Agent -> 分析因子-股价关系
        5. 可视化Agent -> 生成H5报告
        6. 推送Agent -> 推送飞书
        """
        steps = {}
        errors = {}

        # Step 1: 爬虫
        logger.info("=" * 60)
        logger.info("Step 1/6: 财报爬虫")
        try:
            crawler = self.agents.get("report_crawler")
            if crawler:
                step_result = await crawler.execute(params)
                steps["crawl"] = step_result
                reports = step_result.get("reports", [])
                logger.info(f"  抓取财报: {len(reports)} 份")
            else:
                steps["crawl"] = {"error": "Agent未注册"}
        except Exception as e:
            logger.error(f"  爬虫失败: {e}")
            steps["crawl"] = {"error": str(e)}
            errors["crawl"] = str(e)

        # Step 2: 因子提取
        logger.info("=" * 60)
        logger.info("Step 2/6: 财务因子提取")
        try:
            extractor = self.agents.get("factor_extractor")
            if extractor:
                step_result = await extractor.execute(steps.get("crawl", {}))
                steps["extract"] = step_result
                factors = step_result.get("factors", [])
                logger.info(f"  提取因子: {len(factors)} 个指标")
            else:
                steps["extract"] = {"error": "Agent未注册"}
        except Exception as e:
            logger.error(f"  因子提取失败: {e}")
            steps["extract"] = {"error": str(e)}
            errors["extract"] = str(e)

        # Step 3: 知识库更新
        logger.info("=" * 60)
        logger.info("Step 3/6: 知识库更新")
        try:
            kb = self.agents.get("knowledge_base")
            if kb:
                step_result = await kb.execute(steps.get("extract", {}))
                steps["knowledge"] = step_result
                logger.info(f"  知识库更新完成")
            else:
                steps["knowledge"] = {"error": "Agent未注册"}
        except Exception as e:
            logger.error(f"  知识库更新失败: {e}")
            steps["knowledge"] = {"error": str(e)}

        # Step 4: 量化模型
        logger.info("=" * 60)
        logger.info("Step 4/6: 量化模型分析")
        try:
            quant = self.agents.get("quant_model")
            if quant:
                step_result = await quant.execute(steps.get("extract", {}))
                steps["quant"] = step_result
                logger.info(f"  模型分析完成")
            else:
                steps["quant"] = {"error": "Agent未注册"}
        except Exception as e:
            logger.error(f"  量化分析失败: {e}")
            steps["quant"] = {"error": str(e)}
            errors["quant"] = str(e)

        # Step 5: 可视化
        logger.info("=" * 60)
        logger.info("Step 5/6: H5可视化报告")
        try:
            viz = self.agents.get("visualization")
            if viz:
                step_result = await viz.execute({
                    "factors": steps.get("extract", {}).get("factors", []),
                    "quant_result": steps.get("quant", {}),
                    "reports": steps.get("crawl", {}).get("reports", []),
                })
                steps["viz"] = step_result
                report_path = step_result.get("report_path", "")
                logger.info(f"  报告生成: {report_path}")
            else:
                steps["viz"] = {"error": "Agent未注册"}
        except Exception as e:
            logger.error(f"  可视化失败: {e}")
            steps["viz"] = {"error": str(e)}
            errors["viz"] = str(e)

        # Step 6: 推送飞书
        logger.info("=" * 60)
        logger.info("Step 6/6: 推送飞书")
        try:
            pusher = self.agents.get("push")
            if pusher:
                step_result = await pusher.execute(steps.get("viz", {}))
                steps["push"] = step_result
                logger.info(f"  飞书推送完成")
            else:
                steps["push"] = {"error": "Agent未注册"}
        except Exception as e:
            logger.error(f"  飞书推送失败: {e}")
            steps["push"] = {"error": str(e)}
            errors["push"] = str(e)

        return {"steps": steps, "errors": errors}

    async def _workflow_daily_report(self, params: Dict) -> Dict[str, Any]:
        """每日快报工作流（精简版）"""
        steps = {}
        # 1. 爬取最新财报
        try:
            crawler = self.agents.get("report_crawler")
            if crawler:
                steps["crawl"] = await crawler.execute({"mode": "daily", **params})
        except Exception as e:
            steps["crawl"] = {"error": str(e)}

        # 2. 因子提取
        try:
            extractor = self.agents.get("factor_extractor")
            if extractor:
                steps["extract"] = await extractor.execute(steps.get("crawl", {}))
        except Exception as e:
            steps["extract"] = {"error": str(e)}

        # 3. 量化分析
        try:
            quant = self.agents.get("quant_model")
            if quant:
                steps["quant"] = await quant.execute(steps.get("extract", {}))
        except Exception as e:
            steps["quant"] = {"error": str(e)}

        # 4. 可视化
        try:
            viz = self.agents.get("visualization")
            if viz:
                steps["viz"] = await viz.execute({
                    "factors": steps.get("extract", {}).get("factors", []),
                    "quant_result": steps.get("quant", {}),
                })
        except Exception as e:
            steps["viz"] = {"error": str(e)}

        # 5. 推送
        try:
            pusher = self.agents.get("push")
            if pusher:
                steps["push"] = await pusher.execute(steps.get("viz", {}))
        except Exception as e:
            steps["push"] = {"error": str(e)}

        return steps

    async def _workflow_backfill(self, params: Dict) -> Dict[str, Any]:
        """回填历史财报工作流"""
        steps = {}
        try:
            crawler = self.agents.get("report_crawler")
            if crawler:
                steps["crawl"] = await crawler.execute({"mode": "backfill", **params})
            extractor = self.agents.get("factor_extractor")
            if extractor:
                steps["extract"] = await extractor.execute(steps.get("crawl", {}))
            kb = self.agents.get("knowledge_base")
            if kb:
                steps["knowledge"] = await kb.execute(steps.get("extract", {}))
        except Exception as e:
            steps["error"] = str(e)
        return steps

    def get_agent_status(self) -> Dict[str, Any]:
        return {
            "agents": {aid: {"running": a.is_running, "description": a.description}
                       for aid, a in self.agents.items()},
            "bus_status": message_bus.get_status(),
            "workflow_running": self._running,
        }


orchestrator = Orchestrator()
