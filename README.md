# 资料簿

这是一个用 Flask、Waitress 和 SQLite 做的单页部署练习。输入标题，可附一段备注和一个不超过 5 MB 的文件。保存后，页面会显示记录，并提供附件下载。首次启动会自动创建 `data/records.sqlite3`，其中的 `records` 表同时保存文字、文件名和原始文件内容。

## 一、本地运行（Windows PowerShell）

解压后，在 `upload-demo` 文件夹中打开 PowerShell。需要 Python 3.9 或以上版本。

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

打开 [http://127.0.0.1:8000](http://127.0.0.1:8000)。填一个标题，上传一个你刚创建的测试文本文件，保存后点击「下载」。按 `Ctrl+C` 停止，再运行最后一条命令，确认记录和附件仍可读取。

## 二、部署到云服务器（Ubuntu 或 Debian）

### 1. 上传代码

在自己电脑的 PowerShell 中，进入 `upload-demo.zip` 所在目录。将下面命令里的 `your-user` 和 `your-server-ip` 替换成云平台提供的 SSH 登录用户名和公网 IP。若用私钥登录，两条命令都可加 `-i` 和私钥路径。

```powershell
scp .\upload-demo.zip your-user@your-server-ip:~/
ssh your-user@your-server-ip
```

如果 SSH 连不上，先检查账号、IP 和密钥，再检查云平台安全组是否允许你的 IP 访问 SSH 端口。SSH 默认使用 22 端口。自定义端口时，给 `scp` 加 `-P 端口号`，给 `ssh` 加 `-p 端口号`。

### 2. 安装并启动

登录服务器后，在服务器终端运行以下命令。建议使用有 `sudo` 权限的普通账号。

```bash
sudo apt update
sudo apt install -y python3 python3-venv unzip sqlite3
cd ~
unzip upload-demo.zip
cd upload-demo
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

看到程序开始监听 `127.0.0.1:8000` 后，保留这个终端。在自己电脑**另开一个 PowerShell 窗口**，运行下面的命令，并保持 SSH 隧道窗口开启。

```powershell
ssh -o ExitOnForwardFailure=yes -N -L 127.0.0.1:8080:127.0.0.1:8000 your-user@your-server-ip
```

在自己电脑的浏览器打开 [http://127.0.0.1:8080](http://127.0.0.1:8080)。浏览器访问的是本机 8080 端口，SSH 会把请求转给云服务器上的 8000 端口。这个 Demo 供个人练习，借助 SSH 登录控制访问权限，安全组只需放行 SSH。若本机 8080 被占用，将隧道命令和浏览器地址中的 8080 一起换成空闲端口。 [OpenSSH 端口转发文档](https://man.openbsd.org/ssh#L)

### 3. 让程序退出 SSH 后继续运行

先在运行 `app.py` 的服务器窗口按 `Ctrl+C`。接着在同一个服务器窗口执行整段命令，注册一个开机自启的 systemd 服务。配置中的用户名和目录会取自当前服务器账号。

```bash
sudo tee /etc/systemd/system/upload-demo.service > /dev/null <<EOF
[Unit]
Description=Upload demo
After=network.target

[Service]
User=$(id -un)
WorkingDirectory=$HOME/upload-demo
ExecStart=$HOME/upload-demo/.venv/bin/python $HOME/upload-demo/app.py
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now upload-demo
sudo systemctl status upload-demo --no-pager
```

现在可以退出部署用的 SSH 窗口。浏览器访问仍通过第二个窗口里的 SSH 隧道。应用有异常时，在服务器运行 `sudo journalctl -u upload-demo -n 30 --no-pager` 查看日志。改代码后，运行 `sudo systemctl restart upload-demo` 让新代码生效。 [Flask 的 Waitress 部署文档](https://flask.palletsprojects.com/en/stable/deploying/waitress/)

## 三、在服务器上检查数据

通过浏览器保存一条带附件的记录。登录服务器后，运行下面的查询，核对标题、文件名和文件字节数。

```bash
cd ~/upload-demo
sqlite3 -header -column data/records.sqlite3 \
  'SELECT id, title, filename, length(file_data) AS bytes FROM records ORDER BY id DESC;'
```

再运行 `sudo systemctl restart upload-demo`，刷新浏览器并重新下载附件，验证应用重启后数据仍在。要备份练习数据，可用 SQLite 的备份命令在当前目录生成副本。

```bash
sqlite3 data/records.sqlite3 '.backup records-backup.sqlite3'
```

`app.py` 负责接收表单、读写数据库和返回附件。`templates/index.html` 是页面模板，`static/style.css` 是样式。升级代码或搬家时，把数据库文件或备份一并保留。
