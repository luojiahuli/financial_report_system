"""
财务因子提取Agent
从原始财报数据中提取标准化财务因子，构建分析特征
"""
import asyncio
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

import numpy as np
import requests

from core.base_agent import Agent

logger = logging.getLogger(__name__)

# 关键财务因子定义
FINANCIAL_FACTORS = [
    # 盈利能力
    {"code": "gross_margin", "name": "毛利率", "category": "profitability", "unit": "%"},
    {"code": "net_margin", "name": "净利率", "category": "profitability", "unit": "%"},
    {"code": "roe", "name": "净资产收益率(ROE)", "category": "profitability", "unit": "%"},
    {"code": "roa", "name": "资产收益率(ROA)", "category": "profitability", "unit": "%"},
    # 成长能力
    {"code": "revenue_growth", "name": "营收增长率", "category": "growth", "unit": "%"},
    {"code": "profit_growth", "name": "净利润增长率", "category": "growth", "unit": "%"},
    {"code": "asset_growth", "name": "资产增长率", "category": "growth", "unit": "%"},
    # 财务结构
    {"code": "debt_ratio", "name": "资产负债率", "category": "structure", "unit": "%"},
    {"code": "current_ratio", "name": "流动比率", "category": "structure", "unit": "ratio"},
    # 运营效率
    {"code": "asset_turnover", "name": "资产周转率", "category": "operation", "unit": "ratio"},
    {"code": "inventory_turnover", "name": "存货周转率", "category": "operation", "unit": "ratio"},
    # 每股指标
    {"code": "eps", "name": "每股收益(EPS)", "category": "per_share", "unit": "元"},
    {"code": "bps", "name": "每股净资产", "category": "per_share", "unit": "元"},
    # 市场指标
    {"code": "pe_ratio", "name": "市盈率(PE)", "category": "market", "unit": "ratio"},
    {"code": "pb_ratio", "name": "市净率(PB)", "category": "market", "unit": "ratio"},
]


class FactorExtractorAgent(Agent):
    """
    财务因子提取Agent
    从财报数据提取标准化因子，支持历史对比和行业对标
    """

    def __init__(self, cache_dir: str = "data/reports_cache"):
        super().__init__("factor_extractor", "财务因子提取Agent")
        self.cache_dir = Path(cache_dir)
        self.db_path = self.cache_dir / "reports.db"
        self.factors_def = FINANCIAL_FACTORS

    async def execute(self, params: Dict = None) -> Dict[str, Any]:
        """
        执行因子提取
        输入: reports (List[Dict]) - 原始财报数据
        输出: factors (List[Dict]) - 提取的标准化因子
        """
        params = params or {}
        reports = params.get("reports", [])

        if not reports:
            # 从数据库读取最近缓存
            reports = self._load_from_db()

        logger.info(f"[FactorExtractor] 开始提取因子, 财报数={len(reports)}")
        extracted = self._extract_factors(reports)
        computed = self._compute_derived_factors(extracted)
        normalized = self._normalize_factors(computed)

        logger.info(f"[FactorExtractor] 提取完成: {len(computed)} 条记录, {len(self.factors_def)} 种因子")
        return {
            "factors": computed,
            "normalized": normalized,
            "factor_count": len(self.factors_def),
            "record_count": len(computed),
        }

    def _load_from_db(self) -> List[Dict]:
        """从数据库加载最新财报"""
        if not self.db_path.exists():
            return []
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM reports ORDER BY report_date DESC LIMIT 50")
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def _extract_factors(self, reports: List[Dict]) -> List[Dict]:
        """提取基础财务因子"""
        results = []
        for report in reports:
            stock = report.get("stock_code", "")
            date = report.get("report_date", "")
            try:
                revenue = float(report.get("revenue") or 0)
                net_profit = float(report.get("net_profit") or 0)
                total_assets = float(report.get("total_assets") or 1)
                total_liabilities = float(report.get("total_liabilities") or 0)
                eps = float(report.get("eps") or 0)
                roe = float(report.get("roe") or 0)

                # 基础指标
                gross_margin = None
                if revenue > 0 and report.get("gross_margin") is not None:
                    gross_margin = float(report.get("gross_margin"))

                net_margin = (net_profit / revenue * 100) if revenue > 0 else None
                roa = (net_profit / total_assets * 100) if total_assets > 0 else None
                debt_ratio = (total_liabilities / total_assets * 100) if total_assets > 0 else None

                record = {
                    "stock_code": stock,
                    "stock_name": report.get("stock_name", ""),
                    "report_date": date,
                    "revenue": revenue,
                    "net_profit": net_profit,
                    "total_assets": total_assets,
                    "total_liabilities": total_liabilities,
                    "eps": eps,
                    "roe": roe,
                    "gross_margin": gross_margin,
                    "net_margin": net_margin,
                    "roa": roa,
                    "debt_ratio": debt_ratio,
                }
                results.append(record)
            except Exception as e:
                logger.warning(f"[FactorExtractor] 提取 {stock} {date} 失败: {e}")
        return results

    def _compute_derived_factors(self, base_records: List[Dict]) -> List[Dict]:
        """计算派生因子（增长率、同比等）"""
        # 按股票分组，计算同比增长率
        stock_records: Dict[str, List[Dict]] = {}
        for rec in base_records:
            code = rec["stock_code"]
            if code not in stock_records:
                stock_records[code] = []
            stock_records[code].append(rec)

        enriched = []
        for code, records in stock_records.items():
            # 按日期排序
            records.sort(key=lambda x: x.get("report_date", ""), reverse=True)
            for i, rec in enumerate(records):
                new_rec = rec.copy()
                # 对比上期
                if i + 1 < len(records):
                    prev = records[i + 1]
                    # 营收增长率
                    if prev.get("revenue", 0) > 0:
                        new_rec["revenue_growth"] = (
                            (rec["revenue"] - prev["revenue"]) / prev["revenue"] * 100
                        )
                    # 净利润增长率
                    if prev.get("net_profit", 0) > 0:
                        new_rec["profit_growth"] = (
                            (rec["net_profit"] - prev["net_profit"]) / prev["net_profit"] * 100
                        )
                    # 资产增长率
                    if prev.get("total_assets", 0) > 0:
                        new_rec["asset_growth"] = (
                            (rec["total_assets"] - prev["total_assets"]) / prev["total_assets"] * 100
                        )
                enriched.append(new_rec)

        return enriched

    def _normalize_factors(self, records: List[Dict]) -> Dict[str, List[Dict]]:
        """标准化因子（z-score）"""
        if not records:
            return {}

        # 选取数值型因子进行标准化
        numeric_keys = ["gross_margin", "net_margin", "roe", "roa", "debt_ratio",
                        "revenue_growth", "profit_growth", "eps"]
        normalized = {}
        for key in numeric_keys:
            values = [r.get(key) for r in records if r.get(key) is not None]
            if values:
                mean = np.mean(values)
                std = np.std(values) + 1e-9
                for rec in records:
                    if rec.get(key) is not None:
                        rec[f"{key}_zscore"] = (rec[key] - mean) / std
        return normalized

    def get_factor_summary(self, factors: List[Dict]) -> Dict[str, Any]:
        """因子统计摘要"""
        if not factors:
            return {}
        summary = {}
        for key in ["revenue", "net_profit", "roe", "gross_margin", "net_margin"]:
            vals = [f.get(key) for f in factors if f.get(key) is not None]
            if vals:
                summary[key] = {
                    "mean": round(np.mean(vals), 2),
                    "median": round(np.median(vals), 2),
                    "min": round(np.min(vals), 2),
                    "max": round(np.max(vals), 2),
                    "count": len(vals),
                }
        return summary
