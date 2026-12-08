# 架构与部署说明

本文档记录本项目的**部署模式、与云服务器的关系、Django 框架使用方式、代码提交与保存方式**，以及关键决策背后的原因。面向后续维护者（包括未来接手这个仓库的人，也包括几个月后忘了细节的自己）。

- 项目：房价数据看板（`house_price`）
- 仓库：`git@github.com:YongOnTheRoad/housePrice.git`
- 文档更新时间：2026-12-08

---

## 一、整体架构一览

三层结构，职责边界清晰：

```
┌────────────────────────────────────────────────────────────────────┐
│ 👤 用户浏览器                                                      │
│    │                                                               │
│    │  HTTP  http://124.220.209.94/                                 │
│    ▼                                                               │
├────────────────────────────────────────────────────────────────────┤
│ ☁️  腾讯云轻量应用服务器  Ubuntu 24.04.4 LTS                       │
│     公网 124.220.209.94  ｜  内网 10.0.0.13  ｜  ap-shanghai       │
│                                                                    │
│     ① 云防火墙（控制台配置）                                       │
│        默认仅放行 22  ｜  ⚠️ 需手工放行 TCP:80                     │
│        ↓                                                           │
│     ② nginx 1.24.0（宿主机 systemd 服务）                          │
│        listen 0.0.0.0:80  ｜  唯一对外入口                         │
│        Host/XFF 透传  ｜  静态缓存  ｜  TLS 终止点                 │
│        ↓  proxy_pass 127.0.0.1:8000                                │
│     ③ Docker 容器  house_price-web-1                               │
│        python:3.12-slim  ｜  appuser(uid 1000) 非 root             │
│        gunicorn 27.0.1: master + 2 worker                          │
│        WhiteNoise 分发静态文件                                     │
│        端口 8000 仅绑 127.0.0.1（不对公网裸露）                    │
│        ├── Django 6.1.4 应用                                       │
│        │     web/ 视图 + data.py 演示数据 + 模板                   │
│        └── 卷挂载 /data                                            │
│              ↓                                                     │
│     ④ Docker 卷  house_price_houseprice-data                       │
│        → 容器内 /data/db.sqlite3                                   │
└────────────────────────────────────────────────────────────────────┘
```

**一句话概括**：容器不占独立 IP，通过宿主机 nginx 反代复用云服务器的同一个公网 IP；数据存在 Docker 卷里，代码存在 GitHub 上，三者解耦。

---

## 二、部署模式

### 2.1 为什么是「容器 + 宿主机 nginx」而不是纯容器

| 方案 | 问题 |
|---|---|
| 直接在宿主机跑 `runserver` | 开发服务器不适合生产；依赖污染系统 Python |
| 容器直接暴露 8000 到公网 | 端口裸露、无统一入口、上 HTTPS 要改容器 |
| 容器里塞 nginx | 镜像臃肿、配置改动要重建镜像、日志分散 |
| **容器 + 宿主机 nginx（当前方案）** | ✅ 各司其职：nginx 管入口，容器管应用 |

关键取舍：**nginx 装在宿主机而不是容器内**。这样证书、限流、多站点分发都在容器外做，应用镜像保持纯净，换应用不影响网关。

### 2.2 分层职责

| 层 | 组件 | 负责 | 不负责 |
|---|---|---|---|
| 入口 | 云防火墙 | 端口准入 | 应用逻辑 |
| 网关 | nginx（宿主机） | 80 监听、header 透传、静态缓存、TLS 终止 | 业务逻辑 |
| 应用 | Docker 容器 + gunicorn | Django 请求处理、静态文件分发 | 端口暴露、证书 |
| 数据 | Docker 卷 | 持久化 SQLite | 备份策略 |

### 2.3 一条命令部署

```bash
git clone git@github.com:YongOnTheRoad/housePrice.git
cd housePrice
docker compose up -d --build          # 拉起容器（端口只绑回环）
sudo sh deploy/setup-nginx-proxy.sh   # 配 nginx 反代
# 最后在云控制台放行 TCP:80
```

### 2.4 容器设计要点

| 设计 | 实现 | 原因 |
|---|---|---|
| 多阶段构建 | `builder` 装依赖 → `runtime` 只拷成品 | 运行镜像不含编译器，从根上减小体积与攻击面 |
| 非 root 运行 | `useradd appuser`，`USER appuser` | 容器逃逸后权限受限 |
| 启动自动化 | `docker/entrypoint.sh` 串行执行 `migrate` → `collectstatic` → `gunicorn` | 部署无需人工介入，容器自愈 |
| 健康检查 | `HEALTHCHECK` 打 `/healthz` | `docker compose ps` 直接看到 `healthy`；轻量端点不渲染整页 |
| 端口回环绑定 | `"${BIND_ADDR:-127.0.0.1}:8000:8000"` | 默认不对公网裸露，统一走 nginx |
| 数据外置 | 命名卷 `house_price_houseprice-data` → `/data` | 容器重建不丢数据 |
| 依赖源可覆盖 | `PIP_INDEX_URL` build-arg | 国内走腾讯云镜像，海外改 pypi.org |
| 不写死 container_name | 由 compose 按项目名生成 | 同一台机器可并行跑多套（不同 `HOST_PORT`） |

> 卷名说明：compose 文件里声明的是 `houseprice-data`，实际创建的卷名会自动加项目前缀（目录名），所以是 `house_price_houseprice-data`。`docker volume ls` 可确认。

### 2.5 环境变量清单

配置全部走环境变量，镜像本身不含环境相关信息（`.env.example` 是模板）：

| 变量 | 默认 | 作用 |
|---|---|---|
| `HOST_PORT` | `8000` | 宿主机映射端口 |
| `BIND_ADDR` | `127.0.0.1` | 容器端口绑定地址，改 `0.0.0.0` 才直接暴露公网 |
| `DJANGO_SECRET_KEY` | 占位值 | **生产必须替换**，`openssl rand -base64 48` 生成 |
| `DJANGO_DEBUG` | `0` | 生产保持 0，否则报错页会泄露源码路径 |
| `DJANGO_ALLOWED_HOSTS` | `*` | 逗号分隔，正式环境写具体域名 |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | 空 | HTTPS 反代时填 `https://your-domain.com` |
| `DJANGO_TRUST_PROXY_SSL_HEADER` | `1` | 信任 `X-Forwarded-Proto`，让 `request.is_secure()` 正确 |
| `DJANGO_DB_PATH` | `/data/db.sqlite3` | 数据库位置，指向挂载卷 |
| `GUNICORN_WORKERS` | `2` | 进程数，经验值 `2×CPU+1` |
| `GUNICORN_TIMEOUT` | `60` | 单请求超时秒数 |

---

## 三、与云服务器的关系

### 3.1 服务器信息

| 项 | 值 |
|---|---|
| 产品 | 腾讯云轻量应用服务器（Lighthouse） |
| 实例 ID | `ins-l6foyb45` |
| 实例名 | `lh-1304481071-lhins-cnf8rubq` |
| 地域 | `ap-shanghai`（上海） |
| 操作系统 | Ubuntu 24.04.4 LTS，内核 6.8.0-117-generic |
| 公网 IP | `124.220.209.94` |
| 内网 IP | `10.0.0.13/22` |

### 3.2 「共用一个 IP」如何实现

**容器不需要独立 IP，也不需要弹性 IP。** 做法是让 nginx 监听宿主机的 `0.0.0.0:80`，容器只监听 `127.0.0.1:8000`（仅本机可达），nginx 把公网请求转发给容器：

```
外网 -> 124.220.209.94:80 -> nginx（宿主机） -> 127.0.0.1:8000 -> 容器
```

这样：

- 服务器只有一个公网 IP，所有服务共用
- 容器端口不对外，外网扫不到 8000
- 以后加第二个站点，只需再写一个 nginx `server` 块，按 `server_name` 分流到另一个容器端口

### 3.3 端口状态

| 端口 | 监听方 | 外网可达 | 说明 |
|---|---|---|---|
| 22 | sshd | ✅ | 运维入口 |
| 80 | nginx | ⚠️ 待放行 | 应用入口 |
| 443 | 未启用 | ❌ | 上 HTTPS 时启用 |
| 8000 | docker-proxy（仅 127.0.0.1） | ❌ | 故意收回 |

### 3.4 云防火墙

轻量应用服务器的防火墙是**独立于系统 iptables 的一层**，在控制台配置，并且**优先于**系统规则生效。

因此：本机 `curl http://127.0.0.1/` 返回 200，外网却超时 —— 几乎必然是云防火墙没放行，不是 nginx 或 Docker 的问题。这个判据很好用，排查时先跑它。

放行路径：

> 控制台 → 轻量应用服务器 → 实例 → **防火墙** → 添加规则
> 应用类型 `HTTP(80)`，协议 `TCP`，端口 `80`，来源 `0.0.0.0/0`

### 3.5 服务器上各自装了什么

| 组件 | 安装方式 | 是否在容器内 |
|---|---|---|
| Docker 29.1.3 / Compose 2.40.3 | `apt install docker.io docker-compose-v2` | — |
| nginx 1.24.0 | `apt install nginx` | ❌ 宿主机 |
| Python 运行时 | 镜像自带 `python:3.12-slim` | ✅ |
| Django / gunicorn / WhiteNoise | 镜像内 pip 安装 | ✅ |
| SQLite 数据文件 | 命名卷挂载 | ✅ 卷在宿主机，路径由 Docker 管理 |

宿主机**不需要**装 Python 依赖，这是容器化最直接的好处：宿主机只提供 Docker 和 nginx 两个能力。

---

## 四、Django 框架使用情况

### 4.1 版本与环境

| 项 | 值 |
|---|---|
| Django | 6.1.4 |
| Python | 3.12.3（宿主）/ 3.12-slim（镜像） |
| WSGI 服务器 | gunicorn 27.0.1 |
| 静态文件 | WhiteNoise 6.12.0（挂在中间件栈第二位） |
| 数据库 | SQLite（当前无业务表，仅 Django 内置表） |

### 4.2 项目结构

Django 标准的「项目 + 应用」分离：

```
house_price/
├── manage.py
├── houseprice/              # 项目配置（settings/urls/wsgi/asgi）
│   ├── settings.py          # 全部环境变量化
│   └── urls.py              # 根路由，挂 admin 和 web
├── web/                     # 业务应用
│   ├── data.py              # 静态演示数据（城市/区域/小区/趋势）
│   ├── views.py             # index 视图 + healthz 视图
│   ├── urls.py              # app 内路由
│   └── models.py            # 空，预留
├── templates/web/index.html # 展示页模板
└── static/css/style.css     # 样式
```

### 4.3 请求链路

```
GET /?city=beijing&region=海淀区
  │
  ├─ nginx: location / -> proxy_pass 127.0.0.1:8000（补 Host/XFF 头）
  ├─ gunicorn: 交给 Django WSGI
  ├─ SecurityMiddleware -> WhiteNoiseMiddleware -> ... 
  ├─ houseprice/urls.py: "" -> include("web.urls")
  ├─ web/urls.py: "" -> views.index
  ├─ views.index(): 读 query 参数 -> 查 web/data.py -> 计算 SVG 坐标 -> 组装 context
  └─ render templates/web/index.html -> 响应
```

### 4.4 关键配置说明

| 配置 | 值 | 为什么这么设 |
|---|---|---|
| `DEBUG` | 环境变量，默认 `True` | 本地开发方便；容器里强制 `0`，避免报错页泄露源码 |
| `ALLOWED_HOSTS` | 环境变量，默认 `*` | nginx 透传真实 Host 后，正式环境应写具体域名 |
| `LANGUAGE_CODE` / `TIME_ZONE` | `zh-hans` / `Asia/Shanghai` | 中文站点，时间按东八区 |
| `STATIC_ROOT` | `BASE_DIR/staticfiles` | `collectstatic` 输出目录，容器启动时生成 |
| `STATICFILES_DIRS` | `BASE_DIR/static` | 源码里的静态资源 |
| `STORAGES["staticfiles"]` | `CompressedStaticFilesStorage` | WhiteNoise 预压缩，省 CPU 且能直接发 `.gz` |
| `SECURE_PROXY_SSL_HEADER` | 环境变量控制 | 反代后判断 HTTPS 依赖它，漏配会导致 CSRF 失败 |
| `CSRF_TRUSTED_ORIGINS` | 环境变量 | 跨域/HTTPS 场景必需 |
| 数据库 `NAME` | 环境变量 `DJANGO_DB_PATH` | 容器里指向 `/data` 卷；本地回落到项目根目录 |

### 4.5 进程模型（实测）

容器内是 gunicorn 的标准 master-worker 模型：

```
1 个 master 进程  （pid 1，负责监听、管理 worker、处理信号）
└── 2 个 worker   （pid 19/20，实际处理请求，数量由 GUNICORN_WORKERS 控制）
```

宿主机 `docker top` 能看到 3 个进程。master 由镜像里的 `exec` 接管为 pid 1，因此 `docker stop` 发出的 SIGTERM 能直接送达，实现平滑退出 —— 这也是 entrypoint 里用 `exec "$@"` 而不是裸执行的原因。

### 4.6 中间件顺序的坑

```python
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',   # 必须紧跟 SecurityMiddleware
    ...
]
```

WhiteNoise 的位置是硬要求：它要在所有可能改写响应的中间件之前抢到静态请求，否则静态文件会先经过 session/auth 等逻辑，浪费资源。官方文档明确要求放在 `SecurityMiddleware` 之后、其余中间件之前。

### 4.7 当前实现边界（重要）

**这个项目目前是静态展示界面，没有真实数据层。**

- 数据写死在 `web/data.py`，是 Python 字典常量
- `web/models.py` 是空的，没有定义任何模型
- SQLite 里只有 Django 内置表（auth/session/admin），没有业务表
- 因此数据库当前是「有但不用」的状态

后续接真实数据的三步路径（README 也写了）：

1. `web/models.py` 定义 `City` / `Region` / `Community` / `PriceTrend`
2. 写采集脚本（建议放 `web/management/commands/fetch_data.py`）
3. 视图改成从 ORM 查询 —— 模板结构不需要大改，因为 context 结构已经按数据形状设计好了

### 4.8 前端部分

无前端框架、无 CDN 依赖，纯 Django 模板 + 原生 HTML/CSS：

- 趋势图是手写 SVG `polyline`，坐标在视图里算好传进模板
- 面积段占比条用 CSS `width` 百分比实现
- 响应式靠媒体查询（`max-width: 860px` 转单列）

这么做的原因：依赖越少，容器镜像越好维护，也不受 CDN 可用性影响。

---

## 五、代码提交与保存方式

### 5.1 三处副本，各管一件事

| 位置 | 内容 | 作用 |
|---|---|---|
| 本地 `/home/ubuntu/program/house_price` | 工作区 + `.git` | 开发、提交 |
| GitHub `YongOnTheRoad/housePrice` | 远端仓库 `main` 分支 | 备份、协作、部署源 |
| 服务器 Docker 卷 `house_price_houseprice-data` | `db.sqlite3` | 运行时数据（**不进 Git**） |

关键原则：**代码与数据分离**。代码进 Git，数据进卷，两者都不进对方的管辖范围。

### 5.2 认证方式：只用 SSH，不用 Token

早期试过 HTTPS + Personal Access Token，放弃了，原因是实际踩到：

- token 明文出现在日志里后被 GitHub secret scanning 扫到，**自动吊销**，正在跑的任务突然 401
- 手动粘贴 token 时被界面截断成 `github…vaWI`，只有 13 字节（正常应 40 或 93），认证一直失败却看不出原因
- token 容易落盘到 `.git/config`、`~/.git-credentials`、shell history

改用 SSH 后：

- 私钥 `~/.ssh/id_ed25519`（权限 600）永不出本机，链路上只有签名
- 配一次长期有效，不需要轮换
- 链路被完整监听也拿不到可复用凭据

配置要点：

```bash
ssh-keygen -t ed25519 -C "houseprice@host" -f ~/.ssh/id_ed25519 -N ""
cat ~/.ssh/id_ed25519.pub     # 整行贴到 GitHub Settings -> SSH keys
ssh -T git@github.com         # 出现 successfully authenticated 即可
git remote set-url origin git@github.com:YongOnTheRoad/housePrice.git
```

原理细节（challenge-response 握手、packfile 传输、为什么 token 更易泄露）见 README 的「手工推送到 GitHub（SSH 方式）」章节。

### 5.3 提交规范

采用 Conventional Commits 前缀，中文描述：

| 前缀 | 用途 | 本项目实例 |
|---|---|---|
| `feat:` | 新功能 | 初始化项目、容器化部署、nginx 反代 |
| `fix:` | 修 bug | 移除写死的 container_name |
| `docs:` | 纯文档 | README 增补与重写 |

截至本文档提交前的完整历史（6 次，按时间正序）：

```
f4bc4f0  feat: 初始化 Django 房价展示项目
909fcd4  docs: README 增加手工推送 GitHub 的完整命令与认证说明
c31b45e  docs: 重写推送章节，只保留 SSH 方式并说明原理
45493b4  feat: 容器化部署，clone 后一条 docker 命令即可运行
b233b79  fix: 移除写死的 container_name，避免多实例/多端口部署冲突
5112954  feat: 支持与服务器共用公网 IP 对外访问（nginx 反代）
```

本文档本身是第 7 次提交（`docs:` 前缀）。

### 5.4 标准提交流程

```bash
cd /home/ubuntu/program/house_price

git status                  # 先看改了什么
git add -A                  # 或 git add <具体文件>
git diff --cached           # 提交前复核暂存内容
git commit -m "feat: 说明改了什么"
git push origin main        # SSH 认证，无需输入任何凭据
```

推送后验证：

```bash
git status -sb               # 应显示 ## main...origin/main（无 ahead/behind）
git ls-remote origin         # 核对远端 SHA 与本地一致
```

### 5.5 什么进 Git，什么不进

`.gitignore` 的取舍逻辑：

| 排除项 | 原因 |
|---|---|
| `.venv/` | 本地虚拟环境，平台相关，应由容器重建 |
| `db.sqlite3` | 运行时数据，属于卷的职责 |
| `staticfiles/` | `collectstatic` 产物，构建时生成 |
| `.env` | 含密钥，绝不能进仓库 |
| `__pycache__/` | 字节码缓存 |

`.env.example` 是**例外**（在 `.gitignore` 里显式放行 `!.env.example`）：只放占位值，提供配置模板。

`.dockerignore` 单独一份，比 `.gitignore` 更激进 —— 把 `.git`、`README.md`、`docs` 也排除了。原因：这些文件对构建镜像无用，但会拖慢构建上下文传输。

### 5.6 备份与恢复

| 对象 | 备份方式 | 恢复 |
|---|---|---|
| 代码 | 天然多重（本地 + GitHub） | `git clone` |
| 数据库 | 手工导出卷 | 见下 |

数据库备份：

```bash
# 备份
docker run --rm -v house_price_houseprice-data:/data -v $PWD:/backup \
  alpine tar czf /backup/db-backup.tar.gz -C /data .

# 恢复
docker run --rm -v house_price_houseprice-data:/data -v $PWD:/backup \
  alpine sh -c "rm -rf /data/* && tar xzf /backup/db-backup.tar.gz -C /data"
```

当前数据是演示性质（无业务表），备份优先级低。**接入真实数据后必须配定期备份**，这是当前清单里最需要补的一项。

### 5.7 部署机拉取更新

**当前这台服务器既是开发机也是部署机**，仓库就在 `/home/ubuntu/program/house_price`。所以日常更新流程是同机两步：

```bash
cd /home/ubuntu/program/house_price
git pull origin main              # 拉取远端改动（同机时通常已是最新）
docker compose up -d --build      # 重建镜像并热替换容器
```

若将来引入独立的部署机（开发机与服务器分离），在部署机上：

```bash
git clone git@github.com:YongOnTheRoad/housePrice.git
cd housePrice
cp .env.example .env              # 填好 SECRET_KEY / ALLOWED_HOSTS
docker compose up -d --build
sudo sh deploy/setup-nginx-proxy.sh
```

更新时同样 `git pull` + `docker compose up -d --build`。

⚠️ 注意：`docker compose up -d --build` 会重建镜像并替换容器，但**数据卷不受影响**，SQLite 数据保留。

---

## 六、已知问题与待办

| 项 | 状态 | 说明 |
|---|---|---|
| 云防火墙未放行 80 | ⚠️ 待处理 | 外网无法访问的唯一阻塞项，需控制台操作 |
| 尚未接入 HTTPS | 待办 | 有域名后走 certbot，README 有完整步骤 |
| 无数据库备份策略 | 待办 | 接入真实数据前必须补 |
| 无 CI/CD | 待办 | 目前靠手工 push + 服务器 pull |
| `DJANGO_SECRET_KEY` 用占位值 | ⚠️ 待改 | 正式部署前必须换成 `openssl rand -base64 48` |
| DNS 曾返回黑洞 IP | 观察中 | 本机 stub resolver 间歇性解析到 `57.155.223.240`（能握手但不回数据），导致 git 卡死。可 `resolvectl flush-caches` 或改用公共 DNS |
| 数据是模拟值 | 已知 | `web/data.py` 全为演示数据，不构成购房参考 |

---

## 七、快速排障

按层定位，不要跳步：

```bash
# 1. 容器活着吗
docker compose ps                    # 看 STATUS 是否 healthy
docker compose logs -f web           # 看应用日志

# 2. 容器内应用正常吗
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8000/healthz

# 3. 宿主机 nginx 正常吗
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1/
sudo nginx -t && tail -20 /var/log/nginx/houseprice.error.log

# 4. 外网通不通（用手机流量测，本机测走 NAT 回环不可靠）
```

判定表：

| 现象 | 定位 |
|---|---|
| 容器非 healthy | 应用层：看 `docker compose logs` |
| 容器 OK 但 127.0.0.1 不通 | nginx 层：`nginx -t`、error.log |
| 127.0.0.1 通但外网超时 | **云防火墙**：控制台放行端口 |
| 页面 400 `Invalid HTTP_HOST` | nginx `proxy_set_header` 被 location 覆盖，漏了 `Host` |

最后一条是本项目实际踩过的坑，`deploy/nginx-houseprice.conf` 里有注释警告，每个 `location` 都重复声明了完整 header 组。

---

## 相关文档

- [README.md](README.md) —— 快速开始、Docker 用法、SSH 推送原理、nginx 反代与 HTTPS
- [deploy/nginx-houseprice.conf](deploy/nginx-houseprice.conf) —— nginx 配置模板
- [deploy/setup-nginx-proxy.sh](deploy/setup-nginx-proxy.sh) —— 一键安装反代
- [.env.example](.env.example) —— 环境变量模板
