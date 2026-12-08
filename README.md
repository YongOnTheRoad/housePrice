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
├── Dockerfile           # 多阶段构建，运行 gunicorn
├── docker-compose.yml   # 一条命令拉起服务
├── .dockerignore
├── .env.example         # Docker 部署环境变量样例
├── docker/
│   └── entrypoint.sh    # 迁移 + collectstatic + 启动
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
| `GUNICORN_WORKERS` | `2` | 进程数，经验值 `2 × CPU 核数 + 1` |
| `GUNICORN_TIMEOUT` | `60` | 单请求超时秒数 |

### 数据持久化

SQLite 数据库落在 Docker 命名卷 `houseprice-data` 上，挂载到容器 `/data/db.sqlite3`。所以：

- `docker compose down` 后重新 `up`，数据还在
- 重建镜像也不会覆盖数据
- 想备份：`docker run --rm -v houseprice-data:/data -v $PWD:/backup alpine tar czf /backup/db-backup.tar.gz -C /data .`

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

## 技术栈

- Python 3.12
- Django 6.x
- gunicorn（WSGI 服务器）+ WhiteNoise（静态文件）
- 纯原生 HTML/CSS（无前端框架、无 CDN 依赖）
- Docker 多阶段构建，`python:3.12-slim` 基础镜像
