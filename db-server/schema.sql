-- ===========================================================
-- PostgreSQL 数据库结构定义
--
-- 项目：delivery-ai 制造业智能运营平台
--
-- 主要功能：
-- 1. 创建订单信息表
-- 2. 创建统一生产事件表
-- 3. 创建生产事件附件表
-- 4. 创建数据库查询索引
-- ===========================================================

-- 开启事务，保证数据库结构初始化的原子性
BEGIN;


-- ===========================================================
-- 1. 订单信息表（orders）
-- 保存订单基本信息及当前业务状态
-- ===========================================================

CREATE TABLE public.orders (

    -- 订单编号，唯一标识
    order_id VARCHAR(50) PRIMARY KEY,

    -- 客户名称
    customer VARCHAR(100) NOT NULL,

    -- 产品名称
    product VARCHAR(100) NOT NULL,

    -- 产品规格型号
    product_model VARCHAR(100),

    -- 订单数量，必须大于 0
    quantity INTEGER NOT NULL CHECK (quantity > 0),

    -- 数量单位，默认为台
    unit VARCHAR(20) NOT NULL DEFAULT '台',

    -- 产品单价，允许暂时未报价
    unit_price NUMERIC(16, 4) CHECK (unit_price >= 0),

    -- 金额（元），按每笔订单四舍五入到分；未报价时为空
    amount NUMERIC(24, 2) GENERATED ALWAYS AS (round(quantity * unit_price, 2)) STORED,

    -- 下单日期，默认为当天
    order_date DATE NOT NULL DEFAULT CURRENT_DATE,

    -- 计划交付日期
    due_date DATE NOT NULL,

    -- 实际交付日期，未交付时为 NULL
    actual_delivery_date DATE,

    -- 当前订单状态，例如待生产、生产中、已交付
    status VARCHAR(50) NOT NULL DEFAULT '待生产',

    -- 由销售订单列表中的五角星维护
    is_key_order BOOLEAN NOT NULL DEFAULT FALSE,

    -- 订单优先级，1 为最低，5 为最高
    priority INTEGER NOT NULL DEFAULT 3
        CHECK (priority BETWEEN 1 AND 5),

    -- 订单备注
    remark TEXT,

    -- 数据记录创建时间
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- 数据记录最后更新时间
    -- 更新订单时需要由业务程序或触发器维护
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ===========================================================
-- 2. 统一生产事件表（production_events）
-- 记录生产现场发生的各类业务事件
-- ===========================================================

CREATE TABLE public.production_events (

    -- -------------------------------------------------------
    -- 2.1 事件基础信息
    -- -------------------------------------------------------

    -- 事件唯一编号，自动生成 UUID
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- 事件类型，例如 process_reported、equipment_faulted
    event_type VARCHAR(100) NOT NULL,

    -- 事件数据格式版本
    schema_version VARCHAR(20) NOT NULL DEFAULT '1.0',


    -- -------------------------------------------------------
    -- 2.2 事件来源信息
    -- -------------------------------------------------------

    -- 来源渠道，例如 wechat、pda、web、plc
    source VARCHAR(50) NOT NULL,

    -- 来源实例编号，例如机器人账号或工业网关
    source_id VARCHAR(100) NOT NULL,

    -- 来源端事件唯一编号，用于防止重复上报
    source_event_id TEXT NOT NULL,

    -- 数据采集终端编号
    device_id VARCHAR(100),


    -- -------------------------------------------------------
    -- 2.3 业务对象关联
    -- -------------------------------------------------------

    -- 关联销售订单，外键指向 orders 表
    -- 允许为空，因为部分生产事件与具体订单无关
    order_id VARCHAR(50)
        REFERENCES public.orders(order_id),

    -- 关联生产工单
    work_order_id VARCHAR(50),

    -- 关联生产工序任务
    operation_id VARCHAR(50),

    -- 人：生产操作人员
    operator_id VARCHAR(100),

    -- 机：生产设备
    equipment_id VARCHAR(50),

    -- 料：生产物料
    material_id VARCHAR(50),

    -- 料：物料批次
    material_batch_id VARCHAR(50),

    -- 生产工位
    workstation_id VARCHAR(50),

    -- 法：工艺路线
    process_route_id VARCHAR(50),


    -- -------------------------------------------------------
    -- 2.4 事件具体内容
    -- -------------------------------------------------------

    -- JSONB 格式的业务数据
    -- 不同事件类型可以包含不同的业务字段
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,

    -- 事件补充说明
    remark TEXT,


    -- -------------------------------------------------------
    -- 2.5 时间信息
    -- -------------------------------------------------------

    -- 事件实际发生时间
    occurred_at TIMESTAMPTZ NOT NULL,

    -- 服务器接收并记录事件的时间
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),


    -- -------------------------------------------------------
    -- 2.6 数据约束
    -- -------------------------------------------------------

    -- 防止同一来源实例重复提交相同事件
    UNIQUE (source, source_id, source_event_id),

    -- 确保 payload 为 JSON 对象
    CHECK (jsonb_typeof(payload) = 'object')
);


-- ===========================================================
-- 3. 生产事件附件表（production_event_files）
-- 保存生产事件与照片、文档等业务文件之间的关联
-- 实际文件保存在 storage 目录中
-- ===========================================================

CREATE TABLE public.production_event_files (

    -- 文件记录唯一编号，自动生成 UUID
    file_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- 所属生产事件，外键指向 production_events 表
    -- 禁止直接删除仍然关联附件的生产事件
    event_id UUID NOT NULL
        REFERENCES public.production_events(event_id)
        ON DELETE RESTRICT,

    -- 文件原始名称
    file_name TEXT NOT NULL,

    -- 文件相对于业务文件存储根目录的路径
    -- 例如 orders/SO-001/machining/photo001.jpg
    file_path TEXT NOT NULL UNIQUE,

    -- 文件 MIME 类型，例如 image/jpeg
    content_type VARCHAR(100),

    -- 文件大小，单位为字节
    file_size BIGINT CHECK (file_size >= 0),

    -- 文件 SHA256 摘要，用于文件完整性校验
    sha256 VARCHAR(64),

    -- 文件用途，例如生产照片、检验报告
    file_category VARCHAR(50),

    -- 文件补充说明
    remark TEXT,

    -- 文件记录创建时间
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ===========================================================
-- 4. 数据库查询索引
-- 加快常用业务查询，减少全表扫描
-- ===========================================================


-- -----------------------------------------------------------
-- 4.1 订单信息表索引
-- -----------------------------------------------------------

-- 加快按客户名称查询订单
CREATE INDEX idx_orders_customer
    ON public.orders(customer);

-- 加快按订单状态及计划交付日期查询
-- 适用于订单延期预警、待交付订单统计
CREATE INDEX idx_orders_status_due_date
    ON public.orders(status, due_date);


-- -----------------------------------------------------------
-- 4.2 统一生产事件表索引
-- -----------------------------------------------------------

-- 加快指定订单的历史生产事件查询
CREATE INDEX idx_events_order
    ON public.production_events(order_id, occurred_at DESC);

-- 加快指定事件类型的历史查询
CREATE INDEX idx_events_type
    ON public.production_events(event_type, occurred_at DESC);

-- 加快指定设备的历史事件查询
CREATE INDEX idx_events_equipment
    ON public.production_events(equipment_id, occurred_at DESC);

-- 加快指定工序任务的历史事件查询
CREATE INDEX idx_events_operation
    ON public.production_events(operation_id, occurred_at DESC);

-- 加快指定时间范围内的生产事件查询
-- 适用于生产日报、周报、月报等场景
CREATE INDEX idx_events_time
    ON public.production_events(occurred_at);


-- -----------------------------------------------------------
-- 4.3 生产事件附件表索引
-- -----------------------------------------------------------

-- 加快指定生产事件的附件查询
CREATE INDEX idx_event_files_event
    ON public.production_event_files(event_id);


-- ===========================================================
-- 5. 提交事务
-- 所有数据表及索引创建成功后正式提交
-- ===========================================================

COMMIT;
