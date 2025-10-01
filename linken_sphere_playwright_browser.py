#!/usr/bin/env python3
import asyncio, json, logging, random, time
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple
import requests
from playwright.async_api import async_playwright, Browser, Page, Playwright

# 屏蔽规则回退
try:
    from blocked_urls import get_blocked_patterns_js, filter_links
except ImportError:
    def get_blocked_patterns_js():
        return "['search','/search','/search/','apple.com/jp/search']"
    def filter_links(links):
        blocked = ['search']
        out = []
        for l in links:
            u = l.get('url','') if isinstance(l,dict) else str(l)
            if not any(p in u.lower() for p in blocked): out.append(l)
        return out

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s', handlers=[logging.FileHandler('linken_sphere_browser_log.txt', encoding='utf-8'), logging.StreamHandler()])
logger = logging.getLogger(__name__)


class LinkenSphereAppleBrowser:
    def __init__(self, browse_duration: int = 60, major_cycles: int = 3, max_retries: int = 3, retry_delay: int = 5, profile_uuid: Optional[str] = None, use_existing_session: bool = False, selected_session: Optional[dict] = None, favorites: Optional[List[str]] = None, favorites_output_dir: Optional[str] = None, allow_local_fallback: Optional[bool] = None, bookmarks_folder_name: Optional[str] = None):
        self.browse_duration = browse_duration
        self.major_cycles = major_cycles
        self.minor_cycles_per_major = 8
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        self.profile_uuid = profile_uuid
        self.use_existing_session = use_existing_session
        self.selected_session = selected_session
        self.favorites_to_apply = [str(u).strip() for u in (favorites or []) if str(u).strip()]
        self.favorites_output_dir = favorites_output_dir
        self.favorites_applied: List[str] = []
        if self.favorites_output_dir: self._persist_favorites_snapshot('assigned', applied=[])
        self.api_host, self.api_port = "127.0.0.1", 40080
        self.linken_api_url = f"http://{self.api_host}:{self.api_port}"
        self.base_url = "https://www.apple.com/jp/"
        self.session_data: Dict[str, Any] = {}
        self.available_links: List[Dict[str, str]] = []
        self.visited_links: set[str] = set()
        self.current_major_cycle = 0
        self.current_minor_cycle = 0
        self.retry_stats = {'total_retries': 0, 'successful_retries': 0, 'failed_operations': 0}
        # 当复用已有会话时，默认不允许本地回退；否则默认允许
        # 全局禁用回退到本地浏览器（可显式传入 True 放开，但默认严格禁止）
        self.allow_local_fallback = False if allow_local_fallback is None else bool(allow_local_fallback)
        self.stop_event = None
        self.pause_event = None
        self.thread_info = None
        self.gui_log_callback = None
        self.gui_update_callback = None
        self.allocated_debug_port: Optional[int] = None
        # 书签批量参数
        self.bookmarks_folder_name = bookmarks_folder_name
        logger.info("Linken Sphere Apple 浏览器初始化完成")

    async def retry_operation(self, desc: str, op: Callable[[], Awaitable[Any]], max_retries: Optional[int] = None, retry_delay: Optional[float] = None) -> Optional[Any]:
        attempts = (max_retries if max_retries is not None else self.max_retries) + 1
        delay = retry_delay if retry_delay is not None else self.retry_delay
        for i in range(1, attempts + 1):
            try:
                r = await op();
                if i > 1: self.retry_stats['successful_retries'] += 1
                return r
            except Exception as e:
                self.retry_stats['total_retries'] += 1
                logger.warning(f"{desc} 失败（{i}/{attempts}）：{e}")
                if i >= attempts:
                    self.retry_stats['failed_operations'] += 1
                    logger.error(f"{desc} 最终失败"); return None
                await asyncio.sleep(delay)

    async def safe_goto(self, page: Page, url: str, timeout: int = 30000) -> bool:
        if hasattr(self, 'should_skip_url') and callable(getattr(self, 'should_skip_url')):
            try:
                if self.should_skip_url(url):
                    logger.info(f"⛔ 屏蔽规则命中，跳过导航: {url}")
                    return False
            except Exception:
                pass
        async def _op():
            await page.goto(url, wait_until="domcontentloaded", timeout=timeout)
            await page.wait_for_load_state("networkidle", timeout=10000)
            return True
        return bool(await self.retry_operation(f"导航到 {url}", _op))

    async def safe_eval(self, page: Page, script: str, desc: str) -> Optional[Any]:
        async def _op(): return await page.evaluate(script)
        return await self.retry_operation(desc, _op)

    async def _scroll_to_bottom(self, page: Page) -> bool:
        pos, fails = 0, 0
        while True:
            if self.stop_event and getattr(self.stop_event, 'is_set', lambda: False)():
                if self.gui_log_callback: self.gui_log_callback("🛑 在滚动阶段收到停止信号")
                return False
            info = await self.safe_eval(page, "() => ({h: Math.max(document.body.scrollHeight,document.documentElement.scrollHeight), c: window.innerHeight})", "获取页面滚动信息")
            if not info or 'h' not in info or 'c' not in info:
                fails += 1
                if fails >= 3: return False
                await asyncio.sleep(2); continue
            fails = 0
            max_scroll = max(0, int(info['h']) - int(info['c']))
            if pos >= max_scroll: return True
            pos = min(pos + random.randint(100, 250), max_scroll)
            try: await page.evaluate("(y)=>window.scrollTo({top:y,behavior:'smooth'})", pos)
            except Exception: pass
            pause = random.uniform(0.5, 1.5); elapsed = 0.0
            while elapsed < pause:
                if self.stop_event and getattr(self.stop_event, 'is_set', lambda: False)(): return False
                s = min(0.2, pause - elapsed); await asyncio.sleep(s); elapsed += s
            if random.random() < 0.1:
                read = random.uniform(1.0, 3.0); elapsed = 0.0
                while elapsed < read:
                    if self.stop_event and getattr(self.stop_event, 'is_set', lambda: False)(): return False
                    s = min(0.2, read - elapsed); await asyncio.sleep(s); elapsed += s

    async def precise_browse_page(self, page: Page, duration: int) -> float:
        start = time.time(); await self._scroll_to_bottom(page)
        remain = max(0, duration - (time.time() - start)); t0 = time.time()
        while remain > 0:
            if self.stop_event and getattr(self.stop_event, 'is_set', lambda: False)(): break
            s = min(0.5, remain); await asyncio.sleep(s); remain -= s
        total = time.time() - start
        logger.info(f"页面浏览完成，实际总耗时: {total:.2f} 秒"); return total

    async def get_navigation_links(self, page: Page) -> List[Dict[str, str]]:
        js = "() => {const out=[];try{const seen=new Set();const push=(ns)=>ns.forEach(a=>{const h=a&&a.href?a.href:'';if(!h||h.includes('#')||!h.includes('apple.com/jp/'))return;if(seen.has(h))return;seen.add(h);out.push({url:h,text:(a.textContent||'').trim()});});push(document.querySelectorAll('nav a,.globalnav a,.ac-gn-link'));push(document.querySelectorAll('.tile a,.product-tile a,.hero a,a[href*=\"/jp/\"]'));return out;}catch(e){return []}}"
        links = await self.safe_eval(page, js, "获取页面导航链接")
        if not isinstance(links, list): return []
        uniq, seen = [], set()
        for l in links:
            u = l.get('url') if isinstance(l,dict) else None
            if not u or u in seen: continue
            seen.add(u); uniq.append({'url': u, 'text': l.get('text','') if isinstance(l,dict) else ''})
        links2 = filter_links(uniq)
        if hasattr(self, 'should_skip_url') and callable(getattr(self, 'should_skip_url')):
            links2 = [l for l in links2 if not self.should_skip_url(l.get('url',''))]
        return links2

    async def refresh_links(self, page: Page) -> bool:
        if not await self.safe_goto(page, self.base_url): return False
        self.visited_links.clear()
        self.available_links = await self.get_navigation_links(page)
        logger.info(f"重新获取到 {len(self.available_links)} 个可用链接"); return len(self.available_links) > 0

    async def browse_page(self, page: Page, url: str, duration: int) -> float:
        if not await self.safe_goto(page, url): await asyncio.sleep(duration); return float(duration)
        return await self.precise_browse_page(page, duration)

    def _persist_favorites_snapshot(self, status: str, applied: Optional[List[str]] = None) -> None:
        if not self.favorites_output_dir: return
        try:
            d = Path(self.favorites_output_dir); d.mkdir(parents=True, exist_ok=True)
            payload = {'status': status, 'thread': getattr(self, 'thread_identifier', None), 'assigned': self.favorites_to_apply, 'applied': applied if applied is not None else self.favorites_applied, 'timestamp': datetime.now().isoformat()}
            (d / 'favorites_status.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        except Exception as e:
            logger.warning(f"记录收藏夹状态失败: {e}")

    async def _apply_favorites_to_page(self, page: Page) -> None:
        if not self.favorites_to_apply: return
        try:
            res = await page.evaluate("(urls)=>{window.linkenSphereFavorites=window.linkenSphereFavorites||[];const added=[];urls.forEach(u=>{if(typeof u==='string'&&u&&!window.linkenSphereFavorites.includes(u)){window.linkenSphereFavorites.push(u);added.push(u);}});return {total:window.linkenSphereFavorites.length,added}}", self.favorites_to_apply)
            self.favorites_applied = list(res.get('added') or []) if isinstance(res, dict) else list(self.favorites_to_apply)
            msg = f"已注入 {len(self.favorites_applied)} 条收藏网址"; logger.info("⭐ "+msg)
            if self.gui_log_callback: self.gui_log_callback("⭐ "+msg)
            self._persist_favorites_snapshot('applied', applied=self.favorites_applied)
        except Exception as e:
            logger.error(f"无法注入收藏夹: {e}");
            if self.gui_log_callback: self.gui_log_callback(f"⚠️ 收藏夹注入失败: {e}")
            self._persist_favorites_snapshot('failed', applied=[])

    async def _ensure_bookmarks_bar_visible(self, page: Page) -> None:
        """尝试显示书签栏（Windows/Linux: Ctrl+Shift+B, macOS: Meta+Shift+B）。"""
        try:
            # 默认用 Ctrl+Shift+B；若失败可按需改为 Meta
            await page.keyboard.press("Control+Shift+B")
            await asyncio.sleep(0.2)
        except Exception:
            try:
                await page.keyboard.press("Meta+Shift+B")
                await asyncio.sleep(0.2)
            except Exception:
                pass

    async def _add_bookmarks_via_shortcuts(self, context, urls: List[str], per_url_wait: float = 0.6) -> int:
        """通过快捷键把若干 URL 真正保存为浏览器书签。
        步骤：打开新标签 -> 访问 URL -> Ctrl+D -> Enter -> 关闭标签。
        返回成功添加数量。
        """
        if not urls:
            return 0
        success = 0
        def _norm(u: str) -> str:
            u = (u or '').strip()
            if not u:
                return u
            if u.startswith(('http://', 'https://')):
                return u
            # 统一补 https://
            return f"https://{u}"

        for url in urls:
            try:
                p = await context.new_page()
                target = _norm(url)
                ok = await self.safe_goto(p, target)
                if not ok:
                    await p.close()
                    continue
                await asyncio.sleep(per_url_wait)
                # 添加书签（Win/Linux）
                try:
                    await p.keyboard.press("Control+D")
                except Exception:
                    # macOS
                    await p.keyboard.press("Meta+D")
                await asyncio.sleep(0.3)
                await p.keyboard.press("Enter")
                await asyncio.sleep(0.2)
                success += 1
            except Exception as e:
                logger.warning(f"添加书签失败 {url}: {e}")
            finally:
                try:
                    await p.close()
                except Exception:
                    pass
        return success

    async def _try_extension_bookmarks(self, page: Page, urls: List[str], folder_name: Optional[str]) -> Optional[int]:
        """尝试通过“LS Bookmark Helper”扩展添加书签。
        机制：content.js 监听 window.postMessage，将 {type:'ADD_BOOKMARKS'} 转发给后台，后台使用 chrome.bookmarks API 落盘。
        返回添加数量；若扩展不可用或失败，返回 None。
        """
        if not urls:
            return 0
        folder = folder_name or "Auto Bookmarks"
        try:
            # 等待扩展响应：通过 content script 回发 __lsbmAck
            import random
            token = f"t{int(time.time()*1000)}_{random.randint(1000,9999)}"
            result = await page.evaluate(
                """
                (payload) => new Promise((resolve) => {
                    const token = payload.token;
                    function onMsg(ev){
                        try{
                            const d = ev.data;
                            if(d && d.__lsbmAck === true && d.token === token){
                                window.removeEventListener('message', onMsg);
                                resolve(d.resp || {ok:false});
                            }
                        }catch(e){/*noop*/}
                    }
                    window.addEventListener('message', onMsg);
                    try{ window.postMessage(payload, '*'); }catch(e){}
                    setTimeout(()=>{ try{ window.removeEventListener('message', onMsg);}catch(_){}; resolve({ok:false, timeout:true}); }, 4000);
                })
                """,
                {"__lsbm": True, "type": "ADD_BOOKMARKS", "urls": urls, "folderName": folder, "token": token}
            )
            if isinstance(result, dict) and result.get('ok'):
                added = int(result.get('added') or 0)
                return added
            return None
        except Exception:
            return None

    async def _batch_add_bookmarks(self, context, urls: List[str], batch_size: int = 10, folder_name: Optional[str] = None) -> int:
        """批量添加书签：分批打开多个标签，然后使用 Ctrl+Shift+D 一次性“为所有标签页添加书签”。
        - 不强制等待页面加载完成，尽量使用 wait_until='commit'，无法提交也无妨。
        - 添加后关闭新建的标签，不影响当前窗口。
        返回成功批次数量（近似为添加的 URL 数）。
        """
        if not urls:
            return 0

        def _norm(u: str) -> str:
            u = (u or '').strip()
            if not u:
                return u
            if u.startswith(('http://', 'https://')):
                return u
            return f"https://{u}"

        from datetime import datetime as _dt
        total_added = 0
        if not folder_name:
            folder_name = f"Auto Bookmarks {_dt.now().strftime('%Y%m%d_%H%M%S')}"
        urls = [_norm(u) for u in urls if u and isinstance(u, str)]

        # 基线：当前已有页面集合，便于后续只关闭新增的标签
        baseline = set(context.pages)

        for i in range(0, len(urls), batch_size):
            group = urls[i:i + batch_size]
            new_pages: List[Page] = []
            try:
                # 打开一批新标签
                for u in group:
                    try:
                        p = await context.new_page()
                        new_pages.append(p)
                        try:
                            await p.goto(u, wait_until="commit", timeout=7000)
                        except Exception:
                            # 即使提交失败也不影响书签添加
                            pass
                    except Exception as e:
                        logger.warning(f"打开标签失败 {u}: {e}")

                # 聚焦最后一个新建标签，执行“为所有标签页添加书签”
                target_page = new_pages[-1] if new_pages else (context.pages[-1] if context.pages else None)
                if target_page:
                    try:
                        await target_page.bring_to_front()
                    except Exception:
                        pass
                    try:
                        await target_page.keyboard.press("Control+Shift+D")
                    except Exception:
                        try:
                            await target_page.keyboard.press("Meta+Shift+D")
                        except Exception:
                            pass
                    # 输入文件夹名称并回车保存；Chrome 通常默认保存到“书签栏”
                    await asyncio.sleep(0.35)
                    try:
                        await target_page.keyboard.type(folder_name)
                    except Exception:
                        pass
                    try:
                        await target_page.keyboard.press("Enter")
                    except Exception:
                        pass
                    await asyncio.sleep(0.25)
                    total_added += len(group)
            finally:
                # 只关闭本批新增的页面
                for p in list(context.pages):
                    if p not in baseline:
                        try:
                            await p.close()
                        except Exception:
                            pass
            await asyncio.sleep(0.1)

        return total_added


    async def _connect_via_debug_ports(self, pw: Playwright, ports: List[int]) -> Tuple[Optional[Browser], Optional[int]]:
        for port in ports:
            try:
                endpoint = f"http://127.0.0.1:{port}"
                logger.info(f"尝试连接 Linken Sphere CDP: {endpoint}")
                b = await pw.chromium.connect_over_cdp(endpoint)
                logger.info(f"已连接到 CDP 端口 {port}")
                return b, port
            except Exception as e:
                logger.warning(f"连接 {port} 失败: {e}")
        return None, None

    async def connect_to_running_session(self, pw: Playwright) -> Tuple[Optional[Browser], Optional[int]]:
        if not self.allocated_debug_port:
            logger.error("未指定调试端口（allocated_debug_port）")
            return None, None
        return await self._connect_via_debug_ports(pw, [self.allocated_debug_port])

    def get_linken_sphere_profiles(self) -> List[Dict[str, Any]]:
        try:
            r = requests.get(f"http://127.0.0.1:40080/profiles", timeout=3); return r.json() if r.ok else []
        except Exception:
            return []

    def start_linken_sphere_session(self, profile_uuid: str, debug_port: int) -> Optional[Dict[str, Any]]:
        try:
            r = requests.post(f"http://127.0.0.1:40080/profiles/start", json={"uuid": profile_uuid, "debug_port": debug_port}, timeout=5); return r.json() if r.ok else None
        except Exception:
            return None

    async def run(self) -> bool:
        total = self.major_cycles * self.minor_cycles_per_major
        logger.info(f"总页面访问次数: {total}，使用现有会话: {self.use_existing_session}")
        pw: Optional[Playwright] = None; browser: Optional[Browser] = None
        try:
            pw = await async_playwright().start()
            if self.use_existing_session:
                browser, _ = await self.connect_to_running_session(pw)
            else:
                profs = self.get_linken_sphere_profiles()
                if profs:
                    p = None
                    if self.profile_uuid:
                        for it in profs:
                            if it.get('uuid') == self.profile_uuid: p = it; break
                    else:
                        p = profs[0]
                    if p:
                        dp = self.allocated_debug_port or 12345
                        self.session_data = self.start_linken_sphere_session(p.get('uuid',''), dp) or {}
                        browser, _ = await self._connect_via_debug_ports(pw, [dp])
            if not browser:
                logger.error("未能连接到 Linken Sphere，已禁止回退到本地浏览器。任务终止。")
                return False
            ctx = browser.contexts[0] if browser.contexts else await browser.new_context(viewport={"width":1920,"height":1080})
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()

            # 仅通过扩展方式添加书签
            if self.favorites_to_apply:
                added = await self._try_extension_bookmarks(page, self.favorites_to_apply, self.bookmarks_folder_name)
                if added and added > 0:
                    logger.info(f"✅ 已添加 {added} 个书签到浏览器（扩展）")
                    if self.gui_log_callback:
                        self.gui_log_callback(f"✅ 已添加 {added} 个书签到浏览器（扩展）")
                else:
                    logger.error("❌ 书签扩展未响应或失败，未添加书签")
            for M in range(self.major_cycles):
                if self.stop_event and getattr(self.stop_event, 'is_set', lambda: False)():
                    if self.gui_log_callback: self.gui_log_callback("🛑 收到停止信号，正在退出..."); break
                self.current_major_cycle = M+1
                ok = await self.refresh_links(page); await self._apply_favorites_to_page(page)
                if not ok: continue
                for m in range(self.minor_cycles_per_major):
                    if self.stop_event and getattr(self.stop_event, 'is_set', lambda: False)(): break
                    if self.pause_event and not self.pause_event.is_set():
                        if self.thread_info is not None: self.thread_info['status']='paused'
                        if self.gui_log_callback: self.gui_log_callback("⏸️ 已暂停，等待恢复信号...")
                        if self.gui_update_callback: self.gui_update_callback()
                        while self.pause_event and not self.pause_event.is_set():
                            if self.stop_event and getattr(self.stop_event, 'is_set', lambda: False)(): return True
                            await asyncio.sleep(0.5)
                        if self.thread_info is not None: self.thread_info['status']='running'
                        if self.gui_log_callback: self.gui_log_callback("▶️ 已恢复运行")
                        if self.gui_update_callback: self.gui_update_callback()
                    self.current_minor_cycle = m+1
                    n = M*self.minor_cycles_per_major + m + 1
                    if self.gui_log_callback: self.gui_log_callback(f"📄 正在浏览第 {n}/{total} 页")
                    cand = [l for l in self.available_links if l['url'] not in self.visited_links]
                    if hasattr(self, 'should_skip_url') and callable(getattr(self, 'should_skip_url')):
                        cand = [l for l in cand if not self.should_skip_url(l.get('url',''))]
                    if not cand:
                        self.visited_links.clear(); cand = self.available_links[:]
                        if hasattr(self, 'should_skip_url') and callable(getattr(self, 'should_skip_url')):
                            cand = [l for l in cand if not self.should_skip_url(l.get('url',''))]
                    if cand:
                        ln = random.choice(cand); self.visited_links.add(ln['url'])
                        await self.browse_page(page, ln['url'], self.browse_duration)
                    else:
                        await self.browse_page(page, self.base_url, self.browse_duration)
            logger.info("🎉 所有浏览循环完成！"); self._persist_favorites_snapshot('completed', applied=self.favorites_applied)
            logger.info(f"📊 重试统计：total={self.retry_stats['total_retries']}, ok={self.retry_stats['successful_retries']}, failed={self.retry_stats['failed_operations']}")
            return True
        except Exception as e:
            logger.error(f"运行出错: {e}"); self._persist_favorites_snapshot('error', applied=self.favorites_applied); return False
        finally:
            try:
                if browser: await browser.close()
            finally:
                if pw: await pw.stop()


async def main() -> bool:
    print("🍎 Linken Sphere + Apple Japan 自动化浏览器")
    browser = LinkenSphereAppleBrowser(browse_duration=60, major_cycles=3, max_retries=3, retry_delay=5)
    ok = await browser.run()
    if not ok: print("❌ 自动化浏览失败，请检查 Linken Sphere 或查看日志")
    return ok


if __name__ == "__main__":
    asyncio.run(main())
