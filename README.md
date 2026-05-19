# Quote/0 天气

这是个给 Quote/0 提供天气信息的小脚本。它会从 Open-Meteo 获取当前天气和未来 6 天天气预报，渲染成 296x152 的黑白图片，然后定时推送到 Quote/0。

效果示例：

![Quote/0 天气屏幕示例](sample.jpg)

## 功能

- 显示城市、当前温度、体感温度、湿度和风速
- 显示右上角未来 6 天天气预报
- 使用 Meteocons 天气图标，并缓存到本地
- 每次更新会生成 `preview.png` 方便本地查看
- 支持通过 `.env` 配置城市、坐标、时区和更新间隔
- 可用 `systemd --user` 在用户会话中常驻运行

## 环境要求

- Python 3.9 或更新版本
- 可访问互联网，用于请求 Open-Meteo、Meteocons CDN 和 Quote/0 API
- Quote/0 设备中需要先添加 Image API 内容

安装依赖：

```bash
python3 -m venv venv
source venv/bin/activate
pip install requests schedule cairosvg pillow python-dotenv
```

## `.env` 配置

在项目根目录创建 `.env`：

```dotenv
DOT_API_KEY=你的 Quote/0 API Token
DOT_DEVICE_ID=你的 Quote/0 设备 ID

# 改成需要显示的地区设置
CITY=Shanghai
LATITUDE=31.2304
LONGITUDE=121.4737
TIMEZONE=Asia/Shanghai
UPDATE_EVERY_MINUTES=30
```

必填项：

- `DOT_API_KEY`：Quote/0 API Token，用于鉴权
- `DOT_DEVICE_ID`：要推送图片的 Quote/0 设备 ID

可选项：

- `CITY`：显示在屏幕左上角的城市名，默认 `Shanghai`
- `LATITUDE`：天气查询纬度，默认 `31.2304`
- `LONGITUDE`：天气查询经度，默认 `121.4737`
- `TIMEZONE`：Open-Meteo 使用的时区，默认 `Asia/Shanghai`
- `UPDATE_EVERY_MINUTES`：更新间隔分钟数，默认 `30`

注意：`.env` 里包含密钥和设备信息，不要提交到代码仓库。

## 运行

手动运行：

```bash
source venv/bin/activate
python quote0_weather.py
```

脚本启动后会立刻更新一次，然后按照 `UPDATE_EVERY_MINUTES` 设置持续定时更新。

如果看到下面的错误：

```text
设备中还没有添加 Image API 内容
```

请先在 Dot. App 的 Content Studio / 内容工坊里给对应设备添加 Image API 内容。

## 配置 `systemd --user`

适合 Linux 服务器、树莓派或带 systemd 的设备。下面示例假设项目目录是：

```text
/home/你的用户名/quote0_weather
```

请按实际路径替换。

创建用户级 systemd 服务目录：

```bash
mkdir -p ~/.config/systemd/user
```

创建服务文件：

```bash
vim ~/.config/systemd/user/quote0-weather.service
```

写入下面内容，并把 `WorkingDirectory` 和 `ExecStart` 改成你的真实路径：

```ini
[Unit]
Description=Quote/0 weather image updater
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=/home/你的用户名/quote0_weather
ExecStart=/home/你的用户名/quote0_weather/venv/bin/python /home/你的用户名/quote0_weather/quote0_weather.py
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
```

启用并启动：

```bash
systemctl --user daemon-reload
systemctl --user enable --now quote0-weather.service
```

查看运行状态：

```bash
systemctl --user status quote0-weather.service
```

查看日志：

```bash
journalctl --user -u quote0-weather.service -f
```

如果希望用户退出登录后服务仍然继续运行，需要启用 linger：

```bash
sudo loginctl enable-linger $USER
```

停止服务：

```bash
systemctl --user stop quote0-weather.service
```

重启服务：

```bash
systemctl --user restart quote0-weather.service
```

## 项目文件说明

- `quote0_weather.py`：主脚本，负责获取天气、生成图片和上传到 Quote/0
- `.env`：本地配置文件，不应提交
- `sample.jpg`：README 中使用的效果示例图
- `dejavu-sans-bold.ttf`：本地字体文件，用于稳定渲染文字
- `meteocons_cache/`：天气图标缓存目录，可删除，脚本会自动重新生成
- `preview.png`：运行时生成的本地预览图

## 常见问题

### 修改城市后天气没有变化

请同时修改 `CITY`、`LATITUDE` 和 `LONGITUDE`。`CITY` 只负责显示名称，真正查询天气的是经纬度。

### 图标下载失败

脚本会尝试从 Meteocons CDN 下载 SVG 并转换为 PNG。如果网络不可用，会使用简单的本地图标兜底。

### `cairosvg` 安装或运行失败

`cairosvg` 依赖系统图形库。部分 Linux 发行版可能需要额外安装 Cairo 相关包，例如：

```bash
sudo apt install libcairo2
```

