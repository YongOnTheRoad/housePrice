# windows 本地 git 准备与代码提交

## 一、本地 git 准备
打开 cmd 或 Windows PowerShell(建议使用PowerShell，与linux系统命令行类似)
检查是否具备 git、ssh 命令，依次执行 git --version、ssh -V
```
例如：
PS C:\work\house_price\housePrice> git --version
git version 2.46.0.windows.1
PS C:\work\house_price\housePrice> ssh -V
OpenSSH_for_Windows_9.5p2, LibreSSL 3.8.2
```
如果不具备，搜索 Windows 命令下载方法

## 二、git 全局配置
先检查本地配置
git config --global --list

添加其他配置，下面配置项的功能说明自行搜索，可配置所需要即可
git config --global user.name "" 
git config --global user.email ""
git config --global core.quotepath false
git config --global core.longpaths true
git config --global init.defaultBranch main

## 三、ssh 配置（仓库目前只认 ssh）
先检查本地是否已有 id_****.pub 文件
ls -al ~/.ssh

若没有，生成文件，生成命令如下（具体含义可自行搜索）
ssh-keygen -t ed25519 -C "houseprice@windows" -f ~/.ssh/id_ed25519
提示口令时可直接回车

加公钥到 GitHub
cat ~/.ssh/id_ed25519.pub        # 输出内容发给管理员（me）进行添加
```
PS C:\work\house_price\housePrice> ls ~/.ssh


    目录: C:\Users\93295\.ssh


Mode                 LastWriteTime         Length Name
----                 -------------         ------ ----
-a----          2025/9/9     22:58             66 config
-a----          2025/9/9     22:53            411 id_ed25519
-a----          2025/9/9     22:53            100 id_ed25519.pub
-a----          2025/9/9     22:59            861 known_hosts
-a----          2025/9/9     22:59            103 known_hosts.old


PS C:\work\house_price\housePrice>
PS C:\work\house_price\housePrice> cat ~/.ssh/id_ed25519.pub
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBOLJH2PgeBzLh37X05Bgnk*****SBtFusgrYk+y3TJ ******@qq.com
```

管理员添加后，本地验证 github 仓库连接
ssh -T git@github.com
```
PS C:\work\house_price\housePrice> ssh -T git@github.com
Hi YongOnTheRoad! You've successfully authenticated, but GitHub does not provide shell access.
```
若是连 22 端口超时，可能是校园网封 22，可走 443 端口，具体情况遇到的时候再分析

## 四、克隆代码到本地
创建本地目录，执行 git clone git@github.com:YongOnTheRoad/housePrice.git
```
PS C:\work\house_price> git clone git@github.com:YongOnTheRoad/housePrice.git
Cloning into 'housePrice'...
remote: Enumerating objects: 65, done.
remote: Counting objects: 100% (65/65), done.
remote: Compressing objects: 100% (41/41), done.
remote: Total 65 (delta 21), reused 59 (delta 15), pack-reused 0 (from 0)
Receiving objects: 100% (65/65), 46.49 KiB | 39.00 KiB/s, done.
Resolving deltas: 100% (21/21), done.
PS C:\work\house_price>
PS C:\work\house_price> ls


    目录: C:\work\house_price


Mode                 LastWriteTime         Length Name
----                 -------------         ------ ----
d-----        2026/12/13     12:54                housePrice


PS C:\work\house_price> cd .\housePrice\
PS C:\work\house_price\housePrice> ls


    目录: C:\work\house_price\housePrice


Mode                 LastWriteTime         Length Name
----                 -------------         ------ ----
d-----        2026/12/13     12:54                deploy
d-----        2026/12/13     12:54                docker
d-----        2026/12/13     12:54                houseprice
d-----        2026/12/13     12:54                static
d-----        2026/12/13     12:54                templates
d-----        2026/12/13     12:54                web
-a----        2026/12/13     12:54            520 .dockerignore
-a----        2026/12/13     12:54           1212 .env.example
-a----        2026/12/13     12:54            324 .gitignore
-a----        2026/12/13     12:54          21976 ARCHITECTURE.md
-a----        2026/12/13     12:54           1867 docker-compose.yml
-a----        2026/12/13     12:54           2264 Dockerfile
-a----        2026/12/13     12:54            688 manage.py
-a----        2026/12/13     12:54          21904 README.md
-a----        2026/12/13     12:54             51 requirements.txt


PS C:\work\house_price\housePrice>
```

git log 可查看当前的提交
```
PS C:\work\house_price\housePrice> git log --oneline
9a3ff59 (HEAD -> main, origin/main, origin/HEAD) docs: 新增 ARCHITECTURE.md，记录部署模式/云服务器关系/Django 用法/代码
提交方式
5112954 feat: 支持与服务器共用公网 IP 对外访问（nginx 反代）
b233b79 fix: 移除写死的 container_name，避免多实例/多端口部署冲突
45493b4 feat: 容器化部署，clone 后一条 docker 命令即可运行
c31b45e docs: 重写推送章节，只保留 SSH 方式并说明原理
909fcd4 docs: README 增加手工推送 GitHub 的完整命令与认证说明
f4bc4f0 feat: 初始化 Django 房价展示项目
PS C:\work\house_price\housePrice>
```

## 五、本地修改提交
提交示例
```bash
cd /home/ubuntu/program/house_price

git status                  # 先看改了什么
git add -A                  # 或 git add <具体文件>
git diff --cached           # 提交前复核暂存内容
git commit -m "feat: 说明改了什么"
git push origin main        # SSH 认证，无需输入任何凭据
```

```
PS C:\work\house_price\housePrice> git status
On branch main
Your branch is up to date with 'origin/main'.

Untracked files:
  (use "git add <file>..." to include in what will be committed)
        gitPrepareAndSubmit.md

nothing added to commit but untracked files present (use "git add" to track)
PS C:\work\house_price\housePrice>
PS C:\work\house_price\housePrice> git add -A
PS C:\work\house_price\housePrice>
PS C:\work\house_price\housePrice> git diff --cached
diff --git a/gitPrepareAndSubmit.md b/gitPrepareAndSubmit.md
new file mode 100644
index 0000000..5bf443f
--- /dev/null
+++ b/gitPrepareAndSubmit.md
@@ -0,0 +1,132 @@
+# windows 本地 git 准备与代码提交
+
+## 一、本地 git 准备
+打开 cmd 或 Windows PowerShell(建议使用PowerShell，与linux系统命令行类似)
+检查是否具备 git、ssh 命令，依次执行 git --version、ssh -V
+```
+例如：
+PS C:\work\house_price\housePrice> git --version
+git version 2.46.0.windows.1
+PS C:\work\house_price\housePrice> ssh -V
+OpenSSH_for_Windows_9.5p2, LibreSSL 3.8.2
+```
+如果不具备，搜索 Windows 命令下载方法
+
+## 二、git 全局配置
+先检查本地配置
+git config --global --list
+
+添加其他配置，下面配置项的功能说明自行搜索，可配置所需要即可
+git config --global user.name ""
+git config --global user.email ""
+git config --global core.quotepath false
+git config --global core.longpaths true
+git config --global init.defaultBranch main
+
+## 三、ssh 配置（仓库目前只认 ssh）
+先检查本地是否已有 id_****.pub 文件
+ls -al ~/.ssh
+
+若没有，生成文件，生成命令如下（具体含义可自行搜索）
+ssh-keygen -t ed25519 -C "houseprice@windows" -f ~/.ssh/id_ed25519
+提示口令时可直接回车
+
+加公钥到 GitHub
+cat ~/.ssh/id_ed25519.pub        # 输出内容发给管理员（me）进行添加
+```
+PS C:\work\house_price\housePrice> ls ~/.ssh
+
+
+    目录: C:\Users\93295\.ssh
+
+
+Mode                 LastWriteTime         Length Name
+----                 -------------         ------ ----
+-a----          2025/9/9     22:58             66 config
+-a----          2025/9/9     22:53            411 id_ed25519
+-a----          2025/9/9     22:53            100 id_ed25519.pub
+-a----          2025/9/9     22:59            861 known_hosts
+-a----          2025/9/9     22:59            103 known_hosts.old
+
+
+PS C:\work\house_price\housePrice>
+PS C:\work\house_price\housePrice> cat ~/.ssh/id_ed25519.pub
+ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIBOLJH2PgeBzLh37X05Bgnk*****SBtFusgrYk+y3TJ ******@qq.com
+```
+
+管理员添加后，本地验证 github 仓库连接
+ssh -T git@github.com
+```
+PS C:\work\house_price\housePrice> ssh -T git@github.com
+Hi YongOnTheRoad! You've successfully authenticated, but GitHub does not provide shell access.
+```
+若是连 22 端口超时，可能是校园网封 22，可走 443 端口，具体情况遇到的时候再分析
+
+## 四、克隆代码到本地
+创建本地目录，执行 git clone git@github.com:YongOnTheRoad/housePrice.git
+```
+PS C:\work\house_price> git clone git@github.com:YongOnTheRoad/housePrice.git
+Cloning into 'housePrice'...
+remote: Enumerating objects: 65, done.
+remote: Counting objects: 100% (65/65), done.
+remote: Compressing objects: 100% (41/41), done.
+remote: Total 65 (delta 21), reused 59 (delta 15), pack-reused 0 (from 0)
+Receiving objects: 100% (65/65), 46.49 KiB | 39.00 KiB/s, done.
+Resolving deltas: 100% (21/21), done.
+PS C:\work\house_price>
+PS C:\work\house_price> ls
+
+
+    目录: C:\work\house_price
+
+
+Mode                 LastWriteTime         Length Name
+----                 -------------         ------ ----
+d-----        2026/12/13     12:54                housePrice
+
+
+PS C:\work\house_price> cd .\housePrice\
+PS C:\work\house_price\housePrice> ls
+
+
+    目录: C:\work\house_price\housePrice
+
+
+Mode                 LastWriteTime         Length Name
+----                 -------------         ------ ----
+d-----        2026/12/13     12:54                deploy
+d-----        2026/12/13     12:54                docker
+d-----        2026/12/13     12:54                houseprice
+d-----        2026/12/13     12:54                static
+d-----        2026/12/13     12:54                templates
+d-----        2026/12/13     12:54                web
+-a----        2026/12/13     12:54            520 .dockerignore
+-a----        2026/12/13     12:54           1212 .env.example
+-a----        2026/12/13     12:54            324 .gitignore
+-a----        2026/12/13     12:54          21976 ARCHITECTURE.md
+-a----        2026/12/13     12:54           1867 docker-compose.yml
+-a----        2026/12/13     12:54           2264 Dockerfile
+-a----        2026/12/13     12:54            688 manage.py
+-a----        2026/12/13     12:54          21904 README.md
+-a----        2026/12/13     12:54             51 requirements.txt
+
+
+PS C:\work\house_price\housePrice>
+```
+
+git log 可查看当前的提交
+```
+PS C:\work\house_price\housePrice> git log --oneline
+9a3ff59 (HEAD -> main, origin/main, origin/HEAD) docs: 新增 ARCHITECTURE.md，记录部署模式/云服务器关系/Django 用法/代码
+提交方式
+5112954 feat: 支持与服务器共用公网 IP 对外访问（nginx 反代）
+b233b79 fix: 移除写死的 container_name，避免多实例/多端口部署冲突
+45493b4 feat: 容器化部署，clone 后一条 docker 命令即可运行
+c31b45e docs: 重写推送章节，只保留 SSH 方式并说明原理
+909fcd4 docs: README 增加手工推送 GitHub 的完整命令与认证说明
+f4bc4f0 feat: 初始化 Django 房价展示项目
+PS C:\work\house_price\housePrice>
+```
+
+## 五、本地修改提交
+
PS C:\work\house_price\housePrice> git commit -m "feat: 添加windows本地git准备与提交流程"
[main bafd0b3] feat: 添加windows本地git准备与提交流程
 1 file changed, 132 insertions(+)
 create mode 100644 gitPrepareAndSubmit.md
PS C:\work\house_price\housePrice>
PS C:\work\house_price\housePrice> git push origin main
Enumerating objects: 4, done.
Counting objects: 100% (4/4), done.
Delta compression using up to 16 threads
Compressing objects: 100% (3/3), done.
Writing objects: 100% (3/3), 2.39 KiB | 2.39 MiB/s, done.
Total 3 (delta 1), reused 0 (delta 0), pack-reused 0 (from 0)
remote: Resolving deltas: 100% (1/1), completed with 1 local object.
To github.com:YongOnTheRoad/housePrice.git
   9a3ff59..bafd0b3  main -> main
PS C:\work\house_price\housePrice>
```

## 六、写在最后
代码保存在 github 仓库，运行在 124.220.209.94（腾讯云服务器上 ubuntu/UbuntU1!2@3#4$ 用户名密码应该是这个），服务器上有一个 openclaw（接的 deepseek 大模型）
服务器上已完成 ssh 配置，可直接拉取 https://github.com/YongOnTheRoad/housePrice 仓库代码并完成服务器本地部署
遇到代码的疑难问题可用 openclaw 将代码拉取到服务器本地进行分析、修改、提交、验证，平时的小功能建议在windows本地开发提交（主要是省点 token）
现在可以访问网站了，http://124.220.209.94/
