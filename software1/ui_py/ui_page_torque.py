# -*- coding: utf-8 -*-
# ui_page_torque.py - 动力学分析界面设计
# 功能：扭矩与摩阻计算、粘滑分析

from PyQt6 import QtCore, QtGui, QtWidgets


class Ui_Torque(object):
    def setupUi(self, Torque):
        Torque.setObjectName("TorqueDynamic")
        Torque.resize(1400, 900)

        # 主布局 - 使用水平分割
        self.main_layout = QtWidgets.QVBoxLayout(Torque)
        self.main_layout.setContentsMargins(10, 10, 10, 10)
        self.main_layout.setSpacing(10)

        # ========== 标题栏 ==========
        self.title_widget = QtWidgets.QWidget()
        title_layout = QtWidgets.QHBoxLayout(self.title_widget)

        title_label = QtWidgets.QLabel("动力学分析 - 扭矩与摩阻计算")
        title_label.setStyleSheet("""
            QLabel {
                font-size: 20px;
                font-weight: bold;
                color: #2c3e50;
                padding: 10px;
            }
        """)
        title_layout.addWidget(title_label)

        # 状态指示器
        self.status_label = QtWidgets.QLabel("● 未计算")
        self.status_label.setStyleSheet("""
            QLabel {
                color: #95a5a6;
                font-size: 14px;
                padding: 10px;
            }
        """)
        title_layout.addStretch()
        title_layout.addWidget(self.status_label)

        self.main_layout.addWidget(self.title_widget)

        # ========== 主内容区域（水平分割） ==========
        self.splitter_main = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)

        # ========== 左侧：参数输入区 ==========
        self.left_widget = QtWidgets.QWidget()
        self.left_layout = QtWidgets.QVBoxLayout(self.left_widget)
        self.left_layout.setContentsMargins(5, 5, 5, 5)

        # 创建滚动区域以容纳所有参数
        scroll_area = QtWidgets.QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        scroll_content = QtWidgets.QWidget()
        scroll_layout = QtWidgets.QVBoxLayout(scroll_content)

        # ===== 第1组：井眼轨迹参数（可继承自静力学） =====
        self.group_trajectory = QtWidgets.QGroupBox("1. 井眼轨迹参数")
        self.group_trajectory.setStyleSheet(self.get_groupbox_style())
        trajectory_layout = QtWidgets.QVBoxLayout(self.group_trajectory)

        # 数据来源选择
        data_source_layout = QtWidgets.QHBoxLayout()
        self.radio_import_trajectory = QtWidgets.QRadioButton("从静力学继承")
        self.radio_import_trajectory.setChecked(True)
        self.radio_manual_trajectory = QtWidgets.QRadioButton("手动输入")
        data_source_layout.addWidget(self.radio_import_trajectory)
        data_source_layout.addWidget(self.radio_manual_trajectory)
        data_source_layout.addStretch()
        trajectory_layout.addLayout(data_source_layout)

        # 井眼参数
        form_trajectory = QtWidgets.QFormLayout()

        self.lineEdit_measured_depth = QtWidgets.QLineEdit()
        self.lineEdit_measured_depth.setPlaceholderText("例如: 4572")
        form_trajectory.addRow("测量井深 (m):", self.lineEdit_measured_depth)

        self.lineEdit_hole_diameter = QtWidgets.QLineEdit()
        self.lineEdit_hole_diameter.setPlaceholderText("例如: 215.9")
        form_trajectory.addRow("井眼直径 (mm):", self.lineEdit_hole_diameter)

        self.lineEdit_avg_inclination = QtWidgets.QLineEdit()
        self.lineEdit_avg_inclination.setPlaceholderText("例如: 0")
        form_trajectory.addRow("平均井斜角 (°):", self.lineEdit_avg_inclination)

        trajectory_layout.addLayout(form_trajectory)

        # 详细轨迹表格（可折叠）
        self.btn_toggle_trajectory_table = QtWidgets.QPushButton("▼ 查看详细轨迹")
        self.btn_toggle_trajectory_table.setCheckable(True)
        self.btn_toggle_trajectory_table.setStyleSheet("""
            QPushButton {
                text-align: left;
                padding: 5px;
                border: none;
                background: transparent;
                color: #3498db;
            }
            QPushButton:hover {
                color: #2980b9;
                text-decoration: underline;
            }
        """)
        trajectory_layout.addWidget(self.btn_toggle_trajectory_table)

        self.table_trajectory_detail = QtWidgets.QTableWidget()
        self.table_trajectory_detail.setColumnCount(4)
        self.table_trajectory_detail.setHorizontalHeaderLabels(["起始深度(m)", "终止深度(m)", "井斜角(°)", "方位角(°)"])
        self.table_trajectory_detail.horizontalHeader().setStretchLastSection(True)
        self.table_trajectory_detail.setMaximumHeight(150)
        self.table_trajectory_detail.setVisible(False)
        trajectory_layout.addWidget(self.table_trajectory_detail)

        scroll_layout.addWidget(self.group_trajectory)

        # ===== 第2组：摩阻系数参数 =====
        self.group_friction = QtWidgets.QGroupBox("2. 摩阻系数与接触参数")
        self.group_friction.setStyleSheet(self.get_groupbox_style())
        friction_layout = QtWidgets.QVBoxLayout(self.group_friction)

        form_friction = QtWidgets.QFormLayout()

        self.lineEdit_friction_coef = QtWidgets.QLineEdit()
        self.lineEdit_friction_coef.setText("0.25")
        self.lineEdit_friction_coef.setPlaceholderText("典型值: 0.2-0.35")
        form_friction.addRow("摩擦系数 μ:", self.lineEdit_friction_coef)

        self.lineEdit_sliding_friction = QtWidgets.QLineEdit()
        self.lineEdit_sliding_friction.setText("0.20")
        self.lineEdit_sliding_friction.setPlaceholderText("滑动摩阻系数")
        form_friction.addRow("滑动摩阻系数:", self.lineEdit_sliding_friction)

        self.lineEdit_pipe_unit_weight = QtWidgets.QLineEdit()
        self.lineEdit_pipe_unit_weight.setPlaceholderText("例如: 25.8 (kg/m)")
        form_friction.addRow("钻柱单位重量 (kg/m):", self.lineEdit_pipe_unit_weight)

        friction_layout.addLayout(form_friction)

        # 高级摩阻模型选项
        advanced_friction_layout = QtWidgets.QHBoxLayout()
        self.checkbox_soft_torque = QtWidgets.QCheckBox("考虑软扭矩效应")
        self.checkbox_stick_slip = QtWidgets.QCheckBox("启用粘滑模型")
        self.checkbox_stick_slip.setChecked(True)
        advanced_friction_layout.addWidget(self.checkbox_soft_torque)
        advanced_friction_layout.addWidget(self.checkbox_stick_slip)
        friction_layout.addLayout(advanced_friction_layout)

        dls_layout = QtWidgets.QHBoxLayout()
        self.checkbox_enable_dls = QtWidgets.QCheckBox("启用DLS修正")
        self.lineEdit_kdls = QtWidgets.QLineEdit()
        self.lineEdit_kdls.setPlaceholderText("K_dls (默认 0)")
        self.lineEdit_kdls.setMaximumWidth(80)
        dls_layout.addWidget(self.checkbox_enable_dls)
        dls_layout.addWidget(QtWidgets.QLabel("K_dls:"))
        dls_layout.addWidget(self.lineEdit_kdls)
        dls_layout.addStretch()
        friction_layout.addLayout(dls_layout)

        scroll_layout.addWidget(self.group_friction)

        # ===== 第3组：转速与扭矩边界条件 =====
        self.group_rotation = QtWidgets.QGroupBox("3. 转速与扭矩参数")
        self.group_rotation.setStyleSheet(self.get_groupbox_style())
        rotation_layout = QtWidgets.QVBoxLayout(self.group_rotation)

        form_rotation = QtWidgets.QFormLayout()

        self.lineEdit_surface_rpm = QtWidgets.QLineEdit()
        self.lineEdit_surface_rpm.setText("120")
        self.lineEdit_surface_rpm.setPlaceholderText("例如: 120")
        form_rotation.addRow("地面转速 (rpm):", self.lineEdit_surface_rpm)

        self.lineEdit_surface_torque = QtWidgets.QLineEdit()
        self.lineEdit_surface_torque.setPlaceholderText("例如: 15 (kN·m)")
        form_rotation.addRow("地面扭矩 (kN·m):", self.lineEdit_surface_torque)

        self.lineEdit_bit_torque = QtWidgets.QLineEdit()
        self.lineEdit_bit_torque.setPlaceholderText("例如: 8 (kN·m)")
        form_rotation.addRow("钻头扭矩 (kN·m):", self.lineEdit_bit_torque)

        rotation_layout.addLayout(form_rotation)
        scroll_layout.addWidget(self.group_rotation)

        # ===== 第4组：流体与动载参数 =====
        self.group_fluid = QtWidgets.QGroupBox("4. 流体粘性与动载参数")
        self.group_fluid.setStyleSheet(self.get_groupbox_style())
        fluid_layout = QtWidgets.QVBoxLayout(self.group_fluid)

        # 流体粘性选项
        self.checkbox_fluid_viscosity = QtWidgets.QCheckBox("考虑流体粘性摩阻")
        fluid_layout.addWidget(self.checkbox_fluid_viscosity)

        form_fluid = QtWidgets.QFormLayout()

        self.lineEdit_mud_viscosity = QtWidgets.QLineEdit()
        self.lineEdit_mud_viscosity.setPlaceholderText("例如: 30 (mPa·s)")
        self.lineEdit_mud_viscosity.setEnabled(False)
        form_fluid.addRow("泥浆粘度 (mPa·s):", self.lineEdit_mud_viscosity)

        self.lineEdit_flow_rate = QtWidgets.QLineEdit()
        self.lineEdit_flow_rate.setPlaceholderText("例如: 30 (L/s)")
        self.lineEdit_flow_rate.setEnabled(False)
        form_fluid.addRow("排量 (L/s):", self.lineEdit_flow_rate)

        self.lineEdit_fluid_density_out = QtWidgets.QLineEdit()
        self.lineEdit_fluid_density_out.setPlaceholderText("例如: 1500")
        form_fluid.addRow("井外流体密度 ρ_o (kg/m³):", self.lineEdit_fluid_density_out)

        self.lineEdit_fluid_density_in = QtWidgets.QLineEdit()
        self.lineEdit_fluid_density_in.setPlaceholderText("例如: 900")
        form_fluid.addRow("井内流体密度 ρ_i (kg/m³):", self.lineEdit_fluid_density_in)

        self.lineEdit_fluid_gradient_out = QtWidgets.QLineEdit()
        self.lineEdit_fluid_gradient_out.setPlaceholderText("Go (kg/m⁴)，默认0")
        form_fluid.addRow("外侧梯度 Go:", self.lineEdit_fluid_gradient_out)

        self.lineEdit_fluid_gradient_in = QtWidgets.QLineEdit()
        self.lineEdit_fluid_gradient_in.setPlaceholderText("Gi (kg/m⁴)，默认0")
        form_fluid.addRow("内侧梯度 Gi:", self.lineEdit_fluid_gradient_in)

        self.lineEdit_steel_density = QtWidgets.QLineEdit()
        self.lineEdit_steel_density.setPlaceholderText("钢材密度 (kg/m³)")
        form_fluid.addRow("钢材密度 ρ_s:", self.lineEdit_steel_density)

        fluid_layout.addLayout(form_fluid)

        # 动载选项
        dynamic_load_layout = QtWidgets.QHBoxLayout()
        self.checkbox_dynamic_load = QtWidgets.QCheckBox("考虑动态载荷")
        self.lineEdit_dynamic_factor = QtWidgets.QLineEdit()
        self.lineEdit_dynamic_factor.setText("1.2")
        self.lineEdit_dynamic_factor.setPlaceholderText("动载系数")
        self.lineEdit_dynamic_factor.setMaximumWidth(80)
        dynamic_load_layout.addWidget(self.checkbox_dynamic_load)
        dynamic_load_layout.addWidget(QtWidgets.QLabel("动载系数:"))
        dynamic_load_layout.addWidget(self.lineEdit_dynamic_factor)
        dynamic_load_layout.addStretch()
        fluid_layout.addLayout(dynamic_load_layout)

        scroll_layout.addWidget(self.group_fluid)

        # ===== 第5组：计算设置 =====
        self.group_calculation = QtWidgets.QGroupBox("5. 计算设置")
        self.group_calculation.setStyleSheet(self.get_groupbox_style())
        calc_layout = QtWidgets.QVBoxLayout(self.group_calculation)

        form_calc = QtWidgets.QFormLayout()

        self.spinBox_depth_points = QtWidgets.QSpinBox()
        self.spinBox_depth_points.setRange(50, 1000)
        self.spinBox_depth_points.setValue(100)
        form_calc.addRow("深度计算点数:", self.spinBox_depth_points)

        self.comboBox_friction_model = QtWidgets.QComboBox()
        self.comboBox_friction_model.addItems(["Coulomb模型", "Johancsik模型", "Amontons-Coulomb扩展"])
        form_calc.addRow("摩阻模型:", self.comboBox_friction_model)

        calc_layout.addLayout(form_calc)
        scroll_layout.addWidget(self.group_calculation)

        # ===== 第6组：ANCF动力学参数 =====
        self.group_ancf = QtWidgets.QGroupBox("6. ANCF动力学参数（高级）")
        self.group_ancf.setStyleSheet(self.get_groupbox_style())
        ancf_layout = QtWidgets.QVBoxLayout(self.group_ancf)

        # 启用ANCF计算器选项
        self.checkbox_use_ancf = QtWidgets.QCheckBox("启用ANCF动力学计算器")
        self.checkbox_use_ancf.setChecked(True)
        self.checkbox_use_ancf.setStyleSheet("""
            QCheckBox {
                font-weight: bold;
                color: #2980b9;
                padding: 5px;
            }
        """)
        ancf_layout.addWidget(self.checkbox_use_ancf)

        # ANCF参数说明
        ancf_info = QtWidgets.QLabel(
            "ANCF（绝对节点坐标公式）可精确模拟钻柱的三维耦合振动、"
            "旋钻行为和动态屈曲。启用后将进行时间历程仿真。"
        )
        ancf_info.setWordWrap(True)
        ancf_info.setStyleSheet("color: #7f8c8d; font-size: 11px; padding: 5px;")
        ancf_layout.addWidget(ancf_info)

        form_ancf = QtWidgets.QFormLayout()

        # 离散化参数
        self.spinBox_element_length = QtWidgets.QSpinBox()
        self.spinBox_element_length.setRange(5, 50)
        self.spinBox_element_length.setValue(10)
        self.spinBox_element_length.setSuffix(" m")
        form_ancf.addRow("单元长度:", self.spinBox_element_length)

        # 时间参数
        self.doubleSpinBox_time_step = QtWidgets.QDoubleSpinBox()
        self.doubleSpinBox_time_step.setRange(0.001, 0.1)
        self.doubleSpinBox_time_step.setValue(0.01)
        self.doubleSpinBox_time_step.setDecimals(3)
        self.doubleSpinBox_time_step.setSuffix(" s")
        form_ancf.addRow("时间步长:", self.doubleSpinBox_time_step)

        self.spinBox_simulation_time = QtWidgets.QSpinBox()
        self.spinBox_simulation_time.setRange(5, 60)
        self.spinBox_simulation_time.setValue(10)
        self.spinBox_simulation_time.setSuffix(" s")
        form_ancf.addRow("仿真时长:", self.spinBox_simulation_time)

        ancf_layout.addLayout(form_ancf)

        # 接触模型参数（可折叠）
        self.btn_toggle_contact_params = QtWidgets.QPushButton("▼ 接触模型参数")
        self.btn_toggle_contact_params.setCheckable(True)
        self.btn_toggle_contact_params.setStyleSheet("""
            QPushButton {
                text-align: left;
                padding: 5px;
                border: none;
                background: transparent;
                color: #3498db;
            }
            QPushButton:hover {
                color: #2980b9;
                text-decoration: underline;
            }
        """)
        ancf_layout.addWidget(self.btn_toggle_contact_params)

        self.widget_contact_params = QtWidgets.QWidget()
        contact_params_layout = QtWidgets.QFormLayout(self.widget_contact_params)

        self.lineEdit_contact_stiffness = QtWidgets.QLineEdit()
        self.lineEdit_contact_stiffness.setText("1e6")
        self.lineEdit_contact_stiffness.setPlaceholderText("N/m^1.5")
        contact_params_layout.addRow("法向刚度 kn:", self.lineEdit_contact_stiffness)

        self.lineEdit_contact_damping = QtWidgets.QLineEdit()
        self.lineEdit_contact_damping.setText("1e3")
        self.lineEdit_contact_damping.setPlaceholderText("N·s/m^1.5")
        contact_params_layout.addRow("法向阻尼 cn:", self.lineEdit_contact_damping)

        self.doubleSpinBox_contact_exponent = QtWidgets.QDoubleSpinBox()
        self.doubleSpinBox_contact_exponent.setRange(1.0, 2.0)
        self.doubleSpinBox_contact_exponent.setValue(1.5)
        self.doubleSpinBox_contact_exponent.setDecimals(1)
        contact_params_layout.addRow("接触指数 n:", self.doubleSpinBox_contact_exponent)

        self.widget_contact_params.setVisible(False)
        ancf_layout.addWidget(self.widget_contact_params)

        scroll_layout.addWidget(self.group_ancf)

        # ===== 第7组：风险阈值设定 =====
        self.group_risk_threshold = QtWidgets.QGroupBox("7. 风险阈值与限值")
        self.group_risk_threshold.setStyleSheet(self.get_groupbox_style())
        risk_layout = QtWidgets.QFormLayout(self.group_risk_threshold)

        self.lineEdit_torque_limit = QtWidgets.QLineEdit()
        self.lineEdit_torque_limit.setPlaceholderText("例如: 35 (kN·m)")
        risk_layout.addRow("扭矩限值 T_allow (kN·m):", self.lineEdit_torque_limit)

        self.lineEdit_sigma_yield = QtWidgets.QLineEdit()
        self.lineEdit_sigma_yield.setPlaceholderText("材料屈服强度 (MPa)")
        risk_layout.addRow("材料屈服强度 σ_y (MPa):", self.lineEdit_sigma_yield)

        self.lineEdit_strength_sf = QtWidgets.QLineEdit()
        self.lineEdit_strength_sf.setPlaceholderText("默认 1.5")
        risk_layout.addRow("强度安全系数:", self.lineEdit_strength_sf)

        self.lineEdit_contact_limit = QtWidgets.QLineEdit()
        self.lineEdit_contact_limit.setPlaceholderText("默认 5 (kN)")
        risk_layout.addRow("接触力阈值 F_n (kN):", self.lineEdit_contact_limit)

        self.lineEdit_whirl_threshold = QtWidgets.QLineEdit()
        self.lineEdit_whirl_threshold.setPlaceholderText("默认 0.90")
        risk_layout.addRow("旋钻判据 |WR| ≥:", self.lineEdit_whirl_threshold)

        scroll_layout.addWidget(self.group_risk_threshold)

        # 添加弹性空间
        scroll_layout.addStretch()

        scroll_area.setWidget(scroll_content)
        self.left_layout.addWidget(scroll_area)

        # ===== 操作按钮 =====
        button_layout = QtWidgets.QHBoxLayout()

        self.btn_calculate = QtWidgets.QPushButton("开始计算")
        self.btn_calculate.setStyleSheet(self.get_button_style("blue"))
        self.btn_calculate.setFixedHeight(50)

        self.btn_reset = QtWidgets.QPushButton("重置参数")
        self.btn_reset.setStyleSheet(self.get_button_style("gray"))
        self.btn_reset.setFixedHeight(50)

        button_layout.addWidget(self.btn_reset)
        button_layout.addWidget(self.btn_calculate)

        self.left_layout.addLayout(button_layout)

        # ========== 右侧：结果展示区 ==========
        self.right_widget = QtWidgets.QWidget()
        self.right_layout = QtWidgets.QVBoxLayout(self.right_widget)
        self.right_layout.setContentsMargins(5, 5, 5, 5)

        # 结果标签页
        self.tabWidget_results = QtWidgets.QTabWidget()
        self.tabWidget_results.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #cccccc;
                background: white;
            }
            QTabBar::tab {
                background: #ecf0f1;
                padding: 10px 20px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background: #3498db;
                color: white;
            }
        """)

        # ===== Tab 1: 扭矩分布 =====
        self.tab_torque = QtWidgets.QWidget()
        tab_torque_layout = QtWidgets.QVBoxLayout(self.tab_torque)

        # 扭矩图表
        self.widget_torque_chart = QtWidgets.QWidget()
        self.widget_torque_chart.setMinimumHeight(400)
        tab_torque_layout.addWidget(self.widget_torque_chart)

        # 扭矩统计信息
        stats_torque_layout = QtWidgets.QGridLayout()

        stats_torque_layout.addWidget(QtWidgets.QLabel("最大扭矩:"), 0, 0)
        self.label_max_torque = QtWidgets.QLabel("-- kN·m")
        self.label_max_torque.setStyleSheet("font-weight: bold; color: #e74c3c;")
        stats_torque_layout.addWidget(self.label_max_torque, 0, 1)

        stats_torque_layout.addWidget(QtWidgets.QLabel("最小扭矩:"), 0, 2)
        self.label_min_torque = QtWidgets.QLabel("-- kN·m")
        self.label_min_torque.setStyleSheet("font-weight: bold; color: #27ae60;")
        stats_torque_layout.addWidget(self.label_min_torque, 0, 3)

        stats_torque_layout.addWidget(QtWidgets.QLabel("平均扭矩:"), 1, 0)
        self.label_avg_torque = QtWidgets.QLabel("-- kN·m")
        stats_torque_layout.addWidget(self.label_avg_torque, 1, 1)

        stats_torque_layout.addWidget(QtWidgets.QLabel("扭矩变化率:"), 1, 2)
        self.label_torque_gradient = QtWidgets.QLabel("-- kN·m/m")
        stats_torque_layout.addWidget(self.label_torque_gradient, 1, 3)

        tab_torque_layout.addLayout(stats_torque_layout)

        self.tabWidget_results.addTab(self.tab_torque, "扭矩分布")

        # ===== Tab 2: 摩阻分布 =====
        self.tab_friction = QtWidgets.QWidget()
        tab_friction_layout = QtWidgets.QVBoxLayout(self.tab_friction)

        # 摩阻图表
        self.widget_friction_chart = QtWidgets.QWidget()
        self.widget_friction_chart.setMinimumHeight(400)
        tab_friction_layout.addWidget(self.widget_friction_chart)

        # 摩阻统计信息
        stats_friction_layout = QtWidgets.QGridLayout()

        stats_friction_layout.addWidget(QtWidgets.QLabel("最大摩阻力:"), 0, 0)
        self.label_max_friction = QtWidgets.QLabel("-- kN")
        self.label_max_friction.setStyleSheet("font-weight: bold; color: #e74c3c;")
        stats_friction_layout.addWidget(self.label_max_friction, 0, 1)

        stats_friction_layout.addWidget(QtWidgets.QLabel("累积摩阻力:"), 0, 2)
        self.label_cumulative_friction = QtWidgets.QLabel("-- kN")
        stats_friction_layout.addWidget(self.label_cumulative_friction, 0, 3)

        stats_friction_layout.addWidget(QtWidgets.QLabel("平均摩阻系数:"), 1, 0)
        self.label_avg_friction_coef = QtWidgets.QLabel("--")
        stats_friction_layout.addWidget(self.label_avg_friction_coef, 1, 1)

        tab_friction_layout.addLayout(stats_friction_layout)

        self.tabWidget_results.addTab(self.tab_friction, "摩阻分布")

        # ===== Tab 3: 数据表格 =====
        self.tab_data_table = QtWidgets.QWidget()
        tab_table_layout = QtWidgets.QVBoxLayout(self.tab_data_table)

        # 工具栏
        toolbar_layout = QtWidgets.QHBoxLayout()
        self.btn_export_table = QtWidgets.QPushButton("导出数据")
        self.btn_export_table.setIcon(QtGui.QIcon.fromTheme("document-save"))
        toolbar_layout.addWidget(self.btn_export_table)
        toolbar_layout.addStretch()

        self.lineEdit_search = QtWidgets.QLineEdit()
        self.lineEdit_search.setPlaceholderText("搜索深度...")
        self.lineEdit_search.setMaximumWidth(200)
        toolbar_layout.addWidget(self.lineEdit_search)

        tab_table_layout.addLayout(toolbar_layout)

        # 数据表格
        self.table_results = QtWidgets.QTableWidget()
        self.table_results.setColumnCount(12)
        self.table_results.setHorizontalHeaderLabels([
            "MD (m)",
            "T(z) (kN·m)",
            "F′(z) (kN/m)",
            "F_ax,max (kN)",
            "σ_vM,max (MPa)",
            "WR",
            "N_contact",
            "F_n,peak (kN)",
            "Inc (°)",
            "RPM",
            "备注",
            "风险标签"
        ])
        self.table_results.horizontalHeader().setStretchLastSection(True)
        self.table_results.setAlternatingRowColors(True)
        tab_table_layout.addWidget(self.table_results)

        self.tabWidget_results.addTab(self.tab_data_table, "详细数据")

        # ===== Tab 4: 风险分析 =====
        self.tab_risk = QtWidgets.QWidget()
        tab_risk_layout = QtWidgets.QVBoxLayout(self.tab_risk)

        # 风险区域显示
        risk_info_label = QtWidgets.QLabel("高风险区域识别")
        risk_info_label.setStyleSheet("font-size: 14px; font-weight: bold; padding: 10px;")
        tab_risk_layout.addWidget(risk_info_label)

        self.list_risk_zones = QtWidgets.QListWidget()
        self.list_risk_zones.setStyleSheet("""
            QListWidget::item {
                padding: 10px;
                border-bottom: 1px solid #ecf0f1;
            }
            QListWidget::item:hover {
                background: #ecf0f1;
            }
        """)
        tab_risk_layout.addWidget(self.list_risk_zones)

        # 建议措施
        suggestions_label = QtWidgets.QLabel("优化建议")
        suggestions_label.setStyleSheet("font-size: 14px; font-weight: bold; padding: 10px;")
        tab_risk_layout.addWidget(suggestions_label)

        self.text_suggestions = QtWidgets.QTextEdit()
        self.text_suggestions.setReadOnly(True)
        self.text_suggestions.setMaximumHeight(150)
        tab_risk_layout.addWidget(self.text_suggestions)

        self.tabWidget_results.addTab(self.tab_risk, "风险分析")

        # ===== Tab 5: ANCF动力学（预留，将由代码动态填充） =====
        # 注意：ANCF动力学标签页的详细内容由 page/torque.py 中的
        # create_ancf_dynamics_tab() 方法动态创建
        # 这里只是预留属性以避免类型检查错误
        self.tab_ancf_dynamics = None
        self.widget_ancf_rpm = None
        self.widget_ancf_whirling = None
        self.widget_ancf_lateral = None
        self.widget_ancf_stress = None

        self.right_layout.addWidget(self.tabWidget_results)

        # 底部操作按钮
        bottom_button_layout = QtWidgets.QHBoxLayout()

        self.btn_save_results = QtWidgets.QPushButton("保存结果")
        self.btn_save_results.setStyleSheet(self.get_button_style("green"))
        self.btn_save_results.setFixedHeight(45)

        self.btn_next_step = QtWidgets.QPushButton("确认并进入强度校核 →")
        self.btn_next_step.setStyleSheet(self.get_button_style("blue"))
        self.btn_next_step.setFixedHeight(45)
        self.btn_next_step.setEnabled(False)

        bottom_button_layout.addWidget(self.btn_save_results)
        bottom_button_layout.addStretch()
        bottom_button_layout.addWidget(self.btn_next_step)

        self.right_layout.addLayout(bottom_button_layout)

        # 添加到分割器
        self.splitter_main.addWidget(self.left_widget)
        self.splitter_main.addWidget(self.right_widget)
        self.splitter_main.setStretchFactor(0, 1)  # 左侧占1份
        self.splitter_main.setStretchFactor(1, 2)  # 右侧占2份

        self.main_layout.addWidget(self.splitter_main)

        # 连接信号
        self.checkbox_fluid_viscosity.toggled.connect(self.on_fluid_viscosity_toggled)
        self.btn_toggle_trajectory_table.toggled.connect(self.on_toggle_trajectory_table)
        self.btn_toggle_contact_params.toggled.connect(self.on_toggle_contact_params)
        self.radio_import_trajectory.toggled.connect(self.on_trajectory_source_changed)
        self.checkbox_use_ancf.toggled.connect(self.on_ancf_toggled)

        QtCore.QMetaObject.connectSlotsByName(Torque)

    def on_fluid_viscosity_toggled(self, checked):
        """流体粘性选项切换"""
        self.lineEdit_mud_viscosity.setEnabled(checked)
        self.lineEdit_flow_rate.setEnabled(checked)

    def on_toggle_trajectory_table(self, checked):
        """切换轨迹表格显示"""
        self.table_trajectory_detail.setVisible(checked)
        if checked:
            self.btn_toggle_trajectory_table.setText("▲ 隐藏详细轨迹")
        else:
            self.btn_toggle_trajectory_table.setText("▼ 查看详细轨迹")

    def on_trajectory_source_changed(self, import_data):
        """轨迹数据源切换"""
        # 如果选择从静力学继承，禁用手动输入
        self.lineEdit_measured_depth.setEnabled(not import_data)
        self.lineEdit_hole_diameter.setEnabled(not import_data)
        self.lineEdit_avg_inclination.setEnabled(not import_data)
        self.table_trajectory_detail.setEnabled(not import_data)

    def on_toggle_contact_params(self, checked):
        """切换接触参数显示"""
        self.widget_contact_params.setVisible(checked)
        if checked:
            self.btn_toggle_contact_params.setText("▲ 接触模型参数")
        else:
            self.btn_toggle_contact_params.setText("▼ 接触模型参数")

    def on_ancf_toggled(self, checked):
        """ANCF计算器启用/禁用"""
        # 启用/禁用ANCF相关参数
        self.spinBox_element_length.setEnabled(checked)
        self.doubleSpinBox_time_step.setEnabled(checked)
        self.spinBox_simulation_time.setEnabled(checked)
        self.btn_toggle_contact_params.setEnabled(checked)
        self.widget_contact_params.setEnabled(checked)

    def get_groupbox_style(self):
        """获取GroupBox样式"""
        return """
            QGroupBox {
                font-weight: bold;
                font-size: 13px;
                border: 2px solid #3498db;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 15px;
                padding: 0 5px;
                color: #2c3e50;
            }
        """

    def get_button_style(self, color_type):
        """获取按钮样式"""
        colors = {
            "blue": ("#3498db", "#2980b9"),
            "green": ("#27ae60", "#229954"),
            "gray": ("#95a5a6", "#7f8c8d"),
            "red": ("#e74c3c", "#c0392b")
        }

        normal, hover = colors.get(color_type, colors["blue"])

        return f"""
            QPushButton {{
                background-color: {normal};
                color: white;
                border: none;
                border-radius: 5px;
                padding: 10px 20px;
                font-size: 14px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {hover};
            }}
            QPushButton:pressed {{
                background-color: {hover};
            }}
            QPushButton:disabled {{
                background-color: #bdc3c7;
                color: #7f8c8d;
            }}
        """
