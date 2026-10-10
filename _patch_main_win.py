# -*- coding: utf-8 -*-
import io
p = "ui/main_window.py"
s = io.open(p, encoding="utf-8").read()

# ══════════════════════════════════════════════════
# 改动 A：BPA校准输入框收紧宽度
# ══════════════════════════════════════════════════
old_a = """            self.inp_calibration.setSuffix("  mmHg/min")
            cal_lay.addWidget(self.inp_calibration, 1)"""
new_a = """            self.inp_calibration.setSuffix("  mmHg/min")
            _w = self.inp_calibration.fontMetrics().horizontalAdvance("100.0  mmHg/min") + 24
            self.inp_calibration.setFixedWidth(_w)
            cal_lay.addWidget(self.inp_calibration, 0)"""
assert old_a in s, "改动A锚点未找到"
s = s.replace(old_a, new_a, 1)
print("OK A")

# ══════════════════════════════════════════════════
# 改动 B：稳压时间在 BPA700 模式下变成只读 QLabel
# ══════════════════════════════════════════════════
old_b = """        # ── 稳压时间 ──
        self.inp_duration = QSpinBox()
        self.inp_duration.setRange(*TEST_RANGES["duration"])
        self.inp_duration.setValue(TEST_DEFAULTS["duration"])
        self.inp_duration.setSuffix("  s")
        if show_bpa700:
            self.inp_duration.setEnabled(False)
            self.inp_duration.setToolTip("BPA700 内部自动稳压，此值仅记录不生效")
        grid.addWidget(field_label("稳压时间"), 0, col)
        grid.addWidget(self.inp_duration, 1, col)
        grid.setColumnStretch(col, 1)
        col += 1"""
new_b = """        # ── 稳压时间 ──
        if show_bpa700:
            self.inp_duration = QLabel("BPA700自动稳压")
            self.inp_duration.setStyleSheet(
                f"color:{C['mute']}; font-size:14px;"
                f" background:{C['canvas']};"
                f" border:1px solid {C['hairline']};"
                f" border-radius:4px; padding: 8px 12px;")
            self.inp_duration.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.inp_duration.setToolTip("BPA700 内部自动稳压")
            _w2 = self.inp_duration.fontMetrics().horizontalAdvance("BPA700自动稳压") + 28
            self.inp_duration.setFixedWidth(_w2)
        else:
            self.inp_duration = QSpinBox()
            self.inp_duration.setRange(*TEST_RANGES["duration"])
            self.inp_duration.setValue(TEST_DEFAULTS["duration"])
            self.inp_duration.setSuffix("  s")
        grid.addWidget(field_label("稳压时间"), 0, col)
        grid.addWidget(self.inp_duration, 1, col)
        grid.setColumnStretch(col, 1)
        col += 1"""
assert old_b in s, "改动B锚点未找到"
s = s.replace(old_b, new_b, 1)
print("OK B")

# ══════════════════════════════════════════════════
# 改动 C：_collect_params 兼容 QLabel
# ══════════════════════════════════════════════════
old_c = """        params = {
            "pressure":  self.inp_pressure.value(),
            "duration":  self.inp_duration.value(),
            "threshold": self.inp_threshold.value(),
        }"""
new_c = """        _dur = (self.inp_duration.value()
                if hasattr(self.inp_duration, "value")
                else TEST_DEFAULTS["duration"])
        params = {
            "pressure":  self.inp_pressure.value(),
            "duration":  _dur,
            "threshold": self.inp_threshold.value(),
        }"""
assert old_c in s, "改动C锚点未找到"
s = s.replace(old_c, new_c, 1)
print("OK C")

io.open(p, "w", encoding="utf-8").write(s)
print("== ALL OK ==")
