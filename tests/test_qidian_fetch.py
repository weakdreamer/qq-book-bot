#!/usr/bin/env python3
"""
起点爬虫功能测试脚本

测试目标：验证能否正确获取并解析起点目录页

使用方法：
    cd /workspace/SCN/qq-book-bot
    python tests/test_qidian_fetch.py
"""
import asyncio
import sys
from pathlib import Path

# 添加项目根目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent))

import aiohttp
from bs4 import BeautifulSoup


# 测试配置
TEST_BOOK_ID = "1209977"  # 诡秘之主（热门书籍，大概率存在）
CATALOG_URL_TEMPLATE = "https://www.qidian.com/book/{book_id}/catalog"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}


async def fetch_catalog(book_id: str) -> tuple[int, str]:
    """
    获取目录页HTML
    
    Returns:
        (status_code, html_content)
    """
    url = CATALOG_URL_TEMPLATE.format(book_id=book_id)
    
    print(f"🔍 请求URL: {url}")
    
    async with aiohttp.ClientSession(headers=HEADERS) as session:
        async with session.get(url, timeout=30) as resp:
            html = await resp.text()
            return resp.status, html


def parse_latest_chapter(html: str, book_id: str) -> dict | None:
    """
    解析最新章节
    
    尝试多种CSS选择器策略
    """
    soup = BeautifulSoup(html, 'html.parser')
    
    # 策略1：原始代码中的选择器
    selectors = [
        '.volume-wrap .cf li a',      # 原始
        '.chapter-item a',            # 备选1
        'a[data-cid]',                # 备选2
        '.catalog-list a',            # 备选3
        '#j-catalogWrap a',           # 备选4
    ]
    
    for selector in selectors:
        chapter_links = soup.select(selector)
        if chapter_links:
            print(f"✅ 选择器命中: {selector} ({len(chapter_links)} 个链接)")
            
            # 获取最新章节（通常是最后一个）
            latest = chapter_links[-1]
            title = latest.get_text(strip=True)
            url = latest.get('href', '')
            
            if url and not url.startswith('http'):
                url = f"https://www.qidian.com{url}"
                
            return {
                'title': title,
                'url': url,
                'selector': selector,
                'total_chapters': len(chapter_links)
            }
    
    # 策略2：尝试从页面元数据获取
    print("⚠️ 所有选择器都未命中，尝试从页面元数据获取...")
    
    # 查找 script 标签中的 JSON 数据
    scripts = soup.find_all('script')
    for script in scripts:
        if script.string and 'chapter' in script.string.lower():
            print(f"📝 发现可能包含章节信息的 script 标签")
            # 可以进一步解析 JSON
    
    return None


def analyze_page_structure(html: str):
    """分析页面结构，帮助调试"""
    soup = BeautifulSoup(html, 'html.parser')
    
    print("\n📊 页面结构分析:")
    
    # 查找可能包含章节的容器
    containers = [
        ('.volume-wrap', 'volume-wrap'),
        ('.catalog-list', 'catalog-list'),
        ('#j-catalogWrap', 'j-catalogWrap'),
        ('.chapter-list', 'chapter-list'),
    ]
    
    for selector, name in containers:
        elements = soup.select(selector)
        if elements:
            print(f"  ✓ {name}: {len(elements)} 个")
        else:
            print(f"  ✗ {name}: 未找到")
    
    # 查找所有链接数量
    all_links = soup.find_all('a')
    print(f"\n  总链接数: {len(all_links)}")
    
    # 查找包含 'chapter' 类名的元素
    chapter_elements = soup.find_all(class_=lambda x: x and 'chapter' in x.lower())
    print(f"  包含 'chapter' 类名的元素: {len(chapter_elements)}")


async def main():
    print("=" * 60)
    print("起点爬虫功能测试")
    print("=" * 60)
    
    book_id = TEST_BOOK_ID
    print(f"\n📖 测试书籍ID: {book_id}")
    
    try:
        # Step 1: 获取页面
        print("\n--- Step 1: 获取目录页 ---")
        status, html = await fetch_catalog(book_id)
        print(f"HTTP 状态码: {status}")
        print(f"页面大小: {len(html)} 字符")
        
        if status != 200:
            print(f"❌ 请求失败: HTTP {status}")
            return
        
        # Step 2: 分析页面结构
        print("\n--- Step 2: 分析页面结构 ---")
        analyze_page_structure(html)
        
        # Step 3: 解析最新章节
        print("\n--- Step 3: 解析最新章节 ---")
        result = parse_latest_chapter(html, book_id)
        
        if result:
            print("\n" + "=" * 60)
            print("✅ 解析成功！")
            print("=" * 60)
            print(f"📖 最新章节: {result['title']}")
            print(f"🔗 章节链接: {result['url']}")
            print(f"📊 总章节数: {result['total_chapters']}")
            print(f"🎯 使用选择器: {result['selector']}")
        else:
            print("\n" + "=" * 60)
            print("❌ 解析失败")
            print("=" * 60)
            print("可能原因：")
            print("1. 起点页面结构已变化")
            print("2. 书籍ID不存在")
            print("3. 需要登录才能访问")
            print("\n建议：在浏览器中打开页面，检查实际HTML结构")
            print(f"URL: https://www.qidian.com/book/{book_id}/catalog")
            
            # 保存HTML供调试
            debug_file = Path(__file__).parent / "debug_catalog.html"
            with open(debug_file, 'w', encoding='utf-8') as f:
                f.write(html)
            print(f"\n📝 页面HTML已保存到: {debug_file}")
            
    except aiohttp.ClientError as e:
        print(f"❌ 网络错误: {e}")
    except Exception as e:
        print(f"❌ 未知错误: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
