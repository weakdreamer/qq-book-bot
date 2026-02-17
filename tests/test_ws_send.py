#!/usr/bin/env python3
"""
测试 Napcat WebSocket 消息发送

使用方法：
    python tests/test_ws_send.py <群号> <消息内容>
    
示例：
    python tests/test_ws_send.py 123456789 "测试消息"
    
环境变量：
    NAPCAT_TOKEN: Napcat WebSocket Token（可选）
"""
import asyncio
import sys
import json
import os

try:
    import websockets
except ImportError:
    print("请先安装 websockets: pip install websockets")
    sys.exit(1)


# Napcat WebSocket 配置
WS_URL = "ws://127.0.0.1:3001"
TOKEN = os.environ.get("NAPCAT_TOKEN", "")  # 从环境变量读取


async def test_connection():
    """测试 WebSocket 连接"""
    print(f"🔗 连接到: {WS_URL}")
    
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    
    try:
        async with websockets.connect(
            WS_URL,
            additional_headers=headers,
            max_size=2**26,
            ping_interval=30,
            ping_timeout=10
        ) as ws:
            print("✅ WebSocket 连接成功！")
            
            # 接收一条消息（可能是心跳或欢迎消息）
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=5)
                data = json.loads(raw)
                print(f"📥 收到消息: {json.dumps(data, ensure_ascii=False)[:200]}")
            except asyncio.TimeoutError:
                print("⏳ 5秒内未收到消息（正常，等待心跳）")
                
            return ws
            
    except Exception as e:
        print(f"❌ 连接失败: {e}")
        return None


async def send_group_message(ws, group_id: int, message: str):
    """发送群消息"""
    payload = {
        "action": "send_group_msg",
        "params": {
            "group_id": group_id,
            "message": message
        },
        "echo": "test_1"
    }
    
    print(f"📤 发送消息到群 {group_id}: {message}")
    await ws.send(json.dumps(payload))
    
    # 等待响应
    try:
        raw = await asyncio.wait_for(ws.recv(), timeout=10)
        data = json.loads(raw)
        
        if data.get("echo") == "test_1":
            status = data.get("status", "unknown")
            if status == "ok":
                print(f"✅ 发送成功!")
                return True
            else:
                print(f"❌ 发送失败: {data.get('wording', data)}")
                return False
    except asyncio.TimeoutError:
        print("⏳ 等待响应超时")
        return False


async def get_group_list(ws):
    """获取群列表"""
    payload = {
        "action": "get_group_list",
        "echo": "get_groups"
    }
    
    print("📋 获取群列表...")
    await ws.send(json.dumps(payload))
    
    try:
        raw = await asyncio.wait_for(ws.recv(), timeout=10)
        data = json.loads(raw)
        
        if data.get("echo") == "get_groups":
            groups = data.get("data", [])
            print(f"✅ 共 {len(groups)} 个群:")
            for g in groups[:10]:  # 只显示前10个
                print(f"   - {g.get('group_id')}: {g.get('group_name', '未知')}")
            if len(groups) > 10:
                print(f"   ... 还有 {len(groups) - 10} 个群")
            return groups
    except asyncio.TimeoutError:
        print("⏳ 获取群列表超时")
        return []


async def main():
    print("=" * 50)
    print("Napcat WebSocket 消息发送测试")
    print("=" * 50)
    print()
    
    # 解析命令行参数
    group_id = None
    message = "测试消息 - 来自 qq-book-bot"
    
    if len(sys.argv) > 1:
        try:
            group_id = int(sys.argv[1])
        except ValueError:
            print(f"❌ 无效的群号: {sys.argv[1]}")
            return
            
    if len(sys.argv) > 2:
        message = sys.argv[2]
    
    # 连接
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    
    try:
        async with websockets.connect(
            WS_URL,
            additional_headers=headers,
            max_size=2**26,
            ping_interval=30,
            ping_timeout=10
        ) as ws:
            print("✅ WebSocket 连接成功！")
            print()
            
            # 获取群列表
            groups = await get_group_list(ws)
            
            if group_id:
                # 发送指定群
                await send_group_message(ws, group_id, message)
            else:
                print()
                print("💡 提示: 使用 python tests/test_ws_send.py <群号> <消息> 发送消息")
                
    except Exception as e:
        print(f"❌ 错误: {e}")


if __name__ == "__main__":
    asyncio.run(main())
