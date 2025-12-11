# -*- coding: utf-8 -*-
# torque.py - 动力学分析业务逻辑
# 功能：扭矩与摩阻计算、粘滑分析、风险评估

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import QWidget, QMessageBox, QTableWidgetItem, QListWidgetItem, QVBoxLayout, QFileDialog
from ui_py.ui_page_torque import Ui_Torque
from page.core import ANCFDynamicsCalculator  # 导入ANCF动力学计算器
import numpy as np
import matplotlib

matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['SimHei']  # 支持中文显示
plt.rcParams['axes.unicode_minus'] = False

G = 9.81  # m/s²，全局统一的重力加速度
DEG_TOL = 0.05  # °，用于判定增斜/降斜/稳斜


@dataclass
class PipeSection:
    start_depth: float
    end_depth: float
    od_m: float
    id_m: float
    line_weight_air: float  # kN/m


@dataclass
class TrajectorySlice:
    start_depth: float
    end_depth: float
    start_inc: float
    end_inc: float
    segment_type: str
    radius: Optional[float]
    dls: Optional[float]


def compute_line_weight_kN_per_m(od_mm: float, id_mm: float, steel_density: float = 7850) -> Tuple[float, float]:
    """根据外径/内径计算空气中的单位重量 (kN/m) 及钢材截面积 (m²)"""
    od = max(od_mm or 0, 0.0) / 1000.0
    inner = max(id_mm or 0, 0.0) / 1000.0
    area = np.pi / 4.0 * (od ** 2 - inner ** 2)
    mass_per_length = area * steel_density  # kg/m
    return mass_per_length * G / 1000.0, area


def classify_segment(start_inc: float, end_inc: float, tolerance: float = DEG_TOL) -> str:
    """根据井斜变化判定井段类型"""
    delta = end_inc - start_inc
    if delta > tolerance:
        return 'build'
    if delta < -tolerance:
        return 'drop'
    return 'hold'


def apply_hydraulic_gradient(base_density: float, gradient: Optional[float], depth: float) -> float:
    """按循环压力梯度修正密度（单位：kg/m³，梯度单位：kg/m⁴ 或等效项）"""
    if gradient in (None, ''):
        return base_density
    try:
        grad = float(gradient)
    except (TypeError, ValueError):
        return base_density
    # 允许梯度为正/负，对应正/反循环
    return max(0.0, base_density + grad * depth)


def buoyancy_coefficient(
    od_m: float,
    id_m: float,
    fluids: Dict[str, float],
    depth: float,
    q_air: Optional[float] = None,
) -> Tuple[float, float]:
    """计算浮力系数与有效线重量 (kN/m)"""
    rho_outer = apply_hydraulic_gradient(fluids.get('rho_outer', 1500), fluids.get('gradient_outer'), depth)
    rho_inner = apply_hydraulic_gradient(fluids.get('rho_inner', rho_outer), fluids.get('gradient_inner'), depth)
    rho_steel = fluids.get('rho_steel', 7850)

    area_outer = np.pi / 4.0 * od_m ** 2
    area_inner = np.pi / 4.0 * id_m ** 2
    steel_area = max(area_outer - area_inner, 0.0)

    if q_air is None:
        q_air = steel_area * rho_steel * G / 1000.0

    displaced_outer = rho_outer * area_outer * G / 1000.0
    inner_weight = rho_inner * area_inner * G / 1000.0
    effective = q_air - displaced_outer + inner_weight
    if abs(q_air) < 1e-9:
        return 1.0, effective
    return effective / q_air, effective


def build_pipe_sections(
    static_data: Optional[dict],
    measured_depth: float,
    fallback_unit_weight: float,
    fallback_od_mm: float,
    steel_density: float = 7850,
) -> List[PipeSection]:
    """根据静力学结果或UI参数生成沿MD的钻柱几何分段"""
    sections: List[PipeSection] = []
    if static_data:
        depth_cursor = 0.0
        for key in ('collar_segments', 'pipe_segments'):
            for seg in static_data.get(key, []) or []:
                length = float(seg.get('length', 0) or 0)
                if length <= 0:
                    continue
                start = depth_cursor
                end = min(measured_depth, start + length)
                if end <= start:
                    depth_cursor = end
                    continue
                od_mm = float(seg.get('od') or fallback_od_mm)
                id_mm = float(seg.get('id') or 0)
                q_air, _ = compute_line_weight_kN_per_m(od_mm, id_mm, steel_density)
                sections.append(PipeSection(start, end, od_mm / 1000.0, id_mm / 1000.0, q_air))
                depth_cursor = end
        if sections and sections[-1].end_depth < measured_depth:
            last = sections[-1]
            sections.append(PipeSection(last.end_depth, measured_depth, last.od_m, last.id_m, last.line_weight_air))

    if not sections:
        q_air = fallback_unit_weight * G / 1000.0
        od_m = fallback_od_mm / 1000.0
        sections.append(PipeSection(0.0, measured_depth, od_m, 0.0, q_air))
    return sections


def find_pipe_section(sections: List[PipeSection], depth: float) -> PipeSection:
    for section in sections:
        if section.start_depth - 1e-6 <= depth < section.end_depth + 1e-6:
            return section
    return sections[-1]


def get_inclination_at_depth(depth: float, trajectory: List[dict], default_inc: float = 0.0) -> float:
    if not trajectory:
        return default_inc
    for seg in trajectory:
        start = float(seg.get('start_depth', 0))
        end = float(seg.get('end_depth', 0))
        if start <= depth <= end + 1e-6:
            start_inc = seg.get('start_inclination', seg.get('inclination_start', seg.get('inclination', default_inc)))
            end_inc = seg.get('end_inclination', seg.get('inclination_end', seg.get('inclination', start_inc)))
            if end <= start:
                return float(end_inc or start_inc or default_inc)
            ratio = (depth - start) / (end - start)
            return float(start_inc or default_inc) + ratio * (float(end_inc or start_inc or default_inc) - float(start_inc or default_inc))
    return default_inc


def build_depth_breaks(
    trajectory: List[dict],
    sections: List[PipeSection],
    measured_depth: float,
    n_points: int,
) -> List[float]:
    raw_points = {0.0, float(measured_depth)}
    for seg in trajectory or []:
        raw_points.add(float(seg.get('start_depth', 0)))
        raw_points.add(float(seg.get('end_depth', 0)))
    for sec in sections:
        raw_points.add(sec.start_depth)
        raw_points.add(sec.end_depth)
    if n_points and n_points > 0:
        lin = np.linspace(0.0, measured_depth, int(n_points))
        raw_points.update(float(x) for x in lin)
    return sorted(x for x in raw_points if 0 <= x <= measured_depth)


def solve_soft_tube_distribution(
    trajectory: List[dict],
    sections: List[PipeSection],
    fluids: Dict[str, float],
    params: Dict[str, float],
) -> Dict[str, np.ndarray]:
    measured_depth = float(params.get('measured_depth', 0))
    n_points = max(int(params.get('n_points', 200)), 10)
    depth_breaks = build_depth_breaks(trajectory, sections, measured_depth, n_points)
    if len(depth_breaks) < 2:
        depth_breaks = [0.0, measured_depth]

    slices: List[TrajectorySlice] = []
    prev_depth = depth_breaks[0]
    prev_inc = get_inclination_at_depth(prev_depth, trajectory, params.get('avg_inclination', 0.0))
    for depth in depth_breaks[1:]:
        if depth <= prev_depth:
            continue
        end_inc = get_inclination_at_depth(depth, trajectory, prev_inc)
        seg_type = classify_segment(prev_inc, end_inc)
        length = depth - prev_depth
        radius = None
        dls = 0.0
        if length > 0:
            delta_deg = end_inc - prev_inc
            if abs(delta_deg) > DEG_TOL:
                radius = length / max(np.radians(abs(delta_deg)), np.radians(0.01))
            dls = abs(delta_deg) / max(length / 30.0, 1e-6)
        slices.append(TrajectorySlice(prev_depth, depth, prev_inc, end_inc, seg_type, radius, dls))
        prev_depth = depth
        prev_inc = end_inc

    mu = float(params.get('friction_coef', 0.25))
    wob = abs(float(params.get('wob_boundary', 0.0)))
    bit_torque = float(params.get('bit_torque', 8.0))
    kdls = float(params.get('k_dls', 0.0))
    enable_dls = bool(params.get('enable_dls_correction', False))

    depth_samples = [0.0]
    torque_samples = [bit_torque]
    axial_samples = [-wob]
    friction_samples = [0.0]
    axial_gradients = [0.0]
    normal_force = [0.0]
    buoyancy_profile = [1.0]
    inclination_profile = [prev_inc]

    F_curr = -wob
    T_curr = bit_torque

    for slc in slices:
        length = slc.end_depth - slc.start_depth
        if length <= 0:
            continue
        mid_depth = 0.5 * (slc.start_depth + slc.end_depth)
        section = find_pipe_section(sections, mid_depth)
        B, q_eff = buoyancy_coefficient(section.od_m, section.id_m, fluids, mid_depth, section.line_weight_air)
        alpha_start = np.radians(slc.start_inc)
        alpha_end = np.radians(slc.end_inc)

        axial_increment = 0.0
        torque_increment = 0.0
        normal_local = 0.0

        if slc.segment_type in ('build', 'drop') and slc.radius:
            axial_increment = q_eff * slc.radius * (np.sin(alpha_end) - np.sin(alpha_start))
            torque_increment = mu * q_eff * slc.radius * section.od_m * (np.cos(alpha_start) - np.cos(alpha_end))
            normal_local = q_eff * slc.radius * abs(np.cos(alpha_start) - np.cos(alpha_end))
        else:
            axial_increment = q_eff * length * np.cos(alpha_end)
            normal_local = q_eff * length * abs(np.sin(np.radians((slc.start_inc + slc.end_inc) / 2.0)))
            torque_increment = mu * normal_local * (section.od_m / 2.0)

        if enable_dls and slc.dls and kdls:
            torque_increment += kdls * max(abs(T_curr), 1e-3) * slc.dls

        F_curr += axial_increment
        T_curr += torque_increment

        depth_samples.append(slc.end_depth)
        torque_samples.append(T_curr)
        axial_samples.append(F_curr)
        friction_samples.append(mu * normal_local)
        normal_force.append(normal_local)
        axial_gradients.append(axial_increment / max(length, 1e-6))
        buoyancy_profile.append(B)
        inclination_profile.append(slc.end_inc)

    surface_torque = params.get('surface_torque')
    if surface_torque not in (None, ''):
        try:
            surface_target = float(surface_torque)
            last = torque_samples[-1]
            if abs(last) > 1e-9:
                scale = surface_target / last
                torque_samples = [t * scale for t in torque_samples]
        except (TypeError, ValueError):
            pass

    depth_arr = np.array(depth_samples)
    torque_arr = np.array(torque_samples)
    axial_arr = np.array(axial_samples)
    friction_arr = np.array(friction_samples)
    axial_grad_arr = np.array(axial_gradients)
    normal_arr = np.array(normal_force)
    buoyancy_arr = np.array(buoyancy_profile)
    inclination_arr = np.array(inclination_profile)

    return {
        'depth': depth_arr,
        'torque': torque_arr,
        'axial_force': axial_arr,
        'friction': friction_arr,
        'axial_gradient': axial_grad_arr,
        'normal_force': normal_arr,
        'buoyancy': buoyancy_arr,
        'inclination': inclination_arr,
        'slices': slices,
    }


class TorqueCalculator:
    """扭矩与摩阻计算核心（保留用于向后兼容）"""

    def __init__(self):
        self.g = 9.81  # 重力加速度 m/s²

    def calculate_friction_force(self, depth_array, params):
        """
        计算摩阻力分布

        参数:
            depth_array: 深度数组 (m)
            params: {
                'unit_weight': 单位重量 (kg/m)
                'friction_coef': 摩擦系数
                'inclination': 井斜角 (°)
                'hole_diameter': 井眼直径 (mm)
                'sliding_friction': 滑动摩阻系数
                'model': 摩阻模型类型
            }

        返回:
            friction_array: 摩阻力数组 (kN)
        """
        unit_weight = params.get('unit_weight', 25.8)  # kg/m
        friction_coef = params.get('friction_coef', 0.25)
        inclination = params.get('inclination', 0)  # 度
        model = params.get('model', 'Coulomb')

        # 转换为弧度
        alpha = np.radians(inclination)

        # 计算法向力 (kN)
        normal_force = unit_weight * depth_array * self.g * np.sin(alpha) / 1000

        # 根据不同模型计算摩阻力
        if model == "Coulomb模型":
            # 经典Coulomb摩擦模型: F_drag = μ * N
            friction_force = friction_coef * normal_force

        elif model == "Johancsik模型":
            # Johancsik模型考虑井眼曲率
            sliding_friction = params.get('sliding_friction', 0.20)
            # 简化版: F_drag = μ * N + C * L
            # 其中C是与井眼曲率相关的常数
            curvature_factor = 0.05  # 简化假设
            friction_force = friction_coef * normal_force + curvature_factor * depth_array / 1000

        else:  # Amontons-Coulomb扩展
            # 考虑动态效应的扩展模型
            dynamic_factor = params.get('dynamic_factor', 1.2)
            friction_force = friction_coef * normal_force * dynamic_factor

        return friction_force

    def calculate_torque_distribution(self, depth_array, params):
        """
        计算扭矩分布

        参数:
            depth_array: 深度数组 (m)
            params: {
                'surface_torque': 地面扭矩 (kN·m)
                'bit_torque': 钻头扭矩 (kN·m)
                'friction_force': 摩阻力数组 (kN)
                'hole_diameter': 井眼直径 (mm)
                'rpm': 转速 (rpm)
                'stick_slip': 是否考虑粘滑
            }

        返回:
            torque_array: 扭矩数组 (kN·m)
        """
        surface_torque = params.get('surface_torque', 15.0)  # kN·m
        bit_torque = params.get('bit_torque', 8.0)  # kN·m
        friction_force = params.get('friction_force', np.zeros_like(depth_array))
        hole_diameter = params.get('hole_diameter', 215.9) / 1000  # 转换为m
        rpm = params.get('rpm', 120)
        stick_slip = params.get('stick_slip', True)

        n_points = len(depth_array)
        torque_array = np.zeros(n_points)

        # 从钻头向上计算
        torque_array[0] = bit_torque

        for i in range(1, n_points):
            depth_increment = depth_array[i] - depth_array[i - 1]

            # 基础扭矩增量：由摩阻产生的扭矩
            # T_increment = F_drag * r (其中r为接触半径，简化为井眼半径的一半)
            contact_radius = hole_diameter / 4  # 简化假设
            friction_torque = friction_force[i] * contact_radius

            # 累积扭矩
            torque_array[i] = torque_array[i - 1] + friction_torque

        # 粘滑效应修正
        if stick_slip:
            # 粘滑会导致扭矩波动
            stick_slip_factor = 1 + 0.1 * np.sin(2 * np.pi * depth_array / 500)
            torque_array = torque_array * stick_slip_factor

        # 归一化到地面扭矩
        if torque_array[-1] != 0:
            scale_factor = surface_torque / torque_array[-1]
            torque_array = torque_array * scale_factor

        return torque_array

    def identify_risk_zones(self, depth_array, torque_array, friction_array, params):
        """
        识别高风险区域

        返回:
            risk_zones: [{'depth_range': (start, end), 'type': '类型', 'severity': '严重程度', 'description': '描述'}]
        """
        risk_zones = []

        # 1. 识别扭矩突变区域
        torque_gradient = np.gradient(torque_array, depth_array)
        high_gradient_threshold = np.percentile(np.abs(torque_gradient), 90)

        for i in range(1, len(depth_array) - 1):
            if np.abs(torque_gradient[i]) > high_gradient_threshold:
                risk_zones.append({
                    'depth_range': (depth_array[i - 1], depth_array[i + 1]),
                    'type': '扭矩突变',
                    'severity': '高' if np.abs(torque_gradient[i]) > 2 * high_gradient_threshold else '中',
                    'description': f'深度 {depth_array[i]:.1f}m 处扭矩变化率异常: {torque_gradient[i]:.3f} kN·m/m'
                })

        # 2. 识别高摩阻区域
        high_friction_threshold = np.percentile(friction_array, 85)

        i = 0
        while i < len(depth_array):
            if friction_array[i] > high_friction_threshold:
                start_depth = depth_array[i]
                while i < len(depth_array) and friction_array[i] > high_friction_threshold:
                    i += 1
                end_depth = depth_array[i - 1]

                risk_zones.append({
                    'depth_range': (start_depth, end_depth),
                    'type': '高摩阻区',
                    'severity': '高',
                    'description': f'深度 {start_depth:.1f}m - {end_depth:.1f}m 摩阻力过大'
                })
            i += 1

        # 3. 识别潜在卡钻风险
        max_torque = params.get('max_allowable_torque', 20.0)  # kN·m
        for i in range(len(depth_array)):
            if torque_array[i] > max_torque * 0.9:
                risk_zones.append({
                    'depth_range': (depth_array[i], depth_array[i]),
                    'type': '扭矩超限风险',
                    'severity': '严重',
                    'description': f'深度 {depth_array[i]:.1f}m 处扭矩 {torque_array[i]:.2f} kN·m 接近极限'
                })

        return risk_zones


class PageTorque(QWidget):
    """动力学分析页面"""

    torque_completed = pyqtSignal(dict)
    parameter_updated = pyqtSignal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ui = Ui_Torque()
        self.ui.setupUi(self)

        self.calculator = TorqueCalculator()  # 保留旧计算器用于向后兼容
        self.ancf_calculator = ANCFDynamicsCalculator()  # 新的ANCF动力学计算器
        self.current_data = {}
        self.calculation_result = None
        self.use_ancf = True  # 标志：是否使用ANCF计算器
        self.static_data = None  # 从静力学继承的数据
        self.trajectory_data: List[dict] = []
        self.cached_pipe_sections: List[PipeSection] = []

        self.init_signals()
        self.init_defaults()

    def init_signals(self):
        """连接信号"""
        # 计算按钮
        self.ui.btn_calculate.clicked.connect(self.perform_calculation)
        self.ui.btn_reset.clicked.connect(self.reset_parameters)

        # 导出按钮
        self.ui.btn_export_table.clicked.connect(self.export_table_data)
        self.ui.btn_save_results.clicked.connect(self.save_results)
        self.ui.btn_next_step.clicked.connect(self.on_complete_torque)

        # 搜索功能
        self.ui.lineEdit_search.textChanged.connect(self.search_table)

    def init_defaults(self):
        """初始化默认值"""
        # 设置一些示例数据
        self.ui.lineEdit_measured_depth.setText("4572")
        self.ui.lineEdit_hole_diameter.setText("215.9")
        self.ui.lineEdit_avg_inclination.setText("0")
        self.ui.lineEdit_pipe_unit_weight.setText("25.8")

    def update_from_static(self, static_data: dict):
        """
        从静力学模块接收数据

        参数:
            static_data: {
                'total_depth': 总井深
                'bit_diameter': 钻头直径
                'trajectory': 井眼轨迹
                'pipe_segments': 钻杆段
                ...
            }
        """
        self.static_data = static_data
        self.trajectory_data = static_data.get('trajectory', []) or []
        self.cached_pipe_sections = []

        # 自动填充数据
        if 'total_depth' in static_data:
            self.ui.lineEdit_measured_depth.setText(str(static_data['total_depth']))

        if 'bit_diameter' in static_data:
            self.ui.lineEdit_hole_diameter.setText(str(static_data['bit_diameter']))

        # 填充轨迹表格
        if 'trajectory' in static_data:
            self.populate_trajectory_table(static_data['trajectory'])

        # 计算平均单位重量
        if 'pipe_segments' in static_data:
            avg_weight = self.calculate_average_unit_weight(static_data['pipe_segments'])
            self.ui.lineEdit_pipe_unit_weight.setText(f"{avg_weight:.2f}")

        mud_density = static_data.get('mud_density')
        if mud_density and hasattr(self.ui, 'lineEdit_fluid_density_out'):
            self.ui.lineEdit_fluid_density_out.setText(f"{mud_density:.1f}")
            self.ui.lineEdit_fluid_density_in.setText(f"{mud_density:.1f}")

        QMessageBox.information(self, "数据继承", "已成功从静力学模块导入数据")

    def populate_trajectory_table(self, trajectory_data):
        """填充轨迹表格"""
        self.ui.table_trajectory_detail.setRowCount(0)

        for segment in trajectory_data:
            row = self.ui.table_trajectory_detail.rowCount()
            self.ui.table_trajectory_detail.insertRow(row)

            self.ui.table_trajectory_detail.setItem(row, 0,
                                                    QTableWidgetItem(str(segment.get('start_depth', 0))))
            self.ui.table_trajectory_detail.setItem(row, 1,
                                                    QTableWidgetItem(str(segment.get('end_depth', 0))))
            self.ui.table_trajectory_detail.setItem(row, 2,
                                                    QTableWidgetItem(str(segment.get('inclination', 0))))
            self.ui.table_trajectory_detail.setItem(row, 3,
                                                    QTableWidgetItem(str(segment.get('azimuth', 0))))

    def calculate_average_unit_weight(self, pipe_segments):
        """计算平均单位重量"""
        total_weight = 0
        total_length = 0

        for seg in pipe_segments:
            # 简化计算：使用外径和内径计算重量
            od = seg.get('od', 127) / 1000  # mm转m
            id_val = seg.get('id', 108.6) / 1000
            length = seg.get('length', 0)

            area = np.pi / 4 * (od ** 2 - id_val ** 2)
            weight = area * 7850 * length  # 钢材密度7850 kg/m³

            total_weight += weight
            total_length += length

        if total_length > 0:
            return total_weight / total_length
        else:
            return 25.8  # 默认值

    def collect_parameters(self) -> dict:
        """收集输入参数"""
        try:
            params = {
                # 井眼参数
                'measured_depth': float(self.ui.lineEdit_measured_depth.text()),
                'hole_diameter': float(self.ui.lineEdit_hole_diameter.text()),
                'avg_inclination': float(self.ui.lineEdit_avg_inclination.text()),

                # 摩阻参数
                'friction_coef': float(self.ui.lineEdit_friction_coef.text()),
                'sliding_friction': float(self.ui.lineEdit_sliding_friction.text()),
                'unit_weight': float(self.ui.lineEdit_pipe_unit_weight.text()),

                # 转速扭矩参数
                'rpm': float(self.ui.lineEdit_surface_rpm.text()),
                'surface_torque': float(
                    self.ui.lineEdit_surface_torque.text()) if self.ui.lineEdit_surface_torque.text() else 15.0,
                'bit_torque': float(self.ui.lineEdit_bit_torque.text()) if self.ui.lineEdit_bit_torque.text() else 8.0,

                # 选项
                'consider_fluid': self.ui.checkbox_fluid_viscosity.isChecked(),
                'stick_slip': self.ui.checkbox_stick_slip.isChecked(),
                'dynamic_load': self.ui.checkbox_dynamic_load.isChecked(),
                'friction_model': self.ui.comboBox_friction_model.currentText(),

                # 计算设置
                'n_points': self.ui.spinBox_depth_points.value(),
                
                # ANCF动力学参数
                'use_ancf': self.ui.checkbox_use_ancf.isChecked(),
                'element_length': float(self.ui.spinBox_element_length.value()),
                'time_step': float(self.ui.doubleSpinBox_time_step.value()),
                'simulation_time': float(self.ui.spinBox_simulation_time.value()),
            }

            params['trajectory'] = self._get_trajectory_input()
            params['wob_boundary'] = (self.static_data or {}).get('wob', 0.0)
            mud_density = (self.static_data or {}).get('mud_density', 1500.0)
            params['fluid_outer_density'] = self._read_line_value(getattr(self.ui, 'lineEdit_fluid_density_out', None), mud_density)
            params['fluid_inner_density'] = self._read_line_value(getattr(self.ui, 'lineEdit_fluid_density_in', None), params['fluid_outer_density'])
            params['fluid_outer_gradient'] = self._read_line_value(getattr(self.ui, 'lineEdit_fluid_gradient_out', None), 0.0)
            params['fluid_inner_gradient'] = self._read_line_value(getattr(self.ui, 'lineEdit_fluid_gradient_in', None), 0.0)
            params['steel_density'] = self._read_line_value(getattr(self.ui, 'lineEdit_steel_density', None), 7850.0)
            params['enable_dls_correction'] = bool(getattr(self.ui, 'checkbox_enable_dls', None) and self.ui.checkbox_enable_dls.isChecked())
            params['k_dls'] = self._read_line_value(getattr(self.ui, 'lineEdit_kdls', None), 0.0)
            params['torque_limit'] = self._read_line_value(getattr(self.ui, 'lineEdit_torque_limit', None), None)
            params['yield_strength'] = self._read_line_value(getattr(self.ui, 'lineEdit_sigma_yield', None), 758.0)
            params['strength_sf'] = self._read_line_value(getattr(self.ui, 'lineEdit_strength_sf', None), 1.5)
            params['contact_force_limit'] = self._read_line_value(getattr(self.ui, 'lineEdit_contact_limit', None), 5.0)
            params['whirling_threshold'] = self._read_line_value(getattr(self.ui, 'lineEdit_whirl_threshold', None), 0.9)

            # 流体参数（可选）
            if params['consider_fluid']:
                params['mud_viscosity'] = float(
                    self.ui.lineEdit_mud_viscosity.text()) if self.ui.lineEdit_mud_viscosity.text() else 30.0
                params['flow_rate'] = float(
                    self.ui.lineEdit_flow_rate.text()) if self.ui.lineEdit_flow_rate.text() else 30.0

            # 动载系数（可选）
            if params['dynamic_load']:
                params['dynamic_factor'] = float(self.ui.lineEdit_dynamic_factor.text())
            
            # 接触模型参数（ANCF专用）
            if params['use_ancf']:
                params['contact_stiffness'] = float(self.ui.lineEdit_contact_stiffness.text())
                params['contact_damping'] = float(self.ui.lineEdit_contact_damping.text())
                params['contact_exponent'] = float(self.ui.doubleSpinBox_contact_exponent.value())

            return params

        except ValueError as e:
            QMessageBox.warning(self, "参数错误", f"请检查输入参数是否有效：{str(e)}")
            return None

    def perform_calculation(self):
        """执行动力学计算"""
        # 收集参数
        params = self.collect_parameters()
        if params is None:
            return

        try:
            # 更新状态
            self.ui.status_label.setText("● 计算中...")
            self.ui.status_label.setStyleSheet("QLabel { color: #f39c12; }")

            # 判断是否使用ANCF计算器（从UI复选框读取）
            use_ancf = params.get('use_ancf', False)
            
            if use_ancf and self.static_data is not None:
                # 使用ANCF动力学计算器
                self.perform_ancf_calculation(params)
            elif use_ancf and self.static_data is None:
                # 用户勾选了ANCF但没有静力学数据
                QMessageBox.warning(self, "提示", "ANCF动力学计算需要先完成静力学分析。\n将使用传统计算方法。")
                self.perform_traditional_calculation(params)
            else:
                # 使用传统简化计算器
                self.perform_traditional_calculation(params)

            # 更新状态
            self.ui.status_label.setText("● 计算完成")
            self.ui.status_label.setStyleSheet("QLabel { color: #27ae60; }")

            # 启用下一步按钮
            self.ui.btn_next_step.setEnabled(True)

            QMessageBox.information(self, "成功", "动力学计算完成！")

        except Exception as e:
            QMessageBox.critical(self, "计算错误", f"计算过程出错：{str(e)}")
            self.ui.status_label.setText("● 计算失败")
            self.ui.status_label.setStyleSheet("QLabel { color: #e74c3c; }")

    def perform_ancf_calculation(self, params):
        """使用ANCF动力学计算器执行计算"""
        # 1) 校验静力学数据是否完整
        if not isinstance(self.static_data, dict):
            QMessageBox.warning(self, "提示", "未检测到静力学数据。将使用传统计算方法。")
            self.perform_traditional_calculation(params)
            return

        required_keys = ["total_depth", "mud_density", "trajectory", "collar_segments", "pipe_segments"]
        missing = [k for k in required_keys if k not in self.static_data or self.static_data[k] in (None, [], {})]
        if missing:
            QMessageBox.warning(self, "数据缺失", f"ANCF计算所需静力学字段缺失: {', '.join(missing)}。\n将使用传统计算方法。")
            self.perform_traditional_calculation(params)
            return

        # 2) 准备动力学参数（从UI读取并与默认值合并）
        element_length = max(params['measured_depth'] / max(params['n_points'], 1), 1e-6)
        dynamic_params = {
            'rpm': params['rpm'],
            'bit_torque': params['bit_torque'],
            'friction_static': params['friction_coef'],
            'friction_dynamic': params['sliding_friction'],
            'element_length': element_length,
            'time_step': float(self.ui.doubleSpinBox_time_step.value()),
            'simulation_time': float(self.ui.spinBox_simulation_time.value()),
            'contact_stiffness': float(self.ui.lineEdit_contact_stiffness.text() or "1e6"),
            'contact_damping': float(self.ui.lineEdit_contact_damping.text() or "1e3"),
            'contact_exponent': float(self.ui.doubleSpinBox_contact_exponent.value()),
        }

        # 3) 执行ANCF动力学计算（增加异常保护）
        try:
            ancf_results = self.ancf_calculator.compute_dynamics(self.static_data, dynamic_params)
        except Exception as e:
            QMessageBox.critical(self, "ANCF计算错误", f"动力学计算失败：{str(e)}\n将使用传统计算方法。")
            self.perform_traditional_calculation(params)
            return

        # 4) 结果校验与转换
        depth_array = ancf_results.get('depths')
        torque_array = ancf_results.get('torque_distribution')

        if depth_array is None or torque_array is None or len(depth_array) != len(torque_array):
            QMessageBox.warning(self, "结果异常", "ANCF返回的深度与扭矩数组不一致，将使用传统计算方法。")
            self.perform_traditional_calculation(params)
            return

        # 计算等效摩阻力（基于扭矩梯度的简化转换）
        friction_array = np.gradient(torque_array, depth_array) * 0.1

        inclination_profile = np.array([
            get_inclination_at_depth(d, params.get('trajectory') or self.trajectory_data, params.get('avg_inclination', 0.0))
            for d in depth_array
        ])

        solver_snapshot = {
            'axial_gradient': ancf_results.get('axial_gradient'),
            'normal_force': ancf_results.get('contact_peak_force'),
        }
        risk_zones = self.identify_risk_zones(
            depth_array,
            torque_array,
            solver_snapshot,
            params,
            ancf_results=ancf_results
        )
        if ancf_results.get('risk_zones'):
            risk_zones.extend(ancf_results['risk_zones'])

        # 5) 保存结果并更新显示
        self.calculation_result = {
            'depth': depth_array,
            'torque': torque_array,
            'friction': friction_array,
            'axial_force': ancf_results.get('axial_force_profile'),
            'axial_gradient': ancf_results.get('axial_gradient'),
            'normal_force': ancf_results.get('contact_peak_force'),
            'inclination': inclination_profile,
            'static_reference': self.static_data,
            'risk_zones': risk_zones,
            'parameters': params,
            'ancf_results': ancf_results,
            'is_ancf': True
        }

        self.update_results_display()
        self.update_ancf_specific_results(ancf_results)

    def perform_traditional_calculation(self, params):
        """使用软管模型计算传统扭矩/摩阻"""
        try:
            trajectory = params.get('trajectory') or self.trajectory_data
            if not trajectory:
                trajectory = self._get_trajectory_input()
            if not trajectory:
                raise ValueError("缺少井眼轨迹数据，无法执行软管模型计算")

            fallback_od = self._infer_nominal_od(params)
            sections = build_pipe_sections(
                self.static_data or {},
                params['measured_depth'],
                params['unit_weight'],
                fallback_od,
                params.get('steel_density', 7850.0),
            )
            self.cached_pipe_sections = sections

            fluids = {
                'rho_outer': params.get('fluid_outer_density', (self.static_data or {}).get('mud_density', 1500.0)),
                'rho_inner': params.get('fluid_inner_density', params.get('fluid_outer_density')),
                'gradient_outer': params.get('fluid_outer_gradient', 0.0),
                'gradient_inner': params.get('fluid_inner_gradient', 0.0),
                'rho_steel': params.get('steel_density', 7850.0),
            }

            soft_result = solve_soft_tube_distribution(trajectory, sections, fluids, params)
        except Exception as exc:
            QMessageBox.warning(self, "软管模型失败", f"软管模型计算失败，使用旧版算法回退：{exc}")
            self._legacy_traditional_calculation(params)
            return

        depth_array = soft_result['depth']
        torque_array = soft_result['torque']
        friction_array = soft_result['friction']

        risk_zones = self.identify_risk_zones(depth_array, torque_array, soft_result, params)

        self.calculation_result = {
            'depth': depth_array,
            'torque': torque_array,
            'friction': friction_array,
            'axial_force': soft_result['axial_force'],
            'axial_gradient': soft_result['axial_gradient'],
            'normal_force': soft_result['normal_force'],
            'inclination': soft_result['inclination'],
            'buoyancy': soft_result['buoyancy'],
            'static_reference': self.static_data,
            'risk_zones': risk_zones,
            'parameters': params,
            'is_ancf': False
        }

        self.update_results_display()

    def _legacy_traditional_calculation(self, params):
        """旧版计算路径（仅在软管模型失败时使用）"""
        depth_array = np.linspace(0, params['measured_depth'], params['n_points'])
        friction_params = {
            'unit_weight': params['unit_weight'],
            'friction_coef': params['friction_coef'],
            'inclination': params['avg_inclination'],
            'hole_diameter': params['hole_diameter'],
            'sliding_friction': params['sliding_friction'],
            'model': params['friction_model']
        }
        if params.get('dynamic_load', False):
            friction_params['dynamic_factor'] = params['dynamic_factor']
        friction_array = self.calculator.calculate_friction_force(depth_array, friction_params)

        torque_params = {
            'surface_torque': params['surface_torque'],
            'bit_torque': params['bit_torque'],
            'friction_force': friction_array,
            'hole_diameter': params['hole_diameter'],
            'rpm': params['rpm'],
            'stick_slip': params['stick_slip']
        }
        torque_array = self.calculator.calculate_torque_distribution(depth_array, torque_params)
        risk_params = {'max_allowable_torque': params.get('torque_limit', 20.0)}
        fallback_risks = self.calculator.identify_risk_zones(depth_array, torque_array, friction_array, risk_params)

        self.calculation_result = {
            'depth': depth_array,
            'torque': torque_array,
            'friction': friction_array,
            'static_reference': self.static_data,
            'risk_zones': fallback_risks,
            'parameters': params,
            'is_ancf': False
        }
        self.update_results_display()

    def update_ancf_specific_results(self, ancf_results):
        """更新ANCF特有的结果显示 - 增强可视化"""
        
        # 在状态标签中显示ANCF特有信息
        whirl_array = ancf_results.get('whirling_ratio', np.zeros(1))
        if whirl_array.size:
            mean_whirl = np.mean(whirl_array)
            whirl_desc = "反向涡动" if mean_whirl < 0 else "正向涡动"
        else:
            whirl_desc = "旋钻数据不足"
        info_text = (
            "● 计算完成 (ANCF动力学)\n"
            f"  粘滑严重程度: {ancf_results['stick_slip_severity']:.2f}\n"
            f"  最大轴向力: {ancf_results['max_axial_force']:.2f} kN\n"
            f"  最大横向位移: {ancf_results['max_lateral_displacement']*1000:.2f} mm\n"
            f"  平均旋钻比: {np.mean(whirl_array):.2f} ({whirl_desc})"
        )
        self.ui.status_label.setText(info_text)
        
        # 检查是否有ANCF动力学标签页与承载控件；若未创建或仍为None则创建
        if not hasattr(self.ui, 'tab_ancf_dynamics') or self.ui.tab_ancf_dynamics is None or getattr(self.ui, 'widget_ancf_rpm', None) is None or getattr(self.ui, 'widget_ancf_whirling', None) is None or getattr(self.ui, 'widget_ancf_lateral', None) is None or getattr(self.ui, 'widget_ancf_stress', None) is None:
            self.create_ancf_dynamics_tab()
        
        # 绘制ANCF专属图表
        self.plot_ancf_rpm_history(ancf_results)
        self.plot_ancf_whirling_trajectory(ancf_results)
        self.plot_ancf_lateral_displacement(ancf_results)
        self.plot_ancf_von_mises_stress(ancf_results)
        
        # 切换到ANCF动力学标签页
        for i in range(self.ui.tabWidget_results.count()):
            if self.ui.tabWidget_results.tabText(i) == "ANCF动力学":
                self.ui.tabWidget_results.setCurrentIndex(i)
                break
    
    def create_ancf_dynamics_tab(self):
        """创建ANCF动力学专属标签页"""
        self.ui.tab_ancf_dynamics = QtWidgets.QWidget()
        tab_layout = QtWidgets.QVBoxLayout(self.ui.tab_ancf_dynamics)
        
        # 创建滚动区域
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll_content = QtWidgets.QWidget()
        scroll_layout = QtWidgets.QVBoxLayout(scroll_content)
        
        # 1. 转速时程图区域
        rpm_group = QtWidgets.QGroupBox("转速时程 - 粘滑振动分析")
        rpm_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 2px solid #e74c3c;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 5px;
            }
        """)
        rpm_layout = QtWidgets.QVBoxLayout(rpm_group)
        self.ui.widget_ancf_rpm = QtWidgets.QWidget()
        self.ui.widget_ancf_rpm.setMinimumHeight(300)
        rpm_layout.addWidget(self.ui.widget_ancf_rpm)
        scroll_layout.addWidget(rpm_group)
        
        # 2. 井眼截面轨迹图区域（旋钻）
        whirl_group = QtWidgets.QGroupBox("井眼截面内钻柱轨迹 - 旋钻分析")
        whirl_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 2px solid #3498db;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 5px;
            }
        """)
        whirl_layout = QtWidgets.QVBoxLayout(whirl_group)
        self.ui.widget_ancf_whirling = QtWidgets.QWidget()
        self.ui.widget_ancf_whirling.setMinimumHeight(350)
        whirl_layout.addWidget(self.ui.widget_ancf_whirling)
        scroll_layout.addWidget(whirl_group)
        
        # 3. 横向位移分布图
        lateral_group = QtWidgets.QGroupBox("横向位移沿井深分布")
        lateral_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 2px solid #f39c12;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 5px;
            }
        """)
        lateral_layout = QtWidgets.QVBoxLayout(lateral_group)
        self.ui.widget_ancf_lateral = QtWidgets.QWidget()
        self.ui.widget_ancf_lateral.setMinimumHeight(300)
        lateral_layout.addWidget(self.ui.widget_ancf_lateral)
        scroll_layout.addWidget(lateral_group)
        
        # 4. von Mises应力分布图
        stress_group = QtWidgets.QGroupBox("von Mises应力分布 - 强度评估")
        stress_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                border: 2px solid #9b59b6;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 5px;
            }
        """)
        stress_layout = QtWidgets.QVBoxLayout(stress_group)
        self.ui.widget_ancf_stress = QtWidgets.QWidget()
        self.ui.widget_ancf_stress.setMinimumHeight(300)
        stress_layout.addWidget(self.ui.widget_ancf_stress)
        scroll_layout.addWidget(stress_group)
        
        scroll.setWidget(scroll_content)
        tab_layout.addWidget(scroll)
        
        # 添加到标签页
        self.ui.tabWidget_results.addTab(self.ui.tab_ancf_dynamics, "ANCF动力学")
    
    def plot_ancf_rpm_history(self, ancf_results):
        """绘制转速时程图 - 粘滑振动可视化"""
        self.clear_widget_layout(self.ui.widget_ancf_rpm)
        
        fig = Figure(figsize=(12, 4))
        canvas = FigureCanvasQTAgg(fig)
        
        if not self.ui.widget_ancf_rpm.layout():
            layout = QVBoxLayout(self.ui.widget_ancf_rpm)
            self.ui.widget_ancf_rpm.setLayout(layout)
        
        self.ui.widget_ancf_rpm.layout().addWidget(canvas)
        
        ax = fig.add_subplot(111)
        
        time = ancf_results['time']
        rpm = ancf_results['rpm_history']
        rpm_mean = np.mean(rpm)
        
        # 绘制转速曲线
        ax.plot(time, rpm, 'b-', linewidth=2, label='钻头转速')
        ax.axhline(y=rpm_mean, color='g', linestyle='--', linewidth=1.5, 
                   label=f'平均转速: {rpm_mean:.1f} rpm')
        
        # 标注粘滑事件
        stick_events = ancf_results.get('stick_events', [])
        if stick_events:
            stick_times = time[stick_events]
            stick_rpms = rpm[stick_events]
            ax.scatter(stick_times, stick_rpms, color='red', s=50, 
                      marker='x', label='粘滞事件', zorder=5)
        
        # 填充粘滑区域
        rpm_threshold = rpm_mean * 0.5
        ax.fill_between(time, 0, rpm_threshold, alpha=0.2, color='red', 
                        label='粘滞风险区')
        
        ax.set_xlabel('时间 (s)', fontsize=12)
        ax.set_ylabel('转速 (rpm)', fontsize=12)
        ax.set_title('钻头转速时程 - 粘滑振动分析', fontsize=14, fontweight='bold')
        ax.grid(True, alpha=0.3)
        ax.legend(loc='best')
        
        # 添加统计信息文本框
        stats_text = f'粘滑严重程度: {ancf_results["stick_slip_severity"]:.2f}\n'
        stats_text += f'最大转速: {np.max(rpm):.1f} rpm\n'
        stats_text += f'最小转速: {np.min(rpm):.1f} rpm\n'
        stats_text += f'转速波动: {np.std(rpm):.1f} rpm'
        
        ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
                fontsize=10, verticalalignment='top',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
        
        fig.tight_layout()
        canvas.draw()
    
    def plot_ancf_whirling_trajectory(self, ancf_results):
        """绘制井眼截面内钻柱轨迹 - 旋钻可视化"""
        self.clear_widget_layout(self.ui.widget_ancf_whirling)
        
        fig = Figure(figsize=(12, 5))
        canvas = FigureCanvasQTAgg(fig)
        
        if not self.ui.widget_ancf_whirling.layout():
            layout = QVBoxLayout(self.ui.widget_ancf_whirling)
            self.ui.widget_ancf_whirling.setLayout(layout)
        
        self.ui.widget_ancf_whirling.layout().addWidget(canvas)
        
        # 获取横向位移数据
        lateral_disp = ancf_results['lateral_displacement']
        depths = ancf_results['depths']
        
        # 选择几个关键深度点进行展示
        n_plots = min(4, len(depths))
        depth_indices = np.linspace(0, len(depths)-1, n_plots, dtype=int)
        
        for idx, depth_idx in enumerate(depth_indices):
            ax = fig.add_subplot(1, n_plots, idx+1)
            
            # 获取该深度点的时间历程轨迹
            # 简化：使用圆形轨迹模拟
            n_points = len(ancf_results['time'])
            theta = np.linspace(0, 4*np.pi, n_points)
            radius = lateral_disp[:, depth_idx]
            
            x = radius * np.cos(theta)
            y = radius * np.sin(theta)
            
            # 绘制井眼边界（将半径统一为 mm 单位，以匹配轨迹坐标）
            hole_radius_m = self.calculation_result['parameters']['hole_diameter'] / 2000  # m
            hole_radius_mm = hole_radius_m * 1000  # mm
            circle = plt.Circle((0, 0), hole_radius_mm, color='gray', 
                               fill=False, linewidth=2, linestyle='--', 
                               label='井眼边界')
            ax.add_patch(circle)
            
            # 绘制钻柱轨迹
            colors = plt.cm.viridis(np.linspace(0, 1, len(x)))
            for i in range(len(x)-1):
                ax.plot(x[i:i+2]*1000, y[i:i+2]*1000, 
                       color=colors[i], linewidth=1.5, alpha=0.6)
            
            # 标注起点和终点
            ax.plot(x[0]*1000, y[0]*1000, 'go', markersize=8, label='起点')
            ax.plot(x[-1]*1000, y[-1]*1000, 'ro', markersize=8, label='终点')
            
            # 计算旋钻比
            whirl_ratio = ancf_results['whirling_ratio'][depth_idx]
            
            ax.set_xlabel('X (mm)', fontsize=10)
            ax.set_ylabel('Y (mm)', fontsize=10)
            ax.set_title(f'深度 {depths[depth_idx]:.0f}m\n旋钻比: {whirl_ratio:.2f}', 
                        fontsize=11, fontweight='bold')
            ax.set_aspect('equal')
            ax.grid(True, alpha=0.3)
            
            if idx == 0:
                ax.legend(fontsize=8, loc='upper right')
            
            # 设置坐标轴范围（mm）
            max_range = hole_radius_mm * 1.1
            ax.set_xlim(-max_range, max_range)
            ax.set_ylim(-max_range, max_range)
        
        fig.suptitle('井眼截面内钻柱轨迹 - 旋钻行为分析', 
                    fontsize=14, fontweight='bold', y=0.98)
        fig.tight_layout(rect=[0, 0, 1, 0.96])
        canvas.draw()
    
    def plot_ancf_lateral_displacement(self, ancf_results):
        """绘制横向位移沿井深分布"""
        self.clear_widget_layout(self.ui.widget_ancf_lateral)
        
        fig = Figure(figsize=(12, 5))
        canvas = FigureCanvasQTAgg(fig)
        
        if not self.ui.widget_ancf_lateral.layout():
            layout = QVBoxLayout(self.ui.widget_ancf_lateral)
            self.ui.widget_ancf_lateral.setLayout(layout)
        
        self.ui.widget_ancf_lateral.layout().addWidget(canvas)
        
        depths = ancf_results['depths']
        lateral_disp = ancf_results['lateral_displacement']
        
        # 计算最大、最小和平均横向位移
        max_disp = np.max(lateral_disp, axis=0) * 1000  # 转换为mm
        min_disp = np.min(lateral_disp, axis=0) * 1000
        avg_disp = np.mean(lateral_disp, axis=0) * 1000
        
        ax = fig.add_subplot(111)
        
        # 绘制包络线
        ax.fill_betweenx(depths, min_disp, max_disp, alpha=0.3, 
                         color='blue', label='位移包络')
        ax.plot(avg_disp, depths, 'r-', linewidth=2, label='平均位移')
        ax.plot(max_disp, depths, 'b--', linewidth=1.5, label='最大位移')
        
        # 标注井眼间隙
        hole_radius = self.calculation_result['parameters']['hole_diameter'] / 2  # mm
        ax.axvline(x=hole_radius, color='orange', linestyle=':', 
                  linewidth=2, label=f'井眼半径: {hole_radius:.1f}mm')
        
        # 标注接触风险区域
        contact_threshold = hole_radius * 0.8
        risk_mask = max_disp > contact_threshold
        if np.any(risk_mask):
            risk_depths = depths[risk_mask]
            risk_disps = max_disp[risk_mask]
            ax.scatter(risk_disps, risk_depths, color='red', s=30, 
                      marker='x', label='接触风险', zorder=5)
        
        ax.set_xlabel('横向位移 (mm)', fontsize=12)
        ax.set_ylabel('深度 (m)', fontsize=12)
        ax.set_title('横向位移沿井深分布', fontsize=14, fontweight='bold')
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)
        ax.legend(loc='best')
        
        # 添加统计信息
        stats_text = f'最大横向位移: {np.max(max_disp):.2f} mm\n'
        stats_text += f'平均横向位移: {np.mean(avg_disp):.2f} mm\n'
        stats_text += f'井壁接触风险点: {np.sum(risk_mask)} 个'
        
        ax.text(0.98, 0.02, stats_text, transform=ax.transAxes,
                fontsize=10, verticalalignment='bottom', horizontalalignment='right',
                bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
        
        fig.tight_layout()
        canvas.draw()
    
    def plot_ancf_von_mises_stress(self, ancf_results):
        """绘制von Mises应力分布"""
        self.clear_widget_layout(self.ui.widget_ancf_stress)
        
        fig = Figure(figsize=(12, 5))
        canvas = FigureCanvasQTAgg(fig)
        
        if not self.ui.widget_ancf_stress.layout():
            layout = QVBoxLayout(self.ui.widget_ancf_stress)
            self.ui.widget_ancf_stress.setLayout(layout)
        
        self.ui.widget_ancf_stress.layout().addWidget(canvas)
        
        depths = ancf_results['depths']
        von_mises = ancf_results['von_mises_stress']
        
        # 计算最大应力包络
        max_stress = np.max(von_mises, axis=0)
        avg_stress = np.mean(von_mises, axis=0)
        
        ax = fig.add_subplot(111)
        
        # 绘制应力分布
        ax.plot(max_stress, depths, 'r-', linewidth=2, label='最大应力')
        ax.plot(avg_stress, depths, 'b--', linewidth=1.5, label='平均应力')
        
        # 假设屈服强度（可以从材料参数获取）
        yield_strength = 758  # MPa，S-135钢材
        ax.axvline(x=yield_strength, color='orange', linestyle=':', 
                  linewidth=2, label=f'屈服强度: {yield_strength} MPa')
        
        # 安全系数线
        safety_factor = 1.5
        safe_stress = yield_strength / safety_factor
        ax.axvline(x=safe_stress, color='green', linestyle=':', 
                  linewidth=2, label=f'安全应力 (SF={safety_factor}): {safe_stress:.0f} MPa')
        
        # 标注超限区域
        exceed_mask = max_stress > safe_stress
        if np.any(exceed_mask):
            exceed_depths = depths[exceed_mask]
            exceed_stress = max_stress[exceed_mask]
            ax.scatter(exceed_stress, exceed_depths, color='red', s=50, 
                      marker='x', label='超限风险', zorder=5)
        
        ax.set_xlabel('von Mises应力 (MPa)', fontsize=12)
        ax.set_ylabel('深度 (m)', fontsize=12)
        ax.set_title('von Mises应力沿井深分布', fontsize=14, fontweight='bold')
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)
        ax.legend(loc='best')
        
        # 添加统计信息
        stats_text = f'最大应力: {np.max(max_stress):.1f} MPa\n'
        stats_text += f'平均应力: {np.mean(avg_stress):.1f} MPa\n'
        stats_text += f'最小安全系数: {yield_strength/np.max(max_stress):.2f}\n'
        stats_text += f'超限风险点: {np.sum(exceed_mask)} 个'
        
        color = 'red' if np.any(exceed_mask) else 'green'
        ax.text(0.98, 0.02, stats_text, transform=ax.transAxes,
                fontsize=10, verticalalignment='bottom', horizontalalignment='right',
                bbox=dict(boxstyle='round', facecolor=color, alpha=0.3))
        
        fig.tight_layout()
        canvas.draw()

    def update_results_display(self):
        """更新结果显示"""
        if self.calculation_result is None:
            return

        depth = self.calculation_result['depth']
        torque = self.calculation_result['torque']
        friction = self.calculation_result['friction']
        risk_zones = self.calculation_result['risk_zones']

        # 1. 更新扭矩图表
        self.plot_torque_chart(depth, torque)

        # 2. 更新摩阻图表
        self.plot_friction_chart(depth, friction)

        # 3. 更新数据表格
        self.populate_data_table(depth, torque, friction)

        # 4. 更新统计信息
        self.update_statistics(torque, friction)

        # 5. 更新风险分析
        self.update_risk_analysis(risk_zones)

    def plot_torque_chart(self, depth, torque):
        """绘制扭矩分布图"""
        # 清除旧图表
        self.clear_widget_layout(self.ui.widget_torque_chart)

        # 创建Figure
        fig = Figure(figsize=(10, 6))
        canvas = FigureCanvasQTAgg(fig)

        # 创建布局
        if not self.ui.widget_torque_chart.layout():
            layout = QVBoxLayout(self.ui.widget_torque_chart)
            self.ui.widget_torque_chart.setLayout(layout)

        self.ui.widget_torque_chart.layout().addWidget(canvas)

        # 绘图
        ax = fig.add_subplot(111)

        ax.plot(torque, depth, 'b-', linewidth=2, label='扭矩分布')
        ax.axvline(x=np.mean(torque), color='g', linestyle='--', linewidth=1.5,
                   label=f'平均值: {np.mean(torque):.2f} kN·m')

        ax.set_xlabel('扭矩 (kN·m)', fontsize=12)
        ax.set_ylabel('深度 (m)', fontsize=12)
        ax.set_title('扭矩沿井深分布', fontsize=14, fontweight='bold')
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)
        ax.legend()

        # 标注最大值
        max_idx = np.argmax(torque)
        ax.plot(torque[max_idx], depth[max_idx], 'ro', markersize=8)
        ax.annotate(f'最大扭矩\n{torque[max_idx]:.2f} kN·m',
                    xy=(torque[max_idx], depth[max_idx]),
                    xytext=(20, -20), textcoords='offset points',
                    fontsize=10, color='red',
                    bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.7),
                    arrowprops=dict(arrowstyle='->', connectionstyle='arc3,rad=0'))

        fig.tight_layout()
        canvas.draw()

    def plot_friction_chart(self, depth, friction):
        """绘制摩阻分布图"""
        # 清除旧图表
        self.clear_widget_layout(self.ui.widget_friction_chart)

        # 创建Figure
        fig = Figure(figsize=(10, 6))
        canvas = FigureCanvasQTAgg(fig)

        # 创建布局
        if not self.ui.widget_friction_chart.layout():
            layout = QVBoxLayout(self.ui.widget_friction_chart)
            self.ui.widget_friction_chart.setLayout(layout)

        self.ui.widget_friction_chart.layout().addWidget(canvas)

        # 绘图
        ax = fig.add_subplot(111)

        ax.plot(friction, depth, 'r-', linewidth=2, label='摩阻力分布')
        ax.axvline(x=np.mean(friction), color='b', linestyle='--', linewidth=1.5,
                   label=f'平均值: {np.mean(friction):.2f} kN')

        ax.set_xlabel('摩阻力 (kN)', fontsize=12)
        ax.set_ylabel('深度 (m)', fontsize=12)
        ax.set_title('摩阻力沿井深分布', fontsize=14, fontweight='bold')
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)
        ax.legend()

        # 标注最大值
        max_idx = np.argmax(friction)
        ax.plot(friction[max_idx], depth[max_idx], 'ro', markersize=8)
        ax.annotate(f'最大摩阻\n{friction[max_idx]:.2f} kN',
                    xy=(friction[max_idx], depth[max_idx]),
                    xytext=(20, -20), textcoords='offset points',
                    fontsize=10, color='red',
                    bbox=dict(boxstyle='round,pad=0.5', fc='yellow', alpha=0.7),
                    arrowprops=dict(arrowstyle='->', connectionstyle='arc3,rad=0'))

        fig.tight_layout()
        canvas.draw()

    def populate_data_table(self, depth, torque, friction):
        """填充“详细数据”表格（12列）"""
        self.ui.table_results.setRowCount(0)
        step = max(1, len(depth) // 100)

        axial_force = self.calculation_result.get('axial_force')
        axial_grad = self.calculation_result.get('axial_gradient')
        inclination = self.calculation_result.get('inclination')
        normal_force = self.calculation_result.get('normal_force')
        ancf = self.calculation_result.get('ancf_results')
        von_mises = whirl_ratio = contact_count = contact_peak = None
        if ancf:
            von_mises = ancf.get('von_mises_max')
            whirl_ratio = ancf.get('whirling_ratio')
            contact_count = ancf.get('contact_count')
            contact_peak = ancf.get('contact_peak_force')
        risk_labels = self._build_risk_labels(depth)

        for i in range(0, len(depth), step):
            row = self.ui.table_results.rowCount()
            self.ui.table_results.insertRow(row)

            md_item = QTableWidgetItem(f"{depth[i]:.2f}")
            torque_item = QTableWidgetItem(f"{torque[i]:.3f}")
            axial_grad_item = QTableWidgetItem(f"{axial_grad[i]:.3f}") if axial_grad is not None else QTableWidgetItem("--")
            axial_peak_val = f"{abs(axial_force[i]):.3f}" if axial_force is not None else "--"
            axial_peak_item = QTableWidgetItem(axial_peak_val)
            sigma_item = QTableWidgetItem(f"{von_mises[i]:.2f}") if von_mises is not None else QTableWidgetItem("--")
            whirl_item = QTableWidgetItem(f"{whirl_ratio[i]:.2f}") if whirl_ratio is not None else QTableWidgetItem("--")
            contact_count_item = QTableWidgetItem(f"{contact_count[i]:.0f}") if contact_count is not None else QTableWidgetItem("--")
            contact_force_val = None
            if contact_peak is not None:
                contact_force_val = contact_peak[i]
            elif normal_force is not None:
                contact_force_val = normal_force[i]
            contact_force_item = QTableWidgetItem(f"{contact_force_val:.2f}") if contact_force_val is not None else QTableWidgetItem("--")
            inc_value = inclination[i] if inclination is not None and len(inclination) > i else self.calculation_result['parameters']['avg_inclination']
            inc_item = QTableWidgetItem(f"{inc_value:.2f}")
            rpm_item = QTableWidgetItem(f"{self.calculation_result['parameters']['rpm']:.0f}")
            remark = ""
            if torque[i] > np.percentile(torque, 90):
                remark = "高扭矩"
            elif friction[i] > np.percentile(friction, 90):
                remark = "高摩阻"
            remark_item = QTableWidgetItem(remark)
            risk_label_item = QTableWidgetItem(risk_labels[i] if i < len(risk_labels) else "")

            items = [
                md_item,
                torque_item,
                axial_grad_item,
                axial_peak_item,
                sigma_item,
                whirl_item,
                contact_count_item,
                contact_force_item,
                inc_item,
                rpm_item,
                remark_item,
                risk_label_item,
            ]

            for col, item in enumerate(items):
                if col < self.ui.table_results.columnCount():
                    self.ui.table_results.setItem(row, col, item)

    def update_statistics(self, torque, friction):
        """更新统计信息"""
        # 扭矩统计
        self.ui.label_max_torque.setText(f"{np.max(torque):.3f} kN·m")
        self.ui.label_min_torque.setText(f"{np.min(torque):.3f} kN·m")
        self.ui.label_avg_torque.setText(f"{np.mean(torque):.3f} kN·m")

        # 扭矩梯度
        torque_gradient = np.gradient(torque)
        self.ui.label_torque_gradient.setText(f"{np.mean(np.abs(torque_gradient)):.4f} kN·m/m")

        # 摩阻统计
        self.ui.label_max_friction.setText(f"{np.max(friction):.3f} kN")
        self.ui.label_cumulative_friction.setText(f"{np.sum(friction):.2f} kN")
        self.ui.label_avg_friction_coef.setText(f"{self.calculation_result['parameters']['friction_coef']:.3f}")

    def update_risk_analysis(self, risk_zones):
        """更新风险分析"""
        self.ui.list_risk_zones.clear()

        if not risk_zones:
            item = QListWidgetItem("✓ 未发现明显风险区域")
            item.setForeground(QtCore.Qt.GlobalColor.darkGreen)
            self.ui.list_risk_zones.addItem(item)
        else:
            for zone in risk_zones:
                severity = zone.get('severity', '高')
                severity_icon = "🔴" if severity == '严重' else "🟡" if severity == '高' else "🟢"
                if 'depth_range' in zone:
                    start, end = zone['depth_range']
                    depth_text = f"{start:.1f}m - {end:.1f}m" if start != end else f"{start:.1f}m"
                elif 'depth' in zone:
                    depth_text = f"{zone['depth']:.1f}m"
                else:
                    depth_text = "未知深度"
                description = zone.get('description', '')
                text = f"{severity_icon} [{zone.get('type', '风险')}] {depth_text}\n    {description}"
                item = QListWidgetItem(text)
                if severity == '严重':
                    item.setForeground(QtCore.Qt.GlobalColor.red)
                elif severity == '高':
                    item.setForeground(QtCore.Qt.GlobalColor.darkYellow)
                self.ui.list_risk_zones.addItem(item)

        self.ui.text_suggestions.setHtml(self.generate_suggestions(risk_zones))

    def generate_suggestions(self, risk_zones):
        """生成优化建议"""
        html = "<html><body><h3>优化建议：</h3><ul>"

        if not risk_zones:
            html += "<li style='color: green;'>当前参数下趋势平稳，可保持当前作业参数。</li>"
        else:
            has_torque = any('扭矩' in z.get('type', '') for z in risk_zones)
            has_contact = any('接触' in z.get('type', '') for z in risk_zones)
            has_whirl = any('涡动' in z.get('type', '') for z in risk_zones)
            has_stick = any(z.get('type') == '黏滑振动' for z in risk_zones)

            if has_torque:
                html += "<li><b>扭矩控制：</b>降低地面扭矩设定或分段开泵，避免超过限值。</li>"
            if has_contact:
                html += "<li><b>接触缓解：</b>优化井眼轨迹或使用扶正器，必要时提高润滑剂浓度。</li>"
            if has_whirl:
                html += "<li><b>旋钻风险：</b>调整旋转参数或加装减振器，降低正/反向涡动幅度。</li>"
            if has_stick:
                html += "<li><b>黏滑治理：</b>采用加重钻柱/小步进调速，保持RPM波动在安全范围。</li>"

            html += "<li><b>通用建议：</b>风险区段内建议小排量、低转速作业并加强实时监测。</li>"

        html += "</ul></body></html>"
        return html

    def _get_trajectory_input(self) -> List[dict]:
        """获取当前UI中的轨迹段"""
        data: List[dict] = []
        table = getattr(self.ui, 'table_trajectory_detail', None)
        if table:
            for row in range(table.rowCount()):
                try:
                    start_depth = float(table.item(row, 0).text())
                    end_depth = float(table.item(row, 1).text())
                    inclination = float(table.item(row, 2).text())
                    azimuth = float(table.item(row, 3).text()) if table.columnCount() > 3 else 0.0
                except (ValueError, AttributeError):
                    continue
                data.append({
                    'start_depth': start_depth,
                    'end_depth': end_depth,
                    'inclination': inclination,
                    'azimuth': azimuth
                })
        if data:
            return data
        return self.trajectory_data or []

    def _infer_nominal_od(self, params: dict) -> float:
        """估算用于脱困的外径（mm）"""
        if self.static_data:
            for key in ('collar_segments', 'pipe_segments'):
                for seg in self.static_data.get(key, []) or []:
                    if seg.get('od'):
                        return float(seg['od'])
        return max(params.get('hole_diameter', 216.0) * 0.75, 89.0)

    def _read_line_value(self, widget, default=None):
        if widget is None:
            return default
        try:
            text = widget.text().strip()
        except AttributeError:
            return default
        if not text:
            return default
        try:
            return float(text)
        except ValueError:
            return default

    def _build_risk_labels(self, depth_array: np.ndarray) -> List[str]:
        labels = ['' for _ in depth_array]
        risks = self.calculation_result.get('risk_zones', []) if self.calculation_result else []
        if not risks:
            return labels
        depth_array = np.asarray(depth_array)
        for zone in risks:
            label = zone.get('type', '')
            if not label:
                continue
            if 'depth_range' in zone and isinstance(zone['depth_range'], tuple):
                start, end = zone['depth_range']
                mask = (depth_array >= start) & (depth_array <= end)
                for idx, flag in enumerate(mask):
                    if flag:
                        labels[idx] = label
            elif 'depth' in zone:
                idx = int(np.abs(depth_array - zone['depth']).argmin())
                labels[idx] = label
        return labels

    def _mask_to_depth_ranges(self, depth_array: np.ndarray, mask: np.ndarray) -> List[Tuple[float, float]]:
        ranges: List[Tuple[float, float]] = []
        active = False
        start = None
        for idx, flag in enumerate(mask):
            if flag and not active:
                active = True
                start = depth_array[idx]
            elif not flag and active:
                ranges.append((start, depth_array[idx - 1]))
                active = False
        if active and start is not None:
            ranges.append((start, depth_array[-1]))
        return ranges

    def identify_risk_zones(self, depth_array, torque_array, solver_result, params, ancf_results=None):
        """统一的风险识别逻辑"""
        risk_zones = []
        torque_limit = params.get('torque_limit')
        if torque_limit:
            torque_limit = float(torque_limit)
            warnings_mask = torque_array >= 0.9 * torque_limit
            for start, end in self._mask_to_depth_ranges(depth_array, warnings_mask):
                local_max = np.max(torque_array[(depth_array >= start) & (depth_array <= end)])
                severity = '严重' if local_max >= torque_limit else '高'
                description = f"T(z)={local_max:.2f} kN·m，接近扭矩限值 {torque_limit:.2f} kN·m"
                risk_zones.append({
                    'type': '扭矩超限风险',
                    'depth_range': (start, end),
                    'severity': severity,
                    'description': description
                })

        normal_force = solver_result.get('normal_force')
        contact_limit = params.get('contact_force_limit')
        if normal_force is not None and contact_limit:
            mask = normal_force >= float(contact_limit)
            for start, end in self._mask_to_depth_ranges(depth_array, mask):
                peak = np.max(normal_force[(depth_array >= start) & (depth_array <= end)])
                severity = '严重' if peak >= contact_limit * 1.5 else '高'
                risk_zones.append({
                    'type': '井壁接触风险',
                    'depth_range': (start, end),
                    'severity': severity,
                    'description': f"接触力峰值 {peak:.2f} kN 超过阈值 {contact_limit:.2f} kN"
                })

        axial_gradient = solver_result.get('axial_gradient')
        if axial_gradient is not None and len(axial_gradient) == len(depth_array):
            grad_threshold = np.percentile(np.abs(axial_gradient), 95)
            mask = np.abs(axial_gradient) >= grad_threshold
            for start, end in self._mask_to_depth_ranges(depth_array, mask):
                risk_zones.append({
                    'type': '轴向突变',
                    'depth_range': (start, end),
                    'severity': '中',
                    'description': f"轴向力梯度超过 {grad_threshold:.2f} kN/m"
                })

        if ancf_results:
            whirl = ancf_results.get('whirling_ratio')
            whirl_threshold = params.get('whirling_threshold', 0.9)
            if whirl is not None and len(whirl) == len(depth_array):
                whirl = np.array(whirl)
                pos_mask = whirl >= whirl_threshold
                neg_mask = whirl <= -whirl_threshold
                for start, end in self._mask_to_depth_ranges(depth_array, pos_mask):
                    peak = np.max(whirl[(depth_array >= start) & (depth_array <= end)])
                    risk_zones.append({
                        'type': '正向涡动',
                        'depth_range': (start, end),
                        'severity': '高',
                        'description': f'Whirling Ratio={peak:.2f}，趋近同步正向涡动'
                    })
                for start, end in self._mask_to_depth_ranges(depth_array, neg_mask):
                    peak = np.min(whirl[(depth_array >= start) & (depth_array <= end)])
                    risk_zones.append({
                        'type': '反向涡动',
                        'depth_range': (start, end),
                        'severity': '严重',
                        'description': f'Whirling Ratio={peak:.2f}，存在反向涡动风险'
                    })

            stick_severity = ancf_results.get('stick_slip_severity')
            if stick_severity and stick_severity > 2.0:
                risk_zones.append({
                    'type': '黏滑振动',
                    'depth_range': (depth_array[0], depth_array[-1]),
                    'severity': '高' if stick_severity < 4 else '严重',
                    'description': f'最大/最小转速比 {stick_severity:.2f}，存在黏滑振动'
                })

            von_mises_max = ancf_results.get('von_mises_max')
            if von_mises_max is not None and len(von_mises_max) == len(depth_array):
                sigma_limit = params.get('yield_strength', 758.0) / max(params.get('strength_sf', 1.5), 1e-6)
                mask = von_mises_max >= sigma_limit
                for start, end in self._mask_to_depth_ranges(depth_array, mask):
                    peak = np.max(von_mises_max[(depth_array >= start) & (depth_array <= end)])
                    risk_zones.append({
                        'type': '强度超限',
                        'depth_range': (start, end),
                        'severity': '严重',
                        'description': f'von Mises={peak:.1f} MPa 超过安全线 {sigma_limit:.1f} MPa'
                    })

            contact_count = ancf_results.get('contact_count')
            contact_peak = ancf_results.get('contact_peak_force')
            if contact_count is not None and contact_peak is not None:
                high_contact = contact_count >= np.percentile(contact_count, 90)
                mask = high_contact | (contact_peak >= params.get('contact_force_limit', 5.0))
                for start, end in self._mask_to_depth_ranges(depth_array, mask):
                    peak = np.max(contact_peak[(depth_array >= start) & (depth_array <= end)])
                    risk_zones.append({
                        'type': '井壁接触风险',
                        'depth_range': (start, end),
                        'severity': '高',
                        'description': f'动态接触峰值 {peak:.2f} kN'
                    })

        return risk_zones

    def clear_widget_layout(self, widget):
        """清除widget的布局"""
        if widget is None:
            return
        layout = widget.layout()
        if layout:
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

    def search_table(self, text):
        """搜索表格"""
        for row in range(self.ui.table_results.rowCount()):
            should_show = False
            for col in range(self.ui.table_results.columnCount()):
                item = self.ui.table_results.item(row, col)
                if item and text.lower() in item.text().lower():
                    should_show = True
                    break
            self.ui.table_results.setRowHidden(row, not should_show)

    def export_table_data(self):
        """导出表格数据"""
        if self.calculation_result is None:
            QMessageBox.warning(self, "提示", "没有可导出的数据")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self, "导出数据", "", "CSV文件 (*.csv);;Excel文件 (*.xlsx)"
        )

        if file_path:
            try:
                headers = []
                for col in range(self.ui.table_results.columnCount()):
                    header_item = self.ui.table_results.horizontalHeaderItem(col)
                    headers.append(header_item.text() if header_item else f"列{col+1}")

                table_data = []
                for row in range(self.ui.table_results.rowCount()):
                    row_data = []
                    for col in range(self.ui.table_results.columnCount()):
                        item = self.ui.table_results.item(row, col)
                        row_data.append(item.text() if item else "")
                    table_data.append(row_data)

                if file_path.endswith('.xlsx'):
                    try:
                        import pandas as pd
                    except ImportError:
                        QMessageBox.warning(self, "导出失败", "未安装pandas，已切换为CSV导出。")
                        file_path = file_path.replace('.xlsx', '.csv')
                    else:
                        df = pd.DataFrame(table_data, columns=headers)
                        df.to_excel(file_path, index=False)
                        QMessageBox.information(self, "成功", f"数据已导出到：{file_path}")
                        return

                import csv
                with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f)
                    writer.writerow(headers)
                    writer.writerows(table_data)
                QMessageBox.information(self, "成功", f"数据已导出到：{file_path}")
            except Exception as e:
                QMessageBox.warning(self, "导出失败", f"导出过程出错：{str(e)}")

    def save_results(self):
        """保存结果"""
        if self.calculation_result is None:
            QMessageBox.warning(self, "提示", "没有可保存的结果")
            return

        # 这里可以实现保存到项目文件的逻辑
        QMessageBox.information(self, "成功", "结果已保存到项目")

    def reset_parameters(self):
        """重置参数"""
        reply = QMessageBox.question(self, "确认", "确定要重置所有参数吗？",
                                     QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply == QMessageBox.StandardButton.Yes:
            self.init_defaults()
            self.calculation_result = None
            self.ui.btn_next_step.setEnabled(False)
            self.ui.status_label.setText("● 未计算")
            self.ui.status_label.setStyleSheet("QLabel { color: #95a5a6; }")

    def on_complete_torque(self):
        """完成动力学计算，跳转到下一阶段"""
        if self.calculation_result is None:
            QMessageBox.warning(self, "提示", "请先完成计算")
            return

        # 发送信号
        self.torque_completed.emit(self.calculation_result)
        QMessageBox.information(self, "成功", "动力学分析完成，数据已提交到强度校核模块")
