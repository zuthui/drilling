# -*- coding: utf-8 -*-
# material_v2.py - 改进版静力学计算业务逻辑
# 解决了6个关键问题

from PyQt6 import QtCore
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QMessageBox, QListWidgetItem, QTableWidgetItem
from ui_py.ui_page_material import Ui_Material
from page.core import StaticCalculator
from page.data_tables import (
    CASING_LIBRARY,
    DRILL_COLLAR_LIBRARY,
    DRILL_PIPE_LIBRARY,
    SLIP_DESIGN_FACTORS,
    SLIP_TYPES,
)
import matplotlib

matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['SimHei']  # 支持中文显示
plt.rcParams['axes.unicode_minus'] = False


class PageMaterial(QWidget):
    parameter_updated = pyqtSignal(dict)
    static_completed = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_Material()
        self.ui.setupUi(self)

        self.calculator = StaticCalculator()
        self.current_data = {}
        self.current_step = 0

        # 存储各组件数据
        self.trajectory_segments = []  # 井眼轨迹段
        self.kelly_data = {}  # 方钻杆数据
        self.collar_segments = []  # 钻铤段
        self.pipe_segments = []  # 钻杆段
        self.current_collar_index = -1
        self.current_pipe_index = -1

        self.available_casings = list(CASING_LIBRARY)
        self.collar_specs = list(DRILL_COLLAR_LIBRARY)
        self.pipe_specs = list(DRILL_PIPE_LIBRARY)
        self.current_casing_candidates = list(CASING_LIBRARY)
        self.current_casing_spec = None
        self._syncing_casing = False

        # 钢级-屈服强度映射（根据PDF）
        self.steel_grades = {
            "D级": 379,  # 55000 psi
            "E-75": 517,  # 75000 psi
            "X-95": 655,  # 95000 psi
            "G-105": 724,  # 105000 psi
            "S-135": 931,  # 135000 psi
            "V-150": 1034  # 150000 psi
        }

        # NC型号接头
        self.nc_connections = {
            "NC26": "2-3/8\"",
            "NC31": "2-7/8\"",
            "NC38": "3-1/2\"",
            "NC40": "4\"",
            "NC46": "4-1/2\"",
            "NC50": "5\"",
            "NC56": "5-1/2\"",
            "NC61": "6-5/8\""
        }

        # 旧API接头
        self.api_connections = {
            "IF": "Internal Flush",
            "FH": "Full Hole",
            "XH": "Extra Hole",
            "PAC": "Pack Off Connection"
        }

        self.init_data_sources()
        self.init_signals()
        self.init_defaults()

    # ========== 数据源初始化与工具函数 ==========
    def init_data_sources(self):
        """填充套管、钻铤、钻杆、卡瓦等数据"""
        self.populate_casing_options(self.available_casings)
        self.populate_collar_specs()
        self.populate_pipe_specs()
        self.ui.comboBox_slip_type.addItems(SLIP_TYPES)
        if self.ui.comboBox_slip_type.count() > 0:
            self.ui.comboBox_slip_type.setCurrentIndex(0)

    def populate_casing_options(self, casings):
        """根据井眼选择套管"""
        self.current_casing_candidates = casings if casings else list(CASING_LIBRARY)
        previous_name = self.ui.comboBox_casing_choice.currentText()
        self.ui.comboBox_casing_choice.blockSignals(True)
        self.ui.comboBox_casing_choice.clear()
        for spec in self.current_casing_candidates:
            text = f"{spec.name} (Ø{spec.casing_od_mm:.1f}mm)"
            self.ui.comboBox_casing_choice.addItem(text, spec)
        self.ui.comboBox_casing_choice.blockSignals(False)

        if previous_name:
            idx = self.ui.comboBox_casing_choice.findText(previous_name)
            if idx >= 0:
                self.ui.comboBox_casing_choice.setCurrentIndex(idx)
        if self.ui.comboBox_casing_choice.count() > 0 and self.ui.comboBox_casing_choice.currentIndex() < 0:
            self.ui.comboBox_casing_choice.setCurrentIndex(0)

        self.on_casing_changed(self.ui.comboBox_casing_choice.currentIndex())

    def populate_collar_specs(self):
        self.ui.comboBox_collar_spec.blockSignals(True)
        self.ui.comboBox_collar_spec.clear()
        for spec in self.collar_specs:
            self.ui.comboBox_collar_spec.addItem(spec.name, spec)
        self.ui.comboBox_collar_spec.blockSignals(False)
        if self.ui.comboBox_collar_spec.count() > 0:
            self.ui.comboBox_collar_spec.setCurrentIndex(0)
            self.on_collar_spec_changed(0)

    def populate_pipe_specs(self):
        self.ui.comboBox_pipe_spec.blockSignals(True)
        self.ui.comboBox_pipe_spec.clear()
        for spec in self.pipe_specs:
            self.ui.comboBox_pipe_spec.addItem(spec.name, spec)
        self.ui.comboBox_pipe_spec.blockSignals(False)
        if self.ui.comboBox_pipe_spec.count() > 0:
            self.ui.comboBox_pipe_spec.setCurrentIndex(0)
            self.on_pipe_spec_changed(0)

    def compute_recommended_collar_od(self, casing_spec):
        """根据套管接箍/漂孔推导建议钻铤外径"""
        if casing_spec is None:
            return None
        drift_limit = casing_spec.drift_id_mm - 2 * casing_spec.drift_clearance_mm
        coupling_limit = casing_spec.coupling_od_mm - 2 * casing_spec.coupling_clearance_mm
        return max(0.0, min(drift_limit, coupling_limit))

    def recommend_collar_spec(self, recommended_od):
        """根据建议外径从表二选择钻铤规格"""
        if recommended_od is None or not self.collar_specs:
            return
        candidate = None
        for spec in self.collar_specs:
            if spec.od_mm <= recommended_od + 0.5:
                if candidate is None or spec.od_mm > candidate.od_mm:
                    candidate = spec
        if candidate is None:
            candidate = min(self.collar_specs, key=lambda s: abs(s.od_mm - recommended_od))

        idx = self.ui.comboBox_collar_spec.findText(candidate.name)
        if idx >= 0:
            self._syncing_casing = True
            self.ui.comboBox_collar_spec.setCurrentIndex(idx)
            self._syncing_casing = False

    def lookup_design_factor(self, slip_type, pipe_od_mm):
        ranges = SLIP_DESIGN_FACTORS.get(slip_type, [])
        for min_od, max_od, factor in ranges:
            if min_od <= pipe_od_mm < max_od:
                return factor
        return 1.50

    def update_slip_factor_display(self, factor):
        if factor:
            self.ui.label_slip_design_factor.setText(f"{factor:.2f}")
        else:
            self.ui.label_slip_design_factor.setText("--")

    def init_signals(self):
        """连接所有信号"""
        # 导航按钮
        self.ui.btn_prev.clicked.connect(self.go_prev)
        self.ui.btn_next.clicked.connect(self.go_next)
        self.ui.btn_calculate.clicked.connect(self.perform_calculation)
        self.ui.btn_complete.clicked.connect(self.on_complete_static)

        # 步骤1：井眼轨迹
        self.ui.lineEdit_bit_diameter.textChanged.connect(self.on_bit_diameter_changed)
        self.ui.btn_add_trajectory.clicked.connect(self.add_trajectory_segment)
        self.ui.btn_delete_trajectory.clicked.connect(self.delete_trajectory_segment)
        self.ui.btn_generate_trajectory.clicked.connect(self.generate_trajectory_from_build)

        # 步骤2：方钻杆
        self.ui.comboBox_kelly_size.currentTextChanged.connect(self.update_kelly_properties)
        self.ui.lineEdit_kelly_length.textChanged.connect(self.update_kelly_properties)

        # 步骤3：钻铤
        self.ui.btn_add_collar.clicked.connect(self.add_collar_segment)
        self.ui.btn_delete_collar.clicked.connect(self.delete_collar_segment)
        self.ui.btn_apply_collar.clicked.connect(self.apply_collar_changes)
        self.ui.listWidget_collar_segments.currentRowChanged.connect(self.load_collar_segment)
        self.ui.radio_collar_design.toggled.connect(self.on_collar_mode_changed)
        self.ui.comboBox_casing_choice.currentIndexChanged.connect(self.on_casing_changed)
        self.ui.comboBox_collar_spec.currentIndexChanged.connect(self.on_collar_spec_changed)
        self.ui.lineEdit_collar_od.textChanged.connect(self.auto_calculate_collar)
        self.ui.lineEdit_collar_id.textChanged.connect(self.auto_calculate_collar)

        # 步骤4：钻杆
        self.ui.btn_add_pipe.clicked.connect(self.add_pipe_segment)
        self.ui.btn_delete_pipe.clicked.connect(self.delete_pipe_segment)
        self.ui.btn_apply_pipe.clicked.connect(self.apply_pipe_changes)
        self.ui.listWidget_pipe_segments.currentRowChanged.connect(self.load_pipe_segment)
        self.ui.comboBox_pipe_spec.currentIndexChanged.connect(self.on_pipe_spec_changed)
        self.ui.comboBox_slip_type.currentTextChanged.connect(self.on_slip_type_changed)
        self.ui.comboBox_pipe_grade.currentTextChanged.connect(self.update_pipe_properties)
        self.ui.comboBox_connection_type.currentTextChanged.connect(self.update_connection_list)
        self.ui.lineEdit_pipe_od.textChanged.connect(self.calculate_pipe_pamax)
        self.ui.lineEdit_pipe_id.textChanged.connect(self.calculate_pipe_pamax)

    def init_defaults(self):
        """初始化默认值"""
        self.ui.lineEdit_safety_factor.setText("1.25")
        self.ui.lineEdit_np.setText("0.85")

        # 添加默认井段（直井段）
        self.add_trajectory_segment_default()

        # 更新接头列表
        self.update_connection_list()
        self.on_pipe_spec_changed(self.ui.comboBox_pipe_spec.currentIndex())

    # ========== 导航控制 ==========
    def go_next(self):
        """下一步"""
        if self.current_step == 0:
            if not self.collect_step1_data():
                return
        elif self.current_step == 1:
            if not self.collect_step2_data():
                return
        elif self.current_step == 2:
            if not self.collect_step3_data():
                return
        elif self.current_step == 3:
            if not self.collect_step4_data():
                return
            # 到达步骤5前，显示计算按钮
            self.ui.btn_next.setVisible(False)
            self.ui.btn_calculate.setVisible(True)

        self.current_step += 1
        self.ui.stackedWidget_steps.setCurrentIndex(self.current_step)
        self.ui.update_step_indicator(self.current_step)
        self.ui.btn_prev.setEnabled(True)

    def go_prev(self):
        """上一步"""
        if self.current_step > 0:
            self.current_step -= 1
            self.ui.stackedWidget_steps.setCurrentIndex(self.current_step)
            self.ui.update_step_indicator(self.current_step)

            if self.current_step == 0:
                self.ui.btn_prev.setEnabled(False)

            self.ui.btn_next.setVisible(True)
            self.ui.btn_calculate.setVisible(False)
            self.ui.btn_complete.setVisible(False)

    # ========== 步骤1：井眼轨迹 ==========
    def add_trajectory_segment_default(self):
        """添加默认井段"""
        row = self.ui.table_trajectory.rowCount()
        self.ui.table_trajectory.insertRow(row)
        self.ui.table_trajectory.setItem(row, 0, QTableWidgetItem("0"))
        self.ui.table_trajectory.setItem(row, 1, QTableWidgetItem("4572"))
        self.ui.table_trajectory.setItem(row, 2, QTableWidgetItem("4"))
        self.ui.table_trajectory.setItem(row, 3, QTableWidgetItem("0"))

    def add_trajectory_segment(self):
        """添加井段"""
        row = self.ui.table_trajectory.rowCount()
        self.ui.table_trajectory.insertRow(row)

        # 默认值：从上一段终点开始
        if row > 0:
            prev_end = self.ui.table_trajectory.item(row - 1, 1).text()
            self.ui.table_trajectory.setItem(row, 0, QTableWidgetItem(prev_end))
        else:
            self.ui.table_trajectory.setItem(row, 0, QTableWidgetItem("0"))

        self.ui.table_trajectory.setItem(row, 1, QTableWidgetItem(""))
        self.ui.table_trajectory.setItem(row, 2, QTableWidgetItem("0"))
        self.ui.table_trajectory.setItem(row, 3, QTableWidgetItem("0"))

    def delete_trajectory_segment(self):
        """删除井段"""
        current_row = self.ui.table_trajectory.currentRow()
        if current_row >= 0:
            self.ui.table_trajectory.removeRow(current_row)

    def collect_step1_data(self) -> bool:
        """收集步骤1数据"""
        try:
            # 基础参数
            self.current_data['total_depth'] = float(self.ui.lineEdit_total_depth.text())
            self.current_data['bit_diameter'] = float(self.ui.lineEdit_bit_diameter.text())
            self.current_data['mud_density'] = float(self.ui.lineEdit_mud_density.text())
            self.current_data['wob'] = float(self.ui.lineEdit_wob.text())
            self.current_data['safety_factor'] = float(self.ui.lineEdit_safety_factor.text())
            self.current_data['np'] = float(self.ui.lineEdit_np.text())

            # 拉力余量（可选）
            pull_margin_text = self.ui.lineEdit_pull_margin.text()
            self.current_data['pull_margin'] = float(pull_margin_text) if pull_margin_text else None

            # 造斜参数（可选，用于自动井斜模型）
            kop_text = self.ui.lineEdit_kop_depth.text()
            theta_text = self.ui.lineEdit_theta_max.text()
            build_text = self.ui.lineEdit_build_rate.text()
            try:
                self.current_data['kop_depth'] = float(kop_text) if kop_text else None
            except ValueError:
                self.current_data['kop_depth'] = None
            try:
                self.current_data['theta_max'] = float(theta_text) if theta_text else None
            except ValueError:
                self.current_data['theta_max'] = None
            try:
                self.current_data['build_rate_deg_per_30m'] = float(build_text) if build_text else None
            except ValueError:
                self.current_data['build_rate_deg_per_30m'] = None

            # 井眼轨迹
            self.trajectory_segments = []
            for row in range(self.ui.table_trajectory.rowCount()):
                segment = {
                    'start_depth': float(self.ui.table_trajectory.item(row, 0).text()),
                    'end_depth': float(self.ui.table_trajectory.item(row, 1).text()),
                    'inclination': float(self.ui.table_trajectory.item(row, 2).text()),
                    'azimuth': float(self.ui.table_trajectory.item(row, 3).text())
                }
                self.trajectory_segments.append(segment)

            self.current_data['trajectory'] = self.trajectory_segments

            # 验证
            if self.current_data['total_depth'] <= 0:
                raise ValueError("井深必须大于0")
            if len(self.trajectory_segments) == 0:
                # 若未填写井段，但提供了造斜参数，则自动补一个默认直井段用于显示
                if (self.current_data.get('kop_depth') is not None and
                        self.current_data.get('theta_max') is not None and
                        self.current_data.get('build_rate_deg_per_30m') is not None):
                    self.trajectory_segments = [{
                        'start_depth': 0.0,
                        'end_depth': self.current_data['total_depth'],
                        'inclination': 0.0,
                        'azimuth': 0.0
                    }]
                    self.current_data['trajectory'] = self.trajectory_segments
                else:
                    raise ValueError("请至少添加一个井段或填写造斜参数后点击生成轨迹")

            return True
        except ValueError as e:
            QMessageBox.warning(self, "输入错误", f"请检查输入：{str(e)}")
            return False

    def on_bit_diameter_changed(self):
        """根据钻头选择推荐套管"""
        text = self.ui.lineEdit_bit_diameter.text()
        try:
            bit_diameter = float(text) if text else None
        except ValueError:
            bit_diameter = None

        if bit_diameter is None:
            candidates = self.available_casings
        else:
            candidates = [
                spec for spec in self.available_casings
                if spec.bit_range_mm[0] <= bit_diameter <= spec.bit_range_mm[1]
            ]
            if not candidates:
                candidates = self.available_casings

        self.populate_casing_options(candidates)

    # ========== 步骤2：方钻杆 ==========
    def update_kelly_properties(self):
        """更新方钻杆属性"""
        try:
            size_text = self.ui.comboBox_kelly_size.currentText()
            length_text = self.ui.lineEdit_kelly_length.text()

            if not length_text:
                return

            # 提取尺寸（mm）
            size_mm = float(size_text.split('(')[1].split('mm')[0])
            length = float(length_text)

            # 简化计算：单位重量 ≈ 面积 * 密度
            # 方钻杆为实心或空心，这里用近似公式
            unit_weight = size_mm * 0.15  # kg/m，简化
            total_weight = unit_weight * length

            self.ui.label_kelly_weight.setText(f"{unit_weight:.2f} kg/m")
            self.ui.label_kelly_total_weight.setText(f"{total_weight:.2f} kg")
        except:
            pass

    def collect_step2_data(self) -> bool:
        """收集步骤2数据"""
        try:
            length_text = self.ui.lineEdit_kelly_length.text()
            if not length_text:
                raise ValueError("请输入方钻杆长度")

            self.kelly_data = {
                'type': self.ui.comboBox_kelly_type.currentText(),
                'size': self.ui.comboBox_kelly_size.currentText(),
                'length': float(length_text),
                'grade': self.ui.comboBox_kelly_grade.currentText()
            }

            self.current_data['kelly'] = self.kelly_data
            return True
        except ValueError as e:
            QMessageBox.warning(self, "输入错误", f"请检查输入：{str(e)}")
            return False

    # ========== 步骤3：钻铤 ==========
    def on_collar_mode_changed(self, checked):
        """切换钻铤设计模式"""
        if self.ui.radio_collar_design.isChecked():
            self.ui.lineEdit_collar_length.setReadOnly(True)
            self.ui.lineEdit_collar_length.setPlaceholderText("自动计算")
        else:
            self.ui.lineEdit_collar_length.setReadOnly(False)
            self.ui.lineEdit_collar_length.setPlaceholderText("输入长度")

    def on_casing_changed(self, index):
        """套管选择变更"""
        spec = self.ui.comboBox_casing_choice.itemData(index)
        if spec is None:
            self.current_casing_spec = None
            self.ui.label_casing_coupling.setText("--")
            self.ui.label_casing_drift.setText("--")
            self.ui.label_recommended_collar.setText("--")
            return

        self.current_casing_spec = spec
        self.ui.label_casing_coupling.setText(f"{spec.coupling_od_mm:.1f} mm")
        self.ui.label_casing_drift.setText(f"{spec.drift_id_mm:.1f} mm")
        recommended = self.compute_recommended_collar_od(spec)
        if recommended is not None:
            self.ui.label_recommended_collar.setText(f"≤ {recommended:.1f} mm")
            self.recommend_collar_spec(recommended)
        else:
            self.ui.label_recommended_collar.setText("--")

    def on_collar_spec_changed(self, index):
        """钻铤规格切换"""
        spec = self.ui.comboBox_collar_spec.itemData(index)
        if spec is None:
            return
        self.ui.lineEdit_collar_od.setText(f"{spec.od_mm:.1f}")
        self.ui.lineEdit_collar_id.setText(f"{spec.id_mm:.1f}")
        if not self._syncing_casing:
            self.auto_calculate_collar()

    def auto_calculate_collar(self):
        """自动计算钻铤长度"""
        if not self.ui.radio_collar_design.isChecked():
            return

        try:
            if 'wob' not in self.current_data or 'trajectory' not in self.current_data:
                return

            od = float(self.ui.lineEdit_collar_od.text() or 0) / 1000  # mm转m
            id_val = float(self.ui.lineEdit_collar_id.text() or 0) / 1000

            if od <= 0 or id_val <= 0:
                return

            params = {
                'wob': self.current_data['wob'],
                'collar_od': od,
                'collar_id': id_val,
                'mud_density': self.current_data['mud_density'],
                'safety_factor': self.current_data.get('safety_factor', 1.25),
                'np': self.current_data.get('np', 0.85),
                'total_depth': self.current_data['total_depth'],
                'trajectory': self.current_data['trajectory']
            }

            result = self.calculator.calc_collar_length(params)

            self.ui.lineEdit_collar_length.setText(f"{result['collar_length']:.2f}")
            self.ui.label_collar_calc_length.setText(f"{result['collar_length']:.2f} m")
            self.ui.label_collar_unit_weight.setText(f"{result['unit_weight']:.2f} kg/m")
            self.ui.label_collar_provided_wob.setText(f"{result['provided_wob']:.2f} kN")

        except (ValueError, KeyError):
            pass

    def add_collar_segment(self):
        """添加钻铤段"""
        spec = self.ui.comboBox_collar_spec.currentData() or (self.collar_specs[0] if self.collar_specs else None)
        od = spec.od_mm if spec else 158.8
        id_val = spec.id_mm if spec else 57.2
        segment = {
            'spec_name': spec.name if spec else '自定义',
            'od': od,
            'id': id_val,
            'length': 0,
            'material': 'API标准钢'
        }
        self.collar_segments.append(segment)

        spec_name = segment.get('spec_name', '')
        item_text = f"钻铤段 #{len(self.collar_segments)}\n{spec_name}\nØ{segment['od']}×Ø{segment['id']}mm"
        item = QListWidgetItem(item_text)
        self.ui.listWidget_collar_segments.addItem(item)
        self.ui.listWidget_collar_segments.setCurrentRow(len(self.collar_segments) - 1)

    def delete_collar_segment(self):
        """删除钻铤段"""
        current_row = self.ui.listWidget_collar_segments.currentRow()
        if current_row >= 0:
            self.collar_segments.pop(current_row)
            self.ui.listWidget_collar_segments.takeItem(current_row)

    def load_collar_segment(self, index):
        """加载钻铤段"""
        if index < 0 or index >= len(self.collar_segments):
            return

        self.current_collar_index = index
        segment = self.collar_segments[index]

        self.ui.lineEdit_collar_od.setText(str(segment['od']))
        self.ui.lineEdit_collar_id.setText(str(segment['id']))
        self.ui.lineEdit_collar_length.setText(str(segment['length']))

        spec_name = segment.get('spec_name')
        if spec_name:
            spec_index = self.ui.comboBox_collar_spec.findText(spec_name)
            if spec_index >= 0:
                self.ui.comboBox_collar_spec.setCurrentIndex(spec_index)

        material_index = self.ui.comboBox_collar_material.findText(segment['material'])
        if material_index >= 0:
            self.ui.comboBox_collar_material.setCurrentIndex(material_index)

    def apply_collar_changes(self):
        """应用钻铤段修改"""
        if self.current_collar_index < 0:
            QMessageBox.warning(self, "提示", "请先选择一个钻铤段")
            return

        try:
            spec = self.ui.comboBox_collar_spec.currentData()
            spec_name = spec.name if spec else self.ui.comboBox_collar_spec.currentText()
            segment = {
                'spec_name': spec_name,
                'od': float(self.ui.lineEdit_collar_od.text()),
                'id': float(self.ui.lineEdit_collar_id.text()),
                'length': float(self.ui.lineEdit_collar_length.text()),
                'material': self.ui.comboBox_collar_material.currentText()
            }

            self.collar_segments[self.current_collar_index] = segment

            item_text = (
                f"钻铤段 #{self.current_collar_index + 1}\n{segment['spec_name']}\n"
                f"Ø{segment['od']}×Ø{segment['id']}mm\n长度: {segment['length']}m"
            )
            self.ui.listWidget_collar_segments.item(self.current_collar_index).setText(item_text)

            QMessageBox.information(self, "成功", "钻铤段参数已更新")
        except ValueError:
            QMessageBox.warning(self, "错误", "请输入有效的数值")

    def collect_step3_data(self) -> bool:
        """收集步骤3数据"""
        if len(self.collar_segments) == 0:
            QMessageBox.warning(self, "提示", "请至少添加一个钻铤段")
            return False

        # 验证钻铤段是否都有长度
        for i, seg in enumerate(self.collar_segments):
            if seg['length'] <= 0:
                QMessageBox.warning(self, "提示", f"钻铤段 #{i + 1} 长度无效")
                return False

        self.current_data['collar_segments'] = self.collar_segments
        if self.current_casing_spec:
            self.current_data['casing_spec'] = {
                'name': self.current_casing_spec.name,
                'casing_od_mm': self.current_casing_spec.casing_od_mm,
                'drift_id_mm': self.current_casing_spec.drift_id_mm,
                'coupling_od_mm': self.current_casing_spec.coupling_od_mm
            }
        return True

    # ========== 步骤4：钻杆 ==========
    def on_pipe_spec_changed(self, index):
        """钻杆规格选择"""
        spec = self.ui.comboBox_pipe_spec.itemData(index)
        if spec is None:
            return

        self.ui.lineEdit_pipe_od.setText(f"{spec.od_mm:.1f}")
        self.ui.lineEdit_pipe_id.setText(f"{spec.id_mm:.1f}")

        self.ui.comboBox_connection_type.blockSignals(True)
        self.ui.comboBox_connection_type.setCurrentText(spec.connection_type)
        self.ui.comboBox_connection_type.blockSignals(False)
        self.update_connection_list()

        size_index = self.ui.comboBox_connection_size.findText(spec.connection_size)
        if size_index >= 0:
            self.ui.comboBox_connection_size.setCurrentIndex(size_index)

        self.calculate_pipe_pamax()

    def on_slip_type_changed(self):
        """卡瓦类型变化"""
        self.calculate_pipe_pamax()

    def update_connection_list(self):
        """更新钻杆接头列表"""
        conn_type = self.ui.comboBox_connection_type.currentText()
        self.ui.comboBox_connection_size.clear()

        if "NC" in conn_type:
            self.ui.comboBox_connection_size.addItems(list(self.nc_connections.keys()))
        else:
            self.ui.comboBox_connection_size.addItems(list(self.api_connections.keys()))

    def update_pipe_properties(self):
        """更新钻杆属性"""
        grade = self.ui.comboBox_pipe_grade.currentText()
        yield_strength = self.steel_grades.get(grade, 0)
        self.ui.label_pipe_yield.setText(f"(屈服强度: {yield_strength} MPa)")

        # 触发Pamax计算
        self.calculate_pipe_pamax()

    def calculate_pipe_pamax(self):
        """计算钻杆的Pamax（三种方法）"""
        try:
            grade = self.ui.comboBox_pipe_grade.currentText()
            od_mm = float(self.ui.lineEdit_pipe_od.text() or 0)
            id_mm = float(self.ui.lineEdit_pipe_id.text() or 0)
            od = od_mm / 1000  # mm转m
            id_val = id_mm / 1000

            if od <= 0 or id_val <= 0:
                return

            import math
            area = math.pi / 4 * (od ** 2 - id_val ** 2)  # m²
            yield_strength = self.steel_grades.get(grade, 0) * 1e6  # MPa转Pa
            Py = area * yield_strength / 1000  # kN

            # 方法1：安全系数法
            nn = self.current_data.get('safety_factor', 1.25)
            Pamax_safety = 0.9 * Py / nn

            # 方法2：拉力余量法
            Mop = self.current_data.get('pull_margin', 0)
            if Mop:
                Pamax_margin = 0.9 * Py - Mop
            else:
                Pamax_margin = None

            # 方法3：设计系数法（卡瓦挤毁）
            # 简化：假设设计系数 = 屈服强度 / 拉伸应力 >= 1.5
            # 这里需要知道当前位置的拉伸应力，暂时使用简化公式
            # Pamax_design = 0.9 * Py / 1.5  # 假设要求设计系数≥1.5
            Pamax_design = Pamax_safety  # 简化处理

            slip_type = self.ui.comboBox_slip_type.currentText()
            design_factor = self.lookup_design_factor(slip_type, od_mm)
            self.update_slip_factor_display(design_factor)
            Pamax_design = 0.9 * Py / design_factor

            # 显示结果
            self.ui.label_pamax_safety.setText(f"{Pamax_safety:.2f} kN")
            if Pamax_margin:
                self.ui.label_pamax_margin.setText(f"{Pamax_margin:.2f} kN")
            else:
                self.ui.label_pamax_margin.setText("未设置拉力余量")
            self.ui.label_pamax_design.setText(f"{Pamax_design:.2f} kN")

            # 取最小值
            pamax_values = [Pamax_safety]
            if Pamax_margin:
                pamax_values.append(Pamax_margin)
            pamax_values.append(Pamax_design)

            Pamax_final = min(pamax_values)
            self.ui.label_pamax_final.setText(f"{Pamax_final:.2f} kN ⭐")

            # 计算钻杆长度
            self.calculate_pipe_length(Pamax_final, area)

        except (ValueError, ZeroDivisionError):
            pass

    def calculate_pipe_length(self, Pamax, area):
        """计算钻杆段长度"""
        try:
            mud_density = self.current_data.get('mud_density', 1500)

            # 计算已有组件的总重量
            total_weight_below = 0.0

            # 方钻杆
            if 'kelly' in self.current_data:
                try:
                    kelly_weight = float(self.ui.label_kelly_total_weight.text().split()[0])
                    total_weight_below += kelly_weight * 9.81 / 1000  # kg -> kN
                except Exception:
                    pass

            # 钻铤
            for collar in self.collar_segments:
                collar_od = collar['od'] / 1000
                collar_id = collar['id'] / 1000
                collar_area = 3.14159 / 4 * (collar_od ** 2 - collar_id ** 2)
                collar_weight = collar_area * 7850 * 9.81 * collar['length'] / 1000  # kN
                buoyancy = 1 - mud_density / 7850
                total_weight_below += collar_weight * buoyancy

            # 已有钻杆段
            for pipe in self.pipe_segments:
                pipe_od = pipe['od'] / 1000
                pipe_id = pipe['id'] / 1000
                pipe_area = 3.14159 / 4 * (pipe_od ** 2 - pipe_id ** 2)
                pipe_weight = pipe_area * 7850 * 9.81 * pipe['length'] / 1000  # kN
                buoyancy = 1 - mud_density / 7850
                total_weight_below += pipe_weight * buoyancy

            # 当前钻杆段单位重量
            pipe_unit_weight = area * 7850 * 9.81 / 1000  # kN/m
            buoyancy = 1 - mud_density / 7850
            pipe_unit_weight *= buoyancy

            # 计算长度：Lp = (Pamax / Kf - 已有重量) / 单位重量
            # 简化：不考虑井斜角
            length_calc = (Pamax - total_weight_below) / pipe_unit_weight

            if length_calc > 0:
                self.ui.lineEdit_pipe_length_calc.setText(f"{length_calc:.2f}")
            else:
                self.ui.lineEdit_pipe_length_calc.setText("负值（参数不合理）")

        except:
            pass

    def add_pipe_segment(self):
        """添加钻杆段"""
        spec = self.ui.comboBox_pipe_spec.currentData() or (self.pipe_specs[0] if self.pipe_specs else None)
        od = spec.od_mm if spec else 114.3
        id_val = spec.id_mm if spec else 97.2
        connection_type = spec.connection_type if spec else self.ui.comboBox_connection_type.currentText()
        connection_size = spec.connection_size if spec else self.ui.comboBox_connection_size.currentText()
        segment = {
            'spec_name': spec.name if spec else '自定义',
            'grade': self.ui.comboBox_pipe_grade.currentText(),
            'od': od,
            'id': id_val,
            'length': 0,
            'connection_type': connection_type,
            'connection_size': connection_size,
            'slip_type': self.ui.comboBox_slip_type.currentText(),
            'pamax': 0
        }
        self.pipe_segments.append(segment)

        item_text = f"钻杆段 #{len(self.pipe_segments)}\n{segment['spec_name']}\n{segment['grade']}, Ø{segment['od']}mm"
        item = QListWidgetItem(item_text)
        self.ui.listWidget_pipe_segments.addItem(item)
        self.ui.listWidget_pipe_segments.setCurrentRow(len(self.pipe_segments) - 1)

    def delete_pipe_segment(self):
        """删除钻杆段"""
        current_row = self.ui.listWidget_pipe_segments.currentRow()
        if current_row >= 0:
            self.pipe_segments.pop(current_row)
            self.ui.listWidget_pipe_segments.takeItem(current_row)

    def load_pipe_segment(self, index):
        """加载钻杆段"""
        if index < 0 or index >= len(self.pipe_segments):
            return

        self.current_pipe_index = index
        segment = self.pipe_segments[index]

        spec_name = segment.get('spec_name')
        if spec_name:
            spec_index = self.ui.comboBox_pipe_spec.findText(spec_name)
            if spec_index >= 0:
                self.ui.comboBox_pipe_spec.setCurrentIndex(spec_index)

        self.ui.comboBox_pipe_grade.setCurrentText(segment['grade'])
        self.ui.lineEdit_pipe_od.setText(str(segment['od']))
        self.ui.lineEdit_pipe_id.setText(str(segment['id']))
        self.ui.lineEdit_pipe_length_actual.setText(str(segment['length']))
        self.ui.comboBox_connection_type.setCurrentText(segment['connection_type'])
        self.ui.comboBox_connection_size.setCurrentText(segment['connection_size'])
        slip_type = segment.get('slip_type')
        if slip_type:
            slip_index = self.ui.comboBox_slip_type.findText(slip_type)
            if slip_index >= 0:
                self.ui.comboBox_slip_type.setCurrentIndex(slip_index)

    def apply_pipe_changes(self):
        """应用钻杆段修改"""
        if self.current_pipe_index < 0:
            QMessageBox.warning(self, "提示", "请先选择一个钻杆段")
            return

        try:
            length_actual = float(self.ui.lineEdit_pipe_length_actual.text())

            spec = self.ui.comboBox_pipe_spec.currentData()
            spec_name = spec.name if spec else self.ui.comboBox_pipe_spec.currentText()
            slip_type = self.ui.comboBox_slip_type.currentText()
            od_value = float(self.ui.lineEdit_pipe_od.text())
            design_factor = self.lookup_design_factor(slip_type, od_value)

            segment = {
                'spec_name': spec_name,
                'grade': self.ui.comboBox_pipe_grade.currentText(),
                'od': od_value,
                'id': float(self.ui.lineEdit_pipe_id.text()),
                'length': length_actual,
                'connection_type': self.ui.comboBox_connection_type.currentText(),
                'connection_size': self.ui.comboBox_connection_size.currentText(),
                'slip_type': slip_type,
                'design_factor': design_factor,
                'pamax': float(self.ui.label_pamax_final.text().split()[0])
            }

            self.pipe_segments[self.current_pipe_index] = segment

            item_text = (
                f"钻杆段 #{self.current_pipe_index + 1}\n{segment['spec_name']}\n"
                f"{segment['grade']}, Ø{segment['od']}mm\n长度: {segment['length']}m"
            )
            self.ui.listWidget_pipe_segments.item(self.current_pipe_index).setText(item_text)

            QMessageBox.information(self, "成功", "钻杆段参数已更新")
        except ValueError:
            QMessageBox.warning(self, "错误", "请输入有效的数值")

    def collect_step4_data(self) -> bool:
        """收集步骤4数据"""
        if len(self.pipe_segments) == 0:
            QMessageBox.warning(self, "提示", "请至少添加一个钻杆段")
            return False

        for i, seg in enumerate(self.pipe_segments):
            if seg['length'] <= 0:
                QMessageBox.warning(self, "提示", f"钻杆段 #{i + 1} 长度无效")
                return False

        self.current_data['pipe_segments'] = self.pipe_segments
        return True

    # ========== 步骤5：计算与结果 ==========
    def perform_calculation(self):
        """执行静力学计算"""
        try:
            # 调用计算核心
            result = self.calculator.compute_static(self.current_data)

            # 填充设计结果表格
            self.populate_design_table(result)

            # 绘制轴向力分布图
            self.plot_axial_force_chart(result['axial_force_distribution'])
            # 绘制井眼轨迹图
            self.plot_wellpath_chart(self.current_data)

            # 显示汇总信息
            self.ui.label_total_length.setText(f"{result['total_length']:.2f} m")
            self.ui.label_total_weight.setText(f"{result['total_weight']:.2f} kg")
            self.ui.label_neutral_point_final.setText(f"{result['neutral_point']:.2f} m")
            self.ui.label_min_safety_factor.setText(f"{result['min_safety_factor']:.2f}")
            # 显示钩载
            try:
                self.ui.label_hook_load.setText(f"{result['hook_load']:.2f} kN")
            except Exception:
                self.ui.label_hook_load.setText("--")

            # 显示结论
            if result['is_safe']:
                self.ui.label_final_conclusion.setText("✓ 静力学校核通过")
                self.ui.label_final_conclusion.setStyleSheet("""
                    QLabel {
                        background-color: #d4edda;
                        border: 3px solid #28a745;
                        border-radius: 5px;
                        padding: 15px;
                        color: #155724;
                        font-size: 16px;
                        font-weight: bold;
                    }
                """)
            else:
                self.ui.label_final_conclusion.setText("✗ 静力学校核失败")
                self.ui.label_final_conclusion.setStyleSheet("""
                    QLabel {
                        background-color: #f8d7da;
                        border: 3px solid #dc3545;
                        border-radius: 5px;
                        padding: 15px;
                        color: #721c24;
                        font-size: 16px;
                        font-weight: bold;
                    }
                """)

            # 显示完成按钮
            self.ui.btn_calculate.setVisible(False)
            self.ui.btn_complete.setVisible(True)

            # 保存结果
            self.static_result = result

        except Exception as e:
            QMessageBox.critical(self, "计算错误", f"静力学计算失败：{str(e)}\n{str(e.__traceback__)}")

    def populate_design_table(self, result):
        """填充设计结果表格"""
        self.ui.table_design_result.setRowCount(0)

        components = result.get('components_list', [])

        for i, comp in enumerate(components):
            row = self.ui.table_design_result.rowCount()
            self.ui.table_design_result.insertRow(row)

            self.ui.table_design_result.setItem(row, 0, QTableWidgetItem(str(i + 1)))
            self.ui.table_design_result.setItem(row, 1, QTableWidgetItem(comp['name']))
            self.ui.table_design_result.setItem(row, 2, QTableWidgetItem(comp['spec']))
            self.ui.table_design_result.setItem(row, 3, QTableWidgetItem(f"{comp['length']:.2f}"))
            self.ui.table_design_result.setItem(row, 4, QTableWidgetItem(f"{comp['weight']:.2f}"))

    def plot_axial_force_chart(self, distribution):
        """绘制轴向力分布图（使用matplotlib）"""
        # 清除旧图表
        for i in reversed(
                range(self.ui.widget_axial_force_chart.layout().count() if self.ui.widget_axial_force_chart.layout() else 0)):
            self.ui.widget_axial_force_chart.layout().itemAt(i).widget().setParent(None)

        # 创建Figure
        fig = Figure(figsize=(8, 6))
        canvas = FigureCanvasQTAgg(fig)

        # 创建布局
        if not self.ui.widget_axial_force_chart.layout():
            from PyQt6.QtWidgets import QVBoxLayout
            layout = QVBoxLayout(self.ui.widget_axial_force_chart)
            self.ui.widget_axial_force_chart.setLayout(layout)

        self.ui.widget_axial_force_chart.layout().addWidget(canvas)

        # 绘图
        ax = fig.add_subplot(111)

        depth_array = distribution['depth']
        force_array = distribution['force']

        ax.plot(force_array, depth_array, 'b-', linewidth=2, label='轴向力')
        ax.axvline(x=0, color='r', linestyle='--', linewidth=1.5, label='中性点')

        ax.set_xlabel('轴向力 (kN)', fontsize=12)
        ax.set_ylabel('深度 (m)', fontsize=12)
        ax.set_title('轴向力沿井深分布', fontsize=14, fontweight='bold')
        ax.invert_yaxis()  # 反转Y轴，深度向下
        ax.grid(True, alpha=0.3)
        ax.legend()

        # 标注关键点
        neutral_idx = None
        for i in range(len(force_array) - 1):
            if force_array[i] < 0 and force_array[i + 1] >= 0:
                neutral_idx = i
                break

        if neutral_idx is not None:
            ax.plot(force_array[neutral_idx], depth_array[neutral_idx], 'ro', markersize=8)
            ax.annotate('中性点', xy=(force_array[neutral_idx], depth_array[neutral_idx]),
                        xytext=(10, -10), textcoords='offset points',
                        fontsize=10, color='red',
                        bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.7),
                        arrowprops=dict(arrowstyle='->', connectionstyle='arc3,rad=0'))

        fig.tight_layout()
        canvas.draw()

    def generate_trajectory_from_build(self):
        """根据 KOP/θmax/造斜率 生成近似井眼轨迹并填充到表格"""
        try:
            total_depth_text = self.ui.lineEdit_total_depth.text()
            kop_text = self.ui.lineEdit_kop_depth.text()
            theta_text = self.ui.lineEdit_theta_max.text()
            build_text = self.ui.lineEdit_build_rate.text()

            if not (total_depth_text and kop_text and theta_text and build_text):
                QMessageBox.warning(self, "提示", "请先填写井深、KOP、θmax 和造斜率再生成轨迹")
                return

            total_depth = float(total_depth_text)
            kop = float(kop_text)
            theta_max = float(theta_text)
            build_rate = float(build_text)  # °/30m

            # 计算造斜结束深度
            r_deg_per_m = build_rate / 30.0
            if r_deg_per_m <= 0:
                QMessageBox.warning(self, "提示", "造斜率必须大于0")
                return
            build_end = kop + theta_max / r_deg_per_m

            # 清空表格
            self.ui.table_trajectory.setRowCount(0)

            # 段1：直井段 [0, kop] 倾角=0
            row = self.ui.table_trajectory.rowCount()
            self.ui.table_trajectory.insertRow(row)
            self.ui.table_trajectory.setItem(row, 0, QTableWidgetItem(f"{0.0}"))
            self.ui.table_trajectory.setItem(row, 1, QTableWidgetItem(f"{min(kop, total_depth):.2f}"))
            self.ui.table_trajectory.setItem(row, 2, QTableWidgetItem(f"{0.0}"))
            self.ui.table_trajectory.setItem(row, 3, QTableWidgetItem(f"{0.0}"))

            # 段2：造斜段 [kop, build_end] 分段逼近线性增长（5段）
            if kop < total_depth:
                n_seg = 5
                seg_start = kop
                seg_end = min(build_end, total_depth)
                if seg_end > seg_start:
                    step = (seg_end - seg_start) / n_seg
                    for i in range(n_seg):
                        s = seg_start + i * step
                        e = seg_start + (i + 1) * step
                        if e > seg_end:
                            e = seg_end
                        inc_mid = min(theta_max, r_deg_per_m * (((s + e) / 2) - kop)) if r_deg_per_m > 0 else 0.0
                        row = self.ui.table_trajectory.rowCount()
                        self.ui.table_trajectory.insertRow(row)
                        self.ui.table_trajectory.setItem(row, 0, QTableWidgetItem(f"{s:.2f}"))
                        self.ui.table_trajectory.setItem(row, 1, QTableWidgetItem(f"{e:.2f}"))
                        self.ui.table_trajectory.setItem(row, 2, QTableWidgetItem(f"{inc_mid:.2f}"))
                        self.ui.table_trajectory.setItem(row, 3, QTableWidgetItem(f"{0.0}"))

            # 段3：稳斜段 [build_end, total_depth] 倾角=θmax
            if build_end < total_depth:
                row = self.ui.table_trajectory.rowCount()
                self.ui.table_trajectory.insertRow(row)
                self.ui.table_trajectory.setItem(row, 0, QTableWidgetItem(f"{max(build_end, 0):.2f}"))
                self.ui.table_trajectory.setItem(row, 1, QTableWidgetItem(f"{total_depth:.2f}"))
                self.ui.table_trajectory.setItem(row, 2, QTableWidgetItem(f"{theta_max:.2f}"))
                self.ui.table_trajectory.setItem(row, 3, QTableWidgetItem(f"{0.0}"))

            QMessageBox.information(self, "成功", "已根据造斜参数生成近似轨迹")
        except ValueError:
            QMessageBox.warning(self, "错误", "请填写有效的数值")

    def plot_wellpath_chart(self, data: dict):
        """绘制井眼轨迹图（二维水平位移-深度）"""
        # 清除旧图表
        for i in reversed(
                range(self.ui.widget_wellpath_chart.layout().count() if self.ui.widget_wellpath_chart.layout() else 0)):
            self.ui.widget_wellpath_chart.layout().itemAt(i).widget().setParent(None)

        # 创建Figure
        fig = Figure(figsize=(6, 4))
        canvas = FigureCanvasQTAgg(fig)

        # 创建布局
        if not self.ui.widget_wellpath_chart.layout():
            from PyQt6.QtWidgets import QVBoxLayout
            layout = QVBoxLayout(self.ui.widget_wellpath_chart)
            self.ui.widget_wellpath_chart.setLayout(layout)

        self.ui.widget_wellpath_chart.layout().addWidget(canvas)

        ax = fig.add_subplot(111)

        total_depth = data.get('total_depth', 0) or 0
        if total_depth <= 0:
            fig.tight_layout()
            canvas.draw()
            return

        kop = data.get('kop_depth', None)
        theta_max = data.get('theta_max', None)
        build_rate = data.get('build_rate_deg_per_30m', None)
        trajectory = data.get('trajectory', []) or []

        # 采样深度
        import numpy as np
        import math
        n = 200
        depths = np.linspace(0, total_depth, n)

        def inc_with_build(d, kop_depth, tmax, brate):
            try:
                r = float(brate) / 30.0
            except Exception:
                return 0.0
            if r <= 0:
                return 0.0
            build_end = kop_depth + float(tmax) / r
            if d < kop_depth:
                return 0.0
            elif d <= build_end:
                return min(float(tmax), r * (d - kop_depth))
            else:
                return float(tmax)

        def inc_from_trajectory(d):
            for seg in trajectory:
                if seg['start_depth'] <= d <= seg['end_depth']:
                    return float(seg.get('inclination', 0.0))
            return 0.0

        # 计算水平位移
        x = np.zeros_like(depths)
        for i in range(1, len(depths)):
            d = depths[i]
            dd = depths[i] - depths[i - 1]
            if kop is not None and theta_max is not None and build_rate is not None:
                inc_deg = inc_with_build(d, kop, theta_max, build_rate)
            else:
                inc_deg = inc_from_trajectory(d)
            x[i] = x[i - 1] + math.sin(math.radians(inc_deg)) * dd

        ax.plot(x, depths, 'g-', linewidth=2, label='井眼轨迹（水平位移）')
        ax.set_xlabel('水平位移 (m)', fontsize=12)
        ax.set_ylabel('深度 (m)', fontsize=12)
        ax.set_title('井眼轨迹（二维）', fontsize=14, fontweight='bold')
        ax.grid(True, alpha=0.3)
        ax.invert_yaxis()
        ax.legend()

        fig.tight_layout()
        canvas.draw()

    def on_complete_static(self):
        """完成静力学计算"""
        if not hasattr(self, 'static_result'):
            QMessageBox.warning(self, "提示", "请先完成计算")
            return

        # 发送信号
        self.static_completed.emit(self.static_result)
        QMessageBox.information(self, "成功", "静力学计算完成，即将跳转到动力学分析")
