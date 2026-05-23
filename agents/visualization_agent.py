"""
可视化Agent
生成科幻风格H5财报分析报告
"""
import asyncio
import base64
import json
import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional

from core.base_agent import Agent

logger = logging.getLogger(__name__)


class VisualizationAgent(Agent):
    """
    可视化Agent
    生成科幻赛博风格的H5财报分析报告
    """

    def __init__(self, output_dir: str = "reports", cache_dir: str = "data/reports_cache"):
        super().__init__("visualization", "可视化Agent")
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.cache_dir = Path(cache_dir)
        self.db_path = self.cache_dir / "reports.db"

    async def execute(self, params: Dict = None) -> Dict[str, Any]:
        """
        执行可视化
        输入: factors, quant_result, reports
        输出: report_path
        """
        params = params or {}
        factors = params.get("factors", [])
        quant_result = params.get("quant_result", {})
        signals = quant_result.get("signals", []) if isinstance(quant_result, dict) else []
        reports = params.get("reports", [])

        if not factors and not signals:
            factors = self._load_factors_from_db()

        logger.info(f"[Visualization] 生成H5报告, 因子={len(factors)}, 信号={len(signals)}")

        # 构建HTML
        html = self._build_html(factors, signals, quant_result)

        # 保存
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        report_path = self.output_dir / f"financial_report_{timestamp}.html"
        report_path.write_text(html, encoding="utf-8")

        logger.info(f"[Visualization] 报告已生成: {report_path}")
        return {"report_path": str(report_path), "report_name": report_path.name}

    def _build_html(self, factors: List[Dict], signals: List[Dict], quant_result: Dict) -> str:
        """构建科幻风格H5报告"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        buy_signals = [s for s in signals if s.get("signal") == "买入"]
        sell_signals = [s for s in signals if s.get("signal") == "卖出"]

        # 特征重要性
        fi = quant_result.get("feature_importance", {}) if isinstance(quant_result, dict) else {}
        fi_items = sorted(fi.items(), key=lambda x: x[1], reverse=True) if fi else []
        best_model = quant_result.get("best_model", "N/A") if isinstance(quant_result, dict) else "N/A"

        # 构建各区块
        parts = []

        # 统计卡片
        parts.append(f"""
  <div class="grid">
    <div class="stat-card">
      <div class="value">{len(signals)}</div>
      <div class="label">覆盖股票</div>
    </div>
    <div class="stat-card">
      <div class="value">{len(buy_signals)}</div>
      <div class="label">买入信号</div>
    </div>
    <div class="stat-card">
      <div class="value">{len(sell_signals)}</div>
      <div class="label">卖出信号</div>
    </div>
  </div>
        """)

        # 买入信号
        if buy_signals:
            cards_html = "\n".join(self._signal_card_html(s) for s in buy_signals[:6])
            parts.append(f"""
  <div class="section">
    <div class="section-title">买入信号 ({len(buy_signals)}只)</div>
    <div class="signal-grid">
      {cards_html}
    </div>
  </div>
            """)

        # 卖出信号
        if sell_signals:
            cards_html = "\n".join(self._signal_card_html(s) for s in sell_signals[:6])
            parts.append(f"""
  <div class="section">
    <div class="section-title">卖出信号 ({len(sell_signals)}只)</div>
    <div class="signal-grid">
      {cards_html}
    </div>
  </div>
            """)

        # 因子重要性
        if fi_items:
            fi_bars = ""
            for k, v in fi_items:
                name = self._factor_name(k)
                fi_bars += f"""
      <div class="fi-bar-container">
        <div class="fi-label">
          <span>{name}</span>
          <span>{v:.3f}</span>
        </div>
        <div class="fi-bar">
          <div class="fi-fill" style="width:{v*100:.1f}%"></div>
        </div>
      </div>"""
            parts.append(f"""
  <div class="section">
    <div class="section-title">量化模型因子重要性</div>
    <div style="margin-bottom:12px;">
      <span class="model-score"><span class="model-name">最佳模型</span>: <span class="model-r2">{best_model}</span></span>
    </div>
    <div style="max-width:600px;">
      {fi_bars}
    </div>
  </div>
            """)
        else:
            parts.append("""
  <div class="section">
    <div class="section-title">量化模型因子重要性</div>
    <div style="color:#64748b;">数据不足，待积累更多财报后输出</div>
  </div>
            """)

        # 因子表格
        if factors:
            rows_html = "\n".join(self._factor_row_html(f) for f in factors[:20])
            parts.append(f"""
  <div class="section">
    <div class="section-title">核心财务因子 ({len(factors)}条记录)</div>
    <table class="factor-table">
      <thead>
        <tr>
          <th>股票</th><th>日期</th><th>ROE(%)</th><th>毛利率(%)</th>
          <th>净利率(%)</th><th>营收增长(%)</th><th>净利增长(%)</th><th>资产负债率(%)</th>
        </tr>
      </thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>
  </div>
            """)

        # 知识库卡片
        parts.append("""
  <div class="section">
    <div class="section-title">财务因子解读</div>
    <div style="display:grid; grid-template-columns: repeat(2, 1fr); gap: 12px;">
      <div style="background:#1e293b; border-radius:8px; padding:14px;">
        <div style="color:#60a5fa; font-weight:600; margin-bottom:6px;">ROE (净资产收益率)</div>
        <div style="color:#94a3b8; font-size:12px; line-height:1.6;">
          巴菲特最看重指标。 <span style="color:#10b981;">&gt;15%优秀</span> ·
          <span style="color:#f59e0b;">8-15%良好</span> ·
          <span style="color:#ef4444;">&lt;8%较差</span>
        </div>
      </div>
      <div style="background:#1e293b; border-radius:8px; padding:14px;">
        <div style="color:#60a5fa; font-weight:600; margin-bottom:6px;">营收/净利润增长率</div>
        <div style="color:#94a3b8; font-size:12px; line-height:1.6;">
          成长能力指标。 <span style="color:#10b981;">&gt;20%高增长</span> ·
          <span style="color:#f59e0b;">0-20%稳定</span> ·
          <span style="color:#ef4444;">&lt;0%下滑</span>
        </div>
      </div>
    </div>
  </div>
        """)

        body_content = "\n".join(parts)

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>财报分析报告 {timestamp}</title>
<style>
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{ background: #0a0e27; color: #c8d6f8; font-family: 'PingFang SC', sans-serif; font-size: 14px; padding: 20px; }}
  .container {{ max-width: 1200px; margin: 0 auto; }}
  .header {{ text-align: center; padding: 30px 20px; background: linear-gradient(135deg, #0f1740, #1a237e, #0d47a1); border: 1px solid #1e3a8a; border-radius: 16px; margin-bottom: 24px; position: relative; overflow: hidden; }}
  .header::before {{ content: ''; position: absolute; top: 0; left: -100%; width: 200%; height: 100%; background: linear-gradient(90deg, transparent, rgba(59,130,246,0.1), transparent); animation: shimmer 3s infinite; }}
  @keyframes shimmer {{ 0% {{ left: -100%; }} 100% {{ left: 100%; }} }}
  .header h1 {{ font-size: 28px; font-weight: 700; background: linear-gradient(90deg, #60a5fa, #a78bfa, #f472b6); -webkit-background-clip: text; -webkit-text-fill-color: transparent; margin-bottom: 8px; }}
  .header .subtitle {{ color: #94a3b8; font-size: 13px; letter-spacing: 2px; }}
  .header .timestamp {{ color: #3b82f6; font-size: 12px; margin-top: 6px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 16px; margin-bottom: 16px; }}
  .stat-card {{ background: linear-gradient(145deg, #111827, #1f2937); border: 1px solid #1e3a8a; border-radius: 12px; padding: 20px; text-align: center; position: relative; overflow: hidden; }}
  .stat-card::after {{ content: ''; position: absolute; top: 0; left: 0; right: 0; height: 2px; background: linear-gradient(90deg, transparent, #3b82f6, transparent); }}
  .stat-card .value {{ font-size: 32px; font-weight: 700; background: linear-gradient(90deg, #60a5fa, #a78bfa); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }}
  .stat-card .label {{ color: #64748b; font-size: 12px; margin-top: 6px; text-transform: uppercase; letter-spacing: 1px; }}
  .section {{ background: linear-gradient(145deg, #111827, #1f2937); border: 1px solid #1e3a8a; border-radius: 12px; padding: 20px; margin-bottom: 16px; }}
  .section-title {{ font-size: 16px; font-weight: 600; color: #60a5fa; margin-bottom: 16px; display: flex; align-items: center; gap: 8px; }}
  .section-title::before {{ content: '▸'; color: #3b82f6; }}
  .signal-grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; }}
  .signal-card {{ border-radius: 10px; padding: 14px; border-left: 3px solid; }}
  .signal-card.buy {{ background: rgba(16, 185, 129, 0.1); border-color: #10b981; }}
  .signal-card.sell {{ background: rgba(239, 68, 68, 0.1); border-color: #ef4444; }}
  .signal-card.hold {{ background: rgba(245, 158, 11, 0.1); border-color: #f59e0b; }}
  .signal-card .stock {{ font-size: 16px; font-weight: 600; margin-bottom: 4px; }}
  .signal-card.buy .stock {{ color: #10b981; }}
  .signal-card.sell .stock {{ color: #ef4444; }}
  .signal-card.hold .stock {{ color: #f59e0b; }}
  .signal-card .code {{ font-size: 11px; color: #64748b; margin-bottom: 8px; }}
  .signal-card .explanations {{ font-size: 12px; color: #94a3b8; line-height: 1.6; }}
  .signal-card .score {{ font-size: 20px; font-weight: 700; float: right; margin-top: -28px; }}
  .fi-bar-container {{ margin-bottom: 10px; }}
  .fi-label {{ font-size: 12px; color: #94a3b8; margin-bottom: 4px; display: flex; justify-content: space-between; }}
  .fi-bar {{ height: 8px; background: #1e293b; border-radius: 4px; overflow: hidden; }}
  .fi-fill {{ height: 100%; background: linear-gradient(90deg, #3b82f6, #8b5cf6); border-radius: 4px; transition: width 1s ease; }}
  .factor-table {{ width: 100%; border-collapse: collapse; }}
  .factor-table th {{ background: #1e3a8a; color: #93c5fd; padding: 10px 12px; text-align: left; font-size: 12px; font-weight: 500; }}
  .factor-table td {{ padding: 8px 12px; border-bottom: 1px solid #1e293b; font-size: 13px; }}
  .factor-table tr:nth-child(even) td {{ background: rgba(30, 41, 59, 0.5); }}
  .positive {{ color: #10b981; }}
  .negative {{ color: #ef4444; }}
  .neutral {{ color: #94a3b8; }}
  .glow-text {{ animation: glow 2s ease-in-out infinite alternate; }}
  @keyframes glow {{ from {{ text-shadow: 0 0 5px #3b82f6, 0 0 10px #3b82f6; }} to {{ text-shadow: 0 0 10px #60a5fa, 0 0 20px #60a5fa; }} }}
  .model-score {{ display: inline-block; background: linear-gradient(135deg, #1e3a8a, #312e81); border: 1px solid #4c1d95; border-radius: 8px; padding: 8px 16px; margin: 4px; font-size: 12px; }}
  .model-name {{ color: #a78bfa; }}
  .model-r2 {{ color: #10b981; font-weight: 600; }}
  .footer {{ text-align: center; color: #475569; font-size: 11px; padding: 20px; margin-top: 20px; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1 class="glow-text">财报智能分析报告</h1>
    <div class="subtitle">FINANCIAL REPORT INTELLIGENT ANALYSIS SYSTEM</div>
    <div class="timestamp">{timestamp} &middot; AI量化分析 &middot; Multi-Agent驱动</div>
  </div>
{body_content}
</div>
<div class="footer">
  Generated by Financial Report Multi-Agent System &middot; {timestamp}<br>
  仅供参考，不构成投资建议
</div>
</body>
</html>"""
        return html

    def _signal_card_html(self, signal: Dict) -> str:
        """生成信号卡片HTML"""
        cls = {"买入": "buy", "卖出": "sell", "持有": "hold"}.get(signal.get("signal", "持有"), "hold")
        score = signal.get("score", 0)
        stock = signal.get("stock_name", "") or signal.get("stock_code", "")
        code = signal.get("stock_code", "")
        explanations = signal.get("explanations", [])
        price = signal.get("current_price", "N/A")
        roe = signal.get("roe")
        rg = signal.get("revenue_growth")
        pg = signal.get("profit_growth")

        detail_parts = []
        if roe: detail_parts.append(f"ROE={roe:.1f}%")
        if rg: detail_parts.append(f"营收+{rg:.1f}%")
        if pg: detail_parts.append(f"净利+{pg:.1f}%")
        if price and price != "N/A": detail_parts.append(f"现价={price}")

        return f"""<div class="signal-card {cls}">
  <div class="stock">{stock} <span style="font-size:11px; color:#64748b;">{code}</span></div>
  <div class="code">{" · ".join(detail_parts)}</div>
  <div class="explanations">{"<br>".join(explanations) if explanations else "基本面良好"}</div>
  <div class="score" style="color:{'#10b981' if cls=='buy' else '#ef4444' if cls=='sell' else '#f59e0b'}">{score:+.2f}</div>
</div>"""

    def _factor_row_html(self, f: Dict) -> str:
        """生成表格行HTML"""
        def val(v):
            if v is None: return "-"
            try: return f"{float(v):.2f}"
            except: return str(v)
        def cls_v(v):
            if v is None: return "neutral"
            try: return "positive" if float(v) > 0 else "negative"
            except: return "neutral"
        return f"""<tr>
  <td>{f.get('stock_name','') or f.get('stock_code','')}</td>
  <td style="color:#64748b;">{f.get('report_date','')}</td>
  <td class="{cls_v(f.get('roe'))}">{val(f.get('roe'))}</td>
  <td class="{cls_v(f.get('gross_margin'))}">{val(f.get('gross_margin'))}</td>
  <td class="{cls_v(f.get('net_margin'))}">{val(f.get('net_margin'))}</td>
  <td class="{cls_v(f.get('revenue_growth'))}">{val(f.get('revenue_growth'))}</td>
  <td class="{cls_v(f.get('profit_growth'))}">{val(f.get('profit_growth'))}</td>
  <td class="{'negative' if (f.get('debt_ratio') or 0) > 70 else 'neutral'}">{val(f.get('debt_ratio'))}</td>
</tr>"""

    def _factor_name(self, code: str) -> str:
        names = {
            "roe": "ROE(净资产收益率)",
            "gross_margin": "毛利率",
            "net_margin": "净利率",
            "debt_ratio": "资产负债率",
            "revenue_growth": "营收增长率",
            "profit_growth": "净利润增长率",
            "eps": "每股收益(EPS)",
        }
        return names.get(code, code)

    def _compute_factor_stats(self, factors: List[Dict]) -> Dict[str, Any]:
        """计算因子统计"""
        import numpy as np
        stats = {}
        for key in ["roe", "gross_margin", "net_margin", "revenue_growth"]:
            vals = [f.get(key) for f in factors if f.get(key) is not None]
            if vals:
                stats[key] = {
                    "mean": round(np.mean(vals), 2),
                    "median": round(np.median(vals), 2),
                    "count": len(vals),
                }
        return stats

    def _load_factors_from_db(self) -> List[Dict]:
        """从数据库加载"""
        if not self.db_path.exists():
            return []
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        c = conn.cursor()
        c.execute("SELECT * FROM reports ORDER BY report_date DESC LIMIT 20")
        rows = c.fetchall()
        conn.close()
        return [dict(row) for row in rows]
