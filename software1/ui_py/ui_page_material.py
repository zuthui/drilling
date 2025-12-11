# -*- coding: utf-8 -*-
# 改进版静力学计算界面 V2.0
# 支持：多井斜角、复合钻柱、三种Pamax计算方法、方钻杆、钻杆接头选择

from PyQt6 import QtCore, QtGui, QtWidgets


class Ui_Material(object):
    def setupUi(self, Material):
        Material.setObjectName("MaterialV2")
        Material.resize(1400, 900)

        # 主布局
        self.main_layout = QtWidgets.QVBoxLayout(Material)

        # ========== 步骤指示器 ==========
        self.step_indicator_widget = QtWidgets.QWidget()
        self.step_indicator_layout = QtWidgets.QHBoxLayout(self.step_indicator_widget)

        self.steps = []
        step_names = ["井眼轨迹", "方钻杆", "钻铤设计", "钻杆设计", "计算结果"]
        for i, name in enumerate(step_names):
            step_widget = QtWidgets.QWidget()
            step_layout = QtWidgets.QVBoxLayout(step_widget)

            step_label = QtWidgets.QLabel(str(i + 1))
            step_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
            step_label.setFixedSize(50, 50)
            step_label.setStyleSheet("""
                QLabel {
                    background-color: #ecf0f1;
                    border: 2px solid #bdc3c7;
                    border-radius: 25px;
                    font-size: 18px;
                    font-weight: bold;
                }
            """)

            name_label = QtWidgets.QLabel(name)
            name_label.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)

            step_layout.addWidget(step_label, alignment=QtCore.Qt.AlignmentFlag.AlignCenter)
            step_layout.addWidget(name_label)

            self.steps.append(step_label)
            self.step_indicator_layout.addWidget(step_widget)

            if i < 4:
                line = QtWidgets.QFrame()
                line.setFrameShape(QtWidgets.QFrame.Shape.HLine)
                line.setFixedWidth(80)
                self.step_indicator_layout.addWidget(line)

        self.main_layout.addWidget(self.step_indicator_widget)

        # ========== StackedWidget ==========
        self.stackedWidget_steps = QtWidgets.QStackedWidget()

        # ========== 步骤1：井眼轨迹（支持多井斜角） ==========
        self.page_step1 = self.create_step1_trajectory()
        self.stackedWidget_steps.addWidget(self.page_step1)

        # ========== 步骤2：方钻杆选择 ==========
        self.page_step2 = self.create_step2_kelly()
        self.stackedWidget_steps.addWidget(self.page_step2)

        # ========== 步骤3：钻铤设计（支持多段） ==========
        self.page_step3 = self.create_step3_collar()
        self.stackedWidget_steps.addWidget(self.page_step3)

        # ========== 步骤4：钻杆设计（复合钻柱） ==========
        self.page_step4 = self.create_step4_pipe()
        self.stackedWidget_steps.addWidget(self.page_step4)

        # ========== 步骤5：计算结果（含表格） ==========
        self.page_step5 = self.create_step5_result()
        self.stackedWidget_steps.addWidget(self.page_step5)

        self.main_layout.addWidget(self.stackedWidget_steps)

        # ========== 导航按钮 ==========
        nav_widget = QtWidgets.QWidget()
        nav_layout = QtWidgets.QHBoxLayout(nav_widget)

        self.btn_prev = QtWidgets.QPushButton("上一步")
        self.btn_prev.setFixedSize(120, 50)
        self.btn_prev.setStyleSheet(self.get_button_style("gray"))

        self.btn_next = QtWidgets.QPushButton("下一步")
        self.btn_next.setFixedSize(120, 50)
        self.btn_next.setStyleSheet(self.get_button_style("green"))

        nav_layout.addWidget(self.btn_prev)
        nav_layout.addWidget(self.btn_next)
        nav_layout.addStretch()

        self.btn_calculate = QtWidgets.QPushButton("开始计算")
        self.btn_calculate.setFixedSize(150, 50)
        self.btn_calculate.setStyleSheet(self.get_button_style("blue"))
        self.btn_calculate.setVisible(False)
        nav_layout.addWidget(self.btn_calculate)

        self.btn_complete = QtWidgets.QPushButton("完成并跳转动力学")
        self.btn_complete.setFixedSize(200, 50)
        self.btn_complete.setStyleSheet(self.get_button_style("green"))
        self.btn_complete.setVisible(False)
        nav_layout.addWidget(self.btn_complete)

        self.main_layout.addWidget(nav_widget)

        self.stackedWidget_steps.setCurrentIndex(0)
        self.update_step_indicator(0)
        self.btn_prev.setEnabled(False)

    def create_step1_trajectory(self):
        """步骤1：井眼轨迹（支持多井斜角）"""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)

        title = QtWidgets.QLabel("步骤1：井眼轨迹参数（支持多井斜角）")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #2980b9;")
        layout.addWidget(title)

        # 基础参数
        group_basic = QtWidgets.QGroupBox("基础参数")
        group_basic_layout = QtWidgets.QFormLayout(group_basic)

        self.lineEdit_total_depth = QtWidgets.QLineEdit()
        self.lineEdit_total_depth.setPlaceholderText("例如: 4572")
        group_basic_layout.addRow("设计井深 (m):", self.lineEdit_total_depth)

        self.lineEdit_bit_diameter = QtWidgets.QLineEdit()
        self.lineEdit_bit_diameter.setPlaceholderText("例如: 215.9")
        group_basic_layout.addRow("钻头直径 (mm):", self.lineEdit_bit_diameter)

        self.lineEdit_mud_density = QtWidgets.QLineEdit()
        self.lineEdit_mud_density.setPlaceholderText("例如: 1500")
        group_basic_layout.addRow("泥浆密度 (kg/m³):", self.lineEdit_mud_density)

        self.lineEdit_wob = QtWidgets.QLineEdit()
        self.lineEdit_wob.setPlaceholderText("例如: 246.4")
        group_basic_layout.addRow("设计钻压 (kN):", self.lineEdit_wob)

        layout.addWidget(group_basic)

        # 井眼轨迹表格（支持多井斜角）
        group_trajectory = QtWidgets.QGroupBox("井眼轨迹（多井斜角支持）")
        group_trajectory_layout = QtWidgets.QVBoxLayout(group_trajectory)

        info_label = QtWidgets.QLabel("💡 提示：可添加多个井段，每段有不同的井斜角")
        info_label.setStyleSheet("color: #856404; font-style: italic;")
        group_trajectory_layout.addWidget(info_label)

        self.table_trajectory = QtWidgets.QTableWidget(0, 4)
        self.table_trajectory.setHorizontalHeaderLabels(["井段起点(m)", "井段终点(m)", "井斜角(°)", "方位角(°)"])
        self.table_trajectory.horizontalHeader().setStretchLastSection(True)
        self.table_trajectory.setMinimumHeight(200)
        group_trajectory_layout.addWidget(self.table_trajectory)

        btn_layout = QtWidgets.QHBoxLayout()
        self.btn_add_trajectory = QtWidgets.QPushButton("+ 添加井段")
        self.btn_add_trajectory.setStyleSheet(self.get_button_style("blue"))
        self.btn_delete_trajectory = QtWidgets.QPushButton("- 删除选中井段")
        self.btn_delete_trajectory.setStyleSheet(self.get_button_style("red"))
        btn_layout.addWidget(self.btn_add_trajectory)
        btn_layout.addWidget(self.btn_delete_trajectory)
        btn_layout.addStretch()
        group_trajectory_layout.addLayout(btn_layout)

        layout.addWidget(group_trajectory)

        # 安全系数设置
        group_safety = QtWidgets.QGroupBox("安全系数与设计参数")
        group_safety_layout = QtWidgets.QFormLayout(group_safety)

        self.lineEdit_safety_factor = QtWidgets.QLineEdit()
        self.lineEdit_safety_factor.setText("1.25")
        group_safety_layout.addRow("安全系数 nn:", self.lineEdit_safety_factor)

        self.lineEdit_pull_margin = QtWidgets.QLineEdit()
        self.lineEdit_pull_margin.setPlaceholderText("例如: 444.8")
        group_safety_layout.addRow("拉力余量 (kN):", self.lineEdit_pull_margin)

        self.lineEdit_np = QtWidgets.QLineEdit()
        self.lineEdit_np.setText("0.85")
        group_safety_layout.addRow("中和点设计系数 Np:", self.lineEdit_np)

        layout.addWidget(group_safety)

        # 造斜段参数（自动生成轨迹）
        group_build = QtWidgets.QGroupBox("造斜段参数（自动生成轨迹）")
        group_build_layout = QtWidgets.QFormLayout(group_build)

        self.lineEdit_kop_depth = QtWidgets.QLineEdit()
        self.lineEdit_kop_depth.setPlaceholderText("KOP造斜点深度 (m)，例如: 1000")
        group_build_layout.addRow("KOP深度 (m):", self.lineEdit_kop_depth)

        self.lineEdit_theta_max = QtWidgets.QLineEdit()
        self.lineEdit_theta_max.setPlaceholderText("最大井斜角 θmax (°)，例如: 60")
        group_build_layout.addRow("最大井斜角 θmax (°):", self.lineEdit_theta_max)

        self.lineEdit_build_rate = QtWidgets.QLineEdit()
        self.lineEdit_build_rate.setPlaceholderText("造斜率 r (°/30m)，例如: 3")
        group_build_layout.addRow("造斜率 r (°/30m):", self.lineEdit_build_rate)

        self.btn_generate_trajectory = QtWidgets.QPushButton("生成轨迹")
        self.btn_generate_trajectory.setStyleSheet(self.get_button_style("blue"))
        group_build_layout.addRow("", self.btn_generate_trajectory)

        layout.addWidget(group_build)
        layout.addStretch()

        return page

    def create_step2_kelly(self):
        """步骤2：方钻杆选择"""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)

        title = QtWidgets.QLabel("步骤2：方钻杆选择")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #2980b9;")
        layout.addWidget(title)

        info = QtWidgets.QLabel("💡 方钻杆尺寸应比钻杆尺寸大一级，长度应比钻杆长2-3m")
        info.setStyleSheet("background-color: #fff3cd; padding: 10px; border-radius: 5px; color: #856404;")
        layout.addWidget(info)

        group_kelly = QtWidgets.QGroupBox("方钻杆参数")
        group_kelly_layout = QtWidgets.QFormLayout(group_kelly)

        self.comboBox_kelly_type = QtWidgets.QComboBox()
        self.comboBox_kelly_type.addItems(["六方", "四方"])
        group_kelly_layout.addRow("方钻杆类型:", self.comboBox_kelly_type)

        self.comboBox_kelly_size = QtWidgets.QComboBox()
        self.comboBox_kelly_size.addItems(
            ["3-1/2\" (88.9mm)", "4-1/2\" (114.3mm)", "5-1/2\" (139.7mm)", "6-5/8\" (168.3mm)"])
        group_kelly_layout.addRow("方钻杆尺寸:", self.comboBox_kelly_size)

        self.lineEdit_kelly_length = QtWidgets.QLineEdit()
        self.lineEdit_kelly_length.setPlaceholderText("通常12-14m")
        group_kelly_layout.addRow("方钻杆长度 (m):", self.lineEdit_kelly_length)

        self.comboBox_kelly_grade = QtWidgets.QComboBox()
        self.comboBox_kelly_grade.addItems(["G-105", "S-135"])
        group_kelly_layout.addRow("方钻杆钢级:", self.comboBox_kelly_grade)

        layout.addWidget(group_kelly)

        # 自动计算方钻杆质量
        group_kelly_calc = QtWidgets.QGroupBox("📊 计算属性")
        group_kelly_calc.setStyleSheet("QGroupBox { background-color: #e3f2fd; border-radius: 5px; }")
        group_kelly_calc_layout = QtWidgets.QFormLayout(group_kelly_calc)

        self.label_kelly_weight = QtWidgets.QLabel("--")
        group_kelly_calc_layout.addRow("单位重量:", self.label_kelly_weight)

        self.label_kelly_total_weight = QtWidgets.QLabel("--")
        group_kelly_calc_layout.addRow("总重量:", self.label_kelly_total_weight)

        layout.addWidget(group_kelly_calc)
        layout.addStretch()

        return page

    def create_step3_collar(self):
        """步骤3：钻铤设计（支持多段）"""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(page)

        # 左侧：钻铤段列表
        left_widget = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left_widget)

        title_left = QtWidgets.QLabel("钻铤段列表")
        title_left.setStyleSheet("font-weight: bold; font-size: 14px;")
        left_layout.addWidget(title_left)

        info = QtWidgets.QLabel("💡 相邻钻铤外径差不宜小于25.4mm，抗弯刚度比<2.5")
        info.setStyleSheet("color: #856404; font-size: 12px;")
        info.setWordWrap(True)
        left_layout.addWidget(info)

        self.listWidget_collar_segments = QtWidgets.QListWidget()
        left_layout.addWidget(self.listWidget_collar_segments)

        btn_layout = QtWidgets.QHBoxLayout()
        self.btn_add_collar = QtWidgets.QPushButton("+ 添加钻铤段")
        self.btn_add_collar.setStyleSheet(self.get_button_style("blue"))
        self.btn_delete_collar = QtWidgets.QPushButton("- 删除")
        self.btn_delete_collar.setStyleSheet(self.get_button_style("red"))
        btn_layout.addWidget(self.btn_add_collar)
        btn_layout.addWidget(self.btn_delete_collar)
        left_layout.addLayout(btn_layout)

        layout.addWidget(left_widget)

        # 右侧：钻铤详细参数
        right_widget = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right_widget)

        title_right = QtWidgets.QLabel("当前钻铤段参数")
        title_right.setStyleSheet("font-weight: bold; font-size: 14px;")
        right_layout.addWidget(title_right)

        # 设计模式
        group_mode = QtWidgets.QGroupBox("设计模式")
        group_mode_layout = QtWidgets.QVBoxLayout(group_mode)

        self.radio_collar_design = QtWidgets.QRadioButton("自动计算钻铤长度（推荐）")
        self.radio_collar_design.setChecked(True)
        self.radio_collar_check = QtWidgets.QRadioButton("手动输入钻铤长度（校核模式）")

        group_mode_layout.addWidget(self.radio_collar_design)
        group_mode_layout.addWidget(self.radio_collar_check)
        right_layout.addWidget(group_mode)

        # 套管/井眼信息
        group_casing = QtWidgets.QGroupBox("井眼 / 套管约束")
        group_casing_layout = QtWidgets.QFormLayout(group_casing)

        self.comboBox_casing_choice = QtWidgets.QComboBox()
        group_casing_layout.addRow("套管规格:", self.comboBox_casing_choice)

        self.label_casing_coupling = QtWidgets.QLabel("--")
        group_casing_layout.addRow("接箍外径 (mm):", self.label_casing_coupling)

        self.label_casing_drift = QtWidgets.QLabel("--")
        group_casing_layout.addRow("漂孔直径 (mm):", self.label_casing_drift)

        self.label_recommended_collar = QtWidgets.QLabel("--")
        self.label_recommended_collar.setStyleSheet("color: #c0392b; font-weight: bold;")
        group_casing_layout.addRow("建议钻铤外径:", self.label_recommended_collar)

        right_layout.addWidget(group_casing)

        # 钻铤规格
        group_collar_spec = QtWidgets.QGroupBox("钻铤规格")
        group_collar_spec_layout = QtWidgets.QFormLayout(group_collar_spec)

        self.comboBox_collar_spec = QtWidgets.QComboBox()
        group_collar_spec_layout.addRow("钻铤规格:", self.comboBox_collar_spec)

        self.lineEdit_collar_od = QtWidgets.QLineEdit()
        self.lineEdit_collar_od.setReadOnly(True)
        self.lineEdit_collar_od.setPlaceholderText("从规格自动带出")
        group_collar_spec_layout.addRow("外径 (mm):", self.lineEdit_collar_od)

        self.lineEdit_collar_id = QtWidgets.QLineEdit()
        self.lineEdit_collar_id.setReadOnly(True)
        self.lineEdit_collar_id.setPlaceholderText("从规格自动带出")
        group_collar_spec_layout.addRow("内径 (mm):", self.lineEdit_collar_id)

        self.lineEdit_collar_length = QtWidgets.QLineEdit()
        self.lineEdit_collar_length.setReadOnly(True)
        self.lineEdit_collar_length.setPlaceholderText("自动计算")
        group_collar_spec_layout.addRow("长度 (m):", self.lineEdit_collar_length)

        self.comboBox_collar_material = QtWidgets.QComboBox()
        self.comboBox_collar_material.addItems(["API标准钢", "非磁性钢", "铝合金"])
        group_collar_spec_layout.addRow("材料:", self.comboBox_collar_material)

        right_layout.addWidget(group_collar_spec)

        # 计算结果
        group_collar_result = QtWidgets.QGroupBox("📊 计算结果")
        group_collar_result.setStyleSheet("QGroupBox { background-color: #d5f4e6; border-radius: 5px; }")
        group_collar_result_layout = QtWidgets.QFormLayout(group_collar_result)

        self.label_collar_calc_length = QtWidgets.QLabel("--")
        group_collar_result_layout.addRow("计算长度:", self.label_collar_calc_length)

        self.label_collar_unit_weight = QtWidgets.QLabel("--")
        group_collar_result_layout.addRow("单位重量:", self.label_collar_unit_weight)

        self.label_collar_provided_wob = QtWidgets.QLabel("--")
        group_collar_result_layout.addRow("提供钻压:", self.label_collar_provided_wob)

        right_layout.addWidget(group_collar_result)

        self.btn_apply_collar = QtWidgets.QPushButton("应用到当前钻铤段")
        self.btn_apply_collar.setStyleSheet(self.get_button_style("blue"))
        right_layout.addWidget(self.btn_apply_collar)

        right_layout.addStretch()
        layout.addWidget(right_widget)

        return page

    def create_step4_pipe(self):
        """步骤4：钻杆设计（复合钻柱）"""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QHBoxLayout(page)

        # 左侧：钻杆段列表
        left_widget = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left_widget)

        title_left = QtWidgets.QLabel("钻杆段列表（复合钻柱）")
        title_left.setStyleSheet("font-weight: bold; font-size: 14px;")
        left_layout.addWidget(title_left)

        info = QtWidgets.QLabel("💡 建议：上大下小、上厚下薄、上高下低（钢级）\n从下往上依次添加钻杆段")
        info.setStyleSheet("background-color: #fff3cd; padding: 8px; border-radius: 5px; color: #856404;")
        info.setWordWrap(True)
        left_layout.addWidget(info)

        self.listWidget_pipe_segments = QtWidgets.QListWidget()
        left_layout.addWidget(self.listWidget_pipe_segments)

        btn_layout = QtWidgets.QHBoxLayout()
        self.btn_add_pipe = QtWidgets.QPushButton("+ 添加钻杆段")
        self.btn_add_pipe.setStyleSheet(self.get_button_style("blue"))
        self.btn_delete_pipe = QtWidgets.QPushButton("- 删除")
        self.btn_delete_pipe.setStyleSheet(self.get_button_style("red"))
        btn_layout.addWidget(self.btn_add_pipe)
        btn_layout.addWidget(self.btn_delete_pipe)
        left_layout.addLayout(btn_layout)

        layout.addWidget(left_widget)

        # 右侧：钻杆详细参数
        right_widget = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right_widget)

        title_right = QtWidgets.QLabel("当前钻杆段参数")
        title_right.setStyleSheet("font-weight: bold; font-size: 14px;")
        right_layout.addWidget(title_right)

        # 钢级选择
        group_pipe_grade = QtWidgets.QGroupBox("钢级与规格")
        group_pipe_grade_layout = QtWidgets.QFormLayout(group_pipe_grade)

        self.comboBox_pipe_spec = QtWidgets.QComboBox()
        group_pipe_grade_layout.addRow("钻杆规格:", self.comboBox_pipe_spec)

        grade_layout = QtWidgets.QHBoxLayout()
        self.comboBox_pipe_grade = QtWidgets.QComboBox()
        self.comboBox_pipe_grade.addItems(["D级", "E-75", "X-95", "G-105", "S-135", "V-150"])
        self.label_pipe_yield = QtWidgets.QLabel("(屈服强度: -- MPa)")
        grade_layout.addWidget(self.comboBox_pipe_grade)
        grade_layout.addWidget(self.label_pipe_yield)
        group_pipe_grade_layout.addRow("钢级:", grade_layout)

        self.lineEdit_pipe_od = QtWidgets.QLineEdit()
        self.lineEdit_pipe_od.setReadOnly(True)
        self.lineEdit_pipe_od.setPlaceholderText("从规格自动带出")
        group_pipe_grade_layout.addRow("外径 (mm):", self.lineEdit_pipe_od)

        self.lineEdit_pipe_id = QtWidgets.QLineEdit()
        self.lineEdit_pipe_id.setReadOnly(True)
        self.lineEdit_pipe_id.setPlaceholderText("从规格自动带出")
        group_pipe_grade_layout.addRow("内径 (mm):", self.lineEdit_pipe_id)

        # 钻杆接头选择（重要！）
        connection_layout = QtWidgets.QHBoxLayout()
        self.comboBox_connection_type = QtWidgets.QComboBox()
        self.comboBox_connection_type.addItems(["NC型号", "旧API型号"])
        self.comboBox_connection_size = QtWidgets.QComboBox()
        # 根据类型动态更新
        connection_layout.addWidget(self.comboBox_connection_type)
        connection_layout.addWidget(self.comboBox_connection_size)
        group_pipe_grade_layout.addRow("钻杆接头:", connection_layout)

        right_layout.addWidget(group_pipe_grade)

        group_slip = QtWidgets.QGroupBox("卡瓦 / 设计系数选择")
        group_slip_layout = QtWidgets.QFormLayout(group_slip)

        self.comboBox_slip_type = QtWidgets.QComboBox()
        group_slip_layout.addRow("卡瓦类型:", self.comboBox_slip_type)

        self.label_slip_design_factor = QtWidgets.QLabel("--")
        self.label_slip_design_factor.setStyleSheet("color: #c0392b; font-weight: bold;")
        group_slip_layout.addRow("对应Kf:", self.label_slip_design_factor)

        right_layout.addWidget(group_slip)

        # Pamax计算（三种方法）
        group_pamax = QtWidgets.QGroupBox("⭐ 最大允许静拉负荷Pamax计算")
        group_pamax.setStyleSheet(
            "QGroupBox { background-color: #fef9e7; border: 2px solid #f39c12; border-radius: 5px; }")
        group_pamax_layout = QtWidgets.QVBoxLayout(group_pamax)

        pamax_info = QtWidgets.QLabel("系统将使用三种方法计算Pamax，并自动取最小值")
        pamax_info.setStyleSheet("color: #856404; font-weight: bold;")
        group_pamax_layout.addWidget(pamax_info)

        pamax_form = QtWidgets.QFormLayout()

        self.label_pamax_safety = QtWidgets.QLabel("--")
        pamax_form.addRow("安全系数法:", self.label_pamax_safety)

        self.label_pamax_margin = QtWidgets.QLabel("--")
        pamax_form.addRow("拉力余量法:", self.label_pamax_margin)

        self.label_pamax_design = QtWidgets.QLabel("--")
        pamax_form.addRow("设计系数法:", self.label_pamax_design)

        self.label_pamax_final = QtWidgets.QLabel("--")
        self.label_pamax_final.setStyleSheet("color: #c0392b; font-weight: bold; font-size: 14px;")
        pamax_form.addRow("采用值(最小):", self.label_pamax_final)

        group_pamax_layout.addLayout(pamax_form)
        right_layout.addWidget(group_pamax)

        # 计算长度
        group_pipe_length = QtWidgets.QGroupBox("钻杆段长度计算")
        group_pipe_length_layout = QtWidgets.QFormLayout(group_pipe_length)

        self.lineEdit_pipe_length_calc = QtWidgets.QLineEdit()
        self.lineEdit_pipe_length_calc.setReadOnly(True)
        self.lineEdit_pipe_length_calc.setPlaceholderText("自动计算")
        group_pipe_length_layout.addRow("计算长度 (m):", self.lineEdit_pipe_length_calc)

        self.lineEdit_pipe_length_actual = QtWidgets.QLineEdit()
        self.lineEdit_pipe_length_actual.setPlaceholderText("输入实际长度（取整）")
        group_pipe_length_layout.addRow("实际长度 (m):", self.lineEdit_pipe_length_actual)

        right_layout.addWidget(group_pipe_length)

        self.btn_apply_pipe = QtWidgets.QPushButton("应用到当前钻杆段")
        self.btn_apply_pipe.setStyleSheet(self.get_button_style("blue"))
        right_layout.addWidget(self.btn_apply_pipe)

        right_layout.addStretch()
        layout.addWidget(right_widget)

        return page

    def create_step5_result(self):
        """步骤5：计算结果（含表格）"""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)

        title = QtWidgets.QLabel("步骤5：静力学计算结果")
        title.setStyleSheet("font-size: 16px; font-weight: bold; color: #2980b9;")
        layout.addWidget(title)

        # 分割布局：左侧图表，右侧表格
        content_layout = QtWidgets.QHBoxLayout()

        # 左侧：轴向力分布图
        left_widget = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left_widget)

        chart_title = QtWidgets.QLabel("轴向力分布图")
        chart_title.setStyleSheet("font-weight: bold;")
        left_layout.addWidget(chart_title)

        # Matplotlib画布占位
        self.widget_axial_force_chart = QtWidgets.QWidget()
        self.widget_axial_force_chart.setMinimumSize(600, 500)
        self.widget_axial_force_chart.setStyleSheet("background-color: white; border: 2px solid #bdc3c7;")
        left_layout.addWidget(self.widget_axial_force_chart)

        # 井眼轨迹图
        wellpath_title = QtWidgets.QLabel("井眼轨迹图")
        wellpath_title.setStyleSheet("font-weight: bold;")
        left_layout.addWidget(wellpath_title)

        self.widget_wellpath_chart = QtWidgets.QWidget()
        self.widget_wellpath_chart.setMinimumSize(600, 300)
        self.widget_wellpath_chart.setStyleSheet("background-color: white; border: 2px solid #bdc3c7;")
        left_layout.addWidget(self.widget_wellpath_chart)

        content_layout.addWidget(left_widget)

        # 右侧：设计结果表格
        right_widget = QtWidgets.QWidget()
        right_layout = QtWidgets.QVBoxLayout(right_widget)

        table_title = QtWidgets.QLabel("📊 钻柱设计结果表")
        table_title.setStyleSheet("font-weight: bold; font-size: 14px;")
        right_layout.addWidget(table_title)

        self.table_design_result = QtWidgets.QTableWidget(0, 5)
        self.table_design_result.setHorizontalHeaderLabels([
            "序号", "组件名称", "规格", "长度(m)", "质量(kg)"
        ])
        self.table_design_result.horizontalHeader().setStretchLastSection(True)
        self.table_design_result.setMinimumHeight(400)
        right_layout.addWidget(self.table_design_result)

        # 汇总信息
        group_summary = QtWidgets.QGroupBox("汇总信息")
        group_summary_layout = QtWidgets.QFormLayout(group_summary)

        self.label_total_length = QtWidgets.QLabel("--")
        group_summary_layout.addRow("总长度:", self.label_total_length)

        self.label_total_weight = QtWidgets.QLabel("--")
        group_summary_layout.addRow("总质量:", self.label_total_weight)

        self.label_neutral_point_final = QtWidgets.QLabel("--")
        group_summary_layout.addRow("中性点位置:", self.label_neutral_point_final)

        self.label_min_safety_factor = QtWidgets.QLabel("--")
        group_summary_layout.addRow("最小安全系数:", self.label_min_safety_factor)

        self.label_hook_load = QtWidgets.QLabel("--")
        group_summary_layout.addRow("钩载 (kN):", self.label_hook_load)

        right_layout.addWidget(group_summary)

        content_layout.addWidget(right_widget)
        layout.addLayout(content_layout)

        # 结论
        self.label_final_conclusion = QtWidgets.QLabel("计算完成，等待验证...")
        self.label_final_conclusion.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        self.label_final_conclusion.setStyleSheet("""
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
        layout.addWidget(self.label_final_conclusion)

        return page

    def get_button_style(self, color_type):
        """统一按钮样式"""
        colors = {
            "blue": ("#3498db", "#2980b9"),
            "green": ("#27ae60", "#229954"),
            "red": ("#e74c3c", "#c0392b"),
            "gray": ("#95a5a6", "#7f8c8d")
        }
        bg, hover = colors.get(color_type, colors["blue"])
        return f"""
            QPushButton {{
                background-color: {bg};
                color: white;
                border: none;
                padding: 10px;
                border-radius: 5px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: {hover};
            }}
            QPushButton:disabled {{
                background-color: #ecf0f1;
                color: #bdc3c7;
            }}
        """

    def update_step_indicator(self, current_step):
        """更新步骤指示器"""
        for i, step_label in enumerate(self.steps):
            if i < current_step:
                step_label.setText("✓")
                step_label.setStyleSheet("""
                    QLabel {
                        background-color: #27ae60;
                        border: 2px solid #229954;
                        border-radius: 25px;
                        color: white;
                        font-size: 18px;
                        font-weight: bold;
                    }
                """)
            elif i == current_step:
                step_label.setText(str(i + 1))
                step_label.setStyleSheet("""
                    QLabel {
                        background-color: #3498db;
                        border: 2px solid #2980b9;
                        border-radius: 25px;
                        color: white;
                        font-size: 18px;
                        font-weight: bold;
                    }
                """)
            else:
                step_label.setText(str(i + 1))
                step_label.setStyleSheet("""
                    QLabel {
                        background-color: #ecf0f1;
                        border: 2px solid #bdc3c7;
                        border-radius: 25px;
                        font-size: 18px;
                        font-weight: bold;
                    }
                """)

    def retranslateUi(self, Material):
        Material.setWindowTitle("静力学计算 V2.0")
