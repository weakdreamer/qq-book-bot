# QQ Book Bot 云端测试方案

> 版本：v0.1.0
> 日期：2026-02-15
> 目标：快速验证机器人可用性，从云端开发测试到本地生产部署

## 1. 云端开发环境选择

### 1.1 推荐方案

| 平台 | 优势 | 劣势 | 适用场景 |
|------|------|------|---------|
| **CloudStudio** | VSCode在线IDE、直连服务器、支持Docker | 需要腾讯云账号 | **推荐首选** |
| GitHub Codespaces | GitHub集成好 | 国内访问慢、费用高 | 开源项目 |
| 阿里云CloudShell | 免费、阿里云集成 | 功能有限 | 快速调试 |

### 1.2 CloudStudio 方案（推荐）

```
优势：
1. 在线VSCode，体验接近本地开发
2. 直连腾讯云服务器，无需本地环境
3. 内置Docker支持
4. 支持终端和端口转发
5. 项目数据持久化

使用流程：
1. 登录 CloudStudio
2. 创建工作空间（选择2C2G配置）
3. 克隆或上传项目代码
4. 在线开发调试
5. 验证通过后导出部署到生产服务器
```

---

## 2. 云端测试流程

### 2.1 Phase 1: 环境准备（30分钟）

```bash
# 1. 创建工作目录
mkdir -p /workspace/qq-book-bot
cd /workspace/qq-book-bot

# 2. 检查环境
docker --version
docker-compose --version
python3 --version

# 3. 克隆项目（假设已推送到Git）
# git clone https://github.com/your-repo/qq-book-bot.git .
# 或直接上传项目文件
```

### 2.2 Phase 2: Napcat部署（30分钟）

```bash
# 1. 创建数据目录
mkdir -p data/napcat data/qq config

# 2. 启动Napcat容器
docker run -d \
  --name napcat \
  --restart always \
  -p 6099:6099 \
  -p 3001:3001 \
  -v $(pwd)/data/napcat:/app/napcat/config \
  -v $(pwd)/data/qq:/app/.config/QQ \
  -e TZ=Asia/Shanghai \
  mlikiowa/napcat-docker:latest

# 3. 查看Napcat日志
docker logs -f napcat

# 4. 访问WebUI扫码登录QQ
# http://<服务器IP>:6099
```

### 2.3 Phase 3: 机器人部署（20分钟）

```bash
# 1. 复制配置文件
cp config/config.example.toml config/config.toml

# 2. 编辑配置
# 修改 napcat.host 为 "127.0.0.1" 或 "napcat"（如果在同一Docker网络）
# 修改 bot.admin_qq 和 bot.enabled_groups

# 3. 构建并启动
docker-compose up -d --build

# 4. 查看日志
docker-compose logs -f bot
```

### 2.4 Phase 4: 功能验证（30分钟）

```
测试清单：

□ Napcat连接测试
  - 查看日志确认WebSocket连接成功
  - 确认心跳正常

□ 群消息测试
  - 在测试群发送消息
  - 查看日志确认消息被记录

□ 起点更新测试
  - 添加测试书籍到数据库
  - 手动触发检测或等待定时触发
  - 验证推送消息

□ 迎新测试（可选）
  - 邀请测试账号入群
  - 验证欢迎消息

□ 长期稳定性测试
  - 运行24小时以上
  - 检查内存占用
  - 检查日志异常
```

---

## 3. 快速测试脚本

### 3.1 一键部署脚本

```bash
#!/bin/bash
# scripts/deploy.sh

set -e

echo "=== QQ Book Bot 部署脚本 ==="

# 检查依赖
echo "[1/5] 检查依赖..."
command -v docker >/dev/null 2>&1 || { echo "需要安装Docker"; exit 1; }
command -v docker-compose >/dev/null 2>&1 || { echo "需要安装Docker Compose"; exit 1; }

# 创建目录
echo "[2/5] 创建目录..."
mkdir -p data/napcat data/qq data/bot config logs

# 检查配置
echo "[3/5] 检查配置..."
if [ ! -f config/config.toml ]; then
    echo "请先创建 config/config.toml"
    exit 1
fi

# 启动Napcat
echo "[4/5] 启动Napcat..."
if ! docker ps | grep -q napcat; then
    docker run -d \
      --name napcat \
      --restart always \
      -p 6099:6099 \
      -p 3001:3001 \
      -v $(pwd)/data/napcat:/app/napcat/config \
      -v $(pwd)/data/qq:/app/.config/QQ \
      -e TZ=Asia/Shanghai \
      mlikiowa/napcat-docker:latest
    echo "Napcat已启动，请访问 http://<IP>:6099 扫码登录QQ"
    echo "登录后重新运行此脚本"
    exit 0
fi

# 启动机器人
echo "[5/5] 启动机器人..."
docker-compose up -d --build

echo "部署完成！"
echo "查看日志: docker-compose logs -f bot"
```

### 3.2 健康检查脚本

```bash
#!/bin/bash
# scripts/health_check.sh

echo "=== QQ Book Bot 健康检查 ==="

# 检查Napcat
echo -n "Napcat状态: "
if docker ps | grep -q napcat; then
    echo "✓ 运行中"
else
    echo "✗ 未运行"
fi

# 检查机器人
echo -n "机器人状态: "
if docker ps | grep -q qq-book-bot; then
    echo "✓ 运行中"
else
    echo "✗ 未运行"
fi

# 检查WebSocket连接
echo -n "WebSocket连接: "
if docker logs qq-book-bot 2>&1 | grep -q "Napcat 连接成功"; then
    echo "✓ 已连接"
else
    echo "✗ 未连接"
fi

# 检查数据库
echo -n "数据库状态: "
if [ -f data/bot.db ]; then
    echo "✓ 存在 ($(du -h data/bot.db | cut -f1))"
else
    echo "✗ 不存在"
fi

# 内存占用
echo -n "内存占用: "
docker stats --no-stream --format "{{.MemUsage}}" qq-book-bot 2>/dev/null || echo "无法获取"

echo "检查完成"
```

---

## 4. 常见问题排查

### 4.1 Napcat无法连接

```
问题：机器人日志显示"连接失败"

排查步骤：
1. 检查Napcat是否运行: docker ps | grep napcat
2. 检查端口是否开放: netstat -tlnp | grep 3001
3. 检查Napcat日志: docker logs napcat
4. 检查配置中的host和port是否正确
5. 如果在同一Docker网络，确保使用容器名

解决方案：
- 重启Napcat: docker restart napcat
- 检查token配置
- 确认QQ已登录
```

### 4.2 消息无法发送

```
问题：推送消息失败

排查步骤：
1. 检查机器人是否在目标群
2. 检查群号配置是否正确
3. 检查Napcat日志是否有错误

解决方案：
- 邀请机器人加入群
- 检查群权限设置
```

### 4.3 起点爬取失败

```
问题：无法获取起点小说信息

排查步骤：
1. 手动访问起点目录页确认URL
2. 检查网络连接
3. 查看是否有反爬限制

解决方案：
- 增加请求间隔
- 使用代理
- 更新页面解析逻辑
```

---

## 5. 从云端迁移到本地生产

### 5.1 迁移步骤

```bash
# 1. 导出配置和数据
tar -czvf qq-book-bot-backup.tar.gz \
  config/ \
  data/bot.db \
  data/napcat/

# 2. 下载到本地
# 使用scp或其他方式下载

# 3. 在本地服务器解压
tar -xzvf qq-book-bot-backup.tar.gz

# 4. 修改配置（如果需要）
# 修改 config/config.toml

# 5. 启动服务
docker-compose up -d
```

### 5.2 注意事项

```
迁移前：
□ 备份所有配置和数据
□ 记录当前QQ账号登录状态（可能需要重新扫码）
□ 导出数据库

迁移后：
□ 重新配置Napcat（可能需要重新扫码）
□ 验证所有功能
□ 检查日志确认无异常
□ 配置自动备份
```

---

## 6. 监控与告警

### 6.1 日志监控

```bash
# 实时日志
docker-compose logs -f bot

# 查看错误日志
docker logs qq-book-bot 2>&1 | grep -i error

# 导出日志
docker logs qq-book-bot > logs/bot-$(date +%Y%m%d).log
```

### 6.2 状态报告（每日）

```python
# 在机器人中实现每日状态报告
async def daily_report():
    """每日状态报告，发送到管理群"""
    stats = {
        "运行时间": get_uptime(),
        "消息处理数": get_message_count(),
        "起点检测次数": get_check_count(),
        "更新推送数": get_notify_count(),
        "内存占用": get_memory_usage(),
        "数据库大小": get_db_size()
    }
    
    message = "📊 QQ Book Bot 每日状态报告\n"
    message += "\n".join(f"{k}: {v}" for k, v in stats.items())
    
    await send_to_admin_group(message)
```

### 6.3 告警机制

```
告警场景：
1. WebSocket断连超过5分钟
2. 数据库写入失败
3. 起点检测连续失败3次
4. 内存占用超过500MB

告警方式：
1. 发送到管理群
2. 发送邮件（可选）
```

---

## 7. 成本估算

### 7.1 云端测试成本

| 项目 | 配置 | 月费用 | 说明 |
|------|------|--------|------|
| 腾讯云CVM | 2C2G | ~50元 | 测试环境 |
| 带宽 | 1Mbps | ~20元 | 够用 |
| **总计** | - | **~70元/月** | 测试阶段 |

### 7.2 本地生产成本

| 项目 | 配置 | 月费用 | 说明 |
|------|------|--------|------|
| VPS | 2C2G50GB | ~50-100元 | 长期运行 |
| 域名（可选） | - | ~50元/年 | 如需HTTPS |
| **总计** | - | **~50-100元/月** | 生产环境 |

---

## 8. 快速验证清单

```
□ Docker环境OK
□ Napcat运行正常，QQ已登录
□ 机器人启动成功
□ WebSocket连接成功
□ 群消息能正常接收
□ 聊天记录能正常存储
□ 起点更新能正常检测
□ 推送消息能正常发送
□ 日志无异常错误
□ 内存占用正常（<300MB）
□ 运行24小时无崩溃
```

验证通过后，即可迁移到生产环境长期运行。
