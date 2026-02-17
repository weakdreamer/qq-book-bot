#!/usr/bin/env python3
"""起点爬虫测试 - 详细版"""
import asyncio
import aiohttp
from bs4 import BeautifulSoup

CATALOG_URL = "https://www.qidian.com/book/1209977/catalog"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

async def test():
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        async with session.get(CATALOG_URL, timeout=30) as resp:
            print(f"状态码: {resp.status}")
            print(f"响应头: {dict(resp.headers)}")
            html = await resp.text()
            print(f"\n页面内容 ({len(html)} 字符):")
            print("=" * 60)
            print(html[:2000])  # 打印前2000字符
            print("=" * 60)
            
            # 保存完整HTML
            with open('/workspace/SCN/qq-book-bot/tests/debug_response.html', 'w', encoding='utf-8') as f:
                f.write(html)
            print("\n完整响应已保存到 tests/debug_response.html")

asyncio.run(test())
