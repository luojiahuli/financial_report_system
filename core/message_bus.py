"""
财报分析多智能体系统 - 消息总线
"""
import uuid
import asyncio
import logging
from dataclasses import dataclass, field
from typing import Dict, List, Callable, Any, Optional
from datetime import datetime
from enum import Enum

logger = logging.getLogger(__name__)


class MessageType(Enum):
    REQUEST = "request"
    RESPONSE = "response"
    BROADCAST = "broadcast"
    HEARTBEAT = "heartbeat"


class Priority(Enum):
    LOW = 0
    NORMAL = 1
    HIGH = 2
    URGENT = 3


@dataclass
class Message:
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    type: MessageType = MessageType.REQUEST
    sender: str = ""
    receivers: List[str] = field(default_factory=list)
    content: Dict[str, Any] = field(default_factory=dict)
    priority: Priority = Priority.NORMAL
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    correlation_id: Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "sender": self.sender,
            "receivers": self.receivers,
            "content": self.content,
            "priority": self.priority.value,
            "timestamp": self.timestamp,
            "correlation_id": self.correlation_id,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Message":
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            type=MessageType(data.get("type", "request")),
            sender=data.get("sender", ""),
            receivers=data.get("receivers", []),
            content=data.get("content", {}),
            priority=Priority(data.get("priority", 1)),
            timestamp=data.get("timestamp", datetime.now().isoformat()),
            correlation_id=data.get("correlation_id"),
        )


class MessageBus:
    """
    消息总线 - Agent间通信的核心
    """

    def __init__(self):
        self._subscribers: Dict[str, Callable] = {}
        self._pending_responses: Dict[str, asyncio.Future] = {}
        self._history: List[Message] = []
        self._lock = asyncio.Lock()

    def subscribe(self, agent_id: str, callback: Callable[[Message], None]):
        self._subscribers[agent_id] = callback
        logger.info(f"[MessageBus] Agent '{agent_id}' 订阅消息")

    def unsubscribe(self, agent_id: str):
        if agent_id in self._subscribers:
            del self._subscribers[agent_id]

    async def send(self, message: Message):
        async with self._lock:
            self._history.append(message)

        if message.correlation_id:
            future = asyncio.get_event_loop().create_future()
            self._pending_responses[message.correlation_id] = future

        if message.receivers:
            for receiver in message.receivers:
                if receiver in self._subscribers:
                    try:
                        cb = self._subscribers[receiver]
                        if asyncio.iscoroutinefunction(cb):
                            await cb(message)
                        else:
                            cb(message)
                    except Exception as e:
                        logger.error(f"[MessageBus] 消息发送失败 {receiver}: {e}")
        else:
            for agent_id, cb in self._subscribers.items():
                if agent_id != message.sender:
                    try:
                        if asyncio.iscoroutinefunction(cb):
                            await cb(message)
                        else:
                            cb(message)
                    except Exception as e:
                        logger.error(f"[MessageBus] 广播失败 {agent_id}: {e}")

        logger.info(f"[MessageBus] {message.sender} -> {message.receivers or 'BROADCAST'}: {message.content.get('action', 'N/A')}")

    async def request(self, sender: str, receiver: str, content: Dict, timeout: float = 60) -> Message:
        correlation_id = str(uuid.uuid4())
        request_msg = Message(
            type=MessageType.REQUEST,
            sender=sender,
            receivers=[receiver],
            content=content,
            correlation_id=correlation_id,
        )
        await self.send(request_msg)
        try:
            response = await asyncio.wait_for(
                self._pending_responses[correlation_id],
                timeout=timeout,
            )
            del self._pending_responses[correlation_id]
            return response
        except asyncio.TimeoutError:
            if correlation_id in self._pending_responses:
                del self._pending_responses[correlation_id]
            raise TimeoutError(f"请求超时: {receiver}")

    def respond(self, message: Message, content: Dict):
        response = Message(
            type=MessageType.RESPONSE,
            sender=message.receivers[0] if message.receivers else "",
            receivers=[message.sender],
            content=content,
            correlation_id=message.id,
        )
        asyncio.create_task(self.send(response))

    def get_history(self, agent_id: Optional[str] = None, limit: int = 100) -> List[Message]:
        if agent_id:
            return [m for m in self._history if m.sender == agent_id or agent_id in m.receivers][-limit:]
        return self._history[-limit:]

    def get_status(self) -> Dict:
        return {
            "subscribers": list(self._subscribers.keys()),
            "history_size": len(self._history),
            "pending_responses": len(self._pending_responses),
        }


message_bus = MessageBus()
