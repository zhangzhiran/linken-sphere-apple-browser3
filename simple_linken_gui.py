#!/usr/bin/env python3
"""
Linken Sphere Apple Browser - 简化GUI界面
紧凑、简洁、功能完整的用户界面

更新说明（2025-10-01）：
- 新增：屏蔽网址功能入口（启用开关、快速添加、刷新规则），并对运行线程即时生效
- 新增：把规则广播到所有浏览器实例；每个新启动的浏览器也会自动套用
- 优化：会话选择器已支持多选并发，保留并增强交互提示
- 优化：统一软件图标，主窗与所有弹窗复用 app_icon.ico
"""

import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import threading
import asyncio
import random
import json
import os
import sys
import platform
from datetime import datetime
import re  # 新增：用于编译屏蔽规则的正则

# 尝试导入主程序
try:
    from linken_sphere_playwright_browser import LinkenSphereAppleBrowser
except ImportError:
    LinkenSphereAppleBrowser = None

try:
    import blocked_urls
except ImportError:
    blocked_urls = None


DEFAULT_FAVORITES_URLS = [
    'pixiv.net',
    'washingtonpost.com',
    'hamusoku.com',
    'antenam.jp',
    'twivideo.net',
    'onelink.me',
    '5ch.net',
    'asayamind.com',
    'togetter.com',
    'yaraon-blog.com',
    'bbc.co.uk',
    'rakuten.co.jp',
    'taboolanews.com',
    'trend-at-tv.com',
    'thetimes.co.uk',
    'kalerkantho.com',
    'nhl.com',
    'forbes.com',
    'amazon.co.jp',
    'fsight.jp',
    'inutomo11.com',
    'the-liberty.com',
    'appmedia.jp',
    'hotpepper.jp',
    'express.co.uk',
    'cookpad.com',
    'girlschannel.net',
    'ameblo.jp',
    'matomeantena.com',
    'goo.ne.jp',
    'mirror.co.uk',
    'blogcms.jp',
    'gegelog.com',
    'suki-kira.com',
    'kagoshimaniax.com',
    'kaigai-antenna.com',
    'dailywire.com',
    'uol.com.br',
    'as.com',
    'basketball-reference.com',
    'higashiku-hanabi.com',
    'cnn.com',
    'mynavi.jp',
    'alfalfalfa.com',
]

class SimpleLinkenGUI:
    def __init__(self):
        self.root = tk.Tk()
        self.setup_window()
        
        # 配置
        self.config = {
            'browse_duration': 60,
            'major_cycles': 3,
            'minor_cycles_per_major': 8,
            'max_retries': 3,
            'linken_api_port': 36555,
            'debug_port': 12345,
            'max_threads': 2,
            'block_enabled': True,     # 新增：屏蔽开关
            'favorites_enabled': True,
            'favorites_min': 5,
            'favorites_max': 10,
            'favorites_urls': list(DEFAULT_FAVORITES_URLS),
            # 仅保留扩展添加方式
            'bookmarks_folder_name': '',     # 自定义文件夹名（可选）
        }
        
        # 状态
        self.browser_threads = {}
        self.thread_counter = 0
        self.is_running = False
        self.selected_sessions = []  # 用户选择的特定会话
        self.available_profiles = []  # 可用的配置文件列表
        self.used_profiles = set()    # 已使用的配置文件UUID

        # 多线程资源管理
        self.used_debug_ports = set()  # 已使用的调试端口
        self.resource_lock = threading.Lock()  # 资源分配锁

        # 屏蔽规则缓存（即时匹配）
        self.blocked_patterns_cache = []
        self.blocked_compiled_cache = []
        
        self.favorites_manager_window = None
        self.config['favorites_urls'] = [str(url).strip() for url in self.config.get('favorites_urls', DEFAULT_FAVORITES_URLS) if str(url).strip()]
        
        self.create_widgets()
        self.load_config()
        self.refresh_profiles()  # 获取可用的配置文件
        self.refresh_blocked_cache()  # 启动时加载屏蔽规则缓存
    
    def setup_window(self):
        """设置主窗口"""
        self.root.title("Linken Sphere Apple Browser")
        self.root.geometry("700x550")
        self.root.configure(bg='#2c2c2c')
        self.root.resizable(True, True)
        self.root.minsize(600, 400)
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

        # 设置应用图标（统一一个）
        self.set_application_icon()

    def set_application_icon(self):
        """设置主窗口图标，只保留一个 ICO 文件"""
        try:
            if getattr(sys, 'frozen', False):
                app_dir = os.path.dirname(sys.executable)
            else:
                app_dir = os.path.dirname(os.path.abspath(__file__))

            icon_path = os.path.join(app_dir, 'app_icon.ico')
            if os.path.exists(icon_path):
                try:
                    self.root.iconbitmap(icon_path)
                    self.icon_path = icon_path
                except Exception as exc:
                    print(f'设置窗口图标失败: {exc}')
                    self.icon_path = None
            else:
                print(f'未找到 app_icon.ico: {icon_path}')
                self.icon_path = None
        except Exception as exc:
            print(f'设置窗口图标时出现异常: {exc}')
            self.icon_path = None

    def create_widgets(self):
        """创建GUI组件"""
        # 主框架
        main_frame = tk.Frame(self.root, bg='#2c2c2c')
        main_frame.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # 标题
        title_label = tk.Label(main_frame, text="Linken Sphere Apple Browser", 
                              bg='#2c2c2c', fg='white', font=('Arial', 14, 'bold'))
        title_label.pack(pady=(0, 15))
        
        # 配置区域
        self.create_config_section(main_frame)
        
        # 控制区域
        self.create_control_section(main_frame)
        
        # 状态区域
        self.create_status_section(main_frame)
        
        # 日志区域
        self.create_log_section(main_frame)
    
    def create_config_section(self, parent):
        """创建配置区域"""
        config_frame = tk.LabelFrame(parent, text="⚙️ 配置", bg='#2c2c2c', fg='white', font=('Arial', 10, 'bold'))
        config_frame.pack(fill=tk.X, pady=(0, 10))
        
        # 配置变量
        self.browse_duration_var = tk.StringVar(value=str(self.config['browse_duration']))
        self.major_cycles_var = tk.StringVar(value=str(self.config['major_cycles']))
        self.minor_cycles_var = tk.StringVar(value=str(self.config['minor_cycles_per_major']))
        self.max_threads_var = tk.StringVar(value=str(self.config['max_threads']))
        self.debug_port_var = tk.StringVar(value=str(self.config['debug_port']))
        
        # 第一行：基本配置
        row1 = tk.Frame(config_frame, bg='#2c2c2c')
        row1.pack(fill=tk.X, padx=10, pady=5)
        
        tk.Label(row1, text="浏览时长(秒):", bg='#2c2c2c', fg='white').pack(side=tk.LEFT)
        tk.Entry(row1, textvariable=self.browse_duration_var, width=8, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(5, 15))
        
        tk.Label(row1, text="大循环:", bg='#2c2c2c', fg='white').pack(side=tk.LEFT)
        tk.Entry(row1, textvariable=self.major_cycles_var, width=5, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(5, 15))
        
        tk.Label(row1, text="小循环:", bg='#2c2c2c', fg='white').pack(side=tk.LEFT)
        tk.Entry(row1, textvariable=self.minor_cycles_var, width=5, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(5, 15))
        
        tk.Label(row1, text="线程数:", bg='#2c2c2c', fg='white').pack(side=tk.LEFT)
        tk.Entry(row1, textvariable=self.max_threads_var, width=5, bg='#404040', fg='white').pack(side=tk.LEFT, padx=5)

        # 第二行：高级选项
        row2 = tk.Frame(config_frame, bg='#2c2c2c')
        row2.pack(fill=tk.X, padx=10, pady=5)

        self.selected_sessions_var = tk.StringVar(value="未选择会话")
        self.selected_sessions_label = tk.Label(
            row2,
            textvariable=self.selected_sessions_var,
            bg='#2c2c2c',
            fg='#c3e0ff',
            font=('Arial', 9),
            anchor='w'
        )
        self.selected_sessions_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        # 刷新会话状态按钮
        self.refresh_sessions_btn = tk.Button(
            row2,
            text="🔄 刷新会话状态",
            command=self.refresh_session_status,
            bg="#1e3a8a",
            fg="white",
            font=("Arial", 9),
            relief=tk.RAISED,
            bd=1,
            cursor="hand2"
        )
        self.refresh_sessions_btn.pack(side=tk.RIGHT, padx=(5, 0))

        # 会话选择按钮
        self.select_session_btn = tk.Button(
            row2,
            text="🎯 选择会话",
            command=self.show_session_selector,
            bg="#6f42c1",
            fg="white",
            font=("Arial", 9),
            relief=tk.RAISED,
            bd=1,
            cursor="hand2"
        )
        self.select_session_btn.pack(side=tk.RIGHT, padx=(5, 0))

        # 第三行：调试端口配置
        row3 = tk.Frame(config_frame, bg='#2c2c2c')
        row3.pack(fill=tk.X, padx=10, pady=5)

        tk.Label(row3, text="调试端口:", bg='#2c2c2c', fg='white').pack(side=tk.LEFT)
        tk.Entry(row3, textvariable=self.debug_port_var, width=8, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(5, 15))

        # 调试端口说明
        tk.Label(row3, text="(启动会话时使用的调试端口)", bg='#2c2c2c', fg='#888888', font=('Arial', 8)).pack(side=tk.LEFT, padx=(10, 0))

        # 第四行：屏蔽网址管理（新增：启用开关 + 快速添加 + 刷新）
        row4 = tk.Frame(config_frame, bg='#2c2c2c')
        row4.pack(fill=tk.X, padx=10, pady=5)

        tk.Label(row4, text='屏蔽网址管理:', bg='#2c2c2c', fg='white').pack(side=tk.LEFT)

        # 新增：启用屏蔽开关
        self.block_enabled_var = tk.BooleanVar(value=bool(self.config.get('block_enabled', True)))
        def on_block_toggle():
            self.config['block_enabled'] = bool(self.block_enabled_var.get())
            self.update_threads_block_rules()
        tk.Checkbutton(
            row4, text='启用屏蔽', variable=self.block_enabled_var,
            command=on_block_toggle, bg='#2c2c2c', fg='white', selectcolor='#404040'
        ).pack(side=tk.LEFT, padx=(10, 0))

        # 管理屏蔽列表弹窗
        tk.Button(
            row4,
            text='🚫 管理屏蔽列表',
            command=self.open_blocked_urls_manager,
            bg='#ff4d4f',
            fg='white',
            font=('Arial', 9, 'bold'),
            relief=tk.RAISED,
            bd=1,
            cursor='hand2'
        ).pack(side=tk.LEFT, padx=(10, 0))

        # 快速添加一条规则（无需进入管理窗口）
        self.quick_block_var = tk.StringVar()
        tk.Entry(row4, textvariable=self.quick_block_var, width=24, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(10, 0))
        def quick_add_block_pattern():
            if 'blocked_urls' not in globals() or blocked_urls is None:
                messagebox.showerror('错误', '未找到 blocked_urls 模块，无法添加规则')
                return
            pat = (self.quick_block_var.get() or '').strip()
            if not pat:
                messagebox.showwarning('提示', '请输入要屏蔽的模式（支持部分匹配、* 和 ?）')
                return
            patterns = self.load_blocked_patterns_global()
            if any(pat.lower() == str(x).lower() for x in patterns):
                messagebox.showinfo('提示', '该模式已存在')
                return
            patterns.append(pat)
            try:
                blocked_urls.BLOCKED_URL_PATTERNS = patterns
                keywords = list(getattr(blocked_urls, 'BLOCKED_KEYWORDS', []))
                if hasattr(blocked_urls, 'save_blocked_config'):
                    blocked_urls.save_blocked_config(patterns, keywords)
                self.quick_block_var.set('')
                self.refresh_blocked_cache()  # 立刻刷新并广播
                self.log_message(f'➕ 已添加屏蔽规则: {pat}')
            except Exception as e:
                messagebox.showerror('错误', f'添加失败: {e}')
        tk.Button(row4, text='➕ 快速添加', command=quick_add_block_pattern,
                  bg='#1e90ff', fg='white', font=('Arial', 9)).pack(side=tk.LEFT, padx=(6, 0))

        tk.Button(row4, text='🔄 刷新规则', command=self.refresh_blocked_cache,
                  bg='#6b7280', fg='white', font=('Arial', 9)).pack(side=tk.LEFT, padx=(6, 0))


        # 收藏夹/书签配置
        row5 = tk.Frame(config_frame, bg='#2c2c2c')
        row5.pack(fill=tk.X, padx=10, pady=5)

        tk.Label(row5, text='书签:', bg='#2c2c2c', fg='white').pack(side=tk.LEFT)

        self.favorites_enabled_var = tk.BooleanVar(value=bool(self.config.get('favorites_enabled', True)))

        def on_favorites_toggle():
            self.config['favorites_enabled'] = bool(self.favorites_enabled_var.get())

        tk.Checkbutton(
            row5, text='启用书签', variable=self.favorites_enabled_var,
            command=on_favorites_toggle, bg='#2c2c2c', fg='white', selectcolor='#404040'
        ).pack(side=tk.LEFT, padx=(10, 0))

        tk.Label(row5, text='每线程注入数量:', bg='#2c2c2c', fg='white').pack(side=tk.LEFT, padx=(12, 0))

        self.favorites_min_var = tk.StringVar(value=str(self.config.get('favorites_min', 5)))
        tk.Spinbox(row5, from_=1, to=99, textvariable=self.favorites_min_var, width=4,
                  bg='#404040', fg='white').pack(side=tk.LEFT, padx=(6, 0))

        tk.Label(row5, text='~', bg='#2c2c2c', fg='white').pack(side=tk.LEFT, padx=(4, 4))

        self.favorites_max_var = tk.StringVar(value=str(self.config.get('favorites_max', 10)))
        tk.Spinbox(row5, from_=1, to=99, textvariable=self.favorites_max_var, width=4,
                  bg='#404040', fg='white').pack(side=tk.LEFT)

        # 仅使用扩展添加书签（不提供快捷键方式的开关）

        tk.Button(
            row5,
            text='⭐ 管理书签列表',
            command=self.open_favorites_manager,
            bg='#f59e0b',
            fg='black',
            font=('Arial', 9, 'bold'),
            relief=tk.RAISED,
            bd=1,
            cursor='hand2'
        ).pack(side=tk.RIGHT)

        # 文件夹名（可选）
        row5b = tk.Frame(config_frame, bg='#2c2c2c')
        row5b.pack(fill=tk.X, padx=10, pady=(0,5))
        tk.Label(row5b, text=' 文件夹名:', bg='#2c2c2c', fg='white').pack(side=tk.LEFT, padx=(0,0))
        self.bookmarks_folder_name_var = tk.StringVar(value=str(self.config.get('bookmarks_folder_name', '')))
        tk.Entry(row5b, textvariable=self.bookmarks_folder_name_var, width=22, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(6,0))

        # 配置按钮
        button_row = tk.Frame(config_frame, bg='#2c2c2c')
        button_row.pack(fill=tk.X, padx=10, pady=5)
        
        tk.Button(button_row, text="💾 保存", command=self.save_config, 
                 bg='#0d7377', fg='white', font=('Arial', 9)).pack(side=tk.LEFT, padx=2)
        tk.Button(button_row, text="📁 导入", command=self.import_config, 
                 bg='#0d7377', fg='white', font=('Arial', 9)).pack(side=tk.LEFT, padx=2)
        tk.Button(button_row, text="📤 导出", command=self.export_config, 
                 bg='#0d7377', fg='white', font=('Arial', 9)).pack(side=tk.LEFT, padx=2)
    
    def create_control_section(self, parent):
        """创建控制区域"""
        control_frame = tk.LabelFrame(parent, text="🎮 控制", bg='#2c2c2c', fg='white', font=('Arial', 10, 'bold'))
        control_frame.pack(fill=tk.X, pady=(0, 10))
        
        button_frame = tk.Frame(control_frame, bg='#2c2c2c')
        button_frame.pack(fill=tk.X, padx=10, pady=10)
        
        # 主要控制按钮
        self.start_button = tk.Button(button_frame, text="🚀 开始", command=self.start_automation,
                                     bg='#28a745', fg='white', font=('Arial', 10, 'bold'), width=8)
        self.start_button.pack(side=tk.LEFT, padx=5)
        
        self.stop_button = tk.Button(button_frame, text="⏹️ 停止", command=self.stop_all_automation,
                                    bg='#dc3545', fg='white', font=('Arial', 10, 'bold'), width=8)
        self.stop_button.pack(side=tk.LEFT, padx=5)
        
        self.new_thread_button = tk.Button(button_frame, text="➕ 新线程", command=self.create_new_thread,
                                          bg='#17a2b8', fg='white', font=('Arial', 10, 'bold'), width=8)
        self.new_thread_button.pack(side=tk.LEFT, padx=5)
        
        tk.Button(button_frame, text="🗑️ 清理", command=self.cleanup_finished_threads,
                 bg='#6c757d', fg='white', font=('Arial', 10, 'bold'), width=8).pack(side=tk.LEFT, padx=5)

        # 已移除“测试添加书签”按钮，统一使用扩展在正常运行时写入
    
    def create_status_section(self, parent):
        """创建状态区域"""
        status_frame = tk.LabelFrame(parent, text="📊 状态", bg='#2c2c2c', fg='white', font=('Arial', 10, 'bold'))
        status_frame.pack(fill=tk.X, pady=(0, 10))
        
        status_content = tk.Frame(status_frame, bg='#2c2c2c')
        status_content.pack(fill=tk.X, padx=10, pady=5)
        
        # 状态标签
        self.status_label = tk.Label(status_content, text="状态: 就绪", bg='#2c2c2c', fg='#28a745', font=('Arial', 10))
        self.status_label.pack(side=tk.LEFT)
        
        self.threads_label = tk.Label(status_content, text="线程: 0/2", bg='#2c2c2c', fg='#17a2b8', font=('Arial', 10))
        self.threads_label.pack(side=tk.RIGHT)
        
        # 线程列表框架
        thread_list_frame = tk.Frame(status_frame, bg='#2c2c2c')
        thread_list_frame.pack(fill=tk.X, padx=10, pady=(0, 5))

        # 线程列表
        self.thread_listbox = tk.Listbox(thread_list_frame, height=3, bg='#404040', fg='white',
                                        selectbackground='#0d7377', font=('Consolas', 9))
        self.thread_listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # 线程控制按钮
        thread_control_frame = tk.Frame(thread_list_frame, bg='#2c2c2c')
        thread_control_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=(5, 0))

        tk.Button(thread_control_frame, text="⏸️", command=self.pause_selected_thread,
                 bg='#ffc107', fg='black', font=('Arial', 8), width=3).pack(pady=1)
        tk.Button(thread_control_frame, text="▶️", command=self.resume_selected_thread,
                 bg='#28a745', fg='white', font=('Arial', 8), width=3).pack(pady=1)
        tk.Button(thread_control_frame, text="⏹️", command=self.stop_selected_thread,
                 bg='#dc3545', fg='white', font=('Arial', 8), width=3).pack(pady=1)
    
    def create_log_section(self, parent):
        """创建日志区域"""
        log_frame = tk.LabelFrame(parent, text="📝 日志", bg='#2c2c2c', fg='white', font=('Arial', 10, 'bold'))
        log_frame.pack(fill=tk.BOTH, expand=True)
        
        # 日志控制
        log_control = tk.Frame(log_frame, bg='#2c2c2c')
        log_control.pack(fill=tk.X, padx=5, pady=2)
        
        tk.Button(log_control, text="🗑️ 清空", command=self.clear_logs, 
                 bg='#6c757d', fg='white', font=('Arial', 8)).pack(side=tk.LEFT, padx=2)
        tk.Button(log_control, text="💾 保存", command=self.save_logs, 
                 bg='#6c757d', fg='white', font=('Arial', 8)).pack(side=tk.LEFT, padx=2)
        
        # 日志文本
        self.log_text = scrolledtext.ScrolledText(log_frame, height=8, bg='#1e1e1e', fg='#00ff00',
                                                 font=('Consolas', 9), wrap=tk.WORD)
        self.log_text.pack(fill=tk.BOTH, expand=True, padx=5, pady=(2, 5))
    
    def load_config(self):
        """加载配置"""
        try:
            if os.path.exists("linken_sphere_config.json"):
                with open("linken_sphere_config.json", 'r', encoding='utf-8') as f:
                    saved_config = json.load(f)
                    self.config.update(saved_config)

                    self.config['favorites_urls'] = self._sanitize_favorites_list(self.config.get('favorites_urls', []))
                    self.config['favorites_min'] = self._safe_int(self.config.get('favorites_min', 5), 5)
                    self.config['favorites_max'] = self._safe_int(self.config.get('favorites_max', 10), 10)
                    if self.config['favorites_min'] < 1:
                        self.config['favorites_min'] = 1
                    if self.config['favorites_max'] < self.config['favorites_min']:
                        self.config['favorites_max'] = self.config['favorites_min']
                    # 仅保留扩展方式；兼容旧配置字段但不再使用
                    self.config.pop('bookmarks_batch_to_bar', None)
                    self.config['bookmarks_folder_name'] = str(self.config.get('bookmarks_folder_name', ''))


                # 更新GUI
                self.browse_duration_var.set(str(self.config['browse_duration']))
                self.major_cycles_var.set(str(self.config['major_cycles']))
                self.minor_cycles_var.set(str(self.config['minor_cycles_per_major']))
                self.max_threads_var.set(str(self.config['max_threads']))
                self.debug_port_var.set(str(self.config.get('debug_port', 12345)))
                # 新增：屏蔽开关
                if hasattr(self, 'block_enabled_var'):
                    self.block_enabled_var.set(bool(self.config.get('block_enabled', True)))
                if hasattr(self, 'favorites_enabled_var'):
                    self.favorites_enabled_var.set(bool(self.config.get('favorites_enabled', True)))
                # 无快捷键方式的 GUI 控件
                if hasattr(self, 'favorites_min_var'):
                    self.favorites_min_var.set(str(self.config.get('favorites_min', 5)))
                if hasattr(self, 'favorites_max_var'):
                    self.favorites_max_var.set(str(self.config.get('favorites_max', 10)))
                if hasattr(self, 'bookmarks_batch_to_bar_var'):
                    self.bookmarks_batch_to_bar_var.set(bool(self.config.get('bookmarks_batch_to_bar', True)))
                if hasattr(self, 'bookmarks_folder_name_var'):
                    self.bookmarks_folder_name_var.set(str(self.config.get('bookmarks_folder_name', '')))



                self.log_message("✅ 配置已加载")
        except Exception as e:
            self.log_message(f"⚠️ 加载配置失败: {e}")

    # ====== 屏蔽规则：加载/编译/判断/广播 ======
    def load_blocked_patterns_global(self):
        """加载 blocked_urls 模块中的规则列表（若模块缺失则返回空列表）"""
        try:
            if 'blocked_urls' in globals() and blocked_urls is not None:
                if hasattr(blocked_urls, 'get_blocked_patterns'):
                    return list(blocked_urls.get_blocked_patterns())
                return list(getattr(blocked_urls, 'BLOCKED_URL_PATTERNS', []))
        except Exception as e:
            self.log_message(f"⚠️ 读取屏蔽规则失败: {e}")
        return []

    def _compile_patterns(self, patterns):
        """把通配/片段模式编译为正则（支持 * 和 ?，以及普通子串匹配）"""
        compiled = []
        for raw in patterns:
            s = str(raw).strip()
            if not s:
                continue
            # 将通配符转为正则：* -> .*, ? -> .
            regex = re.escape(s).replace(r'\*', '.*').replace(r'\?', '.')
            try:
                compiled.append(re.compile(regex, re.IGNORECASE))
            except re.error as e:
                self.log_message(f"⚠️ 无效的屏蔽规则已忽略: {s} ({e})")
        return compiled

    def refresh_blocked_cache(self):
        """刷新屏蔽规则缓存并广播给运行中的浏览器线程"""
        self.blocked_patterns_cache = self.load_blocked_patterns_global()
        self.blocked_compiled_cache = self._compile_patterns(self.blocked_patterns_cache)
        self.log_message(f"🔧 屏蔽规则已载入 {len(self.blocked_patterns_cache)} 条")
        self.update_threads_block_rules()

    def is_url_blocked(self, url: str) -> bool:
        """判断 URL 是否命中屏蔽规则"""
        try:
            if not getattr(self, 'blocked_compiled_cache', None):
                return False
            for r in self.blocked_compiled_cache:
                if r.search(url):
                    return True
            return False
        except Exception as e:
            self.log_message(f"⚠️ 屏蔽判断异常: {e}")
            return False

    def apply_block_rules_to_browser(self, browser):
        """将当前开关与规则应用到浏览器实例（若浏览器支持 update_block_rules 则优先用之）"""
        if not browser:
            return
        enabled = bool(self.block_enabled_var.get())
        patterns = list(getattr(self, 'blocked_patterns_cache', []) or [])
        try:
            if hasattr(browser, 'update_block_rules'):
                browser.update_block_rules(patterns, enabled=enabled)
            else:
                # 退化约定：直接挂属性 + 回调，让浏览模块可选择性读取
                browser.block_urls_enabled = enabled
                browser.blocked_url_patterns = patterns
                browser.should_skip_url = self.is_url_blocked
                # ⚠️ 注意：请在 LinkenSphereAppleBrowser 的“每次跳转前”加入：
                # if getattr(self, 'block_urls_enabled', False) and callable(getattr(self, 'should_skip_url', None)):
                #     if self.should_skip_url(next_url):  # 直接跳过该 URL
                #         if getattr(self, 'gui_log_callback', None):
                #             self.gui_log_callback(f"⛔ 跳过屏蔽网址: {next_url}")
                #         continue  # 或 return/ break，视你的循环结构决定
        except Exception as e:
            self.log_message(f"⚠️ 应用屏蔽规则到浏览器失败: {e}")

    def update_threads_block_rules(self):
        """把最新规则/开关广播到所有运行中的线程内浏览器"""
        for info in self.browser_threads.values():
            browser = info.get('browser')
            if not browser:
                continue
            try:
                self.apply_block_rules_to_browser(browser)
            except Exception as e:
                self.log_message(f"⚠️ 更新线程规则失败: {e}")
    # ====== /屏蔽规则 ======

    def is_session_running(self, session):
        """判断会话是否正在运行"""
        status = session.get('status', '').lower()
        # 包含 'running' 或 'automation' 的状态都视为运行中
        return 'running' in status or 'automation' in status

    def _session_identifier(self, session):
        """生成会话的稳定标识"""
        if not session:
            return None

        uuid = session.get('uuid')
        if uuid:
            return uuid

        name = session.get('name', 'Unknown')
        status = session.get('status', 'Unknown')
        proxy = session.get('proxy', {})
        protocol = proxy.get('protocol', 'Unknown')
        return f"{name}|{status}|{protocol}"

    def refresh_session_status(self):
        """刷新会话状态"""
        try:
            import requests

            # 获取会话状态
            response = requests.get("http://127.0.0.1:40080/sessions", timeout=5)
            response.raise_for_status()
            sessions = response.json()

            # 统计会话状态
            running_sessions = [s for s in sessions if self.is_session_running(s)]
            stopped_sessions = [s for s in sessions if not self.is_session_running(s)]
            running_count = len(running_sessions)
            stopped_count = len(stopped_sessions)
            total_count = len(sessions)

            # 显示状态信息
            status_msg = f"会话状态: 运行中 {running_count} | 已停止 {stopped_count} | 总计 {total_count}"
            self.log_message(f"🔄 {status_msg}")

            # 如果有运行中的会话，显示详细信息
            if running_count > 0:
                self.log_message("📋 运行中的会话:")
                for i, session in enumerate(running_sessions, 1):
                    name = session.get('name', 'Unknown')
                    uuid = session.get('uuid', 'Unknown')
                    status = session.get('status', 'Unknown')
                    proxy = session.get('proxy', {})
                    protocol = proxy.get('protocol', 'Unknown')
                    self.log_message(f"   {i}. {name} ({uuid[:8]}...) - {protocol} - {status}")
            else:
                self.log_message("⚠️ 没有运行中的会话，请先启动 Linken Sphere 会话")

        except Exception as e:
            error_msg = f"❌ 获取会话状态失败: {e}"
            self.log_message(error_msg)

    def show_session_selector(self):
        """显示会话选择器"""
        try:
            import requests

            # 获取会话
            response = requests.get("http://127.0.0.1:40080/sessions", timeout=5)
            response.raise_for_status()
            sessions = response.json()

            if not sessions:
                messagebox.showinfo("信息", "没有找到任何会话\n请先在 Linken Sphere 中创建配置文件")
                return

            # 创建会话选择窗口
            self.create_session_selector_window(sessions)

        except Exception as e:
            messagebox.showerror("错误", f"获取会话列表失败: {e}")

    def create_session_selector_window(self, sessions):
        """创建会话选择窗口（支持多选）"""
        selector_window = tk.Toplevel(self.root)
        selector_window.title("选择会话")
        selector_window.geometry("700x600")
        selector_window.configure(bg='#2c2c2c')
        selector_window.resizable(True, True)
        # 统一图标
        try:
            if getattr(self, 'icon_path', None):
                selector_window.iconbitmap(self.icon_path)
        except Exception:
            pass

        selector_window.transient(self.root)
        selector_window.grab_set()

        title_label = tk.Label(
            selector_window,
            text="🗂️ 选择要使用的会话（可多选并发运行）",
            bg='#2c2c2c',
            fg='white',
            font=('Arial', 14, 'bold')
        )
        title_label.pack(pady=(10, 10))

        control_frame = tk.Frame(selector_window, bg='#2c2c2c')
        control_frame.pack(fill=tk.X, padx=20, pady=10)

        search_frame = tk.Frame(control_frame, bg='#2c2c2c')
        search_frame.pack(fill=tk.X, pady=(0, 10))

        tk.Label(search_frame, text="🔍 搜索:", bg='#2c2c2c', fg='#ffffff', font=('Arial', 10)).pack(side=tk.LEFT)
        search_var = tk.StringVar()
        search_entry = tk.Entry(
            search_frame,
            textvariable=search_var,
            bg='#404040',
            fg='#ffffff',
            insertbackground='#ffffff',
            font=('Arial', 10),
            width=30
        )
        search_entry.pack(side=tk.LEFT, padx=(5, 10))
        search_entry.focus_set()

        sort_frame = tk.Frame(control_frame, bg='#2c2c2c')
        sort_frame.pack(fill=tk.X)

        tk.Label(sort_frame, text="排序:", bg='#2c2c2c', fg='#ffffff', font=('Arial', 10)).pack(side=tk.LEFT)
        sort_var = tk.StringVar(value="name")
        sort_options = [("名称", "name"), ("状态", "status"), ("代理", "proxy")]
        for text, value in sort_options:
            tk.Radiobutton(
                sort_frame,
                text=text,
                variable=sort_var,
                value=value,
                bg='#2c2c2c',
                fg='#ffffff',
                selectcolor='#404040',
                activebackground='#2c2c2c',
                activeforeground='#ffffff',
                font=('Arial', 9)
            ).pack(side=tk.LEFT, padx=(5, 10))

        original_sessions = sessions.copy()
        filtered_sessions = sessions.copy()

        checked_session_ids = set()
        for selected in getattr(self, 'selected_sessions', []) or []:
            identifier = self._session_identifier(selected)
            if identifier:
                checked_session_ids.add(identifier)

        info_label = tk.Label(
            selector_window,
            text="",
            bg='#2c2c2c',
            fg='#cccccc',
            font=('Arial', 10)
        )
        info_label.pack(pady=(0, 5))

        tip_label = tk.Label(
            selector_window,
            text="✅ 勾选一个或多个会话，可并发运行；已停止的会话会自动尝试启动",
            bg='#2c2c2c',
            fg='#ffa500',
            font=('Arial', 9)
        )
        tip_label.pack(pady=(0, 10))

        list_frame = tk.Frame(selector_window, bg='#2c2c2c')
        list_frame.pack(fill=tk.BOTH, expand=True, padx=20, pady=10)

        canvas = tk.Canvas(list_frame, bg='#1e1e1e', highlightthickness=0)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scrollbar = tk.Scrollbar(list_frame, command=canvas.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.configure(yscrollcommand=scrollbar.set)

        items_frame = tk.Frame(canvas, bg='#1e1e1e')
        frame_window = canvas.create_window((0, 0), window=items_frame, anchor='nw')

        def _sync_scrollregion(_event=None):
            canvas.configure(scrollregion=canvas.bbox('all'))

        items_frame.bind('<Configure>', _sync_scrollregion)

        def _match_canvas_width(event):
            canvas.itemconfigure(frame_window, width=event.width)

        canvas.bind('<Configure>', _match_canvas_width)

        session_vars = {}

        def update_statistics():
            running_count = len([s for s in original_sessions if self.is_session_running(s)])
            stopped_count = len([s for s in original_sessions if not self.is_session_running(s)])
            info_label.config(
                text=f"共 {len(original_sessions)} 个会话 (🟢 {running_count} 正在运行, ⚪ {stopped_count} 已停止)"
            )

        def render_session_rows():
            for child in items_frame.winfo_children():
                child.destroy()

            for session in filtered_sessions:
                identifier = self._session_identifier(session)
                if identifier not in session_vars:
                    session_vars[identifier] = tk.BooleanVar(value=identifier in checked_session_ids)
                else:
                    session_vars[identifier].set(identifier in checked_session_ids)

                var = session_vars[identifier]

                def toggle_session(ident=identifier, bound_var=var):
                    if bound_var.get():
                        checked_session_ids.add(ident)
                    else:
                        checked_session_ids.discard(ident)

                row_frame = tk.Frame(items_frame, bg='#1e1e1e', pady=2)
                row_frame.pack(fill=tk.X, anchor='w')

                chk = tk.Checkbutton(
                    row_frame,
                    variable=var,
                    command=toggle_session,
                    bg='#1e1e1e',
                    fg='#ffffff',
                    activebackground='#1e1e1e',
                    activeforeground='#ffffff',
                    selectcolor='#404040',
                    highlightthickness=0
                )
                chk.pack(side=tk.LEFT, padx=(6, 8))

                name = session.get('name', 'Unknown')
                uuid = session.get('uuid', 'Unknown')
                proxy = session.get('proxy', {})
                protocol = proxy.get('protocol', 'Unknown')
                is_running = self.is_session_running(session)
                status_icon = '🟢' if is_running else '⚪'
                status_text = '运行中' if is_running else '已停止'

                label = tk.Label(
                    row_frame,
                    text=f"{status_icon} {name} ({uuid[:8]}...) - {protocol} - {status_text}",
                    bg='#1e1e1e',
                    fg='#00ff00' if is_running else '#cccccc',
                    font=('Consolas', 10),
                    anchor='w'
                )
                label.pack(side=tk.LEFT, fill=tk.X, expand=True)
                label.bind('<Button-1>', lambda _event, cb=chk: cb.invoke())

        def update_session_list():
            nonlocal filtered_sessions

            search_text = search_var.get().lower().strip()
            if search_text:
                filtered_sessions = [
                    session for session in original_sessions
                    if search_text in session.get('name', '').lower()
                    or search_text in session.get('uuid', '').lower()
                    or search_text in session.get('proxy', {}).get('protocol', '').lower()
                ]
            else:
                filtered_sessions = original_sessions.copy()

            sort_by = sort_var.get()
            if sort_by == 'name':
                filtered_sessions.sort(key=lambda x: x.get('name', '').lower())
            elif sort_by == 'status':
                filtered_sessions.sort(key=lambda x: (not self.is_session_running(x), x.get('name', '').lower()))
            elif sort_by == 'proxy':
                filtered_sessions.sort(key=lambda x: (x.get('proxy', {}).get('protocol', ''), x.get('name', '').lower()))

            render_session_rows()
            update_statistics()

        search_var.trace('w', lambda *_: update_session_list())
        sort_var.trace('w', lambda *_: update_session_list())

        update_session_list()

        def on_refresh_complete(new_sessions):
            nonlocal original_sessions, filtered_sessions
            original_sessions = new_sessions.copy()
            filtered_sessions = new_sessions.copy()
            update_session_list()

        button_frame = tk.Frame(selector_window, bg='#2c2c2c')
        button_frame.pack(fill=tk.X, pady=20, padx=20)

        def select_all_visible():
            for session in filtered_sessions:
                identifier = self._session_identifier(session)
                if identifier:
                    checked_session_ids.add(identifier)
            render_session_rows()

        def clear_all_selection():
            checked_session_ids.clear()
            render_session_rows()

        def close_selector():
            try:
                selector_window.grab_release()
            except tk.TclError:
                pass
            selector_window.destroy()

        def select_session():
            selected_candidates = []
            seen = set()
            for session in original_sessions:
                identifier = self._session_identifier(session)
                if identifier in checked_session_ids and identifier not in seen:
                    selected_candidates.append(session)
                    seen.add(identifier)

            if not selected_candidates:
                messagebox.showwarning("提示", "请至少勾选一个会话")
                return

            stopped_sessions = [s for s in selected_candidates if not self.is_session_running(s)]

            if stopped_sessions:
                preview_names = [s.get('name', 'Unknown') for s in stopped_sessions[:5]]
                preview_text = "\n".join(preview_names)
                if len(stopped_sessions) > 5:
                    preview_text += f"\n... 共 {len(stopped_sessions)} 个"

                ask_text = (
                    f"共有 {len(stopped_sessions)} 个会话当前已停止:\n{preview_text}\n\n"
                    "是否尝试自动启动这些会话?"
                )
                if messagebox.askyesno("启动会话", ask_text):
                    failed_to_start = []
                    for session in stopped_sessions:
                        uuid = session.get('uuid')
                        if not uuid or not self.start_linken_sphere_session(uuid):
                            failed_to_start.append(session)

                    if failed_to_start:
                        failed_names = ", ".join(s.get('name', 'Unknown') for s in failed_to_start)
                        messagebox.showerror("错误", f"以下会话启动失败: {failed_names}")
                        selected_candidates = [s for s in selected_candidates if s not in failed_to_start]
                else:
                    selected_candidates = [s for s in selected_candidates if s not in stopped_sessions]

                if not selected_candidates:
                    messagebox.showinfo("提示", "没有可用的会话可供选择")
                    return

            checked_session_ids.clear()
            for session in selected_candidates:
                identifier = self._session_identifier(session)
                if identifier:
                    checked_session_ids.add(identifier)

            self.selected_sessions = selected_candidates
            self.update_selected_sessions_display()

            names = [s.get('name', 'Unknown') for s in selected_candidates]
            if len(names) == 1:
                name = names[0]
                self.log_message(f"✅ 已选择会话: {name}")
                messagebox.showinfo("成功", f"已选择会话:\n{name}\n\n现在可以开始自动化任务")
            else:
                joined_names = ", ".join(names)
                self.log_message(f"✅ 已选择 {len(names)} 个会话: {joined_names}")
                messagebox.showinfo("成功", f"已选择 {len(names)} 个会话，可以并发运行")

            close_selector()

        action_left = tk.Frame(button_frame, bg='#2c2c2c')
        action_left.pack(side=tk.LEFT)

        tk.Button(
            action_left,
            text="🔄 刷新",
            command=lambda: self.refresh_session_list(selector_window, on_refresh_complete, original_sessions, checked_session_ids),
            bg='#17a2b8',
            fg='white',
            font=('Arial', 10, 'bold'),
            width=8
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            action_left,
            text="☑️ 全选当前",
            command=select_all_visible,
            bg='#3b82f6',
            fg='white',
            font=('Arial', 10),
            width=10
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            action_left,
            text="🧹 清除",
            command=clear_all_selection,
            bg='#6b7280',
            fg='white',
            font=('Arial', 10),
            width=8
        ).pack(side=tk.LEFT, padx=5)

        action_right = tk.Frame(button_frame, bg='#2c2c2c')
        action_right.pack(side=tk.RIGHT)

        tk.Button(
            action_right,
            text="取消",
            command=close_selector,
            bg='#6b7280',
            fg='white',
            font=('Arial', 10),
            width=8
        ).pack(side=tk.RIGHT, padx=5)

        tk.Button(
            action_right,
            text="✅ 确认",
            command=select_session,
            bg='#22c55e',
            fg='white',
            font=('Arial', 10, 'bold'),
            width=8
        ).pack(side=tk.RIGHT, padx=5)

        selector_window.protocol('WM_DELETE_WINDOW', close_selector)
        update_statistics()

    def update_selected_sessions_display(self):
        """更新顶部会话选择提示"""
        label_var = getattr(self, 'selected_sessions_var', None)
        if label_var is None:
            return

        try:
            if not self.selected_sessions:
                label_var.set('未选择会话')
            elif len(self.selected_sessions) <= 3:
                names = [session.get('name', 'Unknown') for session in self.selected_sessions]
                label_var.set('已选择: ' + ', '.join(names))
            else:
                label_var.set(f'已选择 {len(self.selected_sessions)} 个会话')
        except tk.TclError:
            pass

    def refresh_session_list(self, window, on_success, current_sessions, checked_ids):
        """刷新会话选择窗口中的会话列表"""
        try:
            import requests

            response = requests.get("http://127.0.0.1:40080/sessions", timeout=5)
            response.raise_for_status()
            sessions = response.json()

            current_sessions.clear()
            current_sessions.extend(sessions)

            if isinstance(checked_ids, set):
                valid_ids = {self._session_identifier(session) for session in sessions}
                stale_ids = {identifier for identifier in list(checked_ids) if identifier not in valid_ids}
                for identifier in stale_ids:
                    checked_ids.discard(identifier)

            if callable(on_success):
                on_success(sessions)

            running_count = len([s for s in sessions if self.is_session_running(s)])
            stopped_count = len([s for s in sessions if not self.is_session_running(s)])
            self.log_message(
                f"✅ 会话列表已刷新，共 {len(sessions)} 个会话 (🟢 {running_count} 正在运行, ⚪ {stopped_count} 已停止)"
            )

        except Exception as e:
            if window and window.winfo_exists():
                messagebox.showerror("错误", f"刷新会话列表失败: {e}")
            else:
                self.log_message(f"⚠️ 刷新会话列表失败: {e}")

    def check_session_proxy_config(self, session_uuid):
        """检查会话的代理配置"""
        try:
            import requests
            response = requests.get("http://127.0.0.1:40080/sessions", timeout=5)
            if response.status_code == 200:
                sessions = response.json()
                for session in sessions:
                    if session.get('uuid') == session_uuid:
                        proxy = session.get('proxy', {})
                        if proxy:
                            self.log_message(f"✅ 会话有代理配置: {proxy.get('protocol', 'Unknown')}")
                            return True
                        else:
                            self.log_message(f"⚠️ 会话没有代理配置")
                            return False
            return False
        except Exception as e:
            self.log_message(f"⚠️ 检查代理配置失败: {e}")
            return False

    def start_linken_sphere_session(self, session_uuid, debug_port=None):
        """启动 Linken Sphere 会话"""
        try:
            import requests
            import time

            self.log_message(f"🚀 正在启动会话 {session_uuid[:8]}...")

            # 直接启动会话，不需要预先检查代理配置
            self.log_message(f"🔗 设置会话连接...")
            try:
                connection_url = "http://127.0.0.1:40080/sessions/connection"
                # 添加必需的 type 参数，通常为 "http" 或 "socks5"
                connection_payload = f'{{\n    "uuid": "{session_uuid}",\n    "type": "http"\n}}'
                headers = {'Content-Type': 'application/json'}

                connection_response = requests.post(connection_url, data=connection_payload, headers=headers, timeout=10)
                self.log_message(f"🔌 连接设置响应: {connection_response.status_code}")

                if connection_response.status_code == 200:
                    self.log_message(f"✅ 会话连接设置成功")
                else:
                    self.log_message(f"⚠️ 连接设置响应: {connection_response.status_code} - {connection_response.text}")
                    # 即使连接设置失败，也尝试启动会话

            except Exception as e:
                self.log_message(f"⚠️ 会话连接设置失败: {e}")
                # 继续尝试启动会话

            # 启动会话 - 按照官方示例格式
            start_url = "http://127.0.0.1:40080/sessions/start"

            # 使用字符串格式的 JSON 载荷，使用传入的调试端口或配置中的端口
            if debug_port is None:
                debug_port = self.config['debug_port']
            start_payload = f'{{\n    "uuid": "{session_uuid}",\n    "headless": false,\n    "debug_port": {debug_port}\n}}'

            headers = {}

            self.log_message(f"📤 发送启动请求到: {start_url}")
            self.log_message(f"📋 请求载荷: {start_payload}")
            start_response = requests.request("POST", start_url, headers=headers, data=start_payload)

            self.log_message(f"📥 收到响应，状态码: {start_response.status_code}")

            if start_response.status_code == 200:
                session_data = start_response.json()
                debug_port = session_data.get('debug_port')
                self.log_message(f"✅ 会话启动成功，调试端口: {debug_port}")
            elif start_response.status_code == 400:
                self.log_message(f"❌ 启动失败 (400): {start_response.text}")
                try:
                    error_data = start_response.json()
                    error_msg = error_data.get('error', 'Unknown error')
                    self.log_message(f"   错误详情: {error_msg}")
                except:
                    pass
                return False
            elif start_response.status_code == 409:
                self.log_message(f"⚠️ 会话已在运行 (409)")
                self.log_message(f"💡 尝试连接到调试端口 {debug_port}")
            else:
                self.log_message(f"❌ 启动失败，状态码: {start_response.status_code}")
                self.log_message(f"   响应内容: {start_response.text}")
                return False

            if start_response.status_code not in (200, 409):
                return False

            # 轮询等待会话启动（最多30秒）
            self.log_message(f"⏳ 等待会话启动...")

            for attempt in range(15):  # 15次，每次2秒
                time.sleep(2)

                try:
                    sessions_response = requests.get("http://127.0.0.1:40080/sessions", timeout=5)
                    sessions_response.raise_for_status()
                    sessions = sessions_response.json()

                    for session in sessions:
                        if session.get('uuid') == session_uuid:
                            status = session.get('status', 'Unknown')
                            self.log_message(f"   状态检查 ({attempt+1}/15): {status}")

                            if self.is_session_running(session):
                                self.log_message(f"✅ 会话启动成功！")
                                return True
                            break

                except Exception as e:
                    self.log_message(f"   状态检查失败: {e}")

            self.log_message(f"⏰ 会话启动超时（30秒）")
            return False

        except requests.exceptions.Timeout:
            self.log_message(f"⏰ 启动请求超时，请稍后重试")
            return False
        except Exception as e:
            self.log_message(f"❌ 启动会话失败: {e}")
            return False

    def refresh_profiles(self):
        """刷新可用的配置文件列表"""
        try:
            import requests
            response = requests.get("http://127.0.0.1:40080/sessions", timeout=5)
            if response.status_code == 200:
                self.available_profiles = response.json()
                self.log_message(f"🔍 发现 {len(self.available_profiles)} 个配置文件")

                # 显示配置文件信息
                for profile in self.available_profiles:
                    name = profile.get('name', 'Unknown')
                    uuid = profile.get('uuid', 'Unknown')
                    self.log_message(f"  📋 {name} ({uuid[:8]}...)")

            else:
                self.log_message("⚠️ 无法获取配置文件列表")
                self.available_profiles = []
        except Exception as e:
            self.log_message(f"⚠️ 获取配置文件失败: {e}")
            self.available_profiles = []

    def get_next_available_profile(self):
        """获取下一个可用的配置文件"""
        if not self.available_profiles:
            self.refresh_profiles()

        # 查找未使用的配置文件
        for profile in self.available_profiles:
            uuid = profile.get('uuid')
            if uuid and uuid not in self.used_profiles:
                self.used_profiles.add(uuid)
                return profile

        # 如果所有配置文件都在使用，返回None
        return None

    def allocate_debug_port(self):
        """分配一个唯一的调试端口"""
        with self.resource_lock:
            base_port = self.config['debug_port']

            # 尝试从基础端口开始分配
            for offset in range(20):  # 最多尝试20个端口
                port = base_port + offset
                if port not in self.used_debug_ports:
                    self.used_debug_ports.add(port)
                    self.log_message(f"🔌 分配调试端口: {port}")
                    return port

            # 如果所有端口都被占用，返回基础端口（可能会冲突）
            self.log_message(f"⚠️ 所有端口都被占用，使用基础端口: {base_port}")
            return base_port

    def release_debug_port(self, port):
        """释放调试端口"""
        with self.resource_lock:
            if port in self.used_debug_ports:
                self.used_debug_ports.remove(port)
                self.log_message(f"🔓 释放调试端口: {port}")

    def save_config(self):
        """保存配置"""
        try:
            # ��GUI��������
            self.config['browse_duration'] = int(self.browse_duration_var.get())
            self.config['major_cycles'] = int(self.major_cycles_var.get())
            self.config['minor_cycles_per_major'] = int(self.minor_cycles_var.get())
            self.config['max_threads'] = int(self.max_threads_var.get())
            self.config['debug_port'] = int(self.debug_port_var.get())
            self.config['block_enabled'] = bool(self.block_enabled_var.get())
            self.config['favorites_enabled'] = bool(self.favorites_enabled_var.get())
            # 无快捷键方式开关

            favorites_min = self._safe_int(self.favorites_min_var.get(), 5)
            favorites_max = self._safe_int(self.favorites_max_var.get(), 10)
            if favorites_min < 1:
                favorites_min = 1
            if favorites_max < favorites_min:
                favorites_max = favorites_min
            self.config['favorites_min'] = favorites_min
            self.config['favorites_max'] = favorites_max
            self.config['favorites_urls'] = self._sanitize_favorites_list(self.config.get('favorites_urls', []))
            # 书签设置：仅扩展方式
            self.config['bookmarks_folder_name'] = str(self.bookmarks_folder_name_var.get()) if hasattr(self, 'bookmarks_folder_name_var') else ''

            with open("linken_sphere_config.json", 'w', encoding='utf-8') as f:
                json.dump(self.config, f, indent=4, ensure_ascii=False)

                
            self.log_message("✅ 配置已保存")
        except Exception as e:
            messagebox.showerror("错误", f"保存配置失败: {e}")

    def import_config(self):
        """导入配置"""
        file_path = filedialog.askopenfilename(
            title="选择配置文件",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if file_path:
            try:
                with open(file_path, 'r', encoding='utf-8') as f:
                    imported_config = json.load(f)
                
                self.config.update(imported_config)

                self.config['favorites_urls'] = self._sanitize_favorites_list(self.config.get('favorites_urls', []))
                self.config['favorites_min'] = self._safe_int(self.config.get('favorites_min', 5), 5)
                self.config['favorites_max'] = self._safe_int(self.config.get('favorites_max', 10), 10)
                if self.config['favorites_min'] < 1:
                    self.config['favorites_min'] = 1
                if self.config['favorites_max'] < self.config['favorites_min']:
                    self.config['favorites_max'] = self.config['favorites_min']

                
                # 更新GUI
                self.browse_duration_var.set(str(self.config['browse_duration']))
                self.major_cycles_var.set(str(self.config['major_cycles']))
                self.minor_cycles_var.set(str(self.config['minor_cycles_per_major']))
                self.max_threads_var.set(str(self.config['max_threads']))
                self.debug_port_var.set(str(self.config.get('debug_port', 12345)))
                if hasattr(self, 'block_enabled_var'):
                    self.block_enabled_var.set(bool(self.config.get('block_enabled', True)))
                if hasattr(self, 'favorites_enabled_var'):
                    self.favorites_enabled_var.set(bool(self.config.get('favorites_enabled', True)))
                if hasattr(self, 'favorites_min_var'):
                    self.favorites_min_var.set(str(self.config.get('favorites_min', 5)))
                if hasattr(self, 'favorites_max_var'):
                    self.favorites_max_var.set(str(self.config.get('favorites_max', 10)))
                
                
                self.log_message(f"📁 配置已导入: {os.path.basename(file_path)}")
            except Exception as e:
                messagebox.showerror("错误", f"导入配置失败: {e}")
    
    def export_config(self):
        """导出配置"""
        file_path = filedialog.asksaveasfilename(
            title="保存配置文件",
            defaultextension=".json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        
        if file_path:
            try:
                # 更新配置
                self.config['browse_duration'] = int(self.browse_duration_var.get())
                self.config['major_cycles'] = int(self.major_cycles_var.get())
                self.config['minor_cycles_per_major'] = int(self.minor_cycles_var.get())
                self.config['max_threads'] = int(self.max_threads_var.get())
                self.config['debug_port'] = int(self.debug_port_var.get())
                self.config['block_enabled'] = bool(self.block_enabled_var.get())
                self.config['favorites_enabled'] = bool(self.favorites_enabled_var.get())

                favorites_min = self._safe_int(self.favorites_min_var.get(), 5)
                favorites_max = self._safe_int(self.favorites_max_var.get(), 10)
                if favorites_min < 1:
                    favorites_min = 1
                if favorites_max < favorites_min:
                    favorites_max = favorites_min
                self.config['favorites_min'] = favorites_min
                self.config['favorites_max'] = favorites_max
                self.config['favorites_urls'] = self._sanitize_favorites_list(self.config.get('favorites_urls', []))

                
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(self.config, f, indent=4, ensure_ascii=False)
                
                self.log_message(f"📤 配置已导出: {os.path.basename(file_path)}")
            except Exception as e:
                messagebox.showerror("错误", f"导出配置失败: {e}")
    
    def _safe_int(self, value, default):
        try:
            return int(str(value).strip())
        except (ValueError, TypeError):
            return default

    def _sanitize_favorites_list(self, items):
        cleaned = []
        seen = set()
        for item in items or []:
            url = str(item).strip()
            if not url:
                continue
            lowered = url.lower()
            if lowered in seen:
                continue
            seen.add(lowered)
            cleaned.append(url)
        return cleaned

    def open_favorites_manager(self):
        """管理收藏夹网址"""
        existing_window = getattr(self, 'favorites_manager_window', None)
        if existing_window and existing_window.winfo_exists():
            existing_window.lift()
            existing_window.focus_force()
            return

        manager = tk.Toplevel(self.root)
        manager.title('收藏夹列表')
        manager.geometry('420x360')
        manager.configure(bg='#2c2c2c')
        manager.transient(self.root)
        manager.grab_set()
        try:
            if getattr(self, 'icon_path', None):
                manager.iconbitmap(self.icon_path)
        except Exception:
            pass

        self.favorites_manager_window = manager

        tk.Label(manager, text='当前收藏夹网址 (一行一条):', bg='#2c2c2c', fg='white').pack(anchor='w', padx=12, pady=(12, 6))

        list_frame = tk.Frame(manager, bg='#2c2c2c')
        list_frame.pack(fill=tk.BOTH, expand=True, padx=12)

        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        listbox = tk.Listbox(
            list_frame,
            selectmode=tk.MULTIPLE,
            yscrollcommand=scrollbar.set,
            bg='#1e1e1e',
            fg='#00ff00',
            font=('Consolas', 10),
            selectbackground='#404040',
            selectforeground='#ffffff'
        )
        listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=listbox.yview)

        input_frame = tk.Frame(manager, bg='#2c2c2c')
        input_frame.pack(fill=tk.X, padx=12, pady=8)

        tk.Label(input_frame, text='新增网址:', bg='#2c2c2c', fg='white').pack(side=tk.LEFT)
        new_entry_var = tk.StringVar()
        tk.Entry(input_frame, textvariable=new_entry_var, width=28, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(6, 12))

        status_var = tk.StringVar(value='提示: 输入域名或完整网址')
        tk.Label(manager, textvariable=status_var, bg='#2c2c2c', fg='#9ca3af', anchor='w').pack(fill=tk.X, padx=12, pady=(0, 8))

        def load_items():
            return self._sanitize_favorites_list(self.config.get('favorites_urls', []))

        def persist(items):
            cleaned = self._sanitize_favorites_list(items)
            self.config['favorites_urls'] = cleaned
            status_var.set(f'已记录 {len(cleaned)} 条收藏网址')
            self.log_message(f"\u2b50 收藏夹列表已更新: {len(cleaned)} 条")
            return cleaned

        def refresh_list():
            items = load_items()
            listbox.delete(0, tk.END)
            for url in items:
                listbox.insert(tk.END, url)
            status_var.set(f'当前共 {len(items)} 条收藏网址')
            return items

        def add_item():
            url = (new_entry_var.get() or '').strip()
            if not url:
                status_var.set('请输入要添加的网址')
                return
            items = load_items()
            if any(url.lower() == existing.lower() for existing in items):
                status_var.set('该网址已存在')
                return
            items.append(url)
            persist(items)
            new_entry_var.set('')
            refresh_list()

        def remove_selected():
            selections = listbox.curselection()
            if not selections:
                status_var.set('请选择要删除的项目')
                return
            items = load_items()
            remaining = [item for idx, item in enumerate(items) if idx not in selections]
            persist(remaining)
            refresh_list()

        def reset_defaults():
            persist(list(DEFAULT_FAVORITES_URLS))
            refresh_list()

        def on_close():
            try:
                manager.grab_release()
            except tk.TclError:
                pass
            self.favorites_manager_window = None
            manager.destroy()

        button_frame = tk.Frame(manager, bg='#2c2c2c')
        button_frame.pack(fill=tk.X, padx=12, pady=(0, 12))

        tk.Button(button_frame, text='添加', command=add_item, bg='#1e90ff', fg='white').pack(side=tk.LEFT)
        tk.Button(button_frame, text='删除选中', command=remove_selected, bg='#ef4444', fg='white').pack(side=tk.LEFT, padx=6)
        tk.Button(button_frame, text='还原默认', command=reset_defaults, bg='#6b7280', fg='white').pack(side=tk.LEFT)
        tk.Button(button_frame, text='关闭', command=on_close, bg='#0d7377', fg='white').pack(side=tk.RIGHT)

        listbox.bind('<Delete>', lambda _event: remove_selected())
        manager.protocol('WM_DELETE_WINDOW', on_close)
        refresh_list()


    def open_blocked_urls_manager(self):
        """打开屏蔽网址管理窗口"""
        if 'blocked_urls' not in globals() or blocked_urls is None:
            messagebox.showerror('错误', '未找到 blocked_urls 模块，无法管理屏蔽列表')
            return

        existing_window = getattr(self, 'blocked_manager_window', None)
        if existing_window and existing_window.winfo_exists():
            existing_window.lift()
            existing_window.focus_force()
            return

        manager = tk.Toplevel(self.root)
        manager.title('屏蔽网址管理')
        manager.geometry('420x360')
        manager.configure(bg='#2c2c2c')
        manager.transient(self.root)
        manager.grab_set()
        # 统一图标
        try:
            if getattr(self, 'icon_path', None):
                manager.iconbitmap(self.icon_path)
        except Exception:
            pass

        self.blocked_manager_window = manager

        tk.Label(manager, text='当前屏蔽的模式 (支持部分匹配):', bg='#2c2c2c', fg='white').pack(anchor='w', padx=12, pady=(12, 6))

        list_frame = tk.Frame(manager, bg='#2c2c2c')
        list_frame.pack(fill=tk.BOTH, expand=True, padx=12)

        scrollbar = tk.Scrollbar(list_frame)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

        listbox = tk.Listbox(
            list_frame,
            selectmode=tk.MULTIPLE,
            yscrollcommand=scrollbar.set,
            bg='#1e1e1e',
            fg='#00ff00',
            font=('Consolas', 10),
            selectbackground='#404040',
            selectforeground='#ffffff'
        )
        listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar.config(command=listbox.yview)

        input_frame = tk.Frame(manager, bg='#2c2c2c')
        input_frame.pack(fill=tk.X, padx=12, pady=8)

        tk.Label(input_frame, text='新增模式:', bg='#2c2c2c', fg='white').pack(side=tk.LEFT)
        new_pattern_var = tk.StringVar()
        tk.Entry(input_frame, textvariable=new_pattern_var, width=28, bg='#404040', fg='white').pack(side=tk.LEFT, padx=(6, 12))

        status_var = tk.StringVar(value='输入完整网址或片段，例如 /search')
        tk.Label(manager, textvariable=status_var, bg='#2c2c2c', fg='#9ca3af', anchor='w').pack(fill=tk.X, padx=12, pady=(0, 8))

        def load_patterns():
            if hasattr(blocked_urls, 'get_blocked_patterns'):
                return blocked_urls.get_blocked_patterns()
            return list(getattr(blocked_urls, 'BLOCKED_URL_PATTERNS', []))

        def get_keywords():
            if hasattr(blocked_urls, 'get_blocked_keywords'):
                return blocked_urls.get_blocked_keywords()
            return list(getattr(blocked_urls, 'BLOCKED_KEYWORDS', []))

        def persist(patterns):
            cleaned = []
            seen = set()
            for entry in patterns:
                item = str(entry).strip()
                if not item:
                    continue
                lowered = item.lower()
                if lowered in seen:
                    continue
                seen.add(lowered)
                cleaned.append(item)

            blocked_urls.BLOCKED_URL_PATTERNS = cleaned
            keywords = get_keywords()
            if hasattr(blocked_urls, 'save_blocked_config'):
                blocked_urls.save_blocked_config(cleaned, keywords)
            status_var.set(f'✅ 已保存 {len(cleaned)} 条屏蔽规则')
            self.log_message(f'🚫 屏蔽列表已更新，共 {len(cleaned)} 条规则')

            # 新增：保存后立即刷新 GUI 缓存 & 广播给运行中浏览器
            self.refresh_blocked_cache()
            return cleaned

        def refresh_list():
            patterns = load_patterns()
            listbox.delete(0, tk.END)
            for item in patterns:
                listbox.insert(tk.END, item)
            status_var.set(f'当前共有 {len(patterns)} 条屏蔽规则')
            return patterns

        def add_pattern():
            pattern = new_pattern_var.get().strip()
            if not pattern:
                status_var.set('⚠️ 请输入要屏蔽的模式')
                return

            patterns = load_patterns()
            if any(pattern.lower() == item.lower() for item in patterns):
                status_var.set('ℹ️ 该模式已存在')
            else:
                patterns.append(pattern)
                persist(patterns)
                refresh_list()
                new_pattern_var.set('')

        def remove_selected():
            selections = listbox.curselection()
            if not selections:
                status_var.set('⚠️ 请先选择要移除的模式')
                return

            patterns = load_patterns()
            remaining = [item for idx, item in enumerate(patterns) if idx not in selections]
            persist(remaining)
            refresh_list()

        def reset_defaults():
            defaults = list(getattr(blocked_urls, 'DEFAULT_BLOCKED_URL_PATTERNS', []))
            persist(defaults)
            refresh_list()

        def on_close():
            status_var.set('')
            try:
                manager.grab_release()
            except tk.TclError:
                pass
            self.blocked_manager_window = None
            manager.destroy()

        button_frame = tk.Frame(manager, bg='#2c2c2c')
        button_frame.pack(fill=tk.X, padx=12, pady=(0, 12))

        tk.Button(button_frame, text='➕ 添加', command=add_pattern, bg='#1e90ff', fg='white').pack(side=tk.LEFT)
        tk.Button(button_frame, text='➖ 移除选中', command=remove_selected, bg='#ef4444', fg='white').pack(side=tk.LEFT, padx=6)
        tk.Button(button_frame, text='↺ 恢复默认', command=reset_defaults, bg='#6b7280', fg='white').pack(side=tk.LEFT)
        tk.Button(button_frame, text='关闭', command=on_close, bg='#0d7377', fg='white').pack(side=tk.RIGHT)

        listbox.bind('<Delete>', lambda _event: remove_selected())
        manager.protocol('WM_DELETE_WINDOW', on_close)
        refresh_list()

    def start_automation(self):
        """开始自动化"""
        if LinkenSphereAppleBrowser is None:
            messagebox.showerror("错误", "无法导入 LinkenSphereAppleBrowser 模块")
            return

        try:
            self.save_config()  # 保存当前配置

            active_threads = len([
                t for t in self.browser_threads.values()
                if t['status'] in ['running', 'starting', 'paused']
            ])
            max_threads = self.config['max_threads']
            available_slots = max_threads - active_threads

            if available_slots <= 0:
                messagebox.showwarning("警告", f"已达到最大线程数 ({max_threads})")
                return

            started_threads = 0
            if self.selected_sessions:
                sessions_to_start = min(len(self.selected_sessions), available_slots)
                for _ in range(sessions_to_start):
                    if self.create_new_thread():
                        started_threads += 1
                    else:
                        break
            else:
                if self.create_new_thread():
                    started_threads = 1

            if started_threads:
                self.log_message(f"🚀 自动化已开始，启动 {started_threads} 个线程")
            else:
                self.log_message("⚠️ 没有新的线程被启动")
        except Exception as e:
            messagebox.showerror("错误", f"启动失败: {e}")
    
    def stop_all_automation(self):
        """停止所有自动化"""
        stopped_count = 0
        for thread_info in self.browser_threads.values():
            if thread_info['status'] in ['running', 'paused', 'starting']:
                thread_info['status'] = 'stopping'
                thread_info['stop_event'].set()
                thread_info['pause_event'].set()  # 确保线程不会卡在暂停状态
                stopped_count += 1

        self.is_running = False
        self.log_message(f"⏹️ 已发送停止信号给 {stopped_count} 个线程")
        self.update_display()

        # 等待一段时间后检查线程状态
        self.root.after(2000, self.check_thread_status)
    
    def create_new_thread(self):
        """创建新的线程"""
        active_threads = [
            t for t in self.browser_threads.values()
            if t['status'] in ['running', 'starting', 'paused']
        ]
        if len(active_threads) >= self.config['max_threads']:
            messagebox.showwarning("警告", f"已达到最大线程数 ({self.config['max_threads']})")
            return False

        self.thread_counter += 1
        thread_id = f"Thread-{self.thread_counter}"

        selected_session = None
        profile_uuid = None
        profile_name = None

        if self.selected_sessions:
            selected_session = self.selected_sessions.pop(0)
            profile_name = selected_session.get('name', 'Unknown')
            self.log_message(f"🎯 使用用户选择的会话: {profile_name}")
            self.update_selected_sessions_display()
        else:
            profile = self.get_next_available_profile()
            if not profile:
                messagebox.showwarning("警告", "没有可用的配置文件，请确保有足够的 Linken Sphere 配置文件。")
                return False
            profile_name = profile.get('name', 'Unknown')
            profile_uuid = profile.get('uuid')

        allocated_debug_port = self.allocate_debug_port()

        thread_info = {
            'id': thread_id,
            'status': 'starting',
            'stop_event': threading.Event(),
            'pause_event': threading.Event(),
            'thread': None,
            'profile_uuid': profile_uuid,
            'profile_name': profile_name,
            'debug_port': allocated_debug_port,
            'selected_session': selected_session,
            'browser': None,  # 新增：保存浏览器实例，便于规则广播
        }

        thread_info['pause_event'].set()

        thread = threading.Thread(target=self.run_browser_thread, args=(thread_info,))
        thread_info['thread'] = thread

        self.browser_threads[thread_id] = thread_info
        thread.start()

        self.is_running = True
        self.update_display()
        label = "会话" if selected_session else "配置"
        self.log_message(f"🚀 创建线程: {thread_id} ({label}: {profile_name})")
        return True

    def prepare_thread_favorites(self, thread_id):
        """Assign favorites to a browser thread."""
        enabled = bool(self.favorites_enabled_var.get()) if hasattr(self, 'favorites_enabled_var') else bool(self.config.get('favorites_enabled', True))
        if not enabled:
            return []

        pool = self._sanitize_favorites_list(self.config.get('favorites_urls', []))
        if not pool:
            return []

        favorites_min = self._safe_int(self.favorites_min_var.get() if hasattr(self, 'favorites_min_var') else self.config.get('favorites_min', 5), self.config.get('favorites_min', 5))
        favorites_max = self._safe_int(self.favorites_max_var.get() if hasattr(self, 'favorites_max_var') else self.config.get('favorites_max', 10), self.config.get('favorites_max', 10))
        if favorites_min < 1:
            favorites_min = 1
        if favorites_max < favorites_min:
            favorites_max = favorites_min

        favorites_max = min(favorites_max, len(pool))
        favorites_min = min(favorites_min, favorites_max) if favorites_max else 0
        if favorites_max == 0:
            return []

        count = random.randint(favorites_min, favorites_max) if favorites_min <= favorites_max else favorites_max
        if count <= 0:
            return []
        if count >= len(pool):
            selection = list(pool)
        else:
            selection = random.sample(pool, count)

        preview = ', '.join(selection[:3]) if selection else ''
        self.log_message(f"\u2b50 {thread_id} favorites assigned: {len(selection)} items" + (f" sample: {preview}" if preview else ""))
        return selection

    def run_browser_thread(self, thread_info):
        """运行浏览器线程"""
        thread_id = thread_info['id']
        profile_uuid = thread_info['profile_uuid']
        profile_name = thread_info['profile_name']
        stop_event = thread_info['stop_event']
        pause_event = thread_info['pause_event']
        allocated_debug_port = thread_info['debug_port']

        try:
            # 检查是否在启动前就被停止
            if stop_event.is_set():
                thread_info['status'] = 'stopped'
                return

            # 获取线程绑定的会话（如果有）
            selected_session = thread_info.get('selected_session')

            # 判断是否使用现有会话：如果线程绑定了会话，则使用现有会话模式
            use_existing = selected_session is not None

            favorites_list = self.prepare_thread_favorites(thread_id)
            favorites_output_dir = None
            if favorites_list:
                base_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'favorites_assignments')
                thread_dir = os.path.join(base_dir, thread_id.replace('-', '_'))
                os.makedirs(thread_dir, exist_ok=True)
                favorites_output_dir = thread_dir
                thread_info['favorites'] = list(favorites_list)

            browser = LinkenSphereAppleBrowser(
                browse_duration=self.config['browse_duration'],
                major_cycles=self.config['major_cycles'],
                max_retries=self.config['max_retries'],
                profile_uuid=profile_uuid,  # 传递指定的配置文件UUID
                use_existing_session=use_existing,  # 根据是否选择会话来决定模式
                selected_session=selected_session,  # 传递用户选择的特定会话
                favorites=favorites_list,
                favorites_output_dir=favorites_output_dir,
                bookmarks_folder_name=str(self.config.get('bookmarks_folder_name', '') or None)
            )

            # 设置调试端口配置
            browser.debug_port_start = allocated_debug_port
            browser.allocated_debug_port = allocated_debug_port

            # 记录实例，并应用屏蔽规则
            thread_info['browser'] = browser
            self.apply_block_rules_to_browser(browser)

            thread_info['status'] = 'running'
            self.log_message(f"🚀 {thread_id} 开始运行 (配置: {profile_name})")
            self.update_display()

            # 运行自动化，带有停止和暂停控制
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            try:
                # 创建一个可控制的运行任务
                task = loop.create_task(self.run_browser_with_control(browser, thread_info))
                loop.run_until_complete(task)
            finally:
                loop.close()

        except Exception as e:
            self.log_message(f"❌ {thread_id} 运行失败: {e}")
            thread_info['status'] = 'error'
        finally:
            # 释放调试端口
            self.release_debug_port(allocated_debug_port)

            # 释放配置文件（仅在使用新会话模式时）
            if profile_uuid and profile_uuid in self.used_profiles:
                self.used_profiles.remove(profile_uuid)
                self.log_message(f"✅ {thread_id} 已完成 (已释放配置: {profile_name})")
            else:
                self.log_message(f"✅ {thread_id} 已完成")

            if thread_info['status'] != 'error':
                thread_info['status'] = 'finished'

            self.update_display()

    async def run_browser_with_control(self, browser, thread_info):
        """带控制的真实浏览器运行"""
        stop_event = thread_info['stop_event']
        pause_event = thread_info['pause_event']

        try:
            # 修改浏览器实例以支持控制信号
            browser.stop_event = stop_event
            browser.pause_event = pause_event
            browser.thread_info = thread_info
            browser.gui_log_callback = self.log_message
            browser.gui_update_callback = self.update_display

            # 运行真实的浏览器自动化
            await browser.run()

        except Exception as e:
            self.log_message(f"❌ {thread_info['id']} 浏览器运行异常: {e}")
            raise
    
    def cleanup_finished_threads(self):
        """清理已完成的线程"""
        finished = [tid for tid, info in self.browser_threads.items() 
                   if info['status'] in ['finished', 'error']]
        
        for thread_id in finished:
            del self.browser_threads[thread_id]
        
        self.update_display()
        self.log_message(f"🗑️ 已清理 {len(finished)} 个线程")

    def pause_selected_thread(self):
        """暂停选中的线程"""
        selection = self.thread_listbox.curselection()
        if not selection:
            messagebox.showwarning("警告", "请先选择一个线程")
            return

        # 从显示文本中提取线程ID（格式类似：'🔄 Thread-3 - running (profile)'）
        selected_text = self.thread_listbox.get(selection[0])
        try:
            thread_id = selected_text.split(' - ')[0].split(' ')[1]  # 提取Thread-X
        except Exception:
            messagebox.showwarning("警告", "无法解析所选线程")
            return

        if thread_id in self.browser_threads:
            thread_info = self.browser_threads[thread_id]
            if thread_info['status'] == 'running':
                thread_info['status'] = 'paused'
                thread_info['pause_event'].clear()  # 暂停线程
                self.log_message(f"⏸️ 线程 {thread_id} 已暂停")
                self.update_display()
            else:
                messagebox.showinfo("信息", f"线程 {thread_id} 当前状态: {thread_info['status']}")

    def resume_selected_thread(self):
        """恢复选中的线程"""
        selection = self.thread_listbox.curselection()
        if not selection:
            messagebox.showwarning("警告", "请先选择一个线程")
            return

        selected_text = self.thread_listbox.get(selection[0])
        try:
            thread_id = selected_text.split(' - ')[0].split(' ')[1]  # 提取Thread-X
        except Exception:
            messagebox.showwarning("警告", "无法解析所选线程")
            return

        if thread_id in self.browser_threads:
            thread_info = self.browser_threads[thread_id]
            if thread_info['status'] == 'paused':
                thread_info['status'] = 'running'
                thread_info['pause_event'].set()  # 恢复线程
                self.log_message(f"▶️ 线程 {thread_id} 已恢复")
                self.update_display()
            else:
                messagebox.showinfo("信息", f"线程 {thread_id} 当前状态: {thread_info['status']}")

    def stop_selected_thread(self):
        """停止选中的线程"""
        selection = self.thread_listbox.curselection()
        if not selection:
            messagebox.showwarning("警告", "请先选择一个线程")
            return

        selected_text = self.thread_listbox.get(selection[0])
        try:
            thread_id = selected_text.split(' - ')[0].split(' ')[1]  # 提取Thread-X
        except Exception:
            messagebox.showwarning("警告", "无法解析所选线程")
            return

        if thread_id in self.browser_threads:
            thread_info = self.browser_threads[thread_id]
            if thread_info['status'] in ['running', 'paused', 'starting']:
                thread_info['status'] = 'stopping'
                thread_info['stop_event'].set()
                thread_info['pause_event'].set()  # 确保不会卡在暂停状态
                self.log_message(f"⏹️ 线程 {thread_id} 正在停止")
                self.update_display()
            else:
                messagebox.showinfo("信息", f"线程 {thread_id} 当前状态: {thread_info['status']}")

    def check_thread_status(self):
        """检查线程状态"""
        active_threads = [tid for tid, info in self.browser_threads.items()
                         if info['status'] in ['running', 'paused', 'starting']]

        if active_threads:
            self.log_message(f"⚠️ 仍有 {len(active_threads)} 个线程在运行")
        else:
            self.log_message("✅ 所有线程已停止")
    
    def update_display(self):
        """更新显示 - 线程安全"""
        def _update():
            try:
                # 更新状态
                running = len([t for t in self.browser_threads.values() if t['status'] == 'running'])
                paused = len([t for t in self.browser_threads.values() if t['status'] == 'paused'])
                active = len([t for t in self.browser_threads.values() if t['status'] in ['running', 'starting', 'paused']])

                if running > 0:
                    self.status_label.config(text="状态: 运行中", fg='#28a745')
                elif paused > 0:
                    self.status_label.config(text="状态: 已暂停", fg='#ffc107')
                else:
                    self.status_label.config(text="状态: 就绪", fg='#6c757d')

                # 显示详细的线程状态
                if paused > 0:
                    self.threads_label.config(text=f"线程: {running}运行 {paused}暂停/{self.config['max_threads']}")
                else:
                    self.threads_label.config(text=f"线程: {active}/{self.config['max_threads']}")

                # 更新线程列表
                self.thread_listbox.delete(0, tk.END)
                for thread_id, info in self.browser_threads.items():
                    status_emoji = {
                        'starting': '🔄',
                        'running': '▶️',
                        'paused': '⏸️',
                        'stopping': '⏹️',
                        'stopped': '🛑',
                        'finished': '✅',
                        'error': '❌'
                    }.get(info['status'], '❓')

                    # 显示配置文件信息
                    profile_name = info.get('profile_name', 'Unknown')
                    profile_short = profile_name[:12] + "..." if len(profile_name) > 12 else profile_name

                    self.thread_listbox.insert(tk.END, f"{status_emoji} {thread_id} - {info['status']} ({profile_short})")
            except tk.TclError:
                # GUI已关闭，忽略错误
                pass

        # 确保在主线程中执行GUI更新
        try:
            self.root.after(0, _update)
        except (tk.TclError, RuntimeError):
            # GUI已关闭，忽略错误
            pass
    
    def log_message(self, message):
        """记录日志 - 线程安全"""
        def _log():
            timestamp = datetime.now().strftime("%H:%M:%S")
            formatted_message = f"[{timestamp}] {message}\n"

            try:
                self.log_text.insert(tk.END, formatted_message)
                self.log_text.see(tk.END)

                # 限制日志行数
                lines = int(self.log_text.index('end-1c').split('.')[0])
                if lines > 1000:
                    self.log_text.delete('1.0', '500.0')
            except tk.TclError:
                # GUI已关闭，忽略错误
                pass

            print(formatted_message.strip())

        # 确保在主线程中执行GUI更新
        try:
            self.root.after(0, _log)
        except (tk.TclError, RuntimeError):
            # GUI已关闭，只打印到控制台
            timestamp = datetime.now().strftime("%H:%M:%S")
            print(f"[{timestamp}] {message}")
    
    def clear_logs(self):
        """清空日志"""
        self.log_text.delete(1.0, tk.END)
        self.log_message("🗑️ 日志已清空")
    
    def save_logs(self):
        """保存日志"""
        file_path = filedialog.asksaveasfilename(
            title="保存日志",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")]
        )
        
        if file_path:
            try:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(self.log_text.get(1.0, tk.END))
                self.log_message(f"💾 日志已保存: {os.path.basename(file_path)}")
            except Exception as e:
                messagebox.showerror("错误", f"保存日志失败: {e}")

    # 已移除测试书签注入功能，避免混淆
    
    def on_closing(self):
        """窗口关闭"""
        if self.is_running:
            if messagebox.askokcancel("确认退出", "程序正在运行，确定退出吗？"):
                self.stop_all_automation()
                self.save_config()
                self.root.destroy()
        else:
            self.save_config()
            self.root.destroy()

def main():
    """主函数"""
    app = SimpleLinkenGUI()
    app.root.mainloop()

if __name__ == "__main__":
    main()
