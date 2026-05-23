"""
知识库Agent
管理财务分析知识库：因子定义、行业基准、财报摘要等
"""
import asyncio
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from core.base_agent import Agent

logger = logging.getLogger(__name__)


FACTOR_DEFINITIONS = {
    "gross_margin": {
        "name": "毛利率",
        "formula": "(营业收入-营业成本)/营业收入×100%",
        "meaning": "衡量核心业务盈利能力，越高越好",
        "good_threshold": ">30%",
        "unit": "%",
    },
    "net_margin": {
        "name": "净利率",
        "formula": "净利润/营业收入×100%",
        "meaning": "综合盈利水平，反映最终获利能力",
        "good_threshold": ">15%",
        "unit": "%",
    },
    "roe": {
        "name": "净资产收益率(ROE)",
        "formula": "净利润/平均净资产×100%",
        "meaning": "股东权益回报率，巴菲特最看重的指标",
        "good_threshold": ">15%",
        "unit": "%",
    },
    "roa": {
        "name": "资产收益率(ROA)",
        "formula": "净利润/平均总资产×100%",
        "meaning": "企业资产利用效率",
        "good_threshold": ">5%",
        "unit": "%",
    },
    "revenue_growth": {
        "name": "营收增长率",
        "formula": "(本期营收-上期营收)/上期营收×100%",
        "meaning": "衡量业务扩张速度",
        "good_threshold": ">20%",
        "unit": "%",
    },
    "profit_growth": {
        "name": "净利润增长率",
        "formula": "(本期净利润-上期净利润)/上期净利润×100%",
        "meaning": "衡量盈利成长性",
        "good_threshold": ">15%",
        "unit": "%",
    },
    "debt_ratio": {
        "name": "资产负债率",
        "formula": "总负债/总资产×100%",
        "meaning": "财务杠杆水平，过高有风险",
        "good_threshold": "<50%",
        "unit": "%",
    },
    "eps": {
        "name": "每股收益(EPS)",
        "formula": "净利润/总股本",
        "meaning": "每股创造的利润",
        "good_threshold": "越高越好",
        "unit": "元",
    },
}


class KnowledgeBaseAgent(Agent):
    """
    知识库Agent
    存储和管理财务分析知识库
    """

    def __init__(self, kb_dir: str = "data/knowledge_base"):
        super().__init__("knowledge_base", "知识库Agent")
        self.kb_dir = Path(kb_dir)
        self.kb_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.kb_dir / "knowledge.db"
        self._init_db()

    def _init_db(self):
        """初始化知识库数据库"""
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()

        # 因子定义表
        c.execute("""
            CREATE TABLE IF NOT EXISTS factor_definitions (
                code TEXT PRIMARY KEY,
                name TEXT,
                formula TEXT,
                meaning TEXT,
                good_threshold TEXT,
                unit TEXT,
                updated_at TEXT
            )
        """)

        # 财报摘要表
        c.execute("""
            CREATE TABLE IF NOT EXISTS report_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                stock_code TEXT,
                stock_name TEXT,
                report_date TEXT,
                summary TEXT,
                key_findings TEXT,
                risk_factors TEXT,
                created_at TEXT,
                UNIQUE(stock_code, report_date)
            )
        """)

        # 行业基准表
        c.execute("""
            CREATE TABLE IF NOT EXISTS industry_benchmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                industry TEXT,
                factor_code TEXT,
                avg_value REAL,
                median_value REAL,
                p25_value REAL,
                p75_value REAL,
                sample_count INTEGER,
                updated_at TEXT
            )
        """)

        conn.commit()
        conn.close()

        # 初始化因子定义
        self._init_factor_definitions()

    def _init_factor_definitions(self):
        """初始化因子定义"""
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()
        for code, info in FACTOR_DEFINITIONS.items():
            c.execute("""
                INSERT OR IGNORE INTO factor_definitions
                (code, name, formula, meaning, good_threshold, unit, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (code, info["name"], info["formula"], info["meaning"],
                  info["good_threshold"], info["unit"], datetime.now().isoformat()))
        conn.commit()
        conn.close()

    async def execute(self, params: Dict = None) -> Dict[str, Any]:
        """
        执行知识库更新
        输入: factors (List[Dict]) - 财务因子
        输出: 知识库更新结果
        """
        params = params or {}
        factors = params.get("factors", [])

        logger.info(f"[KnowledgeBase] 开始更新知识库, 因子数={len(factors)}")

        # 更新财报摘要
        summary_count = self._update_report_summaries(factors)

        # 更新行业基准
        benchmark_count = self._update_industry_benchmarks(factors)

        return {
            "summary_count": summary_count,
            "benchmark_count": benchmark_count,
            "status": "updated",
        }

    def _update_report_summaries(self, factors: List[Dict]):
        """更新财报摘要"""
        if not factors:
            return 0
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()
        count = 0
        for f in factors:
            try:
                summary = self._generate_summary(f)
                key_findings = self._generate_key_findings(f)
                risk_factors = self._generate_risk_factors(f)
                c.execute("""
                    INSERT OR REPLACE INTO report_summaries
                    (stock_code, stock_name, report_date, summary, key_findings,
                     risk_factors, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, (
                    f.get("stock_code"), f.get("stock_name"), f.get("report_date"),
                    summary, json.dumps(key_findings, ensure_ascii=False),
                    json.dumps(risk_factors, ensure_ascii=False),
                    datetime.now().isoformat(),
                ))
                count += 1
            except Exception as e:
                logger.warning(f"[KnowledgeBase] 摘要更新失败: {e}")
        conn.commit()
        conn.close()
        logger.info(f"[KnowledgeBase] 财报摘要更新: {count} 条")
        return count

    def _generate_summary(self, factor: Dict) -> str:
        """生成单条财报摘要"""
        parts = []
        code = factor.get("stock_code", "")
        name = factor.get("stock_name", code)
        date = factor.get("report_date", "")

        roe = factor.get("roe")
        if roe:
            parts.append(f"ROE为{roe:.1f}%，{'优秀' if roe > 15 else '良好' if roe > 8 else '一般'}")

        rg = factor.get("revenue_growth")
        if rg:
            parts.append(f"营收同比增长{rg:.1f}%")

        pg = factor.get("profit_growth")
        if pg:
            parts.append(f"净利润同比增长{pg:.1f}%")

        gm = factor.get("gross_margin")
        if gm:
            parts.append(f"毛利率{gm:.1f}%")

        return f"{name}({code})于{date}发布财报：{', '.join(parts)}。"

    def _generate_key_findings(self, factor: Dict) -> List[str]:
        """生成关键发现"""
        findings = []
        if factor.get("roe", 0) > 15:
            findings.append("ROE表现优秀，股东回报率高")
        if factor.get("revenue_growth", 0) > 20:
            findings.append("营收增长强劲，业务扩张顺利")
        if factor.get("profit_growth", 0) > factor.get("revenue_growth", 0):
            findings.append("净利润增速快于营收，运营效率提升")
        if factor.get("gross_margin", 0) > 30:
            findings.append("毛利率较高，定价能力强")
        return findings

    def _generate_risk_factors(self, factor: Dict) -> List[str]:
        """生成风险因素"""
        risks = []
        if factor.get("debt_ratio", 0) > 70:
            risks.append("资产负债率偏高，偿债压力较大")
        if factor.get("profit_growth", 0) < 0:
            risks.append("净利润同比下滑，需关注持续性")
        if factor.get("gross_margin", 0) and factor.get("gross_margin") < 10:
            risks.append("毛利率偏低，竞争压力大")
        return risks

    def _update_industry_benchmarks(self, factors: List[Dict]) -> int:
        """更新行业基准（按股票简单分组建）"""
        if not factors:
            return 0

        # 简化版：按ROE等核心指标计算全市场基准
        import numpy as np
        conn = sqlite3.connect(str(self.db_path))
        c = conn.cursor()
        count = 0

        for factor_code in ["roe", "gross_margin", "net_margin", "debt_ratio"]:
            vals = [f.get(factor_code) for f in factors if f.get(factor_code) is not None]
            if vals:
                c.execute("""
                    INSERT OR REPLACE INTO industry_benchmarks
                    (industry, factor_code, avg_value, median_value, p25_value, p75_value,
                     sample_count, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    "全市场", factor_code, round(np.mean(vals), 2),
                    round(np.median(vals), 2),
                    round(np.percentile(vals, 25), 2),
                    round(np.percentile(vals, 75), 2),
                    len(vals), datetime.now().isoformat(),
                ))
                count += 1

        conn.commit()
        conn.close()
        logger.info(f"[KnowledgeBase] 行业基准更新: {count} 条")
        return count

    def query(self, query_text: str) -> Dict[str, Any]:
        """查询知识库"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        # 查询因子定义
        c.execute("SELECT * FROM factor_definitions WHERE name LIKE ? OR code LIKE ?",
                  (f"%{query_text}%", f"%{query_text}%"))
        factors = [dict(row) for row in c.fetchall()]

        # 查询财报摘要
        c.execute("SELECT * FROM report_summaries WHERE stock_name LIKE ? OR stock_code LIKE ? ORDER BY report_date DESC",
                  (f"%{query_text}%", f"%{query_text}%"))
        summaries = [dict(row) for row in c.fetchall()]

        conn.close()
        return {"factor_definitions": factors, "report_summaries": summaries}

    def export_knowledge_base(self) -> Dict[str, Any]:
        """导出完整知识库"""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        c = conn.cursor()

        c.execute("SELECT * FROM factor_definitions")
        factors = [dict(row) for row in c.fetchall()]

        c.execute("SELECT * FROM report_summaries ORDER BY report_date DESC")
        summaries = [dict(row) for row in c.fetchall()]

        c.execute("SELECT * FROM industry_benchmarks")
        benchmarks = [dict(row) for row in c.fetchall()]

        conn.close()
        return {
            "factor_definitions": factors,
            "report_summaries": summaries,
            "industry_benchmarks": benchmarks,
            "exported_at": datetime.now().isoformat(),
        }
