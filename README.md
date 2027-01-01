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

## 文档索引

| 文档 | 内容 |
|---|---|
| **README.md**（本文） | 快速开始、Docker 用法、SSH 推送、nginx 反代与 HTTPS |
| **[ARCHITECTURE.md](ARCHITECTURE.md)** | 部署模式、与云服务器的关系、Django 使用细节、代码提交与保存方式、已知问题与排障 |

想了解「这套系统为什么这样部署」看 ARCHITECTURE.md；想了解「怎么跑起来」看本文。

## 目录结构

```
house_price/
├── manage.py
├── requirements.txt
├── Dockerfile           # 多阶段构建，运行 gunicorn
├── docker-compose.yml   # 一条命令拉起服务
├── .dockerignore
├── .env.example         # Docker 部署环境变量样例
├── ARCHITECTURE.md      # 架构与部署说明（服务器/Django/提交方式）
├── docker/
│   └── entrypoint.sh    # 迁移 + collectstatic + 启动
├── deploy/
│   ├── nginx-houseprice.conf   # nginx 反代模板
│   └── setup-nginx-proxy.sh    # 一键安装反代配置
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

## 快速开始（Docker，推荐）

只需 Docker，**不需要装 Python、不需要建虚拟环境**。克隆后执行一条命令即可：

```bash
git clone git@github.com:YongOnTheRoad/housePrice.git
cd housePrice

docker compose up -d --build
```

打开 http://127.0.0.1:8000 即可看到页面。

首次启动约 1~2 分钟（拉取 `python:3.12-slim` + 装依赖），之后 `docker compose up -d` 是秒级。

常用操作：

```bash
docker compose ps                 # 查看状态（healthy 表示健康检查通过）
docker compose logs -f web        # 跟踪日志
docker compose restart web        # 重启
docker compose down               # 停止并删除容器（数据卷保留）
docker compose down -v            # 连数据卷一起删（数据会清空）
```

不想用 compose，也可以用纯 `docker` 命令：

```bash
docker build -t houseprice:latest .

docker run -d \
  --name houseprice-web \
  -p 8000:8000 \
  -v houseprice-data:/data \
  --restart unless-stopped \
  houseprice:latest
```

### 端口与配置

默认映射 `8000:8000`。改端口直接给环境变量：

```bash
HOST_PORT=9000 docker compose up -d
```

要长期部署，先复制一份环境变量文件再改：

```bash
cp .env.example .env
# 编辑 .env，至少把 DJANGO_SECRET_KEY 换成随机值
openssl rand -base64 48
docker compose up -d
```

`.env` 里可配置的项：

| 变量 | 默认 | 说明 |
|---|---|---|
| `HOST_PORT` | `8000` | 宿主机映射端口 |
| `DJANGO_SECRET_KEY` | 占位值 | **生产必须替换**，否则会话/CSRF 不安全 |
| `DJANGO_DEBUG` | `0` | 生产保持 0；设 1 会显示报错详情 |
| `DJANGO_ALLOWED_HOSTS` | `*` | 逗号分隔，正式环境建议写具体域名 |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | 空 | HTTPS 反代时填 `https://your-domain.com` |
| `GUNICORN_WORKERS` | `1` | **必须为 1**：REQ-001 页面自动更新的 SSE 事件中心在进程内，多 worker 会导致通知随机落空 |
| `GUNICORN_THREADS` | `8` | gthread 线程数：保证 SSE 长连接不阻塞其他页面请求 |
| `GUNICORN_TIMEOUT` | `60` | 单请求超时秒数 |

### 数据持久化

SQLite 数据库落在 Docker 命名卷 `houseprice-data` 上，挂载到容器 `/data/db.sqlite3`。所以：

- `docker compose down` 后重新 `up`，数据还在
- 重建镜像也不会覆盖数据
- **首次启动自动初始化**：命名卷为空时，容器会把镜像内 `data/njhouse/seed_db.sqlite3`（当前 30 个统计期、542 条记录）复制为 `/data/db.sqlite3`，然后执行迁移；已有数据的卷不会被覆盖
- 想备份：`docker run --rm -v houseprice-data:/data -v $PWD:/backup alpine tar czf /backup/db-backup.tar.gz -C /data .`
- 想全新重置：`docker compose down -v` 后再 `docker compose up -d --build`（会清空线上采集历史，谨慎）

### 容器内执行管理命令

镜像的 entrypoint 支持参数透传，可以直接跑 Django 管理命令：

```bash
# 创建超级用户（交互式）
docker compose exec web python manage.py createsuperuser

# 或一次性容器
docker run --rm -it -v houseprice-data:/data houseprice:latest manage.py createsuperuser

# 其他命令同样适用
docker run --rm houseprice:latest manage.py check
docker run --rm houseprice:latest manage.py shell -c "print('ok')"
```

### 镜像设计说明

- **多阶段构建**：依赖在 `builder` 阶段装好，再 COPY 到 `runtime`，运行镜像不含编译工具链
- **非 root 运行**：容器内用户 `appuser`（uid 1000），降低逃逸风险
- **启动自动化**：`entrypoint.sh` 依次执行 `migrate` → `collectstatic` → `gunicorn`，无需手工初始化
- **静态文件**：由 WhiteNoise 中间件直接分发，`DEBUG=0` 也能正常加载 CSS，不必额外部署 nginx
- **健康检查**：容器内置 `HEALTHCHECK`，`docker compose ps` 会显示 `healthy`
- **依赖源**：构建时默认走腾讯云 PyPI 镜像（`PIP_INDEX_URL` build-arg），海外机器可覆盖：

```bash
docker build \
  --build-arg PIP_INDEX_URL=https://pypi.org/simple \
  --build-arg PIP_TRUSTED_HOST=pypi.org \
  -t houseprice:latest .
```

## 与服务器共用公网 IP（外部访问）

服务器本身有一个公网 IP，容器不需要单独的 IP。标准做法是 **nginx 反代**：

```
公网 :80  ──>  nginx (宿主机)  ──>  127.0.0.1:8000  ──>  Docker 容器
```

这样做的原因：

- **共用同一个 IP**：不需要额外购买弹性 IP，nginx 直接监听宿主机的 80
- **容器不暴露公网**：`ports` 默认绑 `127.0.0.1`，容器端口只对本机可见，减少攻击面
- **以后加 HTTPS 方便**：证书装在 nginx 上即可，容器无感
- **能跑多个站点**：nginx 按 `server_name` 把不同域名分发到不同容器

### 一分钟部署

```bash
# 1. 拉起容器（容器端口只绑回环，外部不可直连）
cd housePrice
docker compose up -d --build

# 2. 配 nginx 反代（脚本自带备份、校验、自检）
sudo sh deploy/setup-nginx-proxy.sh
```

脚本会完成：备份旧配置 → 安装 `deploy/nginx-houseprice.conf` → 停用 nginx 默认站点 → `nginx -t` 校验 → reload → 自检首页与 `/healthz`。

### 最后一步：云厂商防火墙

本机配置完成后，**还要在云控制台放行端口**，否则外部仍然访问不了。以腾讯云轻量应用服务器为例：

> 控制台 → 轻量应用服务器 → 选择实例 → **防火墙** → 添加规则
> 应用类型 `HTTP(80)`，协议 `TCP`，端口 `80`，来源 `0.0.0.0/0`

放行后访问 `http://<公网IP>/` 即可。

其他厂商路径类似：

| 厂商 | 路径 |
|---|---|
| 腾讯云轻量 | 实例详情 → 防火墙 |
| 腾讯云 CVM | 安全组 → 入站规则 |
| 阿里云 | 安全组 → 配置规则 → 入方向 |
| AWS | EC2 → Security Groups → Inbound rules |
| 华为云 | 安全组 → 入方向规则 |

> 判断问题出在哪一层：公网 `curl` 超时但本机 `curl http://127.0.0.1/` 正常 → 99% 是云防火墙没放行，不是 nginx 或 Docker 的问题。

### 想直接暴露容器端口（不用 nginx）

适合临时测试。把绑定地址改成 `0.0.0.0`，再放行对应端口：

```bash
BIND_ADDR=0.0.0.0 HOST_PORT=8000 docker compose up -d
```

然后云防火墙放行 `8000`，访问 `http://<公网IP>:8000/`。

⚠️ 不推荐长期这样跑：容器直接暴露公网、没有统一入口、以后上 HTTPS 还得改。生产建议始终走 nginx。

### 接入域名与 HTTPS

有域名后（假设 `demo.example.com` 已解析到服务器公网 IP）：

```bash
# 1. 改 nginx 的 server_name
sudo sed -i 's/server_name _;/server_name demo.example.com;/' /etc/nginx/sites-available/houseprice
sudo nginx -t && sudo systemctl reload nginx

# 2. 申请证书（certbot 会自动改写 nginx 配置并配好 443 + 跳转）
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d demo.example.com

# 3. 让 Django 知道自己在 HTTPS 后面
#    编辑 .env
DJANGO_ALLOWED_HOSTS=demo.example.com
DJANGO_CSRF_TRUSTED_ORIGINS=https://demo.example.com
DJANGO_TRUST_PROXY_SSL_HEADER=1
# 然后重启容器
docker compose up -d
```

`DJANGO_TRUST_PROXY_SSL_HEADER=1` 会让 Django 信任 nginx 传来的 `X-Forwarded-Proto`，这样 `request.is_secure()`、CSRF、cookie 的 `Secure` 标记才会正确。**漏配这个会导致后台登录 CSRF 失败。**

### 常见问题

**页面 400 Bad Request（`Invalid HTTP_HOST header`）**

nginx 的 `proxy_set_header` 有个坑：**只要某个 `location` 里出现任意一条 `proxy_set_header`，该 location 就不再继承 server 级的任何 `proxy_set_header`**。漏写 `Host` 时，Host 会变成 upstream 名字（如 `houseprice_app`），Django 校验不过就 400。

本项目的 `nginx-houseprice.conf` 已经在每个 location 里重复声明了完整的 header 组，遇到这个错时先核对这点。

**静态文件 404**

nginx 侧走的是容器内 WhiteNoise，确认容器里 `collectstatic` 已执行：

```bash
docker exec house_price-web-1 ls /app/staticfiles/css/
```

**改了 nginx 配置不生效**

```bash
sudo nginx -t            # 先校验，别跳过
sudo systemctl reload nginx
```

`reload` 是平滑重载，不断连接；`restart` 会中断现有请求。

**外部访问超时，本机正常**

按这个顺序排查：

```bash
# 1. 本机通不通
curl -sS -o /dev/null -w '%{http_code}\n' http://127.0.0.1/

# 2. 内网 IP 通不通
curl -sS -o /dev/null -w '%{http_code}\n' http://<内网IP>/

# 3. 防火墙状态
sudo ss -tlnp | grep ':80 '

# 4. 公网 IP 通不通（从服务器自己测会走 NAT 回环，结果不可靠，
#    用手机流量或其他机器测最准）
```

1、2 通而外部不通 → 云防火墙。3 没有 `:80` 监听 → nginx 没起来。

## 本地运行（不用 Docker）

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

## 手工推送到 GitHub（SSH 方式）

仓库地址：`git@github.com:YongOnTheRoad/housePrice.git`（默认分支 `main`）

本项目**只使用 SSH 密钥认证**，不使用 Personal Access Token。原因见下文「第 4 层：为什么弃用 token」。

### 一、一次性配置：生成密钥对并绑定 GitHub

```bash
# 1. 生成 ed25519 密钥对（-N "" 表示不设口令；如设了口令，后续可用 ssh-agent 缓存）
ssh-keygen -t ed25519 -C "houseprice@your-host" -f ~/.ssh/id_ed25519 -N ""

# 2. 查看公钥（整行复制，包括 ssh-ed25519 开头和结尾的注释）
cat ~/.ssh/id_ed25519.pub

# 3. 可选：记录指纹，方便日后核对
ssh-keygen -lf ~/.ssh/id_ed25519.pub
```

然后把公钥贴到 GitHub：

1. 打开 https://github.com/settings/ssh/new
2. Title 填机器名（如 `VM-0-13-ubuntu`）
3. Key type 保持 `Authentication Key`
4. Key 粘贴上一步 `cat` 出来的**完整一行**
5. 点 **Add SSH key**

验证是否打通：

```bash
ssh -T git@github.com
# 成功输出：Hi <username>! You've successfully authenticated,
#           but GitHub does not provide shell access.
```

> 出现 `does not provide shell access` 是**成功**标志，不是错误。GitHub 的 SSH 端点只允许执行 `git-upload-pack` / `git-receive-pack` 这类子命令，不提供交互式 shell。

### 二、原理：SSH 推送到底发生了什么

理解这几层，遇到问题就不用猜。

**第 1 层：非对称加密，私钥永不出本机**

`ssh-keygen` 生成一对数学上配对的密钥：

| 文件 | 位置 | 作用 | 能否外传 |
|---|---|---|---|
| `id_ed25519` | 本机 `~/.ssh/`，权限必须 600 | **私钥**，用于签名 | 绝对不行 |
| `id_ed25519.pub` | 上传到 GitHub | **公钥**，用于验签 | 可以公开 |

公钥推不出私钥（ed25519 基于 Ed25519 椭圆曲线离散对数，目前无可行攻击）。所以公钥挂在 GitHub 上是安全的，私钥泄露才是灾难。

⚠️ 注意方向别搞反：`~/.ssh/authorized_keys` 是**别人登录本机**用的；`~/.ssh/id_ed25519.pub` 是**本机登录 GitHub**用的。两者方向完全相反。

**第 2 层：握手过程（challenge-response）**

`git push` 时 git 并不自己实现加密，它只是调用系统 `ssh` 命令建立一条隧道。握手大致是：

1. **服务端身份验证**：客户端拿到 github.com 的主机公钥，与 `~/.ssh/known_hosts` 里存的指纹比对。首次连接会问 `Are you sure you want to continue connecting?`，这就是 TOFU（Trust On First Use）——防中间人。指纹对不上会直接 `Host key verification failed`。
2. **客户端身份验证**：服务端从你账号下的公钥列表里挑一个，发一段随机挑战（challenge）。只有持有对应私钥的一方能正确响应。
3. **验证通过后**，服务端确认"这个连接属于 YongOnTheRoad"，随后执行 git 子命令。

全程**私钥不经过网络**，网络上流动的只有签名和随机数。所以即使链路被完整监听，也拿不到能复用的凭据——这是 SSH 比 token 更抗泄露的根本原因。

**第 3 层：git 协议跑在 SSH 通道里**

认证完成后，两边通过 SSH 通道交换 git 数据：

- 推送 → 服务端执行 `git-receive-pack 'YongOnTheRoad/housePrice.git'`
- 拉取 → 服务端执行 `git-upload-pack 'YongOnTheRoad/housePrice.git'`

推送内容被打包成一个 **packfile**（压缩的对象集合 + 提交/树/标签引用），经通道传过去，服务端解包、校验、更新 `refs/heads/main`。

远端格式 `git@github.com:YongOnTheRoad/housePrice.git` 里：`git` 是**用户名**（所有 GitHub 用户都叫 git），真正的账号身份由密钥决定；冒号后是路径，等价于 `ssh://git@github.com/YongOnTheRoad/housePrice.git`。

**第 4 层：为什么弃用 token**

| 对比项 | HTTPS + PAT | SSH 密钥 |
|---|---|---|
| 凭据形态 | 一个可复制的长字符串 | 私钥文件 + 签名 |
| 泄露后果 | 谁拿到谁就能操作仓库，直到被撤销 | 私钥不外传，链路上无可用凭据 |
| 落盘风险 | 易被写进 `.git/config`、`~/.git-credentials`、shell history、CI 日志 | 私钥单文件，权限 600，位置固定 |
| 被扫描吊销 | GitHub secret scanning 一旦发现公开泄露会**自动吊销**，正在跑的任务会突然 401 | 不涉及 |
| 长期维护 | 需记过期时间、按仓库配权限、定期轮换 | 配一次长期有效 |
| 免密体验 | 需 `credential.helper` 才能免重复输入 | `ssh-agent` 原生支持 |

之前就是栽在这上面：token 明文出现在对话/日志里，几分钟后同一把 token 从 HTTP 200 变成 401 `Bad Credentials`，任务中断且难以自证原因。SSH 没有这个攻击面。

### 三、场景 A：本地已有代码，远端是空仓库

```bash
cd /home/ubuntu/program/house_price

# 1. 初始化本地仓库，分支命名为 main
git init -b main

# 2. 设置提交身份（只需一次；建议用 GitHub 用户名 + noreply 邮箱）
git config user.name "YongOnTheRoad"
git config user.email "YongOnTheRoad@users.noreply.github.com"

# 3. 关联远端，用 SSH 地址
#    （已有 origin 时跳过 add，用 git remote -v 检查，
#     地址不对就用 git remote set-url origin git@github.com:YongOnTheRoad/housePrice.git 改）
git remote add origin git@github.com:YongOnTheRoad/housePrice.git
git remote -v

# 4. 把 .gitignore 之外的文件加入暂存区，确认将要提交的内容
git add -A
git status --short

# 5. 提交
git commit -m "feat: 初始化 Django 房价展示项目"

# 6. 推送并建立 upstream 关联
git push -u origin main
```

`-u`（等同 `--set-upstream`）的作用是记下"本地 main 跟踪 origin/main"，之后直接 `git push` / `git pull` 不用再写远端和分支名。

### 四、场景 B：先克隆仓库，再改代码（推荐）

```bash
cd /home/ubuntu/program
git clone git@github.com:YongOnTheRoad/housePrice.git
cd housePrice

# 后续每次改完代码：
git status
git add -A                     # 或 git add <具体文件>
git commit -m "fix: 修复xx问题"
git pull --rebase origin main  # 先同步远端，避免 non-fast-forward
git push origin main
```

### 五、验证与排查

```bash
ssh -T git@github.com          # 认证是否通过（成功见上文）
ssh -vT git@github.com         # 逐行看握手过程，定位卡在哪一层
git remote -v                  # 确认是 git@github.com:... 而非 https://
git branch -avv                # 本地分支有没有跟踪 origin/main
git log --oneline -5           # 提交历史
git push -u origin main -v     # 推送失败时看详细过程
```

常见问题对照：

- `Permission denied (publickey)`
 说明服务端没认到你的密钥。三种原因：公钥没加到 GitHub；`ssh-add -l` 里没有这把 key；`~/.ssh/config` 里 `IdentityFile` 指错。排查用 `ssh -vT git@github.com`，看 `Offering public key:` 那行报的是哪个指纹。
- `Host key verification failed`
 github.com 的主机指纹变了（或被中间人替换）。先 `ssh-keygen -R github.com` 清掉旧记录再连，但**一定要核对新指纹**是否与 GitHub 官方公布的一致。
- `WARNING: UNPROTECTED PRIVATE KEY FILE`
 私钥权限太宽。`chmod 600 ~/.ssh/id_ed25519` 即可。ssh 会主动拒绝使用任何组/其他用户可读的私钥。
- `Updates were rejected because the remote contains work...`
 远端有新提交，先 `git pull --rebase origin main` 再推。
- `src refspec main does not match any`
 还没提交，先 `git add -A && git commit`。
- `Connection timed out` / `Failed to connect to github.com port 443 after N ms`
 网络或 DNS 问题，见下一条。
- **连接建立后长时间无响应，最后超时**
 典型 DNS 投毒症状：解析到一个能完成 TLS 握手、但之后不再回数据的**黑洞 IP**。核对方式：
 ```bash
 getent hosts github.com            # 系统解析结果
 dig +short github.com @8.8.8.8     # 公共 DNS 结果
 ```
 两者不一致，就以公共 DNS 的 IP 为准验证：
 ```bash
 curl -sS --resolve github.com:443:<正确IP> -o /dev/null \
   -w "%{http_code}/%{time_total}s\n" \
   "https://github.com/YongOnTheRoad/housePrice.git/info/refs?service=git-upload-pack"
 ```
 修复：`sudo resolvectl flush-caches`，仍不行则 `sudo resolvectl dns <网卡名> 8.8.8.8 1.1.1.1`。

### 六、可选配置：`~/.ssh/config`

多密钥、多账号或需要保活时，写一份配置省掉所有参数：

```
Host github.com
    HostName github.com
    User git
    IdentityFile ~/.ssh/id_ed25519
    IdentitiesOnly yes        # 只提供指定密钥，避免服务端因密钥过多拒绝
    ServerAliveInterval 30    # 每 30 秒发心跳，防长连接被中间设备掐断
    ServerAliveCountMax 3
```

若 22 端口被网络封锁（企业网/校园网常见），GitHub 提供 443 端口回退，把上面 `Host` 段的前两行改成：

```
Host github.com
    HostName ssh.github.com
    Port 443
```

验证：`ssh -T git@github.com` 仍应返回 successfully authenticated。

### 七、安全清单

- 私钥 `~/.ssh/id_ed25519` 权限必须是 `600`，永不外传、不进仓库、不贴聊天窗口
- 公钥可以随便发，泄露无害
- 给密钥设口令（生成时去掉 `-N ""`），再用 `ssh-agent` 缓存，兼顾安全与免密
- 换机器/怀疑泄露：GitHub → Settings → SSH and GPG keys 删除对应公钥，重新生成即可，旧密钥立即失效
- 只授权单一用途的 deploy key（仓库 → Settings → Deploy keys，可勾选只读）给 CI，不要用个人密钥

## 数据采集（REQ-001 南京网上房地产）

`web/njhouse.py`、`web/njhouse_parse.py` 与管理命令 `scan_njhouse` / `crawl_njhouse` 组成官方数据采集管道，数据落在本地 SQLite 四张表 `raw_monthly_deal`（当前最新值）、`raw_monthly_deal_history`（历史版本，只增不删）、`crawl_log`、`dim_house_type`（模型见 `web/models.py`）。口径约定与验收文档见 `program_plans/001_*.md`。

- **数据统计页**：启动服务后访问 `http://127.0.0.1:8000/req001/`，展示统计概览、带数值标签的 4 张月度折线图、最新统计期数据、全市供应/成交月度明细表、各区二手住宅成交套数数值明细表；首页右上角也有入口。
- **旧数据保留策略**：`web/deal_store.py` 在写库前先把被替换的旧行复制到 `raw_monthly_deal_history`；新增记 `insert`，字段值变化记 `before_update`（旧值）+ `update`（新值），重复采集值未变不重复留档、不删除任何旧记录。
- **每月定时采集**：本地 Windows 为任务计划程序 `housePrice-MonthlyCrawl`（每月 15 日 09:00 执行 `scripts\monthly_crawl.cmd`）；云服务器用宿主机 cron 每月 15 日执行 `scripts/monthly_crawl_docker.sh`（在 `web` 容器内跑 `scripts/run_monthly_crawl.py`，参考模板 `deploy/houseprice.cron.example`），流程为扫描列表 → 取最新统计期 → `crawl_njhouse --period <最新期> --archive-images`，日志在 `data/njhouse/logs/` 与 `/var/log/houseprice-crawl.log`。
- **云服务器 Docker 适配（2027-01-01）**：镜像已包含 `scripts/`、`data/` 与初始数据库快照；容器内 Gunicorn 改为 `gthread` 单 worker × 8 线程，nginx 为 `/req001/events/` 增加 SSE 不缓冲/长连接配置，保证爬虫完成后页面能收到刷新事件。

```powershell
# 1) 扫描“市场行情”栏目列表 -> data/njhouse/source_index.{json,csv}（AC-2 可追溯月份清单）
.\.venv\Scripts\python.exe manage.py scan_njhouse

# 2) 采集入库：单期（按起始月 YYYY-MM）/ 全量回溯 / 同时归档图表
.\.venv\Scripts\python.exe manage.py crawl_njhouse --period 2026-04
.\.venv\Scripts\python.exe manage.py crawl_njhouse --all
.\.venv\Scripts\python.exe manage.py crawl_njhouse --period 2026-04 --archive-images

# 3) 人工录入兜底（CSV 模板：data/njhouse/manual_template.csv）
.\.venv\Scripts\python.exe manage.py crawl_njhouse --manual-csv data\njhouse\manual_template.csv

# 4) 自动化测试（解析器 / 校验点 / 失败不阻断 / 重试告警 / 人工兜底）
.\.venv\Scripts\python.exe manage.py test web
```

约束：仅采集官方公开页面；请求间隔 ≥ 3 秒，失败重试 3 次；`house_type` 保留平台原文用词；平台不公布绝对均价，`avg_price` 为空表示 not_published。

## 技术栈

- Python 3.12
- Django 6.x
- gunicorn（WSGI 服务器）+ WhiteNoise（静态文件）
- 纯原生 HTML/CSS（无前端框架、无 CDN 依赖）
- Docker 多阶段构建，`python:3.12-slim` 基础镜像
