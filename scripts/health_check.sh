#!/bin/bash
# QQ Book Bot 健康检查脚本

echo "========================================"
echo "  QQ Book Bot 健康检查"
echo "========================================"
echo ""

# 检查Napcat
echo -n "Napcat状态: "
if docker ps --format '{{.Names}}' | grep -q napcat; then
    echo "✅ 运行中"
    napcat_id=$(docker ps -q -f name=napcat)
    napcat_uptime=$(docker inspect --format='{{.State.StartedAt}}' $napcat_id 2>/dev/null | cut -d'.' -f1)
    echo "   启动时间: $napcat_uptime"
else
    echo "❌ 未运行"
fi

echo ""

# 检查机器人
echo -n "机器人状态: "
if docker ps --format '{{.Names}}' | grep -q qq-book-bot; then
    echo "✅ 运行中"
    bot_id=$(docker ps -q -f name=qq-book-bot)
    bot_uptime=$(docker inspect --format='{{.State.StartedAt}}' $bot_id 2>/dev/null | cut -d'.' -f1)
    echo "   启动时间: $bot_uptime"
else
    echo "❌ 未运行"
fi

echo ""

# 检查WebSocket连接
echo -n "WebSocket连接: "
if docker logs qq-book-bot 2>&1 | grep -q "Napcat 连接成功"; then
    echo "✅ 已连接"
else
    echo "⚠️  未连接或连接失败"
fi

echo ""

# 检查数据库
echo -n "数据库状态: "
if [ -f data/bot.db ]; then
    db_size=$(du -h data/bot.db | cut -f1)
    echo "✅ 存在 (大小: $db_size)"
    
    # 统计消息数
    msg_count=$(sqlite3 data/bot.db "SELECT COUNT(*) FROM messages" 2>/dev/null || echo "N/A")
    echo "   消息数量: $msg_count"
else
    echo "❌ 不存在"
fi

echo ""

# 内存占用
echo -n "内存占用: "
if docker ps --format '{{.Names}}' | grep -q qq-book-bot; then
    mem=$(docker stats --no-stream --format "{{.MemUsage}}" qq-book-bot 2>/dev/null)
    echo "$mem"
else
    echo "N/A"
fi

echo ""

# 最近日志
echo "最近日志 (最后10行):"
echo "----------------------------------------"
docker logs --tail 10 qq-book-bot 2>&1 | sed 's/^/   /'
echo "----------------------------------------"

echo ""
echo "检查完成"
