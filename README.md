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

## 手工推送到 GitHub

仓库地址：`https://github.com/YongOnTheRoad/housePrice.git`（默认分支 `main`）

### 场景 A：本地代码已存在，远端是空仓库

```bash
cd /home/ubuntu/program/house_price

# 1. 初始化本地仓库，分支命名为 main
git init -b main

# 2. 设置提交身份（只需一次；建议用 GitHub 用户名 + noreply 邮箱）
git config user.name "YongOnTheRoad"
git config user.email "YongOnTheRoad@users.noreply.github.com"

# 3. 关联远端，并确认
#    （已有 origin 时跳过 add，用 git remote -v 检查，
#     地址不对就用 git remote set-url origin <url> 改）
git remote add origin https://github.com/YongOnTheRoad/housePrice.git
git remote -v

# 4. 把 .gitignore 之外的文件加入暂存区，确认将要提交的内容
git add -A
git status --short

# 5. 提交
git commit -m "feat: 初始化 Django 房价展示项目"

# 6. 推送并建立 upstream 关联
git push -u origin main
```

### 场景 B：先克隆仓库，再改代码（推荐，团队协作/已有提交时）

```bash
cd /home/ubuntu/program
git clone https://github.com/YongOnTheRoad/housePrice.git
cd housePrice

# 后续每次改完代码：
git status
git add -A                     # 或 git add <具体文件>
git commit -m "fix: 修复xx问题"
git pull --rebase origin main  # 先同步远端，避免冲突
git push origin main
```

### 认证方式（HTTPS 推送必须带凭据）

GitHub 从 2021 年起**不再支持账号密码**推送，`Password authentication is not supported` 就是踩到这个坑。任选一种：

**方式 1：Personal Access Token（最省事）**

1. GitHub → Settings → Developer settings → Personal access tokens，新建 token（fine-grained 只勾选该仓库的 Contents: Read and write，或 classic 勾 `repo`）
2. 推送时用户名填 GitHub 用户名，密码处粘贴 token：

```bash
git push -u origin main
# Username for 'https://github.com': YongOnTheRoad
# Password for 'https://YongOnTheRoad@github.com': <粘贴 token>
```

3. 想免重复输入，用凭据缓存（token 会明文存在 `~/.git-credentials`，注意机器安全）：

```bash
git config --global credential.helper store
```

或在 URL 里直接带 token（同样会落盘到 `.git/config`，**不建议**提交到共享环境）：

```bash
git remote set-url origin https://<username>:<token>@github.com/YongOnTheRoad/housePrice.git
```

无交互环境（CI/脚本）可用一次性 askpass，避免 token 写进磁盘配置：

```bash
cat > /tmp/askpass.sh <<'EOF'
#!/bin/sh
case "$1" in
  *sername*) printf '%s\n' "YongOnTheRoad" ;;
  *) printf '%s\n' "<token>" ;;
esac
EOF
chmod 700 /tmp/askpass.sh
GIT_ASKPASS=/tmp/askpass.sh GIT_TERMINAL_PROMPT=0 git push -u origin main
rm -f /tmp/askpass.sh
```

**方式 2：SSH 密钥（长期使用推荐）**

```bash
ssh-keygen -t ed25519 -C "your@email.com"      # 一路回车，默认 ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub                      # 复制公钥内容
# 粘贴到 GitHub → Settings → SSH and GPG keys → New SSH key
git remote set-url origin git@github.com:YongOnTheRoad/housePrice.git
ssh -T git@github.com                          # 出现 successfully authenticated 即可
git push -u origin main
```

### 常用排查

```bash
git remote -v                  # 远端地址对不对
git branch -avv                # 本地分支有没有跟踪 origin/main
git log --oneline -5           # 提交历史
git push -u origin main -v     # 推送失败时看详细过程
```

- `Authentication failed` / `Invalid username or token`：token 过期或复制不全，重新生成
- `Updates were rejected because the remote contains work...`：远端已有新提交，先 `git pull --rebase origin main` 再推
- `src refspec main does not match any`：还没提交，先 `git add -A && git commit`
- `Permission denied (publickey)`：SSH 公钥没加到 GitHub，或 remote 还是 HTTPS 地址

> ⚠️ 不要把 token 硬编码进 README、代码或提交历史。若已泄露，立即到 GitHub 撤销并重新生成。

## 技术栈

- Python 3.12
- Django 6.x
- 纯原生 HTML/CSS（无前端框架、无 CDN 依赖）
