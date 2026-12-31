# 用 Docker Compose 部署机会雷达

[English](#english) · [Windows 安装包](WINDOWS-SETUP.md) · [项目首页](../README.md)

适合已经装好 Docker Engine 和 Compose 的电脑或自管主机。第一次构建会下载镜像与依赖，日常查看通过浏览器完成。Windows 用户只需要在本机使用时，可以直接安装 Setup.exe。

## 首次启动

1. [下载 v1.9.0 源码 ZIP](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.9.0/opportunity-radar-1.9.0.zip)，解压到长期保留的可写目录。进入包含 `docker-compose.yml` 的文件夹。
2. 在这个文件夹中打开终端，运行下面的命令。

```sh
docker compose up -d --build
docker compose ps
```

等状态变为 `healthy`。打开 [http://127.0.0.1:8010/](http://127.0.0.1:8010/)，在同一终端获取一次性管理码。

```sh
docker compose exec opportunity-radar python -m opportunity_radar.docker_console
```

3. 将命令输出粘贴到「连接本机看板」，点「打开看板」。管理码 5 分钟内有效，只能使用一次。生成新码会替换上一个未使用的码。登录满 12 小时或容器重启后，刷新页面，重新取码登录。
4. 打开「来源 → 初始组合」，选择地区、领域和网站。添加并同步后回到看板。普通同步无需模型密钥。

服务只映射宿主机的回环端口。请保留 `127.0.0.1`，不要直接对公网开放。管理码不用于手机配对。如果在远端主机部署，可在自己的电脑运行 `ssh -N -L 8011:127.0.0.1:8010 user@host`，替换用户名与主机名，然后访问 [本机 8011](http://127.0.0.1:8011/)。管理码仍在运行容器的主机上获取。

## 端口、时间和权限

| 现象 | 处理 |
| --- | --- |
| 8010 已被占用 | 把 Compose 中的映射改成 `127.0.0.1:8011:8010`，重新运行 `docker compose up -d`，打开 8011 |
| 每日简报时间不对 | 默认时区为 `Asia/Shanghai`。可在项目的 `.env` 中写入 `TZ=Europe/London` 等时区，再运行 `docker compose up -d`。电脑休眠时任务无法运行 |
| 无法打开数据库或编辑信源包 | Linux 默认 UID/GID 为 1000。用 `id -u` 和 `id -g` 查看非 root 用户编号。在 `.env` 中分别设置 `RADAR_UID` 和 `RADAR_GID`，再重建容器。旧目录若归 root 所有，请先停服、备份后核对归属，确保运行账户可以读写这两个挂载目录 |
| 页面打不开 | 用 `docker compose ps` 查看健康状态，运行 `docker compose logs --tail=80 opportunity-radar` 查看日志。分享日志前隐去个人信息和密钥 |

## 日常操作与备份

- 停止或恢复服务用 `docker compose stop` 和 `docker compose start`。查看版本可打开[健康检查](http://127.0.0.1:8010/api/v1/health)。
- `data/` 保存数据库、备份等，`config/source-packs/` 保存信源包。两处都映射到宿主机。容器内保存的密钥可能以明文出现在数据库和快照中，妥善保护这些目录及 `.env`。Windows 安装版使用独立数据目录。
- 升级前先创建应用备份，停止旧服务，另存上述两个目录及本机配置。使用新版 ZIP 时将数据副本复制到新目录，按需合并自定义信源包，避免覆盖新版内置文件。旧容器名称固定，先在已备份的旧项目执行 `docker compose down`，再在新目录执行 `docker compose up -d --build`。
- 核对版本、来源和申请记录后再处理旧副本。需要回退时停止并移除新版容器，在保留的 [v1.8.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.8.0) 目录用升级前的数据副本重新构建。不要同时运行两个写入同一数据库的服务。

## English

1. Extract the [v1.9.0 archive](https://github.com/risingstarmier/opportunity-radar-oss/releases/download/v1.9.0/opportunity-radar-1.9.0.zip). From the directory containing `docker-compose.yml`, run `docker compose up -d --build`. Check `docker compose ps` until healthy.
2. Open [the local dashboard](http://127.0.0.1:8010/) and run `docker compose exec opportunity-radar python -m opportunity_radar.docker_console`. Enter the single-use code within five minutes. Log in again after 12 hours or a restart. Keep the loopback binding. Use an SSH tunnel for a remote host.
3. The default time zone is Asia/Shanghai. Configure `TZ`, `RADAR_UID` and `RADAR_GID` in `.env` as needed. Run `docker compose up -d` to apply changes. The default UID and GID are 1000. Ensure that the service can write both bind mounts.
4. Before an upgrade, stop the service and copy `data/`, `config/source-packs/` and your private configuration to a safe place. Keys may be stored in plain text. Keep the old directory. Run `docker compose down` there before starting the new project with a copy of your data. Verify your sources and applications. For rollback, stop the new stack and rebuild [v1.8.0](https://github.com/risingstarmier/opportunity-radar-oss/releases/tag/v1.8.0) with the pre-upgrade data.
