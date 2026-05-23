"""
量化模型Agent
分析财务因子与股价的量化关系，构建预测模型
"""
import asyncio
import json
import logging
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional

import numpy as np
import pandas as pd
import requests

from core.base_agent import Agent

logger = logging.getLogger(__name__)

try:
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LinearRegression, Ridge
    from sklearn.model_selection import cross_val_score
    from sklearn.preprocessing import StandardScaler
    from sklearn.metrics import r2_score, mean_absolute_error
    HAS_SKLEARN = True
except ImportError:
    HAS_SKLEARN = False


class QuantModelAgent(Agent):
    """
    量化模型Agent
    1. 抓取股价数据
    2. 匹配财务因子与股价
    3. 训练因子-股价关系模型
    4. 输出信号（买入/卖出/持有）
    """

    def __init__(self, cache_dir: str = "data/reports_cache", model_dir: str = "models"):
        super().__init__("quant_model", "量化模型Agent")
        self.cache_dir = Path(cache_dir)
        self.model_dir = Path(model_dir)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.cache_dir / "reports.db"

    async def execute(self, params: Dict = None) -> Dict[str, Any]:
        """
        执行量化分析
        输入: factors (List[Dict]) - 财务因子
        输出: quant_result - 模型结果和信号
        """
        params = params or {}
        factors = params.get("factors", [])
        reports = params.get("reports", [])

        if not factors:
            factors = self._load_factors_from_db()

        logger.info(f"[QuantModel] 开始量化分析, 因子记录={len(factors)}")

        # Step 1: 抓取股价数据
        stock_codes = list(set(f.get("stock_code") for f in factors if f.get("stock_code")))
        price_data = await self._fetch_price_data(stock_codes)

        # Step 2: 构建因子-股价数据集
        dataset = self._build_dataset(factors, price_data)

        if not HAS_SKLEARN:
            return {
                "error": "sklearn未安装",
                "message": "pip install scikit-learn",
                "dataset_size": len(dataset),
            }

        # Step 3: 训练模型
        model_result = self._train_models(dataset)

        # Step 4: 生成信号
        signals = self._generate_signals(dataset, model_result)

        logger.info(f"[QuantModel] 分析完成, 数据集={len(dataset)}, 信号数={len(signals)}")
        return {
            "model_result": model_result,
            "signals": signals,
            "dataset_size": len(dataset),
            "feature_importance": model_result.get("feature_importance", {}),
        }

    async def _fetch_price_data(self, stock_codes: List[str]) -> Dict[str, List[Dict]]:
        """抓取股价数据（近90天）"""
        # 用AKShare免费接口
        price_data = {}
        try:
            import akshare as ak
            end_date = datetime.now().strftime("%Y%m%d")
            start_date = (datetime.now() - timedelta(days=90)).strftime("%Y%m%d")
            for code in stock_codes:
                try:
                    symbol = f"{'sh' if code.startswith('6') else 'sz'}{code}"
                    df = ak.stock_zh_a_hist(symbol=symbol, period="daily",
                                             start_date=start_date, end_date=end_date, adjust="qfq")
                    if not df.empty:
                        price_data[code] = df.to_dict("records")
                    await asyncio.sleep(0.2)
                except Exception as e:
                    logger.warning(f"[QuantModel] 获取 {code} 股价失败: {e}")
        except ImportError:
            logger.warning("[QuantModel] AKShare未安装，使用模拟数据")
            for code in stock_codes:
                price_data[code] = self._mock_price_data(code)
        return price_data

    def _mock_price_data(self, stock_code: str) -> List[Dict]:
        """生成模拟股价数据"""
        import random
        records = []
        base_price = 10.0
        for i in range(90):
            date = (datetime.now() - timedelta(days=89 - i)).strftime("%Y-%m-%d")
            base_price *= (1 + random.uniform(-0.03, 0.035))
            records.append({
                "日期": date,
                "开盘": round(base_price * 0.98, 2),
                "收盘": round(base_price, 2),
                "最高": round(base_price * 1.02, 2),
                "最低": round(base_price * 0.97, 2),
                "成交量": random.randint(1000000, 50000000),
            })
        return records

    def _build_dataset(self, factors: List[Dict], price_data: Dict[str, List[Dict]]) -> List[Dict]:
        """构建因子-股价训练数据集"""
        dataset = []
        for factor in factors:
            code = factor.get("stock_code", "")
            date = factor.get("report_date", "")
            if not code or not date or code not in price_data:
                continue

            prices = price_data.get(code, [])
            # 找最近交易日
            target_date = datetime.strptime(date, "%Y-%m-%d") if isinstance(date, str) else datetime.now()
            closest = min(prices, key=lambda p: abs(
                datetime.strptime(str(p.get("日期", "")), "%Y-%m-%d") - target_date
            ), default=None)
            if not closest:
                continue

            # 计算未来收益率（30天后）
            future_price = None
            for p in prices:
                p_date = datetime.strptime(str(p.get("日期", "")), "%Y-%m-%d")
                if (p_date - target_date).days == 30:
                    future_price = p.get("收盘")
                    break

            if future_price and closest.get("收盘"):
                future_return = (future_price - closest["收盘"]) / closest["收盘"] * 100
                record = {
                    "stock_code": code,
                    "stock_name": factor.get("stock_name", ""),
                    "report_date": date,
                    "price_date": closest.get("日期"),
                    "current_price": closest.get("收盘"),
                    "future_price": future_price,
                    "future_return": future_return,
                    "roe": factor.get("roe"),
                    "gross_margin": factor.get("gross_margin"),
                    "net_margin": factor.get("net_margin"),
                    "debt_ratio": factor.get("debt_ratio"),
                    "revenue_growth": factor.get("revenue_growth"),
                    "profit_growth": factor.get("profit_growth"),
                    "eps": factor.get("eps"),
                }
                dataset.append(record)
        return dataset

    def _train_models(self, dataset: List[Dict]) -> Dict[str, Any]:
        """训练多个量化模型"""
        if len(dataset) < 10:
            return {"error": "数据量不足，需要至少10条记录"}

        df = pd.DataFrame(dataset)
        feature_cols = ["roe", "gross_margin", "net_margin", "debt_ratio",
                        "revenue_growth", "profit_growth", "eps"]
        X = df[feature_cols].fillna(0)
        y = df["future_return"].values

        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)

        results = {}

        # 线性回归
        lr = LinearRegression()
        lr.fit(X_scaled, y)
        lr_scores = cross_val_score(lr, X_scaled, y, cv=3, scoring="r2")
        results["linear"] = {
            "r2": round(lr_scores.mean(), 4),
            "r2_std": round(lr_scores.std(), 4),
            "coef": {col: round(c, 4) for col, c in zip(feature_cols, lr.coef_)},
        }

        # Ridge回归
        ridge = Ridge(alpha=1.0)
        ridge.fit(X_scaled, y)
        ridge_scores = cross_val_score(ridge, X_scaled, y, cv=3, scoring="r2")
        results["ridge"] = {
            "r2": round(ridge_scores.mean(), 4),
            "r2_std": round(ridge_scores.std(), 4),
        }

        # 随机森林
        rf = RandomForestRegressor(n_estimators=50, max_depth=5, random_state=42)
        rf.fit(X_scaled, y)
        rf_scores = cross_val_score(rf, X_scaled, y, cv=3, scoring="r2")
        results["rf"] = {
            "r2": round(rf_scores.mean(), 4),
            "r2_std": round(rf_scores.std(), 4),
            "feature_importance": {col: round(f, 4) for col, f in zip(feature_cols, rf.feature_importances_)},
        }

        # 梯度提升
        gb = GradientBoostingRegressor(n_estimators=50, max_depth=3, random_state=42)
        gb.fit(X_scaled, y)
        gb_scores = cross_val_score(gb, X_scaled, y, cv=3, scoring="r2")
        results["gb"] = {
            "r2": round(gb_scores.mean(), 4),
            "r2_std": round(gb_scores.std(), 4),
            "feature_importance": {col: round(f, 4) for col, f in zip(feature_cols, gb.feature_importances_)},
        }

        # 最佳模型
        best = max(results.items(), key=lambda x: x[1].get("r2", -999))
        results["best_model"] = best[0]
        results["feature_importance"] = results.get(best[0], {}).get("feature_importance", {})

        # 保存模型
        self._save_model(gb, scaler, feature_cols)
        return results

    def _generate_signals(self, dataset: List[Dict], model_result: Dict) -> List[Dict]:
        """生成交易信号"""
        if not dataset or "error" in model_result:
            return []

        # 取最新数据按股票去重
        latest = {}
        for rec in sorted(dataset, key=lambda x: x.get("report_date", ""), reverse=True):
            code = rec["stock_code"]
            if code not in latest:
                latest[code] = rec

        fi = model_result.get("feature_importance", {})
        if not fi:
            fi = {"roe": 0.2, "gross_margin": 0.15, "net_margin": 0.15,
                  "debt_ratio": 0.1, "revenue_growth": 0.2, "profit_growth": 0.2, "eps": 0.1}

        signals = []
        for code, rec in latest.items():
            score = 0.0
            explanations = []

            # ROE评分
            roe = rec.get("roe", 0) or 0
            if roe > 15:
                score += fi.get("roe", 0.2) * 1
                explanations.append(f"ROE={roe:.1f}% (+)")
            elif roe < 5:
                score -= fi.get("roe", 0.2) * 1
                explanations.append(f"ROE={roe:.1f}% (-)")

            # 营收增长
            rg = rec.get("revenue_growth", 0) or 0
            if rg > 20:
                score += fi.get("revenue_growth", 0.2) * 1
                explanations.append(f"营收增长={rg:.1f}% (+)")
            elif rg < 0:
                score -= fi.get("revenue_growth", 0.2) * 1
                explanations.append(f"营收增长={rg:.1f}% (-)")

            # 净利润增长
            pg = rec.get("profit_growth", 0) or 0
            if pg > 20:
                score += fi.get("profit_growth", 0.2) * 1
                explanations.append(f"净利润增长={pg:.1f}% (+)")
            elif pg < 0:
                score -= fi.get("profit_growth", 0.2) * 1
                explanations.append(f"净利润增长={pg:.1f}% (-)")

            # 毛利率
            gm = rec.get("gross_margin", 0) or 0
            if gm > 30:
                score += fi.get("gross_margin", 0.15) * 0.5
                explanations.append(f"毛利率={gm:.1f}% (+)")
            elif gm < 10:
                score -= fi.get("gross_margin", 0.15) * 0.5

            # 资产负债率
            dr = rec.get("debt_ratio", 0) or 0
            if dr > 70:
                score -= fi.get("debt_ratio", 0.1) * 1
                explanations.append(f"负债率={dr:.1f}% (高风险)")
            elif dr < 40:
                score += fi.get("debt_ratio", 0.1) * 0.3

            # 信号判定
            if score >= 0.6:
                signal = "买入"
            elif score <= -0.4:
                signal = "卖出"
            else:
                signal = "持有"

            signals.append({
                "stock_code": code,
                "stock_name": rec.get("stock_name", ""),
                "signal": signal,
                "score": round(score, 3),
                "current_price": rec.get("current_price"),
                "roe": roe,
                "revenue_growth": rg,
                "profit_growth": pg,
                "explanations": explanations,
            })

        signals.sort(key=lambda x: x["score"], reverse=True)
        return signals

    def _load_factors_from_db(self) -> List[Dict]:
        """从数据库加载因子"""
        if not self.db_path.exists():
            return []
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM reports ORDER BY report_date DESC LIMIT 50")
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def _save_model(self, model, scaler, feature_cols: List[str]):
        """保存模型"""
        import pickle
        model_path = self.model_dir / "quant_model.pkl"
        scaler_path = self.model_dir / "scaler.pkl"
        meta_path = self.model_dir / "model_meta.json"
        with open(model_path, "wb") as f:
            pickle.dump(model, f)
        with open(scaler_path, "wb") as f:
            pickle.dump(scaler, f)
        with open(meta_path, "w") as f:
            json.dump({"feature_cols": feature_cols, "saved_at": datetime.now().isoformat()}, f)
        logger.info(f"[QuantModel] 模型已保存: {model_path}")
