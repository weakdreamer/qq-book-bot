#!/usr/bin/env python3
"""测试 RSSHub 获取起点更新"""
import urllib.request
import urllib.error
import ssl

# 忽略SSL证书验证（某些环境需要）
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

# 测试多个 RSSHub 实例
RSSHUB_INSTANCES = [
    "https://rsshub.app",
    "https://rsshub.rssforever.com",
    "https://hub.slarker.me",
]

BOOK_ID = "1209977"

def test_rsshub():
    for instance in RSSHUB_INSTANCES:
        url = f"{instance}/qidian/book/{BOOK_ID}"
        print(f"🔍 测试: {url}")
        
        try:
            req = urllib.request.Request(
                url,
                headers={
                    'User-Agent': 'Mozilla/5.0 (compatible; Bot/1.0)',
                    'Accept': 'application/rss+xml, application/xml, text/xml'
                }
            )
            
            with urllib.request.urlopen(req, timeout=15, context=ssl_context) as resp:
                content = resp.read().decode('utf-8')
                print(f"✅ 成功！获取到 {len(content)} 字符")
                
                # 简单解析
                if '<item>' in content:
                    import re
                    items = re.findall(r'<title><!\[CDATA\[(.*?)\]\]></title>', content)
                    print(f"📖 找到 {len(items)} 个章节")
                    if items[:3]:
                        print("最新章节:")
                        for i, title in enumerate(items[:3], 1):
                            print(f"  {i}. {title}")
                return content
                
        except urllib.error.HTTPError as e:
            print(f"❌ HTTP错误: {e.code}")
        except urllib.error.URLError as e:
            print(f"❌ URL错误: {e.reason}")
        except Exception as e:
            print(f"❌ 错误: {e}")
        
        print()
    
    print("❌ 所有RSSHub实例都失败")
    return None

if __name__ == "__main__":
    test_rsshub()
