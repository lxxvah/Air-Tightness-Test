# -*- coding: utf-8 -*-
"""fix_bpa_checkbox.py — 仅去除 BPA 校准复合控件的外边框"""

import os

BASE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(BASE, "ui", "auto_param_grid.py")

def apply_patch():
    if not os.path.isfile(TARGET):
        print(f"❌ 找不到文件: {TARGET}")
        return

    with open(TARGET, "r", encoding="utf-8") as f:
        content = f.read()

    # 1. 在 _make_widget 中，给 check_dspin 的容器去掉背景和边框
    old_make = """        elif kind == "check_dspin":
            w = QWidget()
            h = QHBoxLayout(w)"""
    
    new_make = """        elif kind == "check_dspin":
            w = QWidget()
            # ★ 新增：清除这个复合控件的默认白底和边框
            w.setStyleSheet("background: transparent; border: none;")
            h = QHBoxLayout(w)"""

    # 2. 在 _rebuild_style 中，跳过给这个复合控件强制套用样式
    old_style = """            else:
                # ★ 关键修复 2：强制重置真正输入框的样式，解决“合格阈值”左侧和顶部边框消失的 Bug
                widget.setStyleSheet("""
    
    new_style = """            else:
                # ★ 新增：如果是包含复选框的复合控件，跳过样式覆盖，防止加框
                if hasattr(widget, "_chk"):
                    continue
                    
                # ★ 关键修复 2：强制重置真正输入框的样式，解决“合格阈值”左侧和顶部边框消失的 Bug
                widget.setStyleSheet("""

    modified = False

    if old_make in content:
        content = content.replace(old_make, new_make)
        modified = True
    else:
        print("  ⏭  [1/2] _make_widget 中未找到匹配代码，可能已修改。")

    if old_style in content:
        content = content.replace(old_style, new_style)
        modified = True
    else:
        print("  ⏭  [2/2] _rebuild_style 中未找到匹配代码，可能已修改。")

    if modified:
        with open(TARGET, "w", encoding="utf-8") as f:
            f.write(content)
        print("✅ 修复完成！已去除 BPA 校准外框。请重启程序查看。")
    else:
        print("⚠ 未做修改，请检查代码是否已经是修复后的状态。")

if __name__ == "__main__":
    apply_patch()