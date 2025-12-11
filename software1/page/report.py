# page/report.py

from PyQt6.QtWidgets import QWidget, QFileDialog, QMessageBox
from ui_py.ui_page_report import Ui_Report

class PageReport(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_Report()
        self.ui.setupUi(self)
        self.latest_data = {}
        self.ui.btn_export.clicked.connect(self.export_report)

    def update_from_data(self, data: dict):
        """根据静力/动力结果生成报告草稿"""
        if not isinstance(data, dict):
            return
        self.latest_data = data
        static_ref = data.get('static_reference') or {}
        ancf = data.get('ancf_results') or {}
        risk_zones = data.get('risk_zones', [])

        lines = ["# 钻柱力学分析报告", ""]
        lines.append("## 静力学摘要")
        lines.append(f"- 设计钻压 WOB: {static_ref.get('wob', '--')} kN")
        lines.append(f"- 钩载 Hook Load: {static_ref.get('hook_load', '--')} kN")
        lines.append(f"- 中性点: {static_ref.get('neutral_point', '--')} m")
        lines.append(f"- 最小安全系数: {static_ref.get('min_safety_factor', '--')}")
        lines.append("")
        lines.append("## 动力学摘要")
        torque_peak = max(data.get('torque', []), default=0)
        lines.append(f"- 最大扭矩: {torque_peak:.2f} kN·m")
        if ancf:
            lines.append(f"- 粘滑严重度: {ancf.get('stick_slip_severity', '--')}")
            whirl = ancf.get('whirling_ratio')
            if whirl is not None and len(whirl) > 0:
                lines.append(f"- 平均旋钻比: {float(sum(whirl)/len(whirl)):.2f}")
        lines.append("")
        lines.append("## 风险汇总")
        if not risk_zones:
            lines.append("- 无显著风险。")
        else:
            for zone in risk_zones:
                lines.append(f"- [{zone.get('type', '风险')}] {zone.get('description', '')}")

        self.ui.text_report.setPlainText("\n".join(lines))

    def export_report(self):
        """导出当前报告文本"""
        if not self.ui.text_report.toPlainText().strip():
            QMessageBox.information(self, "提示", "报告内容为空，请先生成。")
            return
        file_path, _ = QFileDialog.getSaveFileName(self, "导出报告", "", "Markdown (*.md);;文本 (*.txt)")
        if not file_path:
            return
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(self.ui.text_report.toPlainText())
            QMessageBox.information(self, "成功", f"已导出至 {file_path}")
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
