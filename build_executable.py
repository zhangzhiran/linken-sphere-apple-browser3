#!/usr/bin/env python3
"""
精简版可执行文件构建脚本（Windows/macOS）
- Windows 生成 .exe（本机运行）
- macOS 生成 .app（需在 mac 上运行或用 GitHub Actions）
- 打包入口：simple_linken_gui.py
- 同时打包扩展：extensions/bookmarks_helper（用于书签写入）
"""

import platform
import subprocess
import sys
from pathlib import Path


def install_deps():
    print("📦 安装打包依赖…")
    deps = [
        "pyinstaller>=6.0.0",
        "requests>=2.31.0",
        "playwright>=1.40.0",
    ]
    for dep in deps:
        subprocess.run([sys.executable, "-m", "pip", "install", dep], check=True)


def write_spec():
    sysname = platform.system()
    exe_name = "LinkenSphereAppleBrowser.exe" if sysname == "Windows" else "LinkenSphereAppleBrowser"
    console = False if sysname == "Windows" else True
    icon_path = "app_icon.ico" if sysname == "Windows" else ("app_icon.icns" if Path("app_icon.icns").exists() else None)
    icon_line = f"icon='{icon_path}'," if icon_path and Path(icon_path).exists() else ""

    spec = f"""# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path

block_cipher = None

datas = []
if Path('blocked_urls.py').exists():
    datas.append(('blocked_urls.py', '.'))

# 扩展目录打包（递归）
extroot = Path('extensions')/ 'bookmarks_helper'
if extroot.exists():
    for p in extroot.rglob('*'):
        if p.is_file():
            datas.append((str(p), str(p.parent)))

a = Analysis(['simple_linken_gui.py'],
             pathex=[],
             binaries=[],
             datas=datas,
             hiddenimports=['tkinter','tkinter.ttk','tkinter.scrolledtext','tkinter.filedialog','tkinter.messagebox','requests','playwright','asyncio','threading','json'],
             hookspath=[],
             hooksconfig={{}},
             runtime_hooks=[],
             excludes=[],
             win_no_prefer_redirects=False,
             win_private_assemblies=False,
             cipher=block_cipher,
             noarchive=False)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(pyz,
          a.scripts,
          a.binaries,
          a.zipfiles,
          a.datas,
          [],
          name='{exe_name}',
          debug=False,
          bootloader_ignore_signals=False,
          strip=False,
          upx=True,
          upx_exclude=[],
          runtime_tmpdir=None,
          console={str(console)},
          disable_windowed_traceback=False,
          argv_emulation=False,
          target_arch=None,
          {icon_line}
          )
"""
    Path('linken_sphere_browser.spec').write_text(spec, encoding='utf-8')
    print("✅ 生成 spec: linken_sphere_browser.spec")


def build():
    print("🔨 开始打包…")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm", "linken_sphere_browser.spec"], check=True)
    out = "dist/LinkenSphereAppleBrowser.exe" if platform.system() == "Windows" else "dist/LinkenSphereAppleBrowser.app"
    if Path(out).exists():
        print(f"✅ 打包成功: {out}")
    else:
        print("❌ 打包失败：未找到产物")


def main():
    if not Path('simple_linken_gui.py').exists():
        print('❌ 未找到入口文件 simple_linken_gui.py')
        return
    install_deps()
    write_spec()
    build()


if __name__ == '__main__':
    main()

