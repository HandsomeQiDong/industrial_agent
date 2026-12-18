"""CLSP MCP 输入协议。数量必须为整数，时间统一使用小时，成本使用同一币种。"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Quantity = Annotated[int, Field(strict=True, ge=0, le=1_000_000_000)]
PeriodNumber = Annotated[int, Field(strict=True, ge=1, le=104)]
Nonnegative = Annotated[float, Field(strict=True, ge=0, le=1_000_000_000, allow_inf_nan=False)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Product(InputModel):
    product_id: Identifier
    unit: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    initial_inventory: Quantity = Field(description="期初可用库存，与需求、生产数量采用相同基本单位")
    holding_cost: Nonnegative = Field(description="单位期末库存每周期持有成本")
    production_cost: Nonnegative = Field(description="每基本单位生产成本")
    setup_cost: Nonnegative = Field(description="该产品每个生产周期一次准备成本")
    processing_hours: Annotated[float, Field(strict=True, gt=0, le=1_000_000, allow_inf_nan=False)] = Field(
        description="每基本单位产品占用的产能小时数，必须大于零"
    )
    setup_hours: Nonnegative = Field(description="该产品每个生产周期一次准备占用小时数")


class Period(InputModel):
    period: PeriodNumber
    capacity_hours: Nonnegative = Field(description="本周期共享资源池可用产能小时数")
    label: Annotated[str, StringConstraints(max_length=80)] | None = None


class Demand(InputModel):
    product_id: Identifier
    period: PeriodNumber
    quantity: Quantity = Field(description="本周期结束前须满足的需求数量，不允许延期欠交")


class SolverOptions(InputModel):
    time_limit_seconds: Annotated[int, Field(strict=True, ge=1, le=300)] = 60
    mip_relative_gap: Annotated[float, Field(strict=True, ge=0, le=0.1, allow_inf_nan=False)] = 0.001


class CLSPInput(InputModel):
    products: Annotated[list[Product], Field(min_length=1, max_length=200)]
    periods: Annotated[list[Period], Field(min_length=1, max_length=104)]
    demands: Annotated[list[Demand], Field(max_length=10_000)]
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] = "CNY"
    period_unit: Literal["day", "week", "month", "custom"] = "week"
    solver: SolverOptions = Field(default_factory=SolverOptions)

    @model_validator(mode="after")
    def check_references(self) -> "CLSPInput":
        product_ids = [p.product_id for p in self.products]
        if len(set(product_ids)) != len(product_ids):
            raise ValueError("product_id 不得重复")
        if [p.period for p in self.periods] != list(range(1, len(self.periods) + 1)):
            raise ValueError("periods 必须从 1 开始按顺序连续编号，不得重复或跳号")
        if len(product_ids) * len(self.periods) > 10_000:
            raise ValueError("产品数 × 周期数不得超过 10000")
        known = set(product_ids)
        seen = set()
        for demand in self.demands:
            if demand.product_id not in known:
                raise ValueError(f"需求引用未知产品 {demand.product_id}")
            if demand.period > len(self.periods):
                raise ValueError(f"需求周期 {demand.period} 超出计划范围")
            key = (demand.product_id, demand.period)
            if key in seen:
                raise ValueError(f"需求 {key} 重复，请先汇总同产品同周期需求")
            seen.add(key)
        return self


# 仅供协议说明和调用示例使用，求解工具不会自动选用此示例。
EXAMPLE_INPUT = {
    "products": [
        {
            "product_id": "VALVE-CF8-DN50",
            "unit": "件",
            "initial_inventory": 0,
            "holding_cost": 2.0,
            "production_cost": 10.0,
            "setup_cost": 100.0,
            "processing_hours": 0.5,
            "setup_hours": 2.0,
        }
    ],
    "periods": [{"period": 1, "capacity_hours": 40.0}, {"period": 2, "capacity_hours": 40.0}],
    "demands": [
        {"product_id": "VALVE-CF8-DN50", "period": 1, "quantity": 10},
        {"product_id": "VALVE-CF8-DN50", "period": 2, "quantity": 10},
    ],
    "currency": "CNY",
    "period_unit": "week",
    "solver": {"time_limit_seconds": 60, "mip_relative_gap": 0.001},
}
