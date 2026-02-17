"""
起点小说更新检测插件 - Playwright版本

使用 Playwright 无头浏览器绕过 WAF 验证
"""
import asyncio
import random
import time
from datetime import datetime
from typing import Optional
from loguru import logger

from playwright.async_api import async_playwright, Browser, Page

from plugins.base import BasePlugin


class QidianWatcherPlugin(BasePlugin):
    """
    起点小说更新检测插件（Playwright版）
    
    功能：
    - 使用无头浏览器获取起点页面
    - 绕过 WAF 验证
    - 检测最新章节更新
    - 推送到QQ群
    """
    
    name = "qidian_watcher"
    version = "0.3.0"
    priority = 30
    description = "起点小说更新检测插件（Playwright版）"
    
    # 起点书籍页面URL模板
    BOOK_URL = "https://www.qidian.com/book/{book_id}/"
    
    def __init__(self):
        super().__init__()
        self._task: Optional[asyncio.Task] = None
        self._playwright = None
        self._browser: Optional[Browser] = None
        
    async def on_load(self, bot):
        await super().on_load(bot)
        
        # 从配置同步书籍到数据库
        await self._sync_books_from_config()
        
        # 初始化 Playwright 浏览器
        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=True,
                args=[
                    '--disable-blink-features=AutomationControlled',
                    '--no-sandbox',
                    '--disable-dev-shm-usage',
                ]
            )
            logger.info("📚 Playwright 浏览器已启动")
        except Exception as e:
            logger.error(f"📚 Playwright 初始化失败: {e}")
            return
        
        # 启动定时任务
        self._task = asyncio.create_task(self._watch_loop())
        
        logger.info("📚 起点更新检测插件已加载（Playwright版）")
        
    async def _sync_books_from_config(self):
        """从配置文件同步书籍到数据库"""
        books_config = self.bot.config.bot.qidian_books
        
        if not books_config:
            logger.info("📚 配置文件中无监控书籍")
            return
            
        logger.info(f"📚 从配置同步 {len(books_config)} 本书籍...")
        
        for book in books_config:
            if not book.book_id:
                continue
                
            # 转换群号为字符串
            notify_groups = ','.join(str(g) for g in book.notify_groups) if book.notify_groups else ""
            
            # 检查是否已存在
            existing = await self.bot.db.fetch_one(
                "SELECT id FROM qidian_books WHERE book_id = ?",
                (book.book_id,)
            )
            
            if existing:
                # 更新推送群、书名和启用状态
                update_fields = ["notify_group = ?", "enabled = 1"]
                update_params = [notify_groups]
                
                # 如果配置中有书名，也更新
                if book.book_name:
                    update_fields.append("book_name = ?")
                    update_params.append(book.book_name)
                
                update_params.append(book.book_id)
                await self.bot.db.execute(
                    f"UPDATE qidian_books SET {', '.join(update_fields)} WHERE book_id = ?",
                    update_params
                )
                logger.debug(f"📚 更新书籍: {book.book_id} -> {notify_groups or '无群'}")
            else:
                # 插入新书籍
                await self.bot.db.execute(
                    """INSERT INTO qidian_books (book_id, book_name, notify_group, enabled)
                       VALUES (?, ?, ?, 1)""",
                    (book.book_id, book.book_name or "", notify_groups)
                )
                logger.info(f"📚 添加书籍: {book.book_id} -> {notify_groups or '无群'}")
        
        await self.bot.db.commit()
        logger.info("📚 书籍配置同步完成")
        
    async def on_unload(self):
        """卸载时清理"""
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        
        if self._browser:
            await self._browser.close()
            
        if self._playwright:
            await self._playwright.stop()
            
        await super().on_unload()
        logger.info("📚 起点更新检测插件已卸载")
        
    async def handle_event(self, event_type: str, event):
        """不处理消息事件，仅响应定时任务"""
        pass
        
    async def _watch_loop(self):
        """定时检测循环"""
        # 等待初始化完成
        wait_time = 30
        logger.info(f"📚 起点检测任务将在 {wait_time} 秒后启动...")
        await asyncio.sleep(wait_time)  # 给浏览器更多启动时间
        
        # 首次检测
        first_check = True
        
        while self._enabled:
            try:
                if first_check:
                    logger.info("📚 开始首次检测...")
                    first_check = False
                    
                await self._check_all_books()
            except Exception as e:
                logger.error(f"📚 起点检测循环错误: {e}")
                
            # 等待下次检测，2~6分钟随机间隔（反爬优化）
            interval = random.randint(120, 360)
            logger.info(f"📚 本轮检测完成，下次检测: {interval // 60}分{interval % 60}秒后")
            await asyncio.sleep(interval)
            
    async def _check_all_books(self):
        """检测所有监控的书籍"""
        books = await self._get_watching_books()
        
        if not books:
            logger.info("📚 没有需要监控的书籍，跳过检测")
            return
            
        logger.info(f"📚 开始检测 {len(books)} 本书籍...")
        
        for book in books:
            try:
                await self._check_book(book)
                # 间隔3-5秒，避免请求过快
                await asyncio.sleep(3 + (hash(book['book_id']) % 3))
            except Exception as e:
                logger.error(f"检测书籍 {book['book_name']} 失败: {e}")
                
        logger.info("📚 本轮检测完成")
        
    async def _get_watching_books(self) -> list:
        """获取监控的书籍列表"""
        return await self.bot.db.fetch_all(
            "SELECT * FROM qidian_books WHERE enabled = 1"
        )
        
    async def _check_book(self, book: dict):
        """检测单本书的更新"""
        book_id = book['book_id']
        book_name = book['book_name']
        
        logger.debug(f"📚 检测: {book_name} (ID: {book_id})")
        
        try:
            page_info = await self._fetch_book_page(book_id)
            
            if not page_info:
                logger.warning(f"📚 无法获取页面: {book_name}")
                return
                
            latest_chapter = page_info.get('latest_chapter')
            
            if not latest_chapter:
                logger.warning(f"📚 无法解析章节: {book_name}")
                return
                
            if latest_chapter['title'] != book['last_chapter']:
                # 有更新！
                logger.info(f"📚 发现更新: {book_name} - {latest_chapter['title']}")
                
                # 推送到群
                notify_success = await self._notify_update(book, latest_chapter)
                
                # 只有推送成功才更新章节状态，失败则下次重试
                if notify_success:
                    await self._update_book_status(book, latest_chapter, has_update=True)
                    logger.info(f"📚 推送成功，已更新状态: {book_name}")
                else:
                    # 推送失败，只更新检测时间，不更新章节
                    await self._update_book_status(book, latest_chapter, has_update=False)
                    logger.warning(f"📚 推送失败，下次重试: {book_name}")
                
            else:
                # 无更新，仅更新检测时间
                await self._update_book_status(book, latest_chapter, has_update=False)
                
        except Exception as e:
            logger.error(f"📚 检测错误 {book_name}: {e}")
            
    async def _fetch_book_page(self, book_id: str) -> Optional[dict]:
        """
        获取书籍页面信息
        
        Args:
            book_id: 书籍ID
            
        Returns:
            {
                'title': 书名,
                'author': 作者,
                'latest_chapter': {'title': 章节名, 'url': 章节链接},
                'update_time': 更新时间
            }
        """
        url = self.BOOK_URL.format(book_id=book_id)
        
        page = None
        try:
            page = await self._browser.new_page()

            # 设置 User-Agent 避免反爬虫检测
            await page.set_extra_http_headers({
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
            })

            # 设置超时
            page.set_default_timeout(30000)

            # 访问页面（domcontentloaded 更快）
            logger.debug(f"📚 访问: {url}")
            await page.goto(url, wait_until='domcontentloaded')

            # 等待页面加载 - 增加超时到30秒，并增加重试机制
            try:
                # 首先等待页面基本加载
                await page.wait_for_selector('.book-info', timeout=30000)
                
                # 验证页面内容
                book_info = await page.query_selector('.book-info')
                if not book_info:
                    # 如果.book-info不存在，尝试其他选择器
                    logger.warning(f"📚 .book-info 选择器未找到，尝试其他选择器")
                    await page.wait_for_selector('.book-content', timeout=15000)
                    await page.wait_for_selector('div.book-info', timeout=15000)
            except Exception as selector_error:
                logger.warning(f"📚 主要选择器等待失败: {selector_error}")
                
                # 尝试从目录页获取信息
                logger.info(f"📚 尝试从目录页获取信息...")
                return await self._get_latest_from_catalog(page, book_id)

            # 提取书籍信息
            info = await self._extract_book_info(page, book_id)
            return info
            
        except Exception as e:
            logger.error(f"📚 页面获取失败: {e}")
            return None
            
        finally:
            if page:
                await page.close()
                
    async def _extract_book_info(self, page: Page, book_id: str) -> Optional[dict]:
        """
        从页面提取书籍信息
        
        使用 Open Graph meta 标签提取，这是起点页面最稳定的数据来源：
        - og:novel:book_name: 书名
        - og:novel:author: 作者
        - og:novel:latest_chapter_name: 最新章节名
        - og:novel:latest_chapter_url: 最新章节链接
        - og:novel:update_time: 更新时间
        """
        try:
            # 从 meta 标签提取信息
            async def get_meta_content(property_name: str) -> str:
                """获取 meta 标签的 content 属性"""
                try:
                    elem = await page.query_selector(f'meta[property="{property_name}"]')
                    if elem:
                        return await elem.get_attribute('content') or ""
                except:
                    pass
                return ""
            
            # 提取书籍信息
            book_title = await get_meta_content('og:novel:book_name')
            author = await get_meta_content('og:novel:author')
            chapter_name = await get_meta_content('og:novel:latest_chapter_name')
            chapter_url = await get_meta_content('og:novel:latest_chapter_url')
            update_time = await get_meta_content('og:novel:update_time')
            
            # 构建最新章节信息
            latest_chapter = None
            if chapter_name:
                # 处理 URL（可能是 // 开头的协议相对路径）
                if chapter_url and chapter_url.startswith('//'):
                    chapter_url = f"https:{chapter_url}"
                elif chapter_url and not chapter_url.startswith('http'):
                    chapter_url = f"https://www.qidian.com{chapter_url}"
                    
                latest_chapter = {
                    'title': chapter_name.strip(),
                    'url': chapter_url.strip()
                }
            
            # 如果 meta 标签没有章节信息，回退到目录页
            if not latest_chapter:
                latest_chapter = await self._get_latest_from_catalog(page, book_id)
            
            logger.debug(f"📚 提取结果: 书名={book_title}, 作者={author}, 章节={chapter_name}")
            
            return {
                'title': book_title.strip(),
                'author': author.strip(),
                'latest_chapter': latest_chapter,
                'update_time': update_time.strip() or datetime.now().isoformat()
            }
            
        except Exception as e:
            logger.error(f"📚 信息提取失败: {e}")
            return None
            
    async def _get_latest_from_catalog(self, page: Page, book_id: str) -> Optional[dict]:
        """从目录页获取最新章节"""
        try:
            catalog_url = f"https://www.qidian.com/book/{book_id}/catalog"
            await page.goto(catalog_url, wait_until='networkidle')
            
            # 等待目录加载 - 增加超时
            await page.wait_for_selector('.volume-wrap', timeout=20000)
            await page.wait_for_selector('.chapter-item', timeout=15000)
            
            # 获取所有章节链接 - 尝试多种选择器
            selectors = [
                '.volume-wrap .cf li a',
                '.chapter-item a',
                '.volume-item .cf li a',
                '.chapter-list a'
            ]
            
            chapters = None
            for selector in selectors:
                try:
                    chapters = await page.query_selector_all(selector)
                    if chapters:
                        logger.debug(f"📚 使用选择器 '{selector}' 找到 {len(chapters)} 章节")
                        break
                except:
                    continue
                    
            if not chapters:
                logger.warning(f"📚 所有章节选择器都未找到章节")
                return None
                
            if chapters:
                # 最新章节在最后
                latest = chapters[-1]
                title = await latest.inner_text()
                href = await latest.get_attribute('href')
                
                return {
                    'title': title.strip(),
                    'url': href if href.startswith('http') else f"https://www.qidian.com{href}" if href else ""
                }
                
        except Exception as e:
            logger.error(f"📚 目录获取失败: {e}")
            
        return None
        
    async def _update_book_status(
        self, 
        book: dict, 
        chapter: dict, 
        has_update: bool
    ):
        """更新书籍状态"""
        now = time.time()  # Unix 时间戳
        
        if has_update and chapter:
            await self.bot.db.execute("""
                UPDATE qidian_books 
                SET last_chapter = ?, last_chapter_url = ?, 
                    last_check = ?, last_update = ?
                WHERE id = ?
            """, (
                chapter['title'],
                chapter.get('url', ''),
                now,
                now,
                book['id']
            ))
        else:
            await self.bot.db.execute(
                "UPDATE qidian_books SET last_check = ? WHERE id = ?",
                (now, book['id'])
            )
        await self.bot.db.commit()
            
    async def _notify_update(self, book: dict, chapter: dict) -> bool:
        """通知更新（支持多群推送）
        
        Returns:
            bool: 是否至少有一个群推送成功
        """
        book_name = book['book_name']
        chapter_title = chapter['title']
        chapter_url = chapter.get('url', '')
        
        # 解析目标群列表（支持逗号分隔的多群）
        notify_groups = self._parse_notify_groups(book['notify_group'])
        
        if not notify_groups:
            logger.warning(f"📚 无有效推送群: {book_name}")
            return False
        
        message = (
            f"📚 【{book_name}】更新啦！\n"
            f"📖 最新章节：{chapter_title}\n"
            f"🔗 {chapter_url}"
        )
        
        # 多群逐一推送
        results = await self.bot.ws_client.broadcast_to_groups(
            group_ids=notify_groups,
            message=message,
            at_all=True
        )
        
        # 记录推送结果
        success_count = sum(1 for r in results.values() if r.get("status") == "success")
        is_success = success_count > 0  # 至少一个群成功就算成功
        
        await self.bot.db.execute(
            """INSERT INTO operation_logs (operation, status, message)
               VALUES (?, ?, ?)""",
            ("qidian_notify", 
             "success" if success_count == len(notify_groups) else ("partial" if is_success else "failed"),
             f"{book_name} - {chapter_title} -> {success_count}/{len(notify_groups)}群")
        )
        await self.bot.db.commit()
        
        logger.info(f"📚 推送完成: {book_name} -> {success_count}/{len(notify_groups)}群")
        return is_success
            
    def _parse_notify_groups(self, notify_group) -> list:
        """
        解析通知群列表（结合全局配置过滤）
        
        支持格式：
        - 单个群号: 123456789
        - 字符串: "123456789"
        - 多群逗号分隔: "123456789,987654321,111222333"
        
        Returns:
            [群号1, 群号2, ...]（已过滤，仅保留配置允许的群）
        """
        # 解析书籍设置的目标群
        if isinstance(notify_group, int):
            target_groups = [notify_group]
        elif isinstance(notify_group, str):
            target_groups = [int(g.strip()) for g in notify_group.split(',') if g.strip()]
        else:
            target_groups = [int(notify_group)]
        
        # 获取全局配置的允许推送群
        allowed_groups = self.bot.config.bot.qidian_notify_groups
        
        # 如果全局配置为空，允许所有群（向后兼容）
        if not allowed_groups:
            return target_groups
        
        # 过滤：只保留允许的群
        filtered = [g for g in target_groups if g in allowed_groups]
        
        # 如果过滤后为空，记录警告
        if not filtered and target_groups:
            logger.warning(
                f"📚 书籍推送目标 {target_groups} 不在配置的允许列表 {allowed_groups} 中，已跳过"
            )
        
        return filtered
            
    # ==================== 管理接口 ====================
    
    async def add_book(
        self,
        book_id: str,
        book_name: str,
        notify_group,
        author: str = ""
    ) -> bool:
        """
        添加监控书籍
        
        Args:
            book_id: 书籍ID（起点URL中的数字）
            book_name: 书籍名称
            notify_group: 通知群号（支持单个群号或逗号分隔的多群字符串）
            author: 作者名（可选，会自动获取）
            
        Returns:
            是否添加成功
        """
        try:
            # 先验证页面是否可访问
            info = await self._fetch_book_page(book_id)
            
            if not info:
                logger.warning(f"📚 添加失败: 无法获取书籍信息")
                return False
                
            last_chapter = info.get('latest_chapter', {})
            chapter_title = last_chapter.get('title', '') if last_chapter else ''
            
            # 使用实际书名和作者（如果获取到了）
            actual_name = info.get('title') or book_name
            actual_author = info.get('author') or author
            
            # 转换 notify_group 为字符串（支持多群）
            if isinstance(notify_group, int):
                notify_group = str(notify_group)
            elif isinstance(notify_group, list):
                notify_group = ','.join(str(g) for g in notify_group)
                
            await self.bot.db.execute("""
                INSERT INTO qidian_books (book_id, book_name, author, notify_group, last_chapter)
                VALUES (?, ?, ?, ?, ?)
            """, (book_id, actual_name, actual_author, notify_group, chapter_title))
            await self.bot.db.commit()
            
            logger.info(f"📚 添加监控: {actual_name} by {actual_author} (最新: {chapter_title})")
            return True
            
        except Exception as e:
            logger.error(f"📚 添加失败: {e}")
            return False
            
    async def remove_book(self, book_id: str) -> bool:
        """移除监控书籍"""
        try:
            await self.bot.db.execute(
                "UPDATE qidian_books SET enabled = 0 WHERE book_id = ?",
                (book_id,)
            )
            await self.bot.db.commit()
            
            logger.info(f"📚 移除监控: {book_id}")
            return True
            
        except Exception as e:
            logger.error(f"📚 移除失败: {e}")
            return False
            
    async def list_books(self) -> list:
        """列出所有监控书籍"""
        return await self.bot.db.fetch_all(
            "SELECT * FROM qidian_books ORDER BY created_at DESC"
        )
