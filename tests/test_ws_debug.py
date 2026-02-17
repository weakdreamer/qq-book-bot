#!/usr/bin/env python3
"""调试 WebSocket 通信"""
import asyncio
import json
import websockets
import os

WS_URL = "ws://127.0.0.1:3001"
TOKEN = os.environ.get("NAPCAT_TOKEN", "")  # 从环境变量读取

async def main():
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    
    async with websockets.connect(WS_URL, additional_headers=headers) as ws:
        print("✅ 已连接")
        
        # 发送获取群列表请求
        await ws.send(json.dumps({
            "action": "get_group_list",
            "echo": "test_1"
        }))
        print("📤 已发送 get_group_list")
        
        # 持续接收消息
        for i in range(5):
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=5)
                data = json.loads(raw)
                print(f"📥 [{i+1}] {json.dumps(data, ensure_ascii=False)[:500]}")
            except asyncio.TimeoutError:
                print(f"⏳ [{i+1}] 5秒超时")
                
if __name__ == "__main__":
    asyncio.run(main())
