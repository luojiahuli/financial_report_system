"""
GitHub Agent
管理代码上传、版本控制
"""
import asyncio
import json
import logging
import os
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from core.base_agent import Agent

logger = logging.getLogger(__name__)


class GitHubAgent(Agent):
    """
    GitHub Agent
    负责将代码推送到GitHub仓库
    """

    def __init__(self, repo_path: str = "."):
        super().__init__("github", "GitHub推送Agent")
        self.repo_path = Path(repo_path)
        self.remote_url = None

    async def execute(self, params: Dict = None) -> Dict[str, Any]:
        """
        执行GitHub操作
        输入: action (init|push|commit), message, repo_url
        输出: result
        """
        params = params or {}
        action = params.get("action", "push")
        message = params.get("message", f"Update: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
        repo_url = params.get("repo_url", "")

        logger.info(f"[GitHub] 执行操作: {action}")

        try:
            if action == "init":
                return await self._init_repo(params)
            elif action == "push":
                return await self._push_changes(message, repo_url)
            elif action == "commit":
                return await self._commit(message)
            else:
                return {"status": "error", "reason": f"未知操作: {action}"}
        except Exception as e:
            logger.error(f"[GitHub] 操作失败: {e}")
            return {"status": "error", "reason": str(e)}

    async def _init_repo(self, params: Dict) -> Dict[str, Any]:
        """初始化Git仓库"""
        if not self._has_git():
            return {"status": "error", "reason": "git未安装"}

        try:
            # 初始化（如果不存在.git）
            if not (self.repo_path / ".git").exists():
                subprocess.run(["git", "init"], cwd=str(self.repo_path), check=True, capture_output=True)
                logger.info("[GitHub] Git仓库已初始化")

            # 设置远程仓库
            repo_url = params.get("repo_url", "")
            if repo_url:
                subprocess.run(["git", "remote", "add", "origin", repo_url],
                              cwd=str(self.repo_path), check=True, capture_output=True)
                logger.info(f"[GitHub] 远程仓库已设置: {repo_url}")

            # 创建.gitignore
            self._ensure_gitignore()

            return {"status": "success", "action": "init"}
        except subprocess.CalledProcessError as e:
            return {"status": "error", "reason": e.stderr.decode() if e.stderr else str(e)}

    def _ensure_gitignore(self):
        """确保.gitignore存在"""
        gitignore = self.repo_path / ".gitignore"
        patterns = [
            "__pycache__/",
            "*.pyc",
            ".env",
            "data/reports_cache/",
            "data/knowledge_base/*.db",
            "models/*.pkl",
            "reports/*.html",
            "reports/*.png",
            ".DS_Store",
            "*.log",
        ]
        if gitignore.exists():
            existing = gitignore.read_text()
            patterns = [p for p in patterns if p not in existing]
        if patterns:
            gitignore.write_text(
                (gitignore.read_text() + "\n" + "\n".join(patterns) + "\n")
                if gitignore.exists() else "\n".join(patterns) + "\n"
            )
        logger.info("[GitHub] .gitignore已更新")

    def _has_git(self) -> bool:
        """检查git是否可用"""
        try:
            subprocess.run(["git", "--version"], check=True, capture_output=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            return False

    async def _commit(self, message: str) -> Dict[str, Any]:
        """提交更改"""
        if not self._has_git():
            return {"status": "error", "reason": "git未安装"}

        try:
            # 添加所有文件
            subprocess.run(["git", "add", "."], cwd=str(self.repo_path), check=True, capture_output=True)

            # 检查是否有更改
            status = subprocess.run(["git", "status", "--porcelain"],
                                    cwd=str(self.repo_path), capture_output=True, text=True)
            if not status.stdout.strip():
                logger.info("[GitHub] 没有需要提交的文件")
                return {"status": "no_changes"}

            # 提交
            subprocess.run(["git", "commit", "-m", message],
                          cwd=str(self.repo_path), check=True, capture_output=True)
            logger.info(f"[GitHub] 提交成功: {message}")
            return {"status": "success", "action": "commit", "message": message}
        except subprocess.CalledProcessError as e:
            return {"status": "error", "reason": e.stderr.decode() if e.stderr else str(e)}

    async def _push_changes(self, message: str, repo_url: str = "") -> Dict[str, Any]:
        """提交并推送"""
        # 如果没有git仓库，先初始化
        if not (self.repo_path / ".git").exists():
            init_result = await self._init_repo({"repo_url": repo_url})
            if init_result.get("status") == "error":
                return init_result

        # 提交
        commit_result = await self._commit(message)
        if commit_result.get("status") == "no_changes":
            return {"status": "no_changes"}
        if commit_result.get("status") == "error":
            return commit_result

        # 推送
        try:
            branch = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=str(self.repo_path), capture_output=True, text=True,
            ).stdout.strip() or "main"

            result = subprocess.run(
                ["git", "push", "-u", "origin", branch],
                cwd=str(self.repo_path), capture_output=True, text=True, timeout=60,
            )
            if result.returncode == 0:
                logger.info(f"[GitHub] 推送成功: origin/{branch}")
                return {"status": "success", "branch": branch}
            else:
                err = result.stderr.decode() if result.stderr else ""
                # 可能是认证问题
                if "authentication" in err.lower() or "permission denied" in err.lower():
                    return {
                        "status": "auth_error",
                        "reason": "GitHub认证失败，请检查token或SSH key",
                        "hint": "设置GH_TOKEN环境变量或配置git credential",
                    }
                return {"status": "error", "reason": err}
        except subprocess.TimeoutExpired:
            return {"status": "error", "reason": "推送超时"}
        except Exception as e:
            return {"status": "error", "reason": str(e)}

    def get_status(self) -> Dict[str, Any]:
        """获取Git状态"""
        if not self._has_git() or not (self.repo_path / ".git").exists():
            return {"git_available": False, "repo_initialized": False}

        try:
            status = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(self.repo_path), capture_output=True, text=True,
            )
            branch = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                cwd=str(self.repo_path), capture_output=True, text=True,
            ).stdout.strip()

            remote = subprocess.run(
                ["git", "remote", "get-url", "origin"],
                cwd=str(self.repo_path), capture_output=True, text=True,
            ).stdout.strip()

            return {
                "git_available": True,
                "repo_initialized": True,
                "branch": branch,
                "remote": remote,
                "has_changes": bool(status.stdout.strip()),
                "changed_files": len(status.stdout.strip().splitlines()) if status.stdout.strip() else 0,
            }
        except Exception as e:
            return {"git_available": True, "repo_initialized": False, "error": str(e)}
