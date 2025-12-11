# page/string.py

import numpy as np
from PyQt6.QtWidgets import QWidget, QTableWidgetItem, QVBoxLayout
from ui_py.ui_page_string import Ui_String
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg


class PageString(QWidget):
    """强度校核与静力结果页面"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_String()
        self.ui.setupUi(self)
        self.figure = Figure(figsize=(6, 4))
        self.canvas = FigureCanvasQTAgg(self.figure)
        layout = QVBoxLayout(self.ui.widget_plot)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)
        self.current_data = {}

    def update_from_data(self, data: dict):
        """接收动力学页面的数据并刷新静力/强度摘要"""
        if not isinstance(data, dict):
            return
        self.current_data = data
        static_ref = data.get('static_reference') or {}

        wob = static_ref.get('wob')
        hook_load = static_ref.get('hook_load')
        neutral_point = static_ref.get('neutral_point')
        safety_factor = static_ref.get('min_safety_factor')

        self.ui.label_wob_value.setText(f"{wob:.2f} kN" if wob is not None else "-- kN")
        self.ui.label_hook_value.setText(f"{hook_load:.2f} kN" if hook_load is not None else "-- kN")
        self.ui.label_neutral_value.setText(f"{neutral_point:.2f} m" if neutral_point is not None else "-- m")
        self.ui.label_sf_value.setText(f"{safety_factor:.2f}" if safety_factor is not None else "--")

        torque_peak = np.max(data.get('torque', np.array([0])))
        self.ui.label_torque_peak_value.setText(f"{torque_peak:.2f} kN·m")

        ancf = data.get('ancf_results') or {}
        whirl = ancf.get('whirling_ratio')
        if whirl is not None and len(whirl) > 0:
            mean_whirl = np.mean(whirl)
            whirl_desc = "反向" if mean_whirl < 0 else "正向"
            self.ui.label_whirl_value.setText(f"{mean_whirl:.2f} ({whirl_desc})")
        else:
            self.ui.label_whirl_value.setText("--")

        stick = ancf.get('stick_slip_severity')
        self.ui.label_stick_value.setText(f"{stick:.2f}" if stick else "--")

        axial_distribution = static_ref.get('axial_force_distribution')
        self._plot_axial_force(axial_distribution, wob, hook_load, neutral_point)
        self._populate_metrics_table(static_ref, ancf, torque_peak)
        self._update_notes(data.get('risk_zones', []))

    def _plot_axial_force(self, axial_data, wob, hook_load, neutral_point):
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        if axial_data and axial_data.get('depth') is not None:
            depth = np.array(axial_data['depth'])
            force = np.array(axial_data['force'])
            ax.plot(force, depth, color="#1f78b4", linewidth=2, label="轴向力")
            ax.axvline(0, color='gray', linestyle='--', linewidth=1)
            if wob is not None:
                ax.scatter([-wob], [0], color='red', marker='o', label='WOB')
            if hook_load is not None:
                ax.scatter([hook_load], [depth[-1]], color='green', marker='s', label='Hook Load')
            if neutral_point is not None:
                ax.axhline(neutral_point, color='purple', linestyle=':', linewidth=1.5, label='中性点')
            ax.set_xlabel("轴向力 (kN)")
            ax.set_ylabel("深度 (m)")
            ax.set_title("轴向力沿井深分布")
            ax.invert_yaxis()
            ax.grid(True, alpha=0.3)
            ax.legend()
        else:
            ax.text(0.5, 0.5, "缺少静力学分布数据", ha='center', va='center', transform=ax.transAxes)
            ax.axis('off')
        self.canvas.draw()

    def _populate_metrics_table(self, static_ref, ancf_results, torque_peak):
        rows = [
            ("最大扭矩", f"{torque_peak:.2f} kN·m", "动力学"),
        ]
        if ancf_results:
            vmises = ancf_results.get('von_mises_max')
            if vmises is not None:
                rows.append(("von Mises峰值", f"{np.max(vmises):.1f} MPa", "动力学"))
            contact = ancf_results.get('contact_peak_force')
            if contact is not None:
                rows.append(("接触力峰值", f"{np.max(contact):.2f} kN", "动力学"))
        if static_ref:
            rows.append(("总长度", f"{static_ref.get('total_depth', '--')} m", "静力学"))
        self.ui.table_metrics.setRowCount(len(rows))
        for idx, (name, value, source) in enumerate(rows):
            self.ui.table_metrics.setItem(idx, 0, QTableWidgetItem(name))
            self.ui.table_metrics.setItem(idx, 1, QTableWidgetItem(value))
            self.ui.table_metrics.setItem(idx, 2, QTableWidgetItem(source))

    def _update_notes(self, risk_zones):
        if not risk_zones:
            self.ui.text_notes.setPlainText("暂无风险备注。")
            return
        texts = []
        for zone in risk_zones:
            label = zone.get('type', '风险')
            desc = zone.get('description', '')
            depth = zone.get('depth_range', zone.get('depth', ''))
            texts.append(f"[{label}] {depth}: {desc}")
        self.ui.text_notes.setPlainText("\n".join(texts))
