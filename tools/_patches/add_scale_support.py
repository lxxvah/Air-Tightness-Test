# -*- coding: utf-8 -*-
"""fix_scale_final.py — 回归纯 APP_SCALE 缩放方案

做三件事：
  ① 回滚所有 fix_* 脚本对 main_window.py 的改动
  ② 用最简方案重建 _build_ui（无 QScrollArea）
  ③ 保证主窗口最小尺寸跟随缩放
"""
import io
import os
import shutil

ROOT = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(ROOT, "ui", "main_window.py")


def backup(path):
    dst = path + ".bak_final"
    if not os.path.exists(dst):
        shutil.copy2(path, dst)
        print(f"  💾 已备份 → {os.path.basename(dst)}")


def main():
    print("═" * 60)
    print("  回归纯 APP_SCALE 缩放方案")
    print("═" * 60)

    if not os.path.isfile(TARGET):
        print(f"✘ 找不到 {TARGET}")
        return

    backup(TARGET)
    s = io.open(TARGET, encoding="utf-8").read()
    changed = 0

    # ═══════════════════════════════════════════════════════════
    # ① 回滚 _build_ui：从 QScrollArea 版本回到简单版本
    # ═══════════════════════════════════════════════════════════
    old_build_ui = '''    def _build_ui(self):
        from PySide6.QtWidgets import QScrollArea

        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 24)
        root.setSpacing(20)

        body = QHBoxLayout()
        body.setSpacing(20)

        # ── 左侧（滚动区）──
        left_widget = QWidget()
        # ★ 最小宽度：保证 4 列输入框不被压缩（缩放 0.75 时约 760）
        left_widget.setMinimumWidth(px(760))
        left = QVBoxLayout(left_widget)
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(20)
        left.addWidget(self._card_params(), 0)
        left.addWidget(self._card_chart(), 1)
        left.addWidget(self._card_log(), 0)

        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        left_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        left_scroll.setWidget(left_widget)

        # ── 右侧（滚动区）──
        right_widget = QWidget()
        # ★ 最小宽度：保证右侧卡片能容下（缩放 0.75 时约 340）
        right_widget.setMinimumWidth(px(340))
        right = QVBoxLayout(right_widget)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(20)
        right.addWidget(self._card_actions(), 0)
        right.addWidget(self._card_status(), 0)
        right.addWidget(self._card_result(), 1)

        right_scroll = QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        right_scroll.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        right_scroll.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        right_scroll.setWidget(right_widget)

        body.addWidget(left_scroll, 65)
        body.addWidget(right_scroll, 35)
        root.addLayout(body, 1)'''

    new_build_ui = '''    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)

        root = QVBoxLayout(central)
        root.setContentsMargins(px(24), px(20), px(24), px(24))
        root.setSpacing(px(20))

        body = QHBoxLayout()
        body.setSpacing(px(20))

        left = QVBoxLayout()
        left.setSpacing(px(20))
        left.addWidget(self._card_params(), 0)
        left.addWidget(self._card_chart(), 1)
        left.addWidget(self._card_log(), 0)

        right = QVBoxLayout()
        right.setSpacing(px(20))
        right.addWidget(self._card_actions(), 0)
        right.addWidget(self._card_status(), 0)
        right.addWidget(self._card_result(), 1)

        body.addLayout(left, 65)
        body.addLayout(right, 35)
        root.addLayout(body, 1)'''

    if old_build_ui in s:
        s = s.replace(old_build_ui, new_build_ui, 1)
        print("  ✔ ① _build_ui 回滚到无 QScrollArea 版本")
        changed += 1
    elif "def _build_ui(self):\n        from PySide6.QtWidgets import QScrollArea" not in s:
        print("  ℹ ① _build_ui 已经是简版，跳过")
    else:
        print("  ⚠ ① 未找到 QScrollArea 版 _build_ui")

    # ═══════════════════════════════════════════════════════════
    # ② 输入框宽度：改回用 fontMetrics + 小 padding
    #    去掉所有"× 1.8 / × 2.0"的复杂计算，简单点
    # ═══════════════════════════════════════════════════════════
    # 目标压力
    s = s.replace(
        '''        _txt = "400  mmHg"
        _w = int(self.inp_pressure.fontMetrics().horizontalAdvance(_txt) * 1.8) + px(40)
        self.inp_pressure.setMinimumWidth(_w)''',
        '''        _txt = "400  mmHg"
        _w = self.inp_pressure.fontMetrics().horizontalAdvance(_txt) + px(36)
        self.inp_pressure.setMinimumWidth(_w)''',
        1
    )
    # 稳压时间
    s = s.replace(
        '''            _txt = "300  s"
            _w = int(self.inp_duration.fontMetrics().horizontalAdvance(_txt) * 1.8) + px(40)
            self.inp_duration.setMinimumWidth(_w)''',
        '''            _txt = "300  s"
            _w = self.inp_duration.fontMetrics().horizontalAdvance(_txt) + px(36)
            self.inp_duration.setMinimumWidth(_w)''',
        1
    )
    # 合格阈值
    s = s.replace(
        '''        _txt = "20.00  mmHg/min"
        _w = int(self.inp_threshold.fontMetrics().horizontalAdvance(_txt) * 1.8) + px(40)
        self.inp_threshold.setMinimumWidth(_w)''',
        '''        _txt = "20.00  mmHg/min"
        _w = self.inp_threshold.fontMetrics().horizontalAdvance(_txt) + px(36)
        self.inp_threshold.setMinimumWidth(_w)''',
        1
    )
    # 袖带类型
    s = s.replace(
        '''            _txt = "内部袖带 (0x01)"
            _w = int(self.inp_cuff.fontMetrics().horizontalAdvance(_txt) * 1.8) + px(40)
            self.inp_cuff.setMinimumWidth(_w)''',
        '''            _txt = "内部袖带 (0x01)"
            _w = self.inp_cuff.fontMetrics().horizontalAdvance(_txt) + px(56)
            self.inp_cuff.setMinimumWidth(_w)''',
        1
    )
    # 量测时间
    s = s.replace(
        '''            _txt = "999  s"
            _w = int(self.inp_measure_time.fontMetrics().horizontalAdvance(_txt) * 1.8) + px(40)
            self.inp_measure_time.setMinimumWidth(_w)''',
        '''            _txt = "999  s"
            _w = self.inp_measure_time.fontMetrics().horizontalAdvance(_txt) + px(36)
            self.inp_measure_time.setMinimumWidth(_w)''',
        1
    )
    # BPA 校准
    s = s.replace(
        '''            _w_cal = int(cal_w.fontMetrics().horizontalAdvance("☐  100.0  mmHg/min") * 1.8) + px(40)
            cal_w.setMinimumWidth(_w_cal)''',
        '''            _w_cal = cal_w.fontMetrics().horizontalAdvance("☐  100.0  mmHg/min") + px(36)
            cal_w.setMinimumWidth(_w_cal)''',
        1
    )
    print("  ✔ ② 输入框宽度改回简单版")
    changed += 1

    # ═══════════════════════════════════════════════════════════
    # ③ 删除"兜底块"（跟上面重复）
    # ═══════════════════════════════════════════════════════════
    import re
    # 匹配 "★ 兜底" 开始的整段
    pattern = re.compile(
        r'        # ★ 兜底：强制给所有输入框设最小宽度.*?\n'
        r'(?:.*?\n)*?'
        r'        if hasattr\(self, "inp_calibration"\):\n'
        r'            _txt = "100\.0  mmHg/min"\n'
        r'            _w = [^\n]+\n'
        r'            self\.inp_calibration\.setMinimumWidth\([^\n]+\)\n',
        re.MULTILINE
    )
    m = pattern.search(s)
    if m:
        s = s[:m.start()] + s[m.end():]
        print("  ✔ ③ 删除重复的兜底块")
        changed += 1

    # ═══════════════════════════════════════════════════════════
    # ④ 主窗口最小尺寸
    # ═══════════════════════════════════════════════════════════
    if "self.setMinimumSize(px(800), px(540))" in s:
        s = s.replace(
            "self.setMinimumSize(px(800), px(540))",
            "self.setMinimumSize(px(1120), px(720))",
            1
        )
        print("  ✔ ④ 主窗口最小尺寸回到 1120×720")
        changed += 1
    elif "self.setMinimumSize(px(1120), px(720))" in s:
        print("  ℹ ④ 主窗口最小尺寸已是 1120×720")
    else:
        print("  ⚠ ④ 未找到主窗口最小尺寸设置")

    # ═══════════════════════════════════════════════════════════
    # 写回
    # ═══════════════════════════════════════════════════════════
    if changed == 0:
        print("\n⚠ 没有任何改动")
        return

    io.open(TARGET, "w", encoding="utf-8").write(s)
    print(f"\n📝 共修改 {changed} 处")
    print("\n" + "═" * 60)
    print("  ✅ 完成")
    print("═" * 60)
    print("\n验证：")
    print("  python -m py_compile ui/main_window.py")
    print("  python main.py")


if __name__ == "__main__":
    main()