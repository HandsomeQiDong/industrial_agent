"""批量计划 MCP 服务。

本地使用 python server.py --transport stdio；容器使用 Streamable HTTP /mcp。
HTTP 默认仅监听本机，Compose 在 industrial-network 内提供 http://clsp-mcp:8000/mcp。
CLSP_MCP_TOKEN 可启用 Bearer 鉴权；CLSP_ALLOWED_HOSTS 为逗号分隔 Host 白名单。
服务只计算，不读取业务库、不修改订单、不下达工单。
"""

import argparse
import asyncio
import json
import logging
import math
import os
import secrets
import subprocess
import sys
import threading
import time
from decimal import Decimal, ROUND_FLOOR
from importlib.metadata import version
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import ValidationError
from starlette.requests import Request
from starlette.responses import JSONResponse

from schemas import CLSPInput, EXAMPLE_INPUT

LOGGER = logging.getLogger("clsp")
_solve_gate = threading.Lock()
MODEL_LIMITS = [
    "单一共享产能池的多产品、多周期整数批量计划，不是设备级排程。",
    "每个产品每周期计一次生产准备，不模拟换型顺序、炉次、模具和物料齐套。",
    "期末需求必须满足，不允许欠交；允许提前生产，不限制期末剩余库存。",
    "校验通过只说明输入有效，是否可行须由求解器判断。",
    "结果是计划建议，不会写入业务库或自动下达工单。",
]


def validation_result(payload: dict[str, Any]) -> tuple[CLSPInput | None, dict[str, Any]]:
    try:
        data = CLSPInput.model_validate(payload)
    except ValidationError as exc:
        errors = [
            {"field": ".".join(map(str, e["loc"])), "message": e["msg"], "type": e["type"]}
            for e in exc.errors(include_input=False, include_url=False)
        ]
        return None, {"valid": False, "errors": errors}
    warnings = list(MODEL_LIMITS)
    if not any(d.quantity for d in data.demands):
        warnings.append("计划范围内没有正需求。")
    if any(p.holding_cost == 0 for p in data.products):
        warnings.append("存在零库存持有成本，最优方案可能包含同成本的提前生产方案。")
    return data, {
        "valid": True,
        "errors": [],
        "warnings": warnings,
        "products": len(data.products),
        "periods": len(data.periods),
        "product_periods": len(data.products) * len(data.periods),
    }


def to_core_data(data: CLSPInput) -> dict[str, Any]:
    """转换协议参数，缺失需求按零处理；不使用 core.process 的模拟参数。"""
    products = {p.product_id: p for p in data.products}
    periods = {p.period: p for p in data.periods}
    demand = {(i, t): 0 for i in products for t in periods}
    demand.update({(d.product_id, d.period): d.quantity for d in data.demands})
    big_m = {}
    for i, product in products.items():
        # Decimal 避免 0.3 / 0.1 等浮点误差导致少一个可生产单位。
        for t, period in periods.items():
            hours = Decimal(str(period.capacity_hours)) - Decimal(str(product.setup_hours))
            bound = int((hours / Decimal(str(product.processing_hours))).to_integral_value(rounding=ROUND_FLOOR))
            # 不必生产超过整个计划期的总需求，缩紧上界也可防止极小工时产生巨大 M。
            big_m[i, t] = min(max(0, bound), sum(demand[i, k] for k in periods))
    return {
        "P": list(products),
        "T": list(periods),
        "d": demand,
        "M": big_m,
        "I0": {i: p.initial_inventory for i, p in products.items()},
        "h": {i: p.holding_cost for i, p in products.items()},
        "c": {i: p.production_cost for i, p in products.items()},
        "s": {i: p.setup_cost for i, p in products.items()},
        "a": {i: p.processing_hours for i, p in products.items()},
        "b": {i: p.setup_hours for i, p in products.items()},
        "C": {t: p.capacity_hours for t, p in periods.items()},
    }


def _json_safe(value: Any) -> Any:
    """移除 numpy 标量及零产能利用率中的 NaN，保证严格 JSON。"""
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "item"):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _solve_payload(payload: dict[str, Any]) -> dict[str, Any]:
    # 延迟加载数值库，schema/validation/health 不启动求解器。
    import pyomo.environ as pyo
    from pyomo.opt import TerminationCondition
    from core import build_model, report

    data = CLSPInput.model_validate(payload)
    model = build_model(to_core_data(data))
    solver = pyo.SolverFactory("highs")
    if not solver.available(exception_flag=False):
        return {"status": "error", "has_solution": False, "message": "HiGHS 不可用，请安装 requirements.txt"}
    started = time.monotonic()
    result = solver.solve(
        model,
        tee=False,
        load_solutions=False,
        options={
            "time_limit": data.solver.time_limit_seconds,
            "mip_rel_gap": data.solver.mip_relative_gap,
            "threads": 1,
        },
    )
    termination = result.solver.termination_condition
    has_solution = len(result.solution) > 0
    optimal = pyo.check_optimal_termination(result)
    if termination == TerminationCondition.infeasible:
        status = "infeasible"
    elif termination == TerminationCondition.unbounded:
        status = "unbounded"
    elif has_solution:
        status = "optimal" if optimal else "feasible"
    elif termination == TerminationCondition.maxTimeLimit:
        status = "time_limit"
    else:
        status = "no_solution"
    output = {
        "status": status,
        "has_solution": has_solution,
        "optimal": optimal,
        "termination_condition": str(termination),
        "solver_status": str(result.solver.status),
        "elapsed_seconds": round(time.monotonic() - started, 4),
        "solver": {"name": "HiGHS", "version": version("highspy"), **data.solver.model_dump()},
        "currency": data.currency,
        "period_unit": data.period_unit,
        "warnings": list(MODEL_LIMITS),
    }
    if not has_solution:
        output["message"] = "未获得可用计划。请检查需求、期初库存及各周期产能。"
        return output
    model.solutions.load_from(result)
    # 审核返回的整数计划，拒绝数值误差导致的不可执行数量。
    for variable in (model.x, model.I, model.y):
        for v in variable.values():
            if v.value is None or not math.isfinite(v.value) or abs(v.value - round(v.value)) > 1e-5:
                raise RuntimeError("求解结果未通过整数校验")
            v.set_value(round(v.value))
    for constraint in model.component_data_objects(pyo.Constraint, active=True):
        body = pyo.value(constraint.body)
        lower = pyo.value(constraint.lower) if constraint.has_lb() else None
        upper = pyo.value(constraint.upper) if constraint.has_ub() else None
        tolerance = 1e-6
        if (lower is not None and body < lower - tolerance) or (upper is not None and body > upper + tolerance):
            raise RuntimeError("求解结果未通过库存平衡或产能约束校验")
    reports = report(model)
    output["plan"] = [
        {
            "product_id": p.product_id,
            "unit": p.unit,
            "period": t.period,
            "period_label": t.label,
            "demand": int(pyo.value(model.d[p.product_id, t.period])),
            "production": int(pyo.value(model.x[p.product_id, t.period])),
            "ending_inventory": int(pyo.value(model.I[p.product_id, t.period])),
            "setup": bool(pyo.value(model.y[p.product_id, t.period])),
        }
        for p in data.products
        for t in data.periods
    ]
    output["capacity"] = reports["capacity"].reset_index().to_dict(orient="records")
    output["cost"] = reports["cost"].reset_index().to_dict(orient="records")
    output["summary"] = reports["summary"]
    # 不同基本单位产品的数量不可直接累计。保留每产品统计，删除跨产品数量汇总。
    output["product_totals"] = [
        {
            "product_id": p.product_id,
            "unit": p.unit,
            "initial_inventory": p.initial_inventory,
            "demand": sum(row["demand"] for row in output["plan"] if row["product_id"] == p.product_id),
            "production": sum(row["production"] for row in output["plan"] if row["product_id"] == p.product_id),
            "final_inventory": int(pyo.value(model.I[p.product_id, data.periods[-1].period])),
        }
        for p in data.products
    ]
    for key in ("total_demand", "total_production", "initial_inventory", "final_inventory"):
        output["summary"].pop(key)
    if not optimal:
        output["warnings"].append("当前为可行方案，尚未证明达到配置误差范围内的最优。")
    output["objective_bound"] = _json_safe(result.problem.lower_bound)
    return _json_safe(output)


def _worker_main() -> None:
    # 第三方库日志不能污染 stdio MCP 的 stdout；每次求解独立进程。
    result_stream = sys.stdout
    sys.stdout = sys.stderr
    try:
        result = _solve_payload(json.load(sys.stdin))
    except Exception:
        LOGGER.exception("CLSP solver failed")
        result = {"status": "error", "has_solution": False, "message": "求解失败，请检查服务日志和模型输入。"}
    result_stream.write(json.dumps(result, ensure_ascii=True, allow_nan=False))
    result_stream.flush()


def _execute_isolated(payload: dict[str, Any], timeout: int) -> dict[str, Any]:
    if not _solve_gate.acquire(blocking=False):
        return {"status": "busy", "has_solution": False, "message": "正在求解其他计划，请稍后重试。"}
    try:
        # 显式管道隔离计算进程，兼容 Windows 无控制台的 stdio MCP 客户端。
        worker = subprocess.run(
            [sys.executable, str(Path(__file__).resolve()), "--worker"],
            input=json.dumps(payload, ensure_ascii=True, allow_nan=False),
            capture_output=True, text=True, encoding="utf-8", timeout=timeout,
            env={**os.environ, "PYTHONUTF8": "1", "MPLBACKEND": "Agg"},
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        if worker.stderr:
            LOGGER.warning("CLSP worker: %s", worker.stderr[-8000:])
        if worker.returncode != 0:
            return {"status": "error", "has_solution": False, "message": "求解进程异常退出，请检查服务日志。"}
        return json.loads(worker.stdout)
    except subprocess.TimeoutExpired:
        return {
            "status": "timeout",
            "has_solution": False,
            "message": "超过求解时间与进程启动宽限，进程已终止；未返回计划。",
        }
    except (OSError, ValueError):
        LOGGER.exception("Failed to run CLSP worker")
        return {"status": "error", "has_solution": False, "message": "无法运行求解进程，请检查服务日志。"}
    finally:
        _solve_gate.release()


def create_mcp(host: str = "127.0.0.1", port: int = 8000) -> FastMCP:
    allowed_hosts = [
        v.strip()
        for v in os.getenv("CLSP_ALLOWED_HOSTS", f"localhost:{port},127.0.0.1:{port},clsp-mcp:{port}").split(",")
        if v.strip()
    ]
    server = FastMCP(
        "CLSP Planning",
        host=host,
        port=port,
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=allowed_hosts, allowed_origins=[]
        ),
        instructions="先调用 get_clsp_schema 获取单位和限制，再校验、求解。结果仅供计划建议。",
    )
    annotations = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)

    @server.tool(annotations=annotations)
    def get_clsp_schema() -> dict[str, Any]:
        """获取批量计划 JSON Schema、字段单位、模型边界和可运行示例。"""
        return {
            "input_schema": CLSPInput.model_json_schema(),
            "example": EXAMPLE_INPUT,
            "limitations": MODEL_LIMITS,
            "units": {
                "quantity": "每产品基本单位，必须为非负整数",
                "time": "小时",
                "cost": "统一 currency；holding_cost 按单位每周期计费",
            },
            "result_statuses": [
                "optimal",
                "feasible",
                "infeasible",
                "unbounded",
                "time_limit",
                "no_solution",
                "invalid_input",
                "busy",
                "timeout",
                "error",
            ],
        }

    @server.tool(annotations=annotations)
    def validate_clsp_input(payload: dict[str, Any]) -> dict[str, Any]:
        """校验参数类型、单位约定、产品引用、周期和规模；不代表模型一定可行。"""
        return validation_result(payload)[1]

    @server.tool(annotations=annotations)
    async def solve_clsp(payload: dict[str, Any]) -> dict[str, Any]:
        """求解整数批量计划，返回状态、生产/库存、产能和成本。不会修改业务数据。"""
        data, validation = validation_result(payload)
        if data is None:
            return {"status": "invalid_input", "has_solution": False, **validation}
        result = await asyncio.to_thread(_execute_isolated, data.model_dump(), data.solver.time_limit_seconds + 30)
        result["input_warnings"] = validation["warnings"]
        return result

    @server.custom_route("/health", methods=["GET"])
    async def health(request: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "service": "clsp-mcp"})

    return server


class BearerAuth:
    """可选内部 Bearer 令牌，覆盖整个 MCP 路径；健康探针不携带业务信息。"""

    def __init__(self, app: Any, token: str) -> None:
        self.app = app
        self.expected = f"Bearer {token}".encode("utf-8")

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if scope["type"] == "http" and scope["path"] != "/health":
            authorization = dict(scope["headers"]).get(b"authorization", b"")
            if not secrets.compare_digest(authorization, self.expected):
                response = JSONResponse(
                    {"error": "unauthorized"}, status_code=401, headers={"WWW-Authenticate": "Bearer"}
                )
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--transport", choices=["stdio", "streamable-http"], default=os.getenv("CLSP_TRANSPORT", "stdio")
    )
    parser.add_argument("--host", default=os.getenv("CLSP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("CLSP_PORT", "8000")))
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        _worker_main()
        return
    if not 1 <= args.port <= 65535:
        parser.error("port 必须介于 1 和 65535")
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    server = create_mcp(args.host, args.port)
    if args.transport == "stdio":
        server.run(transport="stdio")
    else:
        import uvicorn

        app = server.streamable_http_app()
        token = os.getenv("CLSP_MCP_TOKEN", "")
        if token:
            app = BearerAuth(app, token)
        uvicorn.run(app, host=args.host, port=args.port, access_log=False)


if __name__ == "__main__":
    main()
