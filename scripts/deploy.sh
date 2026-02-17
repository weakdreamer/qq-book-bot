#!/bin/bash
# QQ Book Bot 部署脚本

set -e

echo "========================================"
echo "  QQ Book Bot 部署脚本"
echo "========================================"

# 检查依赖
echo "[1/5] 检查依赖..."
command -v docker >/dev/null 2>&1 || { echo "❌ 需要安装Docker"; exit 1; }
command -v docker-compose >/dev/null 2>&1 || { echo "❌ 需要安装Docker Compose"; exit 1; }
echo "✅ Docker环境检查通过"

# 创建目录
echo "[2/5] 创建目录..."
mkdir -p data/napcat data/qq data/bot config logs
echo "✅ 目录创建完成"

# 检查配置
echo "[3/5] 检查配置..."
if [ ! -f config/config.toml ]; then
    if [ -f config/config.example.toml ]; then
        cp config/config.example.toml config/config.toml
        echo "⚠️  已从模板创建配置文件，请编辑 config/config.toml"
    else
        echo "❌ 配置文件不存在，请创建 config/config.toml"
        exit 1
    fi
fi
echo "✅ 配置文件检查通过"

# 检查Napcat
echo "[4/5] 检查Napcat..."
if docker ps | grep -q napcat; then
    echo "✅ Napcat已运行"
else
    echo "⏳ Napcat未运行，正在启动..."
    docker run -d \
      --name napcat \
      --restart always \
      -p 6099:6099 \
      -v $(pwd)/data/napcat:/app/napcat/config \
      -v $(pwd)/data/qq:/app/.config/QQ \
      -e TZ=Asia/Shanghai \
      mlikiowa/napcat-docker:latest
    
    echo ""
    echo "⚠️  Napcat已启动，请访问 http://<服务器IP>:6099 扫码登录QQ"
    echo "⚠️  登录成功后，重新运行此脚本部署机器人"
    exit 0
fi

# 启动机器人
echo "[5/5] 启动机器人..."
docker-compose up -d --build

echo ""
echo "========================================"
echo "  部署完成！"
echo "========================================"
echo ""
echo "查看日志: docker-compose logs -f bot"
echo "查看状态: docker-compose ps"
echo "停止服务: docker-compose down"
echo ""
