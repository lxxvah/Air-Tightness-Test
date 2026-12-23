# -*- coding: utf-8 -*-
import io
p = "ui/batch_test_dialog.py"
s = io.open(p, encoding="utf-8").read()

# ══════════════════════════════════════════════════
# 改动 D：量测时间输入框收紧宽度
# ══════════════════════════════════════════════════
old_d = """            sp_mt = QSpinBox()
            sp_mt.setRange(*BPA700_DEFAULTS["measure_time_range"])
            sp_mt.setValue(BPA700_DEFAULTS["measure_time"])
            sp_mt.setSuffix(" s")
            sp_mt.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sp_mt.setStyleSheet(self._cell_spin_qss())
            sp_mt.valueChanged.connect(self._update_total_hint)
            self.step_table.setCellWidget(row, self.COL_MEASURE_TIME, sp_mt)"""
new_d = """            sp_mt = QSpinBox()
            sp_mt.setRange(*BPA700_DEFAULTS["measure_time_range"])
            sp_mt.setValue(BPA700_DEFAULTS["measure_time"])
            sp_mt.setSuffix(" s")
            sp_mt.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sp_mt.setStyleSheet(self._cell_spin_qss())
            _wmt = sp_mt.fontMetrics().horizontalAdvance("999  s") + 24
            sp_mt.setFixedWidth(_wmt)
            sp_mt.valueChanged.connect(self._update_total_hint)
            self.step_table.setCellWidget(row, self.COL_MEASURE_TIME, sp_mt)"""
assert old_d in s, "改动D锚点未找到"
s = s.replace(old_d, new_d, 1)
print("OK D")

# ══════════════════════════════════════════════════
# 改动 E：稳压时间在 BPA700 模式下变成 QLabel
# ══════════════════════════════════════════════════
old_e = """        # 稳压时间（BPA700 模式灰化）
        sp_d = QSpinBox()
        sp_d.setRange(*TEST_RANGES["duration"])
        sp_d.setValue(duration)
        sp_d.setSuffix(" s")
        sp_d.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sp_d.setStyleSheet(self._cell_spin_qss())
        sp_d.valueChanged.connect(self._update_total_hint)
        if self._is_bpa700:
            sp_d.setEnabled(False)
            sp_d.setToolTip("BPA700 内部自动稳压，此值仅记录不生效")
        self.step_table.setCellWidget(row, self.COL_DURATION, sp_d)"""
new_e = """        # 稳压时间（BPA700 模式变 QLabel）
        if self._is_bpa700:
            w_d = QLabel("BPA700自动稳压")
            w_d.setStyleSheet(
                f"color:{C['mute']}; font-size:12px;"
                f" background:{C['canvas']};"
                f" border:1px solid {C['hairline']};"
                f" border-radius:4px; padding: 6px 10px;")
            w_d.setAlignment(Qt.AlignmentFlag.AlignCenter)
            w_d.setToolTip("BPA700 内部自动稳压")
            _wd = w_d.fontMetrics().horizontalAdvance("BPA700自动稳压") + 24
            w_d.setFixedWidth(_wd)
            self.step_table.setCellWidget(row, self.COL_DURATION, w_d)
        else:
            sp_d = QSpinBox()
            sp_d.setRange(*TEST_RANGES["duration"])
            sp_d.setValue(duration)
            sp_d.setSuffix(" s")
            sp_d.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sp_d.setStyleSheet(self._cell_spin_qss())
            sp_d.valueChanged.connect(self._update_total_hint)
            self.step_table.setCellWidget(row, self.COL_DURATION, sp_d)"""
assert old_e in s, "改动E锚点未找到"
s = s.replace(old_e, new_e, 1)
print("OK E")

# ══════════════════════════════════════════════════
# 改动 F：_update_total_hint 兼容 QLabel
# ══════════════════════════════════════════════════
old_f = """            if cw and dw:
                count = cw.value()
                if self._is_bpa700 and mw:
                    duration = mw.value()
                else:
                    duration = dw.value()
                total += count
                total_time += count * (duration + self.OBSERVATION_SEC)"""
new_f = """            if cw and dw:
                count = cw.value()
                if self._is_bpa700 and mw:
                    duration = mw.value()
                elif hasattr(dw, "value"):
                    duration = dw.value()
                else:
                    duration = TEST_DEFAULTS["duration"]
                total += count
                total_time += count * (duration + self.OBSERVATION_SEC)"""
assert old_f in s, "改动F锚点未找到"
s = s.replace(old_f, new_f, 1)
print("OK F")

# ══════════════════════════════════════════════════
# 改动 G：_collect_plan 兼容 QLabel
# ══════════════════════════════════════════════════
old_g = """            p = self.step_table.cellWidget(row, self.COL_PRESSURE).value()
            d = self.step_table.cellWidget(row, self.COL_DURATION).value()
            t = self.step_table.cellWidget(row, self.COL_THRESHOLD).value()
            c = self.step_table.cellWidget(row, self.COL_COUNT).value()"""
new_g = """            p = self.step_table.cellWidget(row, self.COL_PRESSURE).value()
            _dw = self.step_table.cellWidget(row, self.COL_DURATION)
            d = (_dw.value() if hasattr(_dw, "value")
                 else TEST_DEFAULTS["duration"])
            t = self.step_table.cellWidget(row, self.COL_THRESHOLD).value()
            c = self.step_table.cellWidget(row, self.COL_COUNT).value()"""
assert old_g in s, "改动G锚点未找到"
s = s.replace(old_g, new_g, 1)
print("OK G")

io.open(p, "w", encoding="utf-8").write(s)
print("== ALL OK ==")
