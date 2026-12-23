# -*- coding: utf-8 -*-
"""auto_param_grid.py — 自适应参数区

卡片宽度变化时，自动缩放字号 / padding / 间距。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget, QGridLayout, QHBoxLayout, QLabel, QComboBox,
    QSpinBox, QDoubleSpinBox, QCheckBox,
)
from core.config import COLORS as C, px


class AutoParamGrid(QWidget):
    """自适应参数区"""

    def __init__(self, parent=None, columns=None, ideal_width=None):
        super().__init__(parent)
        self._scale = 1.0
        self._widgets = []
        self._columns = columns or self._default_columns()
        self._ideal_width = ideal_width or self._compute_ideal_width()
        self._grid = None
        self._build()

    def _default_columns(self):
        return [
            ("目标压力", "spin", {"range": (0, 400), "value": 300,
                                  "suffix": "  mmHg"}),
            ("稳压时间", "spin", {"range": (1, 300), "value": 30,
                                  "suffix": "  s"}),
            ("合格阈值", "dspin", {"range": (0.01, 20.0), "decimals": 2,
                                   "value": 6.0, "suffix": "  mmHg/min"}),
            ("袖带类型", "combo", {"items": ["外部袖带 (0x00)",
                                              "内部袖带 (0x01)"]}),
        ]

    def _compute_ideal_width(self):
        # 每列最少 160px
        return 160 * len(self._columns) + 16 * (len(self._columns) - 1)

    def _build(self):
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(16)
        self._grid.setVerticalSpacing(6)

        self.widgets_by_name = {}

        for col, (label_text, kind, kwargs) in enumerate(self._columns):
            lbl = QLabel(label_text)
            self._grid.addWidget(lbl, 0, col)

            w = self._make_widget(kind, kwargs)
            self._grid.addWidget(w, 1, col)

            self._grid.setColumnStretch(col, 1)
            self._widgets.append((lbl, "label"))
            self._widgets.append((w, "input"))
            self.widgets_by_name[label_text] = w

        self.setMinimumHeight(60)

    def sizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(self._ideal_width, 60)

    def minimumSizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(self._ideal_width, 60)

    def _make_widget(self, kind, kwargs):
        if kind == "spin":
            w = QSpinBox()
            w.setRange(*kwargs["range"])
            w.setValue(kwargs["value"])
            if "suffix" in kwargs:
                w.setSuffix(kwargs["suffix"])
            w.setAlignment(Qt.AlignmentFlag.AlignCenter) # 居中
            return w
        elif kind == "dspin":
            w = QDoubleSpinBox()
            w.setRange(*kwargs["range"])
            w.setDecimals(kwargs.get("decimals", 2))
            w.setValue(kwargs["value"])
            if "suffix" in kwargs:
                w.setSuffix(kwargs["suffix"])
            w.setAlignment(Qt.AlignmentFlag.AlignCenter) # 居中
            return w
        elif kind == "combo":
            w = QComboBox()
            w.addItems(kwargs["items"])
            return w
        elif kind == "label":
            # ★ 伪装成输入框的纯文本标签
            w = QLabel(kwargs.get("text", ""))
            w.setAlignment(Qt.AlignmentFlag.AlignCenter) # 文字居中
            return w
        elif kind == "check_dspin":
            w = QWidget()
            # 外层包裹容器保持透明
            w.setStyleSheet("background: transparent; border: none;")
            h = QHBoxLayout(w)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(6)
            
            chk = QCheckBox()
            chk.setChecked(kwargs.get("checked", False))
            # ★ 只有这里：精准去掉复选框自身的边框和背景
            chk.setStyleSheet("QCheckBox { border: none; background: transparent; }")
            h.addWidget(chk, 0)
            
            dspin = QDoubleSpinBox()
            dspin.setRange(*kwargs["range"])
            dspin.setDecimals(kwargs.get("decimals", 2))
            dspin.setValue(kwargs["value"])
            if "suffix" in kwargs:
                dspin.setSuffix(kwargs["suffix"])
            dspin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            h.addWidget(dspin, 1)
            
            w._chk = chk
            w._dspin = dspin
            return w
        else:
            raise ValueError(f"未知控件类型: {kind}")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_scale()

    def _apply_scale(self):
        w = self.width()
        if w <= 0:
            return
        scale = min(1.0, w / self._ideal_width)
        if abs(scale - self._scale) < 0.02:
            return
        self._scale = scale
        self._rebuild_style(scale)

    def _rebuild_style(self, s):
        font_label = max(9, int(round(12 * s)))
        font_input = max(9, int(round(14 * s)))
        pad_h = max(3, int(round(6 * s)))
        pad_w = max(6, int(round(10 * s)))
        spacing_h = max(4, int(round(16 * s)))
        spacing_v = max(2, int(round(6 * s)))

        self._grid.setHorizontalSpacing(spacing_h)
        self._grid.setVerticalSpacing(spacing_v)

        for widget, kind in self._widgets:
            if kind == "label":
                # 判断是列名（顶部）还是内容（下方）
                if widget.text() == "BPA700自动稳压":
                    # 给“稳压时间”下方的文本套上输入框的完整边框
                    widget.setStyleSheet(
                        f"color: {C['mute']}; "
                        f"font-size: {font_input}px; "
                        f"background: {C['canvas']}; "
                        f"border: 1px solid {C['hairline']}; "
                        f"border-radius: {max(1, int(4 * s))}px; "
                        f"padding: {pad_h}px {pad_w}px;"
                    )
                else:
                    # 正常的列名（如“目标压力”）
                    widget.setStyleSheet(
                        f"color: {C['body_mid']}; "
                        f"font-size: {font_label}px; font-weight: 500;"
                    )
            else:
                # ★ 如果是组合控件，只把它的外层容器设为透明，不影响内部数字框
                if hasattr(widget, "_chk"):
                    widget.setStyleSheet("background: transparent; border: none;")
                    # 重新设置一次只包含内边距和字号的样式，让数字框正常缩放
                    widget._dspin.setStyleSheet(
                        f"background: {C['canvas']}; "
                        f"color: {C['ink']}; "
                        f"border: 1px solid {C['hairline']}; "
                        f"border-radius: {max(1, int(4 * s))}px; "
                        f"padding: {pad_h}px {pad_w}px; "
                        f"font-size: {font_input}px;"
                    )
                    # 复选框保持无边框
                    widget._chk.setStyleSheet("QCheckBox { border: none; background: transparent; }")
                    continue
                    
                # 强制重置真正输入框的样式
                widget.setStyleSheet(
                    f"background: {C['canvas']}; "
                    f"color: {C['ink']}; "
                    f"border: 1px solid {C['hairline']}; "
                    f"border-radius: {max(1, int(4 * s))}px; "
                    f"padding: {pad_h}px {pad_w}px; "
                    f"font-size: {font_input}px;"
                )