#!/usr/bin/env python3
"""
起点更新检测 - RSS版本测试

测试 RSSHub 是否能正常获取起点小说更新

使用方法：
    # 1. 先启动 RSSHub
    cd /workspace/SCN/qq-book-bot
    docker-compose up -d rsshub
    
    # 2. 运行测试
    python tests/test_qidian_rss.py
    
    # 或者测试公共实例
    python tests/test_qidian_rss.py --public
"""
import asyncio
import sys
import xml.etree.ElementTree as ET
from typing import Optional

import aiohttp


# 测试配置
TEST_BOOK_ID = "1209977"  # 诡秘之主
DEFAULT_RSSHUB = "http://localhost:1200"
PUBLIC_RSSHUB = "https://rsshub.app"


async def fetch_rss(session: aiohttp.ClientSession, rsshub_url: str, book_id: str) -> tuple[int, Optional[str]]:
    """获取RSS"""
    url = f"{rsshub_url}/qidian/book/{book_id}"
    print(f"🔍 请求: {url}")
    
    try:
        async with session.get(url, timeout=30) as resp:
            content = await resp.text()
            return resp.status, content
    except Exception as e:
        print(f"❌ 请求失败: {e}")
        return 0, None


def parse_rss(rss_xml: str) -> Optional[dict]:
    """解析RSS"""
    try:
        root = ET.fromstring(rss_xml)
        channel = root.find('channel')
        
        if channel is None:
            return None
            
        # 获取频道信息
        channel_title = channel.findtext('title', '')
        channel_desc = channel.findtext('description', '')
        
        # 获取所有条目
        items = channel.findall('item')
        chapters = []
        
        for item in items[:5]:  # 只取前5个
            title = item.findtext('title', '')
            link = item.findtext('link', '')
            pub_date = item.findtext('pubDate', '')
            chapters.append({
                'title': title,
                'link': link,
                'pub_date': pub_date
            })
            
        return {
            'title': channel_title,
            'description': channel_desc,
            'total_items': len(items),
            'chapters': chapters
        }
        
    except ET.ParseError as e:
        print(f"❌ XML解析错误: {e}")
        return None


async def test_rsshub(rsshub_url: str, book_id: str):
    """测试单个RSSHub实例"""
    print(f"\n{'='*60}")
    print(f"测试 RSSHub: {rsshub_url}")
    print(f"{'='*60}")
    
    headers = {
        "User-Agent": "qq-book-bot/0.2.0 test",
        "Accept": "application/rss+xml, application/xml, text/xml",
    }
    
    async with aiohttp.ClientSession(headers=headers) as session:
        status, content = await fetch_rss(session, rsshub_url, book_id)
        
        if status != 200 or not content:
            print(f"❌ 失败: HTTP {status}")
            return False
            
        print(f"✅ HTTP {status}, 内容长度: {len(content)} 字符")
        
        result = parse_rss(content)
        
        if not result:
            print("❌ RSS解析失败")
            # 保存原始内容供调试
            with open('/workspace/SCN/qq-book-bot/tests/debug_rss.xml', 'w', encoding='utf-8') as f:
                f.write(content)
            print("📝 原始内容已保存到 tests/debug_rss.xml")
            return False
            
        print(f"\n📖 书籍: {result['title']}")
        print(f"📝 描述: {result['description'][:100]}...")
        print(f"📊 总章节: {result['total_items']}")
        
        print(f"\n📚 最新章节:")
        for i, ch in enumerate(result['chapters'][:3], 1):
            print(f"  {i}. {ch['title']}")
            print(f"     🔗 {ch['link'][:60]}...")
            
        return True


async def main():
    print("=" * 60)
    print("起点更新检测 - RSS版本测试")
    print("=" * 60)
    
    book_id = TEST_BOOK_ID
    print(f"📖 测试书籍ID: {book_id}")
    
    # 检查是否使用公共实例
    use_public = "--public" in sys.argv
    
    if use_public:
        print("\n🌐 使用公共RSSHub实例")
        instances = [PUBLIC_RSSHUB]
    else:
        print("\n🏠 使用本地RSSHub实例")
        print("💡 如果失败，请先启动: docker-compose up -d rsshub")
        instances = [DEFAULT_RSSHUB]
    
    for instance in instances:
        success = await test_rsshub(instance, book_id)
        if success:
            print("\n" + "=" * 60)
            print("✅ 测试成功！RSS模式可用")
            print("=" * 60)
            return
        
    print("\n" + "=" * 60)
    print("❌ 所有测试失败")
    print("=" * 60)
    print("\n可能原因:")
    print("1. RSSHub 未启动 → docker-compose up -d rsshub")
    print("2. 书籍ID不存在 → 检查起点URL中的书籍ID")
    print("3. 网络问题 → 检查网络连接")


if __name__ == "__main__":
    asyncio.run(main())
