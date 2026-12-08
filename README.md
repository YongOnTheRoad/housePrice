# 房价数据看板 (house_price)

一个基于 **Django** 的城市/区域房价展示项目。当前为**静态展示界面**（数据硬编码在 `web/data.py`，含前端模拟），后续可接入爬虫或第三方接口提供真实数据。

## 功能

- 多城市切换：深圳 / 北京 / 上海
- 区域内切换：南山区、福田区、宝安区 / 朝阳区、海淀区 / 浦东新区、徐汇区
- 区域均价大字展示 + 环比、同比、在售房源、近30天成交
- 近 12 个月均价走势（纯 SVG 折线图，无第三方依赖）
- 面积段成交占比条形图
- 热门小区表格（均价、环比、建成年份、户型、面积）
- 响应式布局，移动端自动单列

## 目录结构

```
house_price/
├── manage.py
├── requirements.txt
├── houseprice/          # 项目配置
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── web/                 # 业务 app
│   ├── data.py          # 静态演示数据（城市 / 区域 / 小区 / 趋势）
│   ├── views.py         # 视图：index
│   └── urls.py
├── templates/
│   └── web/
│       └── index.html   # 展示页模板
└── static/
    └── css/
        └── style.css    # 页面样式
```

## 本地运行

```bash
cd /home/ubuntu/program/house_price

# 1. 创建虚拟环境（如已存在可跳过）
python3 -m venv .venv
source .venv/bin/activate

# 2. 安装依赖
pip install -r requirements.txt

# 3. 初始化数据库（仅 admin/session 等内置表）
python manage.py migrate

# 4. 启动开发服务器
python manage.py runserver 0.0.0.0:8000
```

访问：

- 首页（默认深圳·南山区）：http://127.0.0.1:8000/
- 指定城市/区域：http://127.0.0.1:8000/?city=beijing&region=海淀区

## 数据说明

`web/data.py` 中的价格、涨跌、小区信息均为**演示用模拟数据**，不构成任何购房参考。真实数据接入方式建议：

1. 新建 `web/models.py`：`City` / `Region` / `Community` / `PriceTrend`
2. 编写采集脚本（如 `web/management/commands/fetch_data.py`）写入数据库
3. 视图改为从 ORM 查询，模板结构无需大改

## 技术栈

- Python 3.12
- Django 6.x
- 纯原生 HTML/CSS（无前端框架、无 CDN 依赖）
