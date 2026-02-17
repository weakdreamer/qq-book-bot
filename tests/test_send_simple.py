#!/usr/bin/env python3
"""测试发送消息并等待响应"""
import asyncio
import json
import websockets
import os

WS_URL = "ws://127.0.0.1:3001"
TOKEN = os.environ.get("NAPCAT_TOKEN", "")  # 从环境变量读取

GROUP_ID = int(os.environ.get("TEST_GROUP_ID", "123456789"))  # 测试群号
MESSAGE = "🤖 测试消息 - qq-book-bot 上线测试"

async def main():
    headers = {"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}
    
    async with websockets.connect(WS_URL, additional_headers=headers) as ws:
        print("✅ 已连接")
        
        # 接收生命周期消息
        raw = await ws.recv()
        print(f"📥 生命周期: {json.loads(raw).get('sub_type')}")
        
        # 发送消息
        payload = {
            "action": "send_group_msg",
            "params": {
                "group_id": GROUP_ID,
                "message": MESSAGE
            },
            "echo": "send_test"
        }
        
        await ws.send(json.dumps(payload))
        print(f"📤 发送到群 {GROUP_ID}: {MESSAGE}")
        
        # 等待响应
        raw = await asyncio.wait_for(ws.recv(), timeout=10)
        data = json.loads(raw)
        
        if data.get("status") == "ok":
            print(f"✅ 发送成功！消息ID: {data.get('data', {}).get('message_id')}")
        else:
            print(f"❌ 发送失败: {data}")
                
if __name__ == "__main__":
    asyncio.run(main())
