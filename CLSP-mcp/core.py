import pandas as pd
import numpy as np

import time
import pyomo.environ as pyo
from pyomo.opt import TerminationCondition

from pathlib import Path

import pandas as pd
import pyomo.environ as pyo
import matplotlib.pyplot as plt


def process(csv_path: str = r"CLSP\data\clsp_sales_orders.csv", n_periods: int = 4) -> dict:

    # ============================
    # 1. 读取销售订单明细
    # ============================
    df = pd.read_csv(csv_path)

    # ============================
    # 2. 定义集合
    # ============================

    # 产品集合
    P = sorted(df["product_id"].unique())

    # 计划周期集合
    T = list(range(1, n_periods + 1))

    # 筛选计划范围内的订单
    df = df[df["period"].isin(T)].copy()

    # ============================
    # 3. 构建需求矩阵
    # ============================
    demand_df = (
        df.groupby(["product_id", "period"])["quantity"]
        .sum()
        .unstack(fill_value=0)
        .reindex(index=P, columns=T, fill_value=0)
    )

    # 各产品各周期的需求量
    d = {(i, t): int(demand_df.loc[i, t]) for i in P for t in T}

    # ============================
    # 4. 初始化产品参数（模拟数据）
    # ============================

    # 初始库存（套）
    I0 = {i: 0 for i in P}

    # 单位库存持有成本（元/套/周期）
    h = {i: 2.0 for i in P}

    # 单位生产成本（元/套）
    c = {i: 0.0 for i in P}

    # 生产准备成本（元/次）
    s = {i: 100.0 for i in P}

    # 单位产品产能消耗（小时/套）
    a = {i: 0.5 for i in P}

    # 生产准备时间（小时/次）
    b = {i: 2.0 for i in P}

    # ============================
    # 5. 初始化周期参数
    # ============================

    # 周期可用产能（小时）
    C = {t: 200.0 for t in T}

    # ============================
    # 6. 计算 Big-M
    # ============================
    M = {(i, t): max(0, int(np.floor((C[t] - b[i]) / a[i]))) for i in P for t in T}

    # ============================
    # 7. 输出需求矩阵
    # ============================
    print(demand_df)

    # ============================
    # 8. 返回模型参数
    # ============================
    return {
        "P": P,
        "T": T,
        "d": d,
        "I0": I0,
        "h": h,
        "c": c,
        "s": s,
        "a": a,
        "b": b,
        "C": C,
        "M": M,
    }


def build_model(data: dict) -> pyo.ConcreteModel:

    # ============================
    # 1. 创建模型
    # ============================
    model = pyo.ConcreteModel(name="CLSP")

    # ============================
    # 2. 定义集合
    # ============================

    # 产品集合
    model.P = pyo.Set(initialize=data["P"])

    # 计划周期集合
    model.T = pyo.Set(initialize=data["T"], ordered=True)

    # ============================
    # 3. 定义模型参数
    # ============================

    # 产品周期需求量
    model.d = pyo.Param(model.P, model.T, initialize=data["d"])

    # 初始库存
    model.I0 = pyo.Param(model.P, initialize=data["I0"])

    # 单位库存持有成本
    model.h = pyo.Param(model.P, initialize=data["h"])

    # 单位生产成本
    model.c = pyo.Param(model.P, initialize=data["c"])

    # 生产准备成本
    model.s = pyo.Param(model.P, initialize=data["s"])

    # 单位产品产能消耗
    model.a = pyo.Param(model.P, initialize=data["a"])

    # 生产准备时间
    model.b = pyo.Param(model.P, initialize=data["b"])

    # 周期可用产能
    model.C = pyo.Param(model.T, initialize=data["C"])

    # 生产数量上界
    model.M = pyo.Param(model.P, model.T, initialize=data["M"])

    # ============================
    # 4. 定义决策变量
    # ============================

    # 产品i在周期t的生产数量
    model.x = pyo.Var(model.P, model.T, domain=pyo.NonNegativeIntegers)

    # 产品i在周期t的期末库存
    model.I = pyo.Var(model.P, model.T, domain=pyo.NonNegativeIntegers)

    # 产品i在周期t是否启动生产
    model.y = pyo.Var(model.P, model.T, domain=pyo.Binary)

    # ============================
    # 5. 定义目标函数
    # ============================

    def objective_rule(m):
        return sum(m.c[i] * m.x[i, t] + m.h[i] * m.I[i, t] + m.s[i] * m.y[i, t] for i in m.P for t in m.T)

    model.objective = pyo.Objective(rule=objective_rule, sense=pyo.minimize)

    # ============================
    # 6. 库存平衡约束
    # ============================

    def inventory_balance_rule(m, i, t):

        # 第一个周期使用初始库存
        if t == m.T.first():
            previous_inventory = m.I0[i]

        # 其余周期使用上一周期的期末库存
        else:
            previous_inventory = m.I[i, m.T.prev(t)]

        return previous_inventory + m.x[i, t] - m.d[i, t] == m.I[i, t]

    model.inventory_balance = pyo.Constraint(model.P, model.T, rule=inventory_balance_rule)

    # ============================
    # 7. 产能约束
    # ============================

    def capacity_rule(m, t):
        return sum(m.a[i] * m.x[i, t] + m.b[i] * m.y[i, t] for i in m.P) <= m.C[t]

    model.capacity = pyo.Constraint(model.T, rule=capacity_rule)

    # ============================
    # 8. 生产启动约束
    # ============================

    def setup_rule(m, i, t):
        return m.x[i, t] <= m.M[i, t] * m.y[i, t]

    model.setup = pyo.Constraint(model.P, model.T, rule=setup_rule)

    # ============================
    # 9. 返回模型
    # ============================

    return model


def solve_model(
    model: pyo.ConcreteModel, time_limit: int = 60, mip_gap: float = 0.001, tee: bool = True
) -> pyo.ConcreteModel:

    # ============================
    # 1. 创建求解器
    # ============================
    solver = pyo.SolverFactory("highs")

    # 检查求解器是否可用
    if not solver.available(exception_flag=False):
        raise RuntimeError("HiGHS求解器不可用")

    # ============================
    # 2. 配置求解参数
    # ============================

    # 最大求解时间（秒）
    solver.options["time_limit"] = time_limit

    # 相对最优性间隙
    solver.options["mip_rel_gap"] = mip_gap

    # ============================
    # 3. 求解模型
    # ============================
    start_time = time.perf_counter()

    result = solver.solve(model, tee=tee, load_solutions=False)

    elapsed_time = time.perf_counter() - start_time

    # ============================
    # 4. 获取求解状态
    # ============================
    status = result.solver.status
    termination = result.solver.termination_condition

    print("\n========== 求解结果 ==========")
    print(f"求解状态: {status}")
    print(f"终止条件: {termination}")
    print(f"求解耗时: {elapsed_time:.3f} 秒")

    # ============================
    # 5. 判断求解结果
    # ============================

    # 获得最优解（在指定求解容差内）
    if pyo.check_optimal_termination(result):

        model.solutions.load_from(result)

        print("模型求解成功")
        print(f"目标函数值: {pyo.value(model.objective):.2f}")

    # 模型不可行
    elif termination == TerminationCondition.infeasible:

        raise RuntimeError("模型不可行，请检查需求和产能约束")

    # 模型无界
    elif termination == TerminationCondition.unbounded:

        raise RuntimeError("模型无界，请检查目标函数和约束条件")

    # 达到最大求解时间
    elif termination == TerminationCondition.maxTimeLimit:

        raise RuntimeError("达到最大求解时间，未确认最优解")

    # 其他异常
    else:

        raise RuntimeError(f"模型求解失败: {termination}")

    # ============================
    # 6. 返回已求解模型
    # ============================
    return model


def report(model: pyo.ConcreteModel) -> dict:

    # ============================
    # 1. 获取产品和计划周期集合
    # ============================
    P = list(model.P)
    T = list(model.T)

    # 检查决策变量是否已获得求解结果
    for var in (model.x, model.I, model.y):
        if any(v.value is None for v in var.values()):
            raise RuntimeError("模型尚未获得完整求解结果")

    # ============================
    # 2. 提取需求矩阵
    # ============================
    demand_df = pd.DataFrame([[pyo.value(model.d[i, t]) for t in T] for i in P], index=P, columns=T)

    # ============================
    # 3. 提取生产计划矩阵
    # ============================
    production_df = pd.DataFrame([[round(pyo.value(model.x[i, t])) for t in T] for i in P], index=P, columns=T)

    # ============================
    # 4. 提取库存计划矩阵
    # ============================
    inventory_df = pd.DataFrame([[round(pyo.value(model.I[i, t])) for t in T] for i in P], index=P, columns=T)

    # ============================
    # 5. 提取生产启动矩阵
    # ============================
    setup_df = pd.DataFrame([[round(pyo.value(model.y[i, t])) for t in T] for i in P], index=P, columns=T)

    # 设置矩阵索引名称
    for df in [demand_df, production_df, inventory_df, setup_df]:
        df.index.name = "product_id"
        df.columns.name = "period"

    # ============================
    # 6. 统计各周期产能负荷
    # ============================
    capacity_records = []

    for t in T:

        # 实际生产占用产能
        production_time = sum(pyo.value(model.a[i] * model.x[i, t]) for i in P)

        # 生产准备占用产能
        setup_time = sum(pyo.value(model.b[i] * model.y[i, t]) for i in P)

        # 总产能占用
        used_capacity = production_time + setup_time

        # 可用产能
        available_capacity = pyo.value(model.C[t])

        # 剩余产能
        remaining_capacity = available_capacity - used_capacity

        # 产能利用率
        utilization = used_capacity / available_capacity if available_capacity > 0 else float("nan")

        capacity_records.append(
            {
                "period": t,
                "production_time": production_time,
                "setup_time": setup_time,
                "used_capacity": used_capacity,
                "available_capacity": available_capacity,
                "remaining_capacity": remaining_capacity,
                "utilization": utilization,
            }
        )

    capacity_df = pd.DataFrame(capacity_records).set_index("period")

    # ============================
    # 7. 统计各周期成本
    # ============================
    cost_records = []

    for t in T:

        # 生产成本
        production_cost = sum(pyo.value(model.c[i] * model.x[i, t]) for i in P)

        # 库存持有成本
        inventory_cost = sum(pyo.value(model.h[i] * model.I[i, t]) for i in P)

        # 生产准备成本
        setup_cost = sum(pyo.value(model.s[i] * model.y[i, t]) for i in P)

        # 总成本
        total_cost = production_cost + inventory_cost + setup_cost

        cost_records.append(
            {
                "period": t,
                "production_cost": production_cost,
                "inventory_cost": inventory_cost,
                "setup_cost": setup_cost,
                "total_cost": total_cost,
            }
        )

    cost_df = pd.DataFrame(cost_records).set_index("period")

    # ============================
    # 8. 汇总关键指标
    # ============================
    total_available = capacity_df["available_capacity"].sum()

    total_used = capacity_df["used_capacity"].sum()

    summary = {
        "total_demand": int(demand_df.sum().sum()),
        "total_production": int(production_df.sum().sum()),
        "initial_inventory": sum(pyo.value(model.I0[i]) for i in P),
        "final_inventory": int(inventory_df[T[-1]].sum()),
        "total_setup": int(setup_df.sum().sum()),
        "production_cost": cost_df["production_cost"].sum(),
        "inventory_cost": cost_df["inventory_cost"].sum(),
        "setup_cost": cost_df["setup_cost"].sum(),
        "total_cost": cost_df["total_cost"].sum(),
        "objective_value": pyo.value(model.objective),
        "total_used_capacity": total_used,
        "total_available_capacity": total_available,
        "capacity_utilization": (total_used / total_available if total_available > 0 else float("nan")),
    }

    # ============================
    # 9. 返回分析结果
    # ============================
    return {
        "demand": demand_df,
        "production": production_df,
        "inventory": inventory_df,
        "setup": setup_df,
        "capacity": capacity_df,
        "cost": cost_df,
        "summary": summary,
    }


if __name__ == "__main__":

    # 1. 数据预处理
    data = process()

    # 2. 构建数学模型
    model = build_model(data)

    # 3. 求解数学模型
    model = solve_model(model, time_limit=60, mip_gap=0.001, tee=True)

    # 4. 提取优化结果
    result = report(model)
