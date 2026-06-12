# 🛡️ 安全合规管理系统 (Security Compliance Management System)

一个企业级的安全配置基线自动化合规管理平台，实现资产安全配置的自动扫描、基准比对、工单流转、升级催办、合规报告全流程闭环管理。

---

## ✨ 核心功能特性

| 模块 | 功能说明 |
|------|---------|
| 🔍 **自动扫描** | 每日凌晨自动扫描所有服务器/应用/数据库/网络设备的安全配置基线，支持口令策略、端口开放、补丁状态、访问控制、数据加密、审计日志等8大分类 |
| 📋 **基准比对** | 10种灵活校验匹配方法（等于/包含/正则/范围/端口扫描等），与内部安全基准逐条比对 |
| 📝 **整改工单** | 发现偏离自动生成工单，自动按责任人/部门分配，支持完整闭环流程：分配→开始→处理→提交→审核→通过/退回→复检→完成 |
| ⏰ **分级时限** | 按严重程度设置截止时间：**高危24h / 中危72h / 低危7天** |
| 🔔 **升级催办** | 超时未处理自动升级至部门主管，每4小时催办一次，支持手动升级 |
| 🧪 **自动复检** | 整改审核通过后自动触发复检，仍不达标自动退回并增加优先级标记 |
| 📤 **基准导入** | 支持CSV格式批量导入安全基准，自动校验数据完整性，与现有资产比对标记受影响项 |
| 📊 **合规报告** | 每日自动生成合规态势报告，包含合规率、未修复项、平均修复时长，支持导出带7种趋势图表的**PDF**和**Excel** |
| 📜 **审计日志** | 所有操作记录详细审计日志，支持按用户/操作/级别/时间段查询 |
| 📢 **实时推送** | 高危偏离项实时通过Webhook推送到企业微信/钉钉安全群 |
| 👥 **RBAC权限** | 4种角色权限：系统管理员/部门经理/安全工程师/审计员 |
| ⏱️ **调度管理** | 可视化管理3个定时任务（每日扫描/每日报告/超时催办），支持立即执行、暂停/恢复 |

---

## 🏗️ 技术架构

```
┌─────────────────────────────────────────────────────────────┐
│                        前端界面层                             │
│        Vue 3 + Element Plus + ECharts 5 (CDN引入)           │
│              (前端: frontend/dist/index.html)                │
└──────────────────────────────┬──────────────────────────────┘
                               │ HTTP / RESTful API
┌──────────────────────────────▼──────────────────────────────┐
│                      FastAPI 应用层                           │
│  ┌──────────┬──────────┬──────────┬──────────┬──────────┐   │
│  │   Auth   │  Router  │ Scheduler│  Schema  │  中间件  │   │
│  └──────────┴──────────┴──────────┴──────────┴──────────┘   │
│  ┌───────────────────────────────────────────────────────┐  │
│  │              服务层 (Services)                         │  │
│  │  Scanner  │  Ticket   │ Benchmark │ Report  │ Notify │  │
│  └───────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │         SQLAlchemy ORM 数据访问层 (Models)             │  │
│  └───────────────────────────────────────────────────────┘  │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                        数据存储层                             │
│  SQLite (默认)  │  可切换 PostgreSQL / MySQL                 │
└─────────────────────────────────────────────────────────────┘
```

### 技术栈清单

| 层级 | 技术选型 | 版本 |
|------|---------|------|
| **后端框架** | FastAPI | 0.115.0 |
| **数据库 ORM** | SQLAlchemy | 2.0.35 |
| **数据验证** | Pydantic v2 | - |
| **任务调度** | APScheduler | 3.10.4 |
| **认证鉴权** | python-jose[cryptography] + bcrypt | - |
| **PDF生成** | ReportLab | 4.0+ |
| **Excel生成** | openpyxl | 3.1.5 |
| **图表绘制** | matplotlib | 3.8+ |
| **推送通知** | requests (Webhook) | - |
| **前端框架** | Vue 3 + Element Plus + ECharts 5 | CDN引入 |
| **HTTP客户端** | Axios | CDN引入 |

---

## 📁 项目目录结构

```
5004/
├── backend/                        # 后端代码根目录
│   ├── __init__.py                 # FastAPI主入口，路由注册、启动事件
│   ├── config.py                   # 全局配置类（数据库、调度、密钥等）
│   ├── database.py                 # SQLAlchemy引擎、会话、基类
│   ├── models.py                   # 10个核心数据模型定义
│   ├── schemas.py                  # 40+ Pydantic请求/响应Schema
│   ├── auth.py                     # JWT认证、密码哈希、权限装饰器
│   ├── init_data.py                # 数据库初始化（默认用户+基准+示例资产）
│   ├── scheduler.py                # APScheduler定时任务（3个Cron作业）
│   ├── utils/
│   │   └── logger.py               # 双输出日志器 + 审计日志DB写入
│   ├── services/                   # 业务服务层
│   │   ├── scanner.py              # 安全扫描引擎（10种校验方法）
│   │   ├── ticket_service.py       # 工单全生命周期管理
│   │   ├── benchmark_service.py    # 基准导入/导出+校验
│   │   ├── report_service.py       # PDF/Excel报告生成
│   │   └── notification.py         # Webhook通知推送
│   └── routers/                    # API路由层（10个模块）
│       ├── auth.py                 # 登录/改密
│       ├── users.py                # 用户CRUD/重置密码
│       ├── assets.py               # 资产管理
│       ├── benchmarks.py           # 基准CRUD + CSV上传
│       ├── scans.py                # 扫描执行/结果/复检
│       ├── tickets.py              # 工单全操作流
│       ├── reports.py              # 报告生成/下载/调度器管理
│       ├── notifications.py        # 通知中心
│       ├── audit_logs.py           # 审计日志查询
│       └── dashboard.py            # 仪表盘统计+图表数据
├── frontend/
│   └── dist/
│       ├── index.html              # HTML骨架（CDN引入所有库）
│       └── app.js                  # Vue应用全部逻辑+模板渲染
├── data/                           # 运行时数据目录（自动创建）
│   ├── app.db                      # SQLite数据库文件
│   ├── uploads/                    # 上传的基准CSV文件
│   ├── reports/                    # 生成的报告文件（PDF/Excel）
│   └── logs/                       # 系统日志（按天轮转）
├── requirements.txt                # Python依赖清单
├── main.py                         # 启动脚本
└── README.md                       # 本文档
```

---

## 🚀 快速开始

### 1. 环境要求

- **操作系统**: Windows 10/11 / Linux / macOS
- **Python 版本**: ≥ 3.9 (推荐 3.10/3.11)
- **浏览器**: Chrome 90+ / Edge 90+ / Firefox 88+

### 2. 安装依赖

```bash
# 进入项目根目录
cd d:\trae-bz\TraeProjects\5004

# （推荐）创建虚拟环境
python -m venv venv

# Windows激活虚拟环境
venv\Scripts\activate

# Linux/macOS激活虚拟环境
# source venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 3. 启动系统

```bash
python main.py
```

系统启动时会自动执行：
1. ✅ 创建 `data/`, `data/uploads/`, `data/reports/`, `data/logs/` 目录
2. ✅ 创建SQLite数据库和10张核心数据表
3. ✅ 初始化**6个默认账号**、**25条安全基准**、**15+条示例资产**（服务器/应用/数据库/网络设备）
4. ✅ 启动APScheduler调度器（3个定时任务）
5. ✅ 挂载前端静态文件

启动成功后，控制台会显示：
```
INFO:     Started server process [xxxxx]
INFO:     Waiting for application startup.
✅ 数据库初始化完成
✅ 默认用户已创建（admin/admin123）
✅ 25条安全基准已加载
✅ 16条示例资产已创建
✅ 调度器已启动，3个任务已注册
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8000 (Press CTRL+C to quit)
```

### 4. 访问系统

| 入口 | URL |
|------|-----|
| 🖥️ **前端管理界面** | http://localhost:8000/ |
| 📚 **API文档 (Swagger)** | http://localhost:8000/api/docs |
| 📖 **API文档 (Redoc)** | http://localhost:8000/api/redoc |
| 💚 **健康检查** | http://localhost:8000/api/health |

---

## 👥 默认账号

| 用户名 | 密码 | 角色 | 权限说明 |
|--------|------|------|---------|
| `admin` | `admin123` | 系统管理员 | 全部权限（用户管理、审计日志、调度器） |
| `manager_it` | `123456` | 部门经理 | 信息技术部：工单分配/审核/升级 |
| `manager_ops` | `123456` | 部门经理 | 运维保障部：工单分配/审核/升级 |
| `engineer01` | `123456` | 安全工程师 | 工单接收与整改处理 |
| `engineer02` | `123456` | 安全工程师 | 工单接收与整改处理 |
| `auditor` | `123456` | 审计员 | 只读权限，合规审计查看 |

> 🔒 **生产环境部署请立即修改所有默认密码！**

---

## ⏱️ 定时任务调度

系统自动注册3个APScheduler Cron作业：

| 任务ID | Cron表达式 | 执行内容 | 说明 |
|--------|-----------|---------|------|
| `daily_security_scan` | `0 2 * * *` | 每日凌晨02:00执行全量安全基线扫描 | 扫描所有活跃资产，生成偏离工单 |
| `daily_compliance_report` | `0 3 * * *` | 每日凌晨03:00生成合规态势日报 | PDF + Excel，含7种趋势图 |
| `ticket_overdue_monitoring` | `0 */4 * * *` | 每4小时执行一次工单超时监控 | 升级超期工单、发送催办通知 |

调度器可在前端 **定时任务** 页面（管理员权限）进行：暂停、恢复、立即手动执行。

---

## 🧪 扫描校验方法

扫描引擎实现了10种灵活的校验匹配方法，可覆盖绝大多数安全配置场景：

| 方法名 | 说明 | 示例基准值 | 适用场景 |
|--------|------|-----------|---------|
| `equals` | 精确等于（区分大小写） | `PermitRootLogin no` | 字符串精确匹配 |
| `iequals` | 忽略大小写相等 | `TLSv1.2` | 协议版本等 |
| `contains` | 包含子串 | `audit=1` | 启动参数检查 |
| `not_contains` | 不包含子串 | `telnet` | 禁用不安全服务 |
| `regex` | 正则表达式匹配 | `^(?=.*[A-Za-z])(?=.*\d).{8,}$` | 密码复杂度规则 |
| `gte` | 大于等于数值 | `8` | 密码最小长度 |
| `lte` | 小于等于数值 | `90` | 密码最大有效期（天） |
| `in_list` | 值在逗号分隔列表中 | `22,80,443,8080` | 开放端口白名单 |
| `port_scan` | 端口应关闭（不在白名单） | `23,135,139,445` | 危险端口检查 |
| `ip_range` | IP属于允许的网段 | `10.0.0.0/8,172.16.0.0/12` | 管理网段限制 |

---

## 📊 合规报告说明

### 报告内容结构

| 维度 | 指标 |
|------|------|
| **总体概览** | 资产总数、基准项数、扫描次数、合规率、工单总数 |
| **偏离统计** | 按严重度（高/中/低）、按类别、按资产类型分布 |
| **工单情况** | 待处理/处理中/已退回/已升级/已完成 各状态数量 |
| **修复效率** | 平均修复时长、不同严重度平均修复时长、超时率 |
| **趋势图表** | 7天合规率趋势、风险分布饼图、类别分布柱状图、工单状态、资产类型 |

### 报告下载格式

- **PDF 格式** (`reportlab` 生成)
  - 自动检测并注册系统中文字体（SimHei/Microsoft YaHei/WenQuanYi等）
  - 内嵌7张matplotlib趋势图表
  - A4尺寸、带页眉页脚

- **Excel 格式** (`openpyxl` 生成)
  - 5个Worksheet：概览、资产合规、偏离明细、工单统计、趋势数据
  - 内嵌趋势图表（Excel原生图表对象）
  - 条件格式高亮标记不合规项

---

## 📧 Webhook推送配置

编辑 [backend/config.py](file:///d:/trae-bz/TraeProjects/5004/backend/config.py) 中的配置项即可启用企业微信/钉钉机器人推送：

```python
class Settings:
    # 是否启用Webhook推送
    ENABLE_WEBHOOK_PUSH: bool = True
    
    # 企业微信群机器人Webhook
    WECOM_WEBHOOK_URL: str = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=YOUR_KEY"
    
    # 钉钉群机器人Webhook
    DINGTALK_WEBHOOK_URL: str = "https://oapi.dingtalk.com/robot/send?access_token=YOUR_TOKEN"
    
    # 推送哪些级别：["high", "medium", "low"]
    WEBHOOK_PUSH_SEVERITIES: list = ["high"]
```

### 推送触发场景

1. **🔴 高危偏离** — 扫描发现严重度=high的配置偏离
2. **⚠️ 工单升级** — 超时工单升级至部门主管
3. **⏰ 超时催办** — 每4小时一次的催办提醒
4. **❌ 复检失败** — 整改后复检仍不达标
5. **✅ 整改完成** — 工单最终关闭通知

---

## 🔌 核心RESTful API列表

全部10个路由模块、约80+个API端点，完整文档请访问 Swagger UI：

**http://localhost:8000/api/docs**

### 常用API速查

| 方法 | 路径 | 说明 | 所需权限 |
|------|------|------|---------|
| POST | `/api/auth/login` | 登录获取Token | 公开 |
| GET | `/api/dashboard/statistics` | 仪表盘总览统计 | 登录用户 |
| GET | `/api/dashboard/charts/chart-data` | 5张图表数据 | 登录用户 |
| GET/POST/PUT/DELETE | `/api/assets[/...]` | 资产CRUD | engineer及以上 |
| GET/POST/PUT/DELETE | `/api/benchmarks[/...]` | 基准CRUD | manager及以上 |
| POST | `/api/benchmarks/upload` | CSV导入基准 | manager及以上 |
| GET | `/api/benchmarks/export/data` | 导出基准CSV | manager及以上 |
| POST | `/api/scans/execute` | 手动触发扫描 | engineer及以上 |
| GET | `/api/scans/results/latest` | 最近扫描结果 | 登录用户 |
| POST | `/api/scans/results/{id}/recheck` | 偏离项复检 | engineer及以上 |
| GET/POST | `/api/tickets[/...]` | 工单列表/详情 | 登录用户 |
| POST | `/api/tickets/{id}/assign` | 分配处理人 | manager |
| POST | `/api/tickets/{id}/submit` | 提交整改审核 | engineer |
| POST | `/api/tickets/{id}/approve` | 审核通过（触发复检） | manager |
| POST | `/api/tickets/{id}/reject` | 退回整改 | manager |
| POST | `/api/tickets/{id}/escalate` | 升级至主管 | 均可 |
| POST | `/api/reports/generate` | 手动生成报告 | manager及以上 |
| GET | `/api/reports/{id}/download` | 下载PDF/Excel | 登录用户 |
| GET | `/api/reports/scheduler/status` | 调度器状态 | admin |
| POST | `/api/reports/scheduler/jobs/{id}/trigger` | 立即执行任务 | admin |
| GET | `/api/audit-logs` | 审计日志查询 | admin |
| GET/POST/PUT/DELETE | `/api/users[/...]` | 用户管理 | admin |

---

## 🛠️ 生产部署建议

### 数据库切换

默认SQLite仅适合演示/小规模使用，生产环境请切换到PostgreSQL/MySQL：

编辑 [backend/config.py](file:///d:/trae-bz/TraeProjects/5004/backend/config.py)：

```python
# PostgreSQL
DATABASE_URL: str = "postgresql+psycopg2://user:password@localhost:5432/compliance_db"

# MySQL
# DATABASE_URL: str = "mysql+pymysql://user:password@localhost:3306/compliance_db"
```

### Gunicorn / Uvicorn 生产启动

```bash
pip install gunicorn uvloop httptools

# 4工作进程，绑定0.0.0.0:8000
gunicorn backend.__init__:app \
  -w 4 -k uvicorn.workers.UvicornWorker \
  -b 0.0.0.0:8000 \
  --timeout 120 \
  --access-logfile data/logs/access.log \
  --error-logfile data/logs/error.log
```

### Nginx 反向代理

```nginx
server {
    listen 80;
    server_name compliance.example.com;

    client_max_body_size 50M;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

---

## ❓ 常见问题 FAQ

**Q1: 启动时提示 `ModuleNotFoundError: No module named 'xxx'`？**  
A: 请先执行 `pip install -r requirements.txt` 安装全部依赖。

**Q2: PDF报告中文字体显示方框/乱码？**  
A: 系统缺少中文字体。请安装：Windows自带微软雅黑/Mac自带Heiti SC/Linux执行 `apt install fonts-wqy-microhei`。程序已内置自动检测字体路径逻辑，无需额外配置。

**Q3: 如何修改定时任务执行时间？**  
A: 编辑 [backend/config.py](file:///d:/trae-bz/TraeProjects/5004/backend/config.py) 中的 `DAILY_SCAN_CRON` / `DAILY_REPORT_CRON` / `TICKET_MONITOR_CRON`，重启服务生效。

**Q4: CSV基准文件格式是什么？**  
A: 系统提供了模板下载按钮（安全基准页→下载模板）。必填字段：`benchmark_id, name, category, severity, config_key, check_method, expected_value, applicable_type`。

**Q5: 如何接入真实的服务器/网络设备扫描？**  
A: 本演示版通过资产的 `config_snapshot`（JSON字段）模拟配置快照。生产环境可在 [backend/services/scanner.py](file:///d:/trae-bz/TraeProjects/5004/backend/services/scanner.py) 的 `_get_actual_value` 方法中，替换为通过SSH/Ansible/SNMP/API实时采集真实设备配置的逻辑，上层校验逻辑无需改动。

---

## 📄 License

企业内部使用。

---

**🎉 安全合规管理系统部署完毕。如有问题请联系系统管理员。**
