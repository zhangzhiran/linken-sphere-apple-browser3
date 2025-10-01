#!/usr/bin/env python3
"""
URL屏蔽配置文件
定义需要屏蔽的URL模式，支持从 JSON 配置文件动态加载
"""

import json
from pathlib import Path
from typing import List

# 默认屏蔽的 URL 模式和关键词
DEFAULT_BLOCKED_URL_PATTERNS: List[str] = [
    # 搜索相关页面
    '/search',
    '/search/',
    'apple.com/jp/search',
]

DEFAULT_BLOCKED_KEYWORDS: List[str] = [
    'search',
]

CONFIG_FILE = Path(__file__).with_name('blocked_urls.json')

# 当前生效的屏蔽规则（在模块导入时尝试从配置文件加载）
BLOCKED_URL_PATTERNS: List[str] = DEFAULT_BLOCKED_URL_PATTERNS.copy()
BLOCKED_KEYWORDS: List[str] = DEFAULT_BLOCKED_KEYWORDS.copy()


def _normalize_entries(entries: List[str]) -> List[str]:
    """清理并标准化用户输入的屏蔽规则"""
    normalized = []
    for entry in entries or []:
        text = str(entry).strip()
        if text and text not in normalized:
            normalized.append(text)
    return normalized


def load_blocked_config() -> None:
    """从 JSON 文件加载屏蔽配置，如果不存在则写入默认配置"""
    global BLOCKED_URL_PATTERNS, BLOCKED_KEYWORDS

    try:
        with CONFIG_FILE.open('r', encoding='utf-8') as fh:
            data = json.load(fh)

        patterns = data.get('patterns')
        keywords = data.get('keywords')

        if isinstance(patterns, list):
            BLOCKED_URL_PATTERNS = _normalize_entries(patterns)
        if isinstance(keywords, list):
            BLOCKED_KEYWORDS = _normalize_entries(keywords)

    except FileNotFoundError:
        save_blocked_config(DEFAULT_BLOCKED_URL_PATTERNS, DEFAULT_BLOCKED_KEYWORDS)
    except Exception as exc:
        print(f"⚠️ 无法加载 blocked_urls.json: {exc}")


def save_blocked_config(patterns: List[str] = None, keywords: List[str] = None) -> None:
    """将当前的屏蔽配置保存到 JSON 文件"""
    data = {
        'patterns': _normalize_entries(patterns or BLOCKED_URL_PATTERNS),
        'keywords': _normalize_entries(keywords or BLOCKED_KEYWORDS),
    }

    try:
        CONFIG_FILE.write_text(
            json.dumps(data, indent=4, ensure_ascii=False),
            encoding='utf-8'
        )
    except Exception as exc:
        print(f"⚠️ 无法写入 blocked_urls.json: {exc}")


# 初始化：加载外部配置（如果存在）
load_blocked_config()


def is_url_blocked(url: str) -> bool:
    """
    检查 URL 是否应该被屏蔽

    Args:
        url: 要检查的 URL

    Returns:
        bool: True 表示应该屏蔽，False 表示允许访问
    """
    if not url:
        return True

    lowered = url.lower()

    for pattern in BLOCKED_URL_PATTERNS:
        if pattern.lower() in lowered:
            return True

    for keyword in BLOCKED_KEYWORDS:
        if keyword.lower() in lowered:
            return True

    return False


def get_blocked_patterns() -> List[str]:
    """返回当前屏蔽的 URL 模式列表的副本"""
    return BLOCKED_URL_PATTERNS.copy()


def get_blocked_keywords() -> List[str]:
    """返回当前屏蔽的关键词列表的副本"""
    return BLOCKED_KEYWORDS.copy()


def get_blocked_patterns_js() -> str:
    """返回用于注入 JavaScript 的屏蔽模式数组字符串"""
    patterns_js = [f"'{pattern}'" for pattern in BLOCKED_URL_PATTERNS]
    return '[' + ', '.join(patterns_js) + ']'


def filter_links(links):
    """
    过滤链接列表，移除被屏蔽的链接

    Args:
        links: 链接列表，每个元素应该有 'url' 字段

    Returns:
        list: 过滤后的链接列表
    """
    filtered = []
    blocked_count = 0

    for link in links:
        url = link.get('url', '') if isinstance(link, dict) else str(link)
        if is_url_blocked(url):
            blocked_count += 1
            continue
        filtered.append(link)

    if blocked_count > 0:
        print(f"🚫 已屏蔽 {blocked_count} 个不适合的链接")

    return filtered


if __name__ == '__main__':
    # 测试 URL 屏蔽功能
    test_urls = [
        'https://www.apple.com/jp/',
        'https://www.apple.com/jp/search',
        'https://www.apple.com/jp/search/',
        'https://www.apple.com/jp/iphone/',
        'https://www.apple.com/jp/mac/',
        'https://www.apple.com/jp/search?q=iphone',
    ]

    print('URL 屏蔽测试:')
    print('=' * 40)
    for url in test_urls:
        status = '🚫 屏蔽' if is_url_blocked(url) else '✅ 允许'
        print(f"{status}: {url}")

    print('\nJavaScript 屏蔽模式:')
    print(get_blocked_patterns_js())