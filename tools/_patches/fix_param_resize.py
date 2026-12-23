# -*- coding: utf-8 -*-
"""clean_project.py — 清理项目 dead code + 归档临时脚本

做 3 件事：
  ① 清理代码内 dead code（main_window / panel / runner / config）
  ② 移动根目录临时脚本到 tools/_patches/
  ③ 保留最近 1 份 .bak_* 备份，其余移到 tools/_bak_archive/
"""
import io
import os
import re
import shutil
import time

ROOT = os.path.dirname(os.path.abspath(__file__))


def backup_file(rel):
    src = os.path.join(ROOT, rel)
    if not os.path.isfile(src):
        return
    dst = src + ".bak_clean"
    if not os.path.exists(dst):
        shutil.copy2(src, dst)
        print(f"  💾 已备份 → {os.path.basename(dst)}")


def patch(rel, patches):
    path = os.path.join(ROOT, rel)
    if not os.path.isfile(path):
        print(f"  ⚠ 文件不存在：{rel}")
        return
    s = io.open(path, encoding="utf-8").read()
    n = 0
    for old, new, tag in patches:
        if old not in s:
            print(f"  ⚠ SKIP {tag}")
            continue
        s = s.replace(old, new, 1)
        print(f"  ✔ {tag}")
        n += 1
    io.open(path, "w", encoding="utf-8").write(s)
    print(f"  📝 {rel}（{n} 处）\n")


# ═══════════════════════════════════════════════════════════════════
# ① main_window.py 清理
# ═══════════════════════════════════════════════════════════════════
PATCH_MAIN = [
    # 1. 删重复的看门狗关闭
    (
        '''        # ★ 测试完成，关闭看门狗（BUG 5）
        if hasattr(self.worker, "set_watchdog"):
            self.worker.set_watchdog(False)

        # ★ 测试完成，关闭看门狗（BUG 5）
        if hasattr(self.worker, "set_watchdog"):
            self.worker.set_watchdog(False)''',
        '''        # ★ 测试完成，关闭看门狗（BUG 5）
        if hasattr(self.worker, "set_watchdog"):
            self.worker.set_watchdog(False)''',
        "①-1 删重复的看门狗关闭"
    ),

    # 2. 删 import BatchTestDialog
    (
        '''from ui.serial_dialog import SerialDialog
from ui.batch_test_dialog import BatchTestDialog
from ui.batch_runner import BatchRunner''',
        '''from ui.serial_dialog import SerialDialog
from ui.batch_runner import BatchRunner''',
        "①-2 删 import BatchTestDialog"
    ),

    # 3. _batch_dialog → _batch_panel（保留兼容，避免批量事件丢失）
    #    用 _batch_panel 替代
    (
        '''    def _on_batch_test_started(self, current: int, total: int, params: dict):
        if self._batch_dialog and self._batch_dialog.isVisible():
            self._batch_dialog.notify_test_started(current, total, params)

    def _on_batch_test_finished(self, index: int, result: dict):
        if not (self._batch_dialog and self._batch_dialog.isVisible()):
            return
        target = (self._batch_runner.get_params(index).get("pressure", 0)
                  if self._batch_runner else 0)
        self._batch_dialog.notify_test_result(index, {**result,
                                                     "target_pressure": target})''',
        '''    def _on_batch_test_started(self, current: int, total: int, params: dict):
        if self._batch_panel is not None and self._batch_panel.isVisible():
            self._batch_panel.notify_test_started(current, total, params)

    def _on_batch_test_finished(self, index: int, result: dict):
        if self._batch_panel is None or not self._batch_panel.isVisible():
            return
        target = (self._batch_runner.get_params(index).get("pressure", 0)
                  if self._batch_runner else 0)
        self._batch_panel.notify_test_result(index, {**result,
                                                     "target_pressure": target})''',
        "①-3 _batch_dialog → _batch_panel（批量测试事件）"
    ),

    # 4. _on_batch_started 里的 _batch_dialog 引用
    (
        '''        if not plan:
            self._log("⚠ 批量计划为空")
            if self._batch_dialog:
                self._batch_dialog.notify_batch_finished("无任务")
            return''',
        '''        if not plan:
            self._log("⚠ 批量计划为空")
            if self._batch_panel is not None:
                self._batch_panel.notify_batch_finished("无任务")
            return''',
        "①-4 _on_batch_started 里的 _batch_dialog"
    ),

    # 5. _on_batch_finished 里的 _batch_dialog
    (
        '''        if self._batch_dialog and self._batch_dialog.isVisible():
            self._batch_dialog.notify_batch_finished(reason)

        self._auto_save_batch()
        self._close_log_stream()''',
        '''        if self._batch_panel is not None and self._batch_panel.isVisible():
            self._batch_panel.notify_batch_finished(reason)

        self._auto_save_batch()
        self._close_log_stream()''',
        "①-5 _on_batch_finished 里的 _batch_dialog"
    ),

    # 6. 删 _on_batch_closed（现在不用）
    (
        '''    def _on_batch_closed(self, _):
        if self._in_batch:
            self._on_batch_stop_requested()
        self._batch_dialog = None

''',
        '',
        "①-6 删 _on_batch_closed"
    ),

    # 7. _auto_save_batch 里的 _batch_dialog → _batch_panel
    (
        '''    def _auto_save_batch(self):
        if self._batch_start_dt is None or self._batch_dialog is None:
            return
        try:
            tbl = self._batch_dialog.step_table''',
        '''    def _auto_save_batch(self):
        if self._batch_start_dt is None or self._batch_panel is None:
            return
        try:
            tbl = self._batch_panel.step_table''',
        "①-7 _auto_save_batch 里的 _batch_dialog"
    ),

    # 8. _auto_save_batch 里剩余 _batch_dialog 引用
    (
        '''            for row in range(tbl.rowCount()):
                p = tbl.cellWidget(row, self._batch_dialog.COL_PRESSURE).value()
                _dw = tbl.cellWidget(row, self._batch_dialog.COL_DURATION)
                if hasattr(_dw, "value"):
                    d = _dw.value()
                else:
                    # BPA700：稳压列是 QLabel，用 measure_time 代替
                    _mw = tbl.cellWidget(row, self._batch_dialog.COL_MEASURE_TIME)
                    d = _mw.value() if _mw else BPA700_DEFAULTS["measure_time"]
                t = tbl.cellWidget(row, self._batch_dialog.COL_THRESHOLD).value()
                c = tbl.cellWidget(row, self._batch_dialog.COL_COUNT).value()
                plan_rows.append((p, d, f"{t:.2f}", c))

            rtb = self._batch_dialog.result_table''',
        '''            for row in range(tbl.rowCount()):
                p = tbl.cellWidget(row, self._batch_panel.COL_PRESSURE).value()
                _dw = tbl.cellWidget(row, self._batch_panel.COL_DURATION)
                if hasattr(_dw, "value"):
                    d = _dw.value()
                else:
                    # BPA700：稳压列是 QLabel，用 measure_time 代替
                    _mw = tbl.cellWidget(row, self._batch_panel.COL_MEASURE_TIME)
                    d = _mw.value() if _mw else BPA700_DEFAULTS["measure_time"]
                t = tbl.cellWidget(row, self._batch_panel.COL_THRESHOLD).value()
                c = tbl.cellWidget(row, self._batch_panel.COL_COUNT).value()
                plan_rows.append((p, d, f"{t:.2f}", c))

            rtb = self._batch_panel.result_table''',
        "①-8 _auto_save_batch 剩余引用"
    ),

    # 9. 删 __init__ 里的 _batch_dialog 初始化
    (
        '''        # 批量
        self._batch_dialog       = None
        self._batch_runner       = None
        self._in_batch           = False
        self._pending_batch_plan = None''',
        '''        # 批量
        self._batch_runner       = None
        self._in_batch           = False
        self._pending_batch_plan = None''',
        "①-9 删 _batch_dialog 初始化"
    ),

    # 10. _start_test_run 里删 _batch_round_ended 死属性
    (
        '''        if is_batch_round:
            self._batch_round_ended = False

''',
        '',
        "①-10 删 _batch_round_ended 死属性"
    ),
]


# ═══════════════════════════════════════════════════════════════════
# ② batch_runner.py 清理
# ═══════════════════════════════════════════════════════════════════
PATCH_RUNNER = [
    (
        '''        self._waiting_round_end: bool = False
        self._round_already_ended: bool = False   # ★ 曲线先停的标记
        self._round_already_ended: bool = False   # ★ 曲线先停的标记''',
        '''        self._waiting_round_end: bool = False
        self._round_already_ended: bool = False   # ★ 曲线先停的标记''',
        "②-1 删重复的 _round_already_ended 定义"
    ),
    (
        '''        self._waiting_round_end = False
        self._round_already_ended = False
        self._round_already_ended = False
        self.log.emit(f"╚═ 批量测试结束（{reason}）═")''',
        '''        self._waiting_round_end = False
        self._round_already_ended = False
        self.log.emit(f"╚═ 批量测试结束（{reason}）═")''',
        "②-2 删 _finish 里重复的 _round_already_ended"
    ),
]


# ═══════════════════════════════════════════════════════════════════
# ③ config.py 清理
# ═══════════════════════════════════════════════════════════════════
PATCH_CFG = [
    # 删 GLOBAL_QSS 占位
    (
        '''# 兼容旧 import：模块加载时构造一次（运行时请用 build_global_qss()）
GLOBAL_QSS = ''   # 在 main.py 里用 build_global_qss() 替代
''',
        '',
        "③-1 删 GLOBAL_QSS 占位"
    ),

    # 删 SIMULATION 字典
    (
        '''SIMULATION = {
    "inflate_sec":  4.0,     # 充气时长（秒）
    "leak_coeff":   0.018,   # 泄漏系数
}
''',
        '',
        "③-2 删 SIMULATION 字典"
    ),

    # 删未用的 BASE_*_FONT_PX（保留 BASE_FONT_PX）
    (
        '''# 基准字号
BASE_FONT_PX        = 14
BASE_LOG_FONT_PX    = 12
BASE_TITLE_FONT_PX  = 20
BASE_RESULT_FONT_PX = 32
BASE_STATUS_FONT_PX = 22
BASE_LIVE_FONT_PX   = 26''',
        '''# 基准字号
BASE_FONT_PX        = 14''',
        "③-3 删未用的 BASE_*_FONT_PX"
    ),
]


# ═══════════════════════════════════════════════════════════════════
# ④ 归档临时脚本
# ═══════════════════════════════════════════════════════════════════
TEMP_SCRIPTS = [
    "add_scale_support.py", "add_scale_menu_v2.py", "convert_to_panel.py",
    "fix_all_bugs.py", "fix_batch_import_final.py", "fix_batch_btn.py",
    "fix_btn_2rows.py", "fix_btn_right_align.py", "fix_btn_final.py",
    "fix_imports.py", "fix_imports_final.py", "fix_layout_v3.py",
    "fix_layout_v4.py", "fix_min_height.py", "fix_panel_width.py",
    "fix_param_resize.py", "fix_param_width.py", "fix_param_width_v2.py",
    "fix_scale_final.py", "fix_scale_layout.py", "fix_scale_min_size.py",
    "fix_three.py", "fix_ui_polish.py", "parametrize_ui.py",
    "parametrize_ui_full.py", "panel_tight_params.py",
    "_patch_batch.py", "_patch_main_win.py", "fix_devices.py",
]


def archive_temp_scripts():
    print("\n[4/4] 归档临时脚本")
    dst_dir = os.path.join(ROOT, "tools", "_patches")
    os.makedirs(dst_dir, exist_ok=True)
    n = 0
    for f in TEMP_SCRIPTS:
        src = os.path.join(ROOT, f)
        if os.path.isfile(src):
            dst = os.path.join(dst_dir, f)
            if not os.path.exists(dst):
                shutil.move(src, dst)
                n += 1
                print(f"    → {f}")
    print(f"  ✔ 移动 {n} 个脚本到 tools/_patches/")


def archive_bak_files():
    print("\n[4/4-附加] 归档多余 .bak 文件")
    dst_dir = os.path.join(ROOT, "tools", "_bak_archive")
    os.makedirs(dst_dir, exist_ok=True)

    # 收集所有 .bak_* 文件
    bak_files = []
    for root, dirs, files in os.walk(ROOT):
        # 跳过归档目录自身
        if "_bak_archive" in root or "_patches" in root:
            continue
        for f in files:
            if ".bak_" in f:
                bak_files.append(os.path.join(root, f))

    # 按 mtime 降序，每组"原始文件"保留最新 1 份
    bak_files.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    kept = set()
    moved = 0
    for p in bak_files:
        # 原始文件路径 = 去掉 .bak_xxx
        base = re.sub(r'\.bak_[^/\\]+$', '', p)
        if base not in kept:
            kept.add(base)
            continue
        # 移动到归档
        dst = os.path.join(dst_dir, os.path.basename(p))
        if not os.path.exists(dst):
            shutil.move(p, dst)
            moved += 1
    print(f"  ✔ 保留 {len(kept)} 份最新备份，其余 {moved} 份归档")


# ═══════════════════════════════════════════════════════════════════
def main():
    print("═" * 60)
    print("  项目清理：dead code + 临时脚本归档")
    print("═" * 60)

    print("\n[0/4] 备份目标文件")
    for rel in ("ui/main_window.py", "ui/batch_runner.py", "core/config.py"):
        backup_file(rel)

    print("\n[1/4] main_window.py 清理")
    patch("ui/main_window.py", PATCH_MAIN)

    print("[2/4] batch_runner.py 清理")
    patch("ui/batch_runner.py", PATCH_RUNNER)

    print("[3/4] config.py 清理")
    patch("core/config.py", PATCH_CFG)

    print("[4/4] 归档")
    archive_temp_scripts()
    archive_bak_files()

    print("\n" + "═" * 60)
    print("  ✅ 完成")
    print("═" * 60)
    print("\n验证：")
    print("  python -m py_compile ui/main_window.py")
    print("  python -m py_compile ui/batch_runner.py")
    print("  python -m py_compile core/config.py")
    print("  python main.py")


if __name__ == "__main__":
    main()