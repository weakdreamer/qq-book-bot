#!/usr/bin/env python3
"""
起点更新检测 - Playwright版本测试

测试无头浏览器能否正确获取起点书籍信息

使用方法：
    # 安装依赖
    pip install playwright
    playwright install chromium
    
    # 运行测试
    python tests/test_playwright_qidian.py
"""
import asyncio
import sys
from datetime import datetime
from typing import Optional

from playwright.async_api import async_playwright, Page, Browser


# 测试配置
TEST_BOOK_ID = "1039365138"  # 用户指定的书籍ID
BOOK_URL_TEMPLATE = "https://www.qidian.com/book/{book_id}/"


async def fetch_book_info(browser: Browser, book_id: str) -> Optional[dict]:
    """
    获取书籍信息
    
    Args:
        browser: Playwright 浏览器实例
        book_id: 书籍ID
        
    Returns:
        书籍信息字典
    """
    url = BOOK_URL_TEMPLATE.format(book_id=book_id)
    print(f"🔍 访问: {url}")
    
    page = None
    try:
        page = await browser.new_page()
        page.set_default_timeout(30000)
        
        # 访问页面
        await page.goto(url, wait_until='networkidle')
        print("✅ 页面加载完成")
        
        # 截图保存（调试用）
        await page.screenshot(path='/workspace/SCN/qq-book-bot/tests/screenshot.png')
        print("📸 截图已保存: tests/screenshot.png")
        
        # 从 Open Graph meta 标签提取信息（最稳定）
        async def get_meta_content(property_name: str) -> str:
            """获取 meta 标签的 content 属性"""
            try:
                elem = await page.query_selector(f'meta[property="{property_name}"]')
                if elem:
                    return await elem.get_attribute('content') or ""
            except:
                pass
            return ""
        
        book_title = await get_meta_content('og:novel:book_name')
        author = await get_meta_content('og:novel:author')
        chapter_name = await get_meta_content('og:novel:latest_chapter_name')
        chapter_url = await get_meta_content('og:novel:latest_chapter_url')
        update_time = await get_meta_content('og:novel:update_time')
        
        if book_title:
            print(f"✅ 书名: {book_title}")
        if author:
            print(f"✅ 作者: {author}")
            
        # 构建最新章节信息
        latest_chapter = None
        if chapter_name:
            # 处理 URL（可能是 // 开头的协议相对路径）
            if chapter_url and chapter_url.startswith('//'):
                chapter_url = f"https:{chapter_url}"
            latest_chapter = {
                'title': chapter_name.strip(),
                'url': chapter_url.strip()
            }
            print(f"✅ 最新章节: {chapter_name}")
        else:
            # 回退到目录页
            latest_chapter = await get_latest_from_catalog(page, book_id)
            
        # 获取页面 HTML（调试）
        html = await page.content()
        with open('/workspace/SCN/qq-book-bot/tests/debug_page.html', 'w', encoding='utf-8') as f:
            f.write(html)
        print("📝 页面HTML已保存: tests/debug_page.html")
        
        return {
            'book_id': book_id,
            'title': book_title.strip(),
            'author': author.strip(),
            'latest_chapter': latest_chapter,
            'update_time': update_time.strip(),
            'fetched_at': datetime.now().isoformat()
        }
        
    except Exception as e:
        print(f"❌ 错误: {e}")
        return None
        
    finally:
        if page:
            await page.close()


async def get_latest_from_catalog(page: Page, book_id: str) -> Optional[dict]:
    """从目录页获取最新章节"""
    print("📚 尝试从目录页获取...")
    
    try:
        catalog_url = f"https://www.qidian.com/book/{book_id}/catalog"
        await page.goto(catalog_url, wait_until='networkidle')
        
        # 等待目录加载
        await page.wait_for_selector('.volume-wrap', timeout=10000)
        
        # 获取所有章节链接
        selectors = [
            '.volume-wrap .cf li a',
            '.chapter-item a',
            'a[data-cid]',
        ]
        
        for sel in selectors:
            chapters = await page.query_selector_all(sel)
            if chapters:
                # 最新章节在最后
                latest = chapters[-1]
                title = await latest.inner_text()
                href = await latest.get_attribute('href')
                
                result = {
                    'title': title.strip(),
                    'url': href or ''
                }
                print(f"✅ 从目录获取最新章节: {title.strip()}")
                return result
                
        print("⚠️ 目录页也未找到章节")
        return None
        
    except Exception as e:
        print(f"⚠️ 目录页获取失败: {e}")
        return None


async def main():
    print("=" * 60)
    print("起点更新检测 - Playwright 版本测试")
    print("=" * 60)
    
    book_id = TEST_BOOK_ID
    if len(sys.argv) > 1:
        book_id = sys.argv[1]
        
    print(f"\n📖 测试书籍ID: {book_id}")
    print(f"🔗 URL: https://www.qidian.com/book/{book_id}/\n")
    
    try:
        print("🚀 启动浏览器...")
        async with async_playwright() as p:
            browser = await p.chromium.launch(
                headless=True,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                ]
            )
            print("✅ 浏览器已启动\n")
            
            result = await fetch_book_info(browser, book_id)
            
            await browser.close()
            
        if result:
            print("\n" + "=" * 60)
            print("✅ 测试成功！")
            print("=" * 60)
            print(f"📖 书名: {result['title']}")
            print(f"✍️ 作者: {result['author']}")
            if result['latest_chapter']:
                print(f"📚 最新章节: {result['latest_chapter']['title']}")
                print(f"🔗 章节链接: {result['latest_chapter']['url']}")
            else:
                print("⚠️ 未找到最新章节信息")
        else:
            print("\n" + "=" * 60)
            print("❌ 测试失败")
            print("=" * 60)
            print("请检查截图和HTML文件分析问题")
            
    except Exception as e:
        print(f"\n❌ 启动失败: {e}")
        print("\n请确保已安装 Playwright:")
        print("  pip install playwright")
        print("  playwright install chromium")


if __name__ == "__main__":
    asyncio.run(main())
