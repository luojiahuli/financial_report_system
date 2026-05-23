"""
推送Agent
截图H5报告并推送至飞书
"""
import asyncio
import json
import logging
import os
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

import requests
from dotenv import load_dotenv

from core.base_agent import Agent

logger = logging.getLogger(__name__)

load_dotenv()


class PushAgent(Agent):
    """
    推送Agent
    负责截图H5报告并推送至飞书
    """

    def __init__(self):
        super().__init__("push", "飞书推送Agent")
        self.feishu_token: Optional[str] = None
        self.token_expires_at: float = 0

    async def execute(self, params: Dict = None) -> Dict[str, Any]:
        """
        执行推送
        输入: report_path, signals, factors
        输出: push_result
        """
        params = params or {}
        report_path = params.get("report_path", "")
        signals = params.get("signals", [])
        factors = params.get("factors", [])

        if not report_path:
            # 找最新报告
            report_dir = Path("reports")
            if report_dir.exists():
                htmls = sorted(report_dir.glob("financial_report_*.html"), reverse=True)
                if htmls:
                    report_path = str(htmls[0])

        if not report_path or not Path(report_path).exists():
            logger.warning("[Push] 报告不存在，跳过推送")
            return {"status": "skipped", "reason": "report_not_found"}

        logger.info(f"[Push] 开始推送: {report_path}")

        # Step 1: Playwright截图
        screenshot_path = await self._screenshot(report_path)
        if not screenshot_path:
            return {"status": "error", "reason": "screenshot_failed"}

        # Step 2: 获取飞书token
        token = await self._get_token()
        if not token:
            return {"status": "error", "reason": "feishu_auth_failed"}

        # Step 3: 上传图片到飞书
        image_key = await self._upload_image(screenshot_path, token)
        if not image_key:
            return {"status": "error", "reason": "feishu_upload_failed"}

        # Step 4: 发送消息
        result = await self._send_message(token, image_key, signals)
        return result

    async def _screenshot(self, report_path: str) -> Optional[str]:
        """Playwright截图"""
        try:
            from playwright.async_api import async_playwright
        except ImportError:
            logger.warning("[Push] Playwright未安装，尝试用其他方式")
            return await self._screenshot_fallback(report_path)

        screenshot_path = report_path.replace(".html", ".png")
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch()
                page = await browser.new_page(viewport={"width": 1400, "height": 900})
                await page.goto(f"file://{report_path}")
                await asyncio.sleep(2)
                await page.screenshot(path=screenshot_path, full_page=True)
                await browser.close()
            logger.info(f"[Push] 截图完成: {screenshot_path}")
            return screenshot_path
        except Exception as e:
            logger.error(f"[Push] 截图失败: {e}")
            return None

    async def _screenshot_fallback(self, report_path: str) -> Optional[str]:
        """备用截图（用wkhtmltoimage）"""
        try:
            import subprocess
            screenshot_path = report_path.replace(".html", ".png")
            result = subprocess.run(
                ["wkhtmltoimage", "--width", "1400", report_path, screenshot_path],
                capture_output=True, timeout=30,
            )
            if result.returncode == 0 and Path(screenshot_path).exists():
                return screenshot_path
        except Exception as e:
            logger.warning(f"[Push] wkhtmltoimage失败: {e}")
        return None

    async def _get_token(self) -> Optional[str]:
        """获取飞书Tenant Access Token"""
        now = asyncio.get_event_loop().time()
        if self.feishu_token and now < self.token_expires_at:
            return self.feishu_token

        app_id = os.getenv("FEISHU_APP_ID")
        app_secret = os.getenv("FEISHU_APP_SECRET")
        if not app_id or not app_secret:
            logger.warning("[Push] 飞书凭据未配置，跳过推送")
            return None

        try:
            resp = requests.post(
                "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                json={"app_id": app_id, "app_secret": app_secret},
                timeout=10,
            )
            data = resp.json()
            if data.get("code") == 0:
                self.feishu_token = data["tenant_access_token"]
                self.token_expires_at = now + data.get("expire", 7200) - 60
                return self.feishu_token
        except Exception as e:
            logger.error(f"[Push] 获取飞书token失败: {e}")
        return None

    async def _upload_image(self, image_path: str, token: str) -> Optional[str]:
        """上传图片到飞书"""
        app_id = os.getenv("FEISHU_APP_ID")
        if not app_id:
            return None

        try:
            with open(image_path, "rb") as f:
                files = {"image": (Path(image_path).name, f, "image/png")}
                data = {"image_type": "message"}
                headers = {"Authorization": f"Bearer {token}"}
                resp = requests.post(
                    f"https://open.feishu.cn/open-apis/im/v1/images",
                    headers=headers, data=data, files=files, timeout=30,
                )
            result = resp.json()
            if result.get("code") == 0:
                return result["data"]["image_key"]
        except Exception as e:
            logger.error(f"[Push] 图片上传失败: {e}")
        return None

    async def _send_message(self, token: str, image_key: str, signals: List[Dict]) -> Dict[str, Any]:
        """发送飞书消息"""
        chat_id = os.getenv("FEISHU_CHAT_ID")
        if not chat_id:
            logger.warning("[Push] FEISHU_CHAT_ID未配置，跳过推送")
            return {"status": "skipped", "reason": "chat_id_not_configured"}

        # 统计信号
        buy = len([s for s in signals if s.get("signal") == "买入"])
        sell = len([s for s in signals if s.get("signal") == "卖出"])
        hold = len([s for s in signals if s.get("signal") == "持有"])

        content = {
            "image_key": image_key,
        }

        text_content = json.dumps([
            {"tag": "text", "text": f"📊 财报分析报告 · {datetime.now().strftime('%H:%M')}\n\n"},
            {"tag": "text", "text": f"🔥 买入信号: {buy}只\n"},
            {"tag": "text", "text": f"⚠️ 卖出信号: {sell}只\n"},
            {"tag": "text", "text": f"⏸️ 持有信号: {hold}只\n\n"},
            {"tag": "text", "text": "详见图片报告 · 仅供参考"},
        ])

        try:
            resp = requests.post(
                "https://open.feishu.cn/open-apis/im/v1/messages",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                },
                json={
                    "receive_id": chat_id,
                    "msg_type": "image",
                    "content": json.dumps(content),
                },
                params={"receive_id_type": "chat_id"},
                timeout=15,
            )
            result = resp.json()
            if result.get("code") == 0:
                logger.info(f"[Push] 飞书推送成功")
                return {"status": "success", "message_id": result.get("data", {}).get("message_id")}
            else:
                logger.error(f"[Push] 飞书推送失败: {result}")
                return {"status": "error", "reason": result}
        except Exception as e:
            logger.error(f"[Push] 发送失败: {e}")
            return {"status": "error", "reason": str(e)}
