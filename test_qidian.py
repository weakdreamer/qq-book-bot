#!/usr/bin/env python3
"""测试起点插件功能"""
import asyncio
from playwright.async_api import async_playwright

async def test_qidian_page():
    """测试获取起点页面"""
    book_id = "1039365138"  # 维校的三好学生
    url = f"https://www.qidian.com/book/{book_id}/"
    
    print(f"🔍 测试获取起点页面: {url}")
    
    async with async_playwright() as p:
        # 启动浏览器（无头模式）
        browser = await p.chromium.launch(
            headless=True,  # 无头模式
            args=[
                '--disable-blink-features=AutomationControlled',
                '--no-sandbox',
                '--disable-dev-shm-usage',
            ]
        )
        
        print("✅ 浏览器已启动")
        
        page = await browser.new_page()
        
        # 设置 User-Agent
        await page.set_extra_http_headers({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        })
        
        page.set_default_timeout(30000)
        
        print("📡 访问页面...")
        
        try:
            # 访问页面
            await page.goto(url, wait_until='domcontentloaded')
            print(f"✅ 页面已加载: {page.url}")
            
            # 等待元素
            print("⏳ 等待 .book-info 元素...")
            try:
                await page.wait_for_selector('.book-info', timeout=30000)
                print("✅ .book-info 元素已找到")
            except:
                print("❌ .book-info 元素未找到，检查页面内容...")
                
                # 获取页面标题
                title = await page.title()
                print(f"  页面标题: {title}")
                
                # 获取页面 URL（检查是否被重定向）
                current_url = page.url
                print(f"  当前 URL: {current_url}")
                
                # 检查是否有验证码或其他提示
                page_content = await page.content()
                
                # 检查关键内容
                if "验证" in page_content or "captcha" in page_content.lower():
                    print("  ⚠️ 检测到验证码页面！")
                elif "访问频率" in page_content or "限制" in page_content:
                    print("  ⚠️ 检测到访问限制页面！")
                elif "403" in page_content or "forbidden" in page_content.lower():
                    print("  ⚠️ 检测到 403 禁止访问！")
                else:
                    # 输出页面部分内容帮助诊断
                    print(f"  页面内容片段: {page_content[:500]}...")
                
                # 尝试获取所有可能的书籍信息元素
                print("\n🔍 尝试其他选择器...")
                selectors = ['.book-info', '.book-content', '.book-detail', '#bookName', '.catalog-hd']
                for sel in selectors:
                    elem = await page.query_selector(sel)
                    if elem:
                        print(f"  ✅ 找到选择器: {sel}")
                        text = await elem.inner_text()
                        print(f"     内容: {text[:100]}")
                
                raise Exception("无法找到书籍信息元素")
            
            # 提取 meta 标签信息
            print("\n📖 提取书籍信息...")
            
            async def get_meta_content(property_name: str) -> str:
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
            
            print(f"  书名: {book_title}")
            print(f"  作者: {author}")
            print(f"  最新章节: {chapter_name}")
            print(f"  章节链接: {chapter_url}")
            
            # 截图保存
            await page.screenshot(path='test_screenshot.png')
            print("\n📸 截图已保存到 test_screenshot.png")
            
            # 等待5秒观察
            print("\n⏰ 等待 5 秒后关闭...")
            await asyncio.sleep(5)
            
        except Exception as e:
            print(f"❌ 错误: {e}")
            # 保存错误截图
            await page.screenshot(path='test_error.png')
            print("📸 错误截图已保存到 test_error.png")
            
        finally:
            await browser.close()
            print("✅ 浏览器已关闭")

if __name__ == "__main__":
    asyncio.run(test_qidian_page())
