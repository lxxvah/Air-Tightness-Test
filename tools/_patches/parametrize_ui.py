# -*- coding: utf-8 -*-
"""parametrize_ui.py — 把所有 UI 硬编码 px 改成 px(N)

原则：
  · 所有 font-size: Npx → font-size:{px(N)}px
  · 所有 padding: Npx Npx → padding:{px(N)}px {px(N)}px
  · 所有 border-radius: Npx → border-radius:{px(N)}px
  · 所有 setFixedSize(N, N) → setFixedSize(px(N), px(N))
  · 所有 setFixedHeight(N) / setFixedWidth(N) / setMinimumHeight(N)
  · 所有 setContentsMargins(N, N, N, N) → px()
  · 所有 setSpacing(N) → setSpacing(px(N))
  · 所有 setPixelSize(N) → setPixelSize(px(N))
  · 所有 QFont.setPixelSize 同理

用法（项目根目录）：
    python parametrize_ui.py
"""
import io
import os
import re
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))

FILES = [
    "ui/main_window.py",
    "ui/pressure_chart.py",
    "ui/batch_test_dialog.py",
    "ui/serial_dialog.py",
    "ui/about_dialog.py",
]


def backup(rel):
    src = os.path.join(ROOT, rel)
    if not os.path.isfile(src):
        return
    dst = src + ".bak_param"
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print(f"  💾 已备份 → {os.path.basename(dst)}")


def ensure_px_import(s, rel):
    """确保 from core.config import ... 里有 px"""
    # 已有 px, 或 import px
    if re.search(r'^\s*px\s*,', s, re.MULTILINE):
        return s, False
    if 'from core.config import px' in s:
        return s, False

    # 找 from core.config import (
    m = re.search(r'from core\.config import \(\s*\n(.*?)\)', s, re.DOTALL)
    if m:
        block = m.group(0)
        # 在 COLORS as C 后加 px
        if 'px' not in block:
            new_block = block.replace(
                "    COLORS as C,",
                "    COLORS as C,\n    px,   # ★ 全局缩放",
                1
            )
            if new_block == block:
                # 备用锚点
                new_block = block.replace(
                    "from core.config import (",
                    "from core.config import (\n    px,",
                    1
                )
            s = s.replace(block, new_block, 1)
            return s, True

    # 单行 import
    m2 = re.search(r'from core\.config import ([^\n]+)', s)
    if m2 and 'px' not in m2.group(1):
        new_line = m2.group(0) + ', px'
        s = s.replace(m2.group(0), new_line, 1)
        return s, True

    return s, False


def process(rel):
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        print(f"  ✘ {rel} 不存在")
        return
    s = io.open(path, encoding="utf-8").read()
    n_total = 0

    # ① 确保 import px
    s, changed = ensure_px_import(s, rel)
    if changed:
        print(f"  ✔ {rel} 加 px import")
        n_total += 1

    # ② font-size: Npx → font-size:{px(N)}px
    #   但要跳过 config.py 里的 build_global_qss（那是 config 自己处理）
    def _fs(m):
        return f"font-size:{{px({m.group(1)})}}px"
    s, n = re.subn(r'font-size:\s*(\d+)px', _fs, s)
    n_total += n
    if n:
        print(f"  ✔ {rel} font-size: Npx（{n} 处）")

    # ③ padding: Npx Npx
    def _pad2(m):
        return f"padding:{{px({m.group(1)})}}px {{px({m.group(2)})}}px"
    s, n = re.subn(r'padding:\s*(\d+)px\s+(\d+)px', _pad2, s)
    n_total += n
    if n:
        print(f"  ✔ {rel} padding: Npx Npx（{n} 处）")

    # ④ padding: Npx
    def _pad1(m):
        return f"padding:{{px({m.group(1)})}}px"
    s, n = re.subn(r'padding:\s*(\d+)px(?!\s*\d)', _pad1, s)
    n_total += n
    if n:
        print(f"  ✔ {rel} padding: Npx（{n} 处）")

    # ⑤ border-radius: Npx
    def _br(m):
        return f"border-radius:{{px({m.group(1)})}}px"
    s, n = re.subn(r'border-radius:\s*(\d+)px', _br, s)
    n_total += n
    if n:
        print(f"  ✔ {rel} border-radius: Npx（{n} 处）")

    # ⑥ setFixedSize(N, N)
    def _fsize(m):
        return f"setFixedSize(px({m.group(1)}), px({m.group(2)}))"
    s, n = re.subn(r'setFixedSize\(\s*(\d+)\s*,\s*(\d+)\s*\)', _fsize, s)
    n_total += n
    if n:
        print(f"  ✔ {rel} setFixedSize（{n} 处）")

    # ⑦ setFixedHeight(N) / setFixedWidth(N)
    def _fh(m):
        return f"setFixedHeight(px({m.group(1)}))"
    s, n = re.subn(r'setFixedHeight\(\s*(\d+)\s*\)', _fh, s)
    n_total += n

    def _fw(m):
        return f"setFixedWidth(px({m.group(1)}))"
    s, n = re.subn(r'setFixedWidth\(\s*(\d+)\s*\)', _fw, s)
    n_total += n

    # ⑧ setMinimumHeight / setMinimumWidth / setMaximumHeight / setMaximumWidth
    def _mh(m):
        return f"setMinimumHeight(px({m.group(1)}))"
    s, n = re.subn(r'setMinimumHeight\(\s*(\d+)\s*\)', _mh, s)
    n_total += n

    def _mw(m):
        return f"setMinimumWidth(px({m.group(1)}))"
    s, n = re.subn(r'setMinimumWidth\(\s*(\d+)\s*\)', _mw, s)
    n_total += n

    # ⑨ setContentsMargins(N, N, N, N)
    def _cm(m):
        return (f"setContentsMargins(px({m.group(1)}), px({m.group(2)}), "
                f"px({m.group(3)}), px({m.group(4)}))")
    s, n = re.subn(
        r'setContentsMargins\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)',
        _cm, s
    )
    n_total += n

    # ⑩ setSpacing(N)
    def _sp(m):
        return f"setSpacing(px({m.group(1)}))"
    s, n = re.subn(r'setSpacing\(\s*(\d+)\s*\)', _sp, s)
    n_total += n
    if n:
        print(f"  ✔ {rel} setSpacing（{n} 处）")

    # ⑪ setPixelSize(N)（QFont）
    def _ps(m):
        return f"setPixelSize(px({m.group(1)}))"
    s, n = re.subn(r'setPixelSize\(\s*(\d+)\s*\)', _ps, s)
    n_total += n

    # ⑫ resize(N, N) / setMinimumSize(N, N)（仅 main_window）
    if rel == "ui/main_window.py":
        def _rs(m):
            return f"resize(px({m.group(1)}), px({m.group(2)}))"
        s, n = re.subn(r'\.resize\(\s*(\d+)\s*,\s*(\d+)\s*\)', _rs, s)
        n_total += n

        def _ms(m):
            return f"setMinimumSize(px({m.group(1)}), px({m.group(2)}))"
        s, n = re.subn(r'setMinimumSize\(\s*(\d+)\s*,\s*(\d+)\s*\)', _ms, s)
        n_total += n

    # ⑬ 处理 f-string 嵌套问题：`{px(N)}` 在非 f-string 里会出现语法错误
    #    简单判断：如果原字符串里有 f" 则 OK
    #    脚本不检测，出语法错误时手动修

    io.open(path, "w", encoding="utf-8").write(s)
    print(f"  📝 {rel}（共 {n_total} 处）\n")


def main():
    print("═" * 60)
    print("  参数化 UI：所有硬编码 px → px(N)")
    print("═" * 60)

    print("\n[0/2] 备份")
    for rel in FILES:
        backup(rel)

    print("\n[1/2] 处理各文件")
    for rel in FILES:
        process(rel)

    print("═" * 60)
    print("  ✅ 完成")
    print("═" * 60)
    print("\n检查：")
    for rel in FILES:
        print(f"  python -m py_compile {rel}")
    print("  python main.py")


if __name__ == "__main__":
    main()