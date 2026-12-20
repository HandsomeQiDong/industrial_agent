FROM python:3.11-slim
WORKDIR /workspace
COPY requirements.txt .
ARG PIP_INDEX_URL=https://pypi.tuna.tsinghua.edu.cn/simple
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py database_tool.py product_bom.py notifications.py production_plan.py production_execution.py user_management.py system_settings.py base_data.py products.py inventory.py sales_orders.py number_reservations.py equipment_registry.py organization.py fulfillment.py ./
COPY releases/ ./releases/
