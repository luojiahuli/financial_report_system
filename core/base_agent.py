"""
财报分析多智能体系统 - Agent基类
"""
import asyncio
import logging
import uuid
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from datetime import datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Agent(ABC):
    """
    Agent基类
    所有Agent都继承自此类
    """

    def __init__(self, agent_id: str, description: str = ""):
        self.agent_id = agent_id
        self.description = description
        self._running = False
        self._message_handlers: Dict[str, callable] = {}
        self._state: Dict[str, Any] = {}
        self._tool_registry: Dict[str, callable] = {}

    @property
    def name(self) -> str:
        return self.agent_id

    @property
    def is_running(self) -> bool:
        return self._running

    def register_handler(self, action: str, handler: callable):
        """注册消息处理器"""
        self._message_handlers[action] = handler
        logger.info(f"[{self.agent_id}] 注册处理器: {action}")

    def register_tool(self, tool_name: str, tool_func: callable):
        """注册工具函数"""
        self._tool_registry[tool_name] = tool_func
        logger.info(f"[{self.agent_id}] 注册工具: {tool_name}")

    async def handle_message(self, message: 'Message'):
        """处理收到的消息"""
        action = message.content.get("action", "")
        if action in self._message_handlers:
            handler = self._message_handlers[action]
            if asyncio.iscoroutinefunction(handler):
                result = await handler(message)
            else:
                result = handler(message)
            return result
        return {"status": "no_handler", "action": action}

    def get_state(self, key: Optional[str] = None) -> Any:
        """获取状态"""
        if key:
            return self._state.get(key)
        return self._state.copy()

    def set_state(self, key: str, value: Any):
        """设置状态"""
        self._state[key] = value

    def start(self):
        """启动Agent"""
        self._running = True
        logger.info(f"[{self.agent_id}] Agent已启动")

    def stop(self):
        """停止Agent"""
        self._running = False
        logger.info(f"[{self.agent_id}] Agent已停止")

    async def run_async(self, *args, **kwargs) -> Dict[str, Any]:
        """异步执行主任务（子类实现）"""
        return await self.execute(*args, **kwargs)

    @abstractmethod
    async def execute(self, *args, **kwargs) -> Dict[str, Any]:
        """执行主要任务（子类必须实现）"""
        pass

    def log(self, level: str, msg: str):
        """日志"""
        getattr(logger, level.lower(), logger.info)(f"[{self.agent_id}] {msg}")
