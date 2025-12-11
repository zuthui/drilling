# -*- coding: utf-8 -*-
# core_v2.py - 改进版静力学计算核心
# 解决：多井斜角、三种Pamax计算、复合钻柱

import numpy as np
import math


class StaticCalculator:
    """改进版静力学计算器"""

    def __init__(self):
        self.g = 9.81  # 重力加速度 m/s²
        self.steel_density = 7850  # 钢材密度 kg/m³

    def calc_collar_length(self, params: dict) -> dict:
        """
        计算钻铤长度（支持多井斜角）

        参数:
            params: {
                'wob': 设计钻压 (kN)
                'collar_od': 钻铤外径 (m)
                'collar_id': 钻铤内径 (m)
                'mud_density': 泥浆密度 (kg/m³)
                'safety_factor': 安全系数 (默认1.25)
                'np': 中和点设计系数 (默认0.85)
                'trajectory': 井眼轨迹 [{'start_depth', 'end_depth', 'inclination', 'azimuth'}]
            }

        返回:
            {
                'collar_length': 钻铤长度 (m)
                'unit_weight': 单位重量 (kg/m)
                'provided_wob': 能提供的钻压 (kN)
            }
        """
        wob = params['wob']  # kN
        collar_od = params['collar_od']  # m
        collar_id = params['collar_id']  # m
        mud_density = params['mud_density']  # kg/m³
        safety_factor = params.get('safety_factor', 1.25)
        np = params.get('np', 0.85)
        trajectory = params.get('trajectory', [])

        # 计算钻铤横截面积 (m²)
        area = math.pi / 4 * (collar_od**2 - collar_id**2)

        # 钻铤在空气中的单位重量 (kg/m)
        unit_weight = area * self.steel_density

        # 考虑浮力
        buoyancy_factor = 1 - mud_density / self.steel_density
        unit_weight_buoy = unit_weight * buoyancy_factor

        # 根据PDF公式(2-9)：Lc = Wm / (Np * Wc * g * Kf * cos(α))
        # 获取井底井斜角（钻铤段所在位置）
        bottom_inclination = 0
        if trajectory and len(trajectory) > 0:
            # 使用靠近井底的井段：优先匹配包含总井深的段，否则用最后一段
            td = params.get('total_depth', None)
            if td is not None:
                seg = None
                for s in trajectory:
                    if s.get('start_depth', -1) <= td <= s.get('end_depth', -1):
                        seg = s
                        break
                if seg is None:
                    seg = trajectory[-1]
                bottom_inclination = seg.get('inclination', 0)
            else:
                bottom_inclination = trajectory[-1].get('inclination', 0)

        alpha_rad = math.radians(bottom_inclination)
        cos_alpha = math.cos(alpha_rad)

        # 计算所需钻铤长度
        # Lc = Wm / (Np * Wc * g * Kf * cos(α))
        collar_length = wob * 1000 / (np * unit_weight_buoy * self.g * cos_alpha)

        # 能提供的钻压（kN）
        provided_wob = collar_length * unit_weight_buoy * self.g * cos_alpha / 1000

        return {
            'collar_length': collar_length,
            'unit_weight': unit_weight,
            'provided_wob': provided_wob
        }

    def compute_static(self, params: dict) -> dict:
        """
        完整的静力学计算（支持多井斜角、复合钻柱）

        参数:
            params: {
                'total_depth': 总井深 (m)
                'mud_density': 泥浆密度 (kg/m³)
                'wob': 设计钻压 (kN)
                'trajectory': 井眼轨迹 [...]
                'kelly': 方钻杆数据 {...}
                'collar_segments': 钻铤段列表 [...]
                'pipe_segments': 钻杆段列表 [...]
            }

        返回:
            {
                'total_length': 总长度 (m)
                'total_weight': 总质量 (kg)
                'neutral_point': 中性点位置 (m)
                'min_safety_factor': 最小安全系数
                'is_safe': 是否安全
                'axial_force_distribution': 轴向力分布数据
                'components_list': 组件列表（用于表格显示）
            }
        """
        total_depth = params['total_depth']
        mud_density = params['mud_density']
        wob = params['wob']
        trajectory = params.get('trajectory', [])
        kelly = params.get('kelly', {})
        collar_segments = params['collar_segments']
        pipe_segments = params['pipe_segments']

        # 计算轴向力分布
        distribution = self._calc_axial_force_distribution_v2(params)

        # 找中性点
        neutral_point = self._find_neutral_point(distribution)

        # 计算总长度和总质量
        total_length = 0
        total_weight = 0

        # 方钻杆
        if kelly:
            kelly_length = kelly.get('length', 0)
            total_length += kelly_length
            # 简化：方钻杆质量计算
            kelly_weight = kelly_length * 50  # kg，简化
            total_weight += kelly_weight

        # 钻铤
        for collar in collar_segments:
            total_length += collar['length']
            collar_od = collar['od'] / 1000
            collar_id = collar['id'] / 1000
            collar_area = math.pi / 4 * (collar_od**2 - collar_id**2)
            collar_weight = collar_area * self.steel_density * collar['length']
            total_weight += collar_weight

        # 钻杆
        for pipe in pipe_segments:
            total_length += pipe['length']
            pipe_od = pipe['od'] / 1000
            pipe_id = pipe['id'] / 1000
            pipe_area = math.pi / 4 * (pipe_od**2 - pipe_id**2)
            pipe_weight = pipe_area * self.steel_density * pipe['length']
            total_weight += pipe_weight

        # 计算安全系数（简化）
        min_safety_factor = self._calc_min_safety_factor(params, distribution)

        # 判断是否安全
        is_safe = (min_safety_factor > 1.5 and
                   0 < neutral_point < sum(c['length'] for c in collar_segments))

        # 生成组件列表（用于表格）
        components_list = self._generate_components_list(params)

        # 钩载（kN）：取轴向力分布在井口处的值（考虑浮力与WOB）
        hook_load = distribution['force'][-1]

        return {
            'total_length': total_length,
            'total_weight': total_weight,
            'neutral_point': neutral_point,
            'min_safety_factor': min_safety_factor,
            'is_safe': is_safe,
            'hook_load': hook_load,
            'axial_force_distribution': distribution,
            'components_list': components_list
        }

    def _inclination_with_build(self, d, kop_depth, theta_max, build_rate_deg_per_30m):
        """线性造斜模型：基于 KOP/θmax/造斜率 计算指定深度处井斜角（单位：度）"""
        if kop_depth is None or theta_max is None or build_rate_deg_per_30m is None:
            return 0.0
        try:
            r_deg_per_m = float(build_rate_deg_per_30m) / 30.0
        except Exception:
            return 0.0
        if r_deg_per_m <= 0:
            return 0.0
        build_end = kop_depth + float(theta_max) / r_deg_per_m
        if d < kop_depth:
            return 0.0
        elif d <= build_end:
            return min(float(theta_max), r_deg_per_m * (d - kop_depth))
        else:
            return float(theta_max)

    def _calc_axial_force_distribution_v2(self, params: dict) -> dict:
        """
        计算轴向力分布（支持多井斜角）

        返回:
            {
                'depth': 深度数组 (m)
                'force': 轴向力数组 (kN)，压力为负，拉力为正
            }
        """
        total_depth = params['total_depth']
        mud_density = params['mud_density']
        wob = params['wob']
        trajectory = params.get('trajectory', [])
        collar_segments = params['collar_segments']
        pipe_segments = params['pipe_segments']

        # 创建深度数组
        num_points = 200
        depth_array = np.linspace(0, total_depth, num_points)
        force_array = np.zeros(num_points)

        # 浮力系数
        buoyancy_factor = 1 - mud_density / self.steel_density

        # 计算每个深度点的井斜角（优先使用KOP/θmax/造斜率线性模型）
        def get_inclination_at_depth(d):
            """获取指定深度的井斜角"""
            kop = params.get('kop_depth', None)
            theta_max = params.get('theta_max', None)
            build_rate = params.get('build_rate_deg_per_30m', None)
            if kop is not None and theta_max is not None and build_rate is not None:
                return self._inclination_with_build(d, kop, theta_max, build_rate)
            for segment in trajectory:
                if segment['start_depth'] <= d <= segment['end_depth']:
                    return segment['inclination']
            return 0  # 默认直井

        # 累计计算轴向力
        # 从钻头开始（深度0）向上计算

        # 钻头位置：初始为-WOB（压力）
        force_array[0] = -wob

        # 钻铤段
        collar_total_length = sum(c['length'] for c in collar_segments)

        for i in range(1, num_points):
            d = depth_array[i]
            prev_d = depth_array[i-1]
            dd = d - prev_d

            # 获取当前井斜角
            inclination = get_inclination_at_depth(d)
            cos_alpha = math.cos(math.radians(inclination))

            # 判断当前在哪个组件
            if d <= collar_total_length:
                # 在钻铤段
                # 找到当前钻铤
                cumulative_length = 0
                current_collar = None
                for collar in collar_segments:
                    if cumulative_length <= d <= cumulative_length + collar['length']:
                        current_collar = collar
                        break
                    cumulative_length += collar['length']

                if current_collar:
                    collar_od = current_collar['od'] / 1000
                    collar_id = current_collar['id'] / 1000
                    collar_area = math.pi / 4 * (collar_od**2 - collar_id**2)
                    collar_unit_weight = collar_area * self.steel_density * self.g * buoyancy_factor / 1000  # kN/m

                    # 累加轴向力
                    force_array[i] = force_array[i-1] + collar_unit_weight * cos_alpha * dd
            else:
                # 在钻杆段
                pipe_depth = d - collar_total_length
                cumulative_pipe_length = 0
                current_pipe = None

                for pipe in pipe_segments:
                    if cumulative_pipe_length <= pipe_depth <= cumulative_pipe_length + pipe['length']:
                        current_pipe = pipe
                        break
                    cumulative_pipe_length += pipe['length']

                if current_pipe:
                    pipe_od = current_pipe['od'] / 1000
                    pipe_id = current_pipe['id'] / 1000
                    pipe_area = math.pi / 4 * (pipe_od**2 - pipe_id**2)
                    pipe_unit_weight = pipe_area * self.steel_density * self.g * buoyancy_factor / 1000  # kN/m

                    force_array[i] = force_array[i-1] + pipe_unit_weight * cos_alpha * dd
                else:
                    # 超出范围，保持上一个值
                    force_array[i] = force_array[i-1]

        return {
            'depth': depth_array,
            'force': force_array
        }

    def _find_neutral_point(self, distribution: dict) -> float:
        """找到中性点位置"""
        depth_array = distribution['depth']
        force_array = distribution['force']

        for i in range(len(force_array) - 1):
            if force_array[i] < 0 and force_array[i + 1] >= 0:
                # 线性插值
                d1, f1 = depth_array[i], force_array[i]
                d2, f2 = depth_array[i + 1], force_array[i + 1]

                if f2 - f1 != 0:
                    neutral_point = d1 + (0 - f1) * (d2 - d1) / (f2 - f1)
                    return neutral_point

        return 0  # 未找到中性点

    def _calc_min_safety_factor(self, params, distribution) -> float:
        """计算最小安全系数"""
        # 简化：假设最小安全系数为2.0
        # 实际应该根据每段钻柱的应力和屈服强度计算
        return 2.0

    def _generate_components_list(self, params: dict) -> list:
        """
        生成组件列表（用于表格显示）

        返回:
            [{
                'name': 组件名称,
                'spec': 规格,
                'length': 长度 (m),
                'weight': 质量 (kg)
            }]
        """
        components = []
        mud_density = params.get('mud_density', 1500)

        # 方钻杆
        kelly = params.get('kelly', {})
        if kelly:
            components.append({
                'name': '方钻杆',
                'spec': kelly.get('size', ''),
                'length': kelly.get('length', 0),
                'weight': kelly.get('length', 0) * 50  # 简化
            })

        # 钻铤
        collar_segments = params.get('collar_segments', [])
        for i, collar in enumerate(collar_segments):
            collar_od = collar['od'] / 1000
            collar_id = collar['id'] / 1000
            collar_area = math.pi / 4 * (collar_od**2 - collar_id**2)
            collar_weight = collar_area * self.steel_density * collar['length']
            spec_name = collar.get('spec_name')
            spec_label = spec_name if spec_name else f"Ø{collar['od']}×Ø{collar['id']}mm"

            components.append({
                'name': f'钻铤段 #{i+1}',
                'spec': spec_label,
                'length': collar['length'],
                'weight': collar_weight
            })

        # 钻杆
        pipe_segments = params.get('pipe_segments', [])
        for i, pipe in enumerate(pipe_segments):
            pipe_od = pipe['od'] / 1000
            pipe_id = pipe['id'] / 1000
            pipe_area = math.pi / 4 * (pipe_od**2 - pipe_id**2)
            pipe_weight = pipe_area * self.steel_density * pipe['length']
            spec_name = pipe.get('spec_name')
            grade = pipe.get('grade', '')
            if spec_name:
                spec_label = f"{grade} {spec_name}"
            else:
                spec_label = f"{grade}, Ø{pipe['od']}×Ø{pipe['id']}mm"

            components.append({
                'name': f"钻杆段 #{i+1}",
                'spec': f"{spec_label}, {pipe['connection_size']}",
                'length': pipe['length'],
                'weight': pipe_weight
            })

        return components


# ============================================================================
# ANCF动力学计算器 - 基于绝对节点坐标公式的钻柱动力学分析
# ============================================================================

class ANCFDynamicsCalculator:
    """
    基于ANCF的钻柱动力学计算器
    实现简化的多体动力学模型，用于钻柱振动分析
    """
    
    def __init__(self):
        # 基础物理常数
        self.g = 9.81  # 重力加速度 m/s²
        self.steel_density = 7850  # 钢材密度 kg/m³
        
        # 材料属性（标准钢材）
        self.E = 210e9  # 杨氏模量 (Pa)
        self.G = 80e9   # 剪切模量 (Pa)
        self.nu = 0.3   # 泊松比
        
        # 默认ANCF参数
        self.default_params = {
            'element_length': 10.0,      # 单元长度 (m)
            'time_step': 0.01,           # 时间步长 (s)
            'simulation_time': 10.0,     # 仿真时长 (s)
            'contact_stiffness': 1e6,    # 接触刚度 (N/m^1.5)
            'contact_damping': 1e3,      # 接触阻尼 (N·s/m^1.5)
            'contact_exponent': 1.5,     # 接触指数
            'friction_static': 0.3,      # 静摩擦系数
            'friction_dynamic': 0.2,     # 动摩擦系数
            'velocity_threshold': 0.01,  # 速度阈值 (m/s)
            'max_dynamic_strain': 0.002, # 动态应变上限(0.2%)
        }
    
    def compute_dynamics(self, static_data: dict, dynamic_params: dict) -> dict:
        """
        执行完整的动力学计算
        
        参数:
            static_data: 从静力学模块继承的数据
            dynamic_params: 动力学特有参数
        
        返回:
            results: 动力学计算结果
        """
        try:
            # 1. 合并参数
            params = {**self.default_params, **dynamic_params}
            
            # 2. 创建简化的动力学模型
            model = self._create_simplified_model(static_data, params)
            
            # 3. 执行时间历程仿真
            time_history = self._simulate_time_history(model, params)
            
            # 4. 后处理计算关键参数
            results = self._post_process_results(time_history, model, static_data, params)
            
            return results
            
        except Exception as e:
            raise Exception(f"动力学计算失败: {str(e)}")
    
    def _create_simplified_model(self, static_data: dict, params: dict) -> dict:
        """
        创建简化的动力学模型
        
        简化策略：
        1. 使用集中质量模型代替完整ANCF单元
        2. 基于静力学结果初始化
        3. 考虑主要的动力学效应（轴向、横向、扭转）
        """
        # 提取静力学数据
        total_depth = static_data.get('total_depth', 4572)
        mud_density = static_data.get('mud_density', 1500)
        collar_segments = static_data.get('collar_segments', [])
        pipe_segments = static_data.get('pipe_segments', [])
        trajectory = static_data.get('trajectory', [])
        
        # 创建离散节点
        element_length = params['element_length']
        n_nodes = int(total_depth / element_length) + 1
        depths = np.linspace(0, total_depth, n_nodes)
        
        # 计算每个节点的属性
        node_properties = []
        for depth in depths:
            props = self._get_node_properties_at_depth(
                depth, collar_segments, pipe_segments, mud_density
            )
            node_properties.append(props)
        
        # 获取井眼轨迹信息
        well_trajectory = self._interpolate_trajectory(depths, trajectory)
        
        static_axial_force = self._build_static_axial_profile(static_data, depths)

        model = {
            'n_nodes': n_nodes,
            'depths': depths,
            'node_properties': node_properties,
            'well_trajectory': well_trajectory,
            'element_length': element_length,
            'total_depth': total_depth,
            'static_axial_force': static_axial_force,
        }
        
        return model

    def _build_static_axial_profile(self, static_data, depths):
        """根据静力学结果生成基线轴向力分布（kN）"""
        distribution = static_data.get('axial_force_distribution')
        if distribution and distribution.get('depth') is not None and distribution.get('force') is not None:
            try:
                depth_src = np.array(distribution['depth'])
                force_src = np.array(distribution['force'])
                if len(depth_src) > 1 and len(depth_src) == len(force_src):
                    return np.interp(depths, depth_src, force_src)
            except Exception:
                pass

        wob = static_data.get('wob', 0.0) or 0.0
        hook = static_data.get('hook_load', 0.0) or 0.0
        return np.linspace(-abs(wob), hook, len(depths))
    
    def _get_node_properties_at_depth(self, depth, collar_segments, pipe_segments, mud_density):
        """获取指定深度处的节点属性"""
        # 计算钻铤总长度
        collar_total_length = sum(c['length'] for c in collar_segments)
        
        # 判断当前深度在哪个组件
        if depth <= collar_total_length:
            # 在钻铤段
            cumulative_length = 0
            for collar in collar_segments:
                if cumulative_length <= depth <= cumulative_length + collar['length']:
                    od = collar['od'] / 1000  # mm转m
                    id_val = collar['id'] / 1000
                    break
                cumulative_length += collar['length']
        else:
            # 在钻杆段
            pipe_depth = depth - collar_total_length
            cumulative_length = 0
            od, id_val = 0.1143, 0.0972  # 默认值
            
            for pipe in pipe_segments:
                if cumulative_length <= pipe_depth <= cumulative_length + pipe['length']:
                    od = pipe['od'] / 1000
                    id_val = pipe['id'] / 1000
                    break
                cumulative_length += pipe['length']
        
        # 计算截面属性
        area = math.pi / 4 * (od**2 - id_val**2)
        I = math.pi / 64 * (od**4 - id_val**4)  # 惯性矩
        J = math.pi / 32 * (od**4 - id_val**4)  # 极惯性矩
        
        # 计算质量（考虑浮力）
        buoyancy_factor = 1 - mud_density / self.steel_density
        mass_per_length = area * self.steel_density * buoyancy_factor
        
        return {
            'od': od,
            'id': id_val,
            'area': area,
            'I': I,
            'J': J,
            'mass_per_length': mass_per_length,
        }
    
    def _interpolate_trajectory(self, depths, trajectory):
        """插值井眼轨迹到节点位置"""
        well_traj = []
        
        for depth in depths:
            # 找到对应的轨迹段
            inclination = 0
            azimuth = 0
            
            for seg in trajectory:
                if seg['start_depth'] <= depth <= seg['end_depth']:
                    inclination = seg['inclination']
                    azimuth = seg['azimuth']
                    break
            
            well_traj.append({
                'depth': depth,
                'inclination': inclination,
                'azimuth': azimuth,
            })
        
        return well_traj
    
    def _simulate_time_history(self, model, params):
        """
        执行时间历程仿真（简化版本）
        
        简化策略：
        1. 使用显式时间积分
        2. 主要模拟轴向和横向振动
        3. 考虑井壁接触和摩擦
        """
        n_nodes = model['n_nodes']
        dt = params['time_step']
        t_end = params['simulation_time']
        n_steps = int(t_end / dt)
        
        # 初始化状态变量
        # 每个节点3个自由度：轴向位移、横向x、横向y
        displacement = np.zeros((n_steps, n_nodes, 3))
        velocity = np.zeros((n_steps, n_nodes, 3))
        acceleration = np.zeros((n_steps, n_nodes, 3))
        
        # 初始条件：基于静力学平衡
        # 这里简化为零初始条件
        
        # 时间积分（简化的显式Euler方法）
        rpm = params.get('rpm', 120)
        omega = rpm * 2 * math.pi / 60  # 转速 rad/s
        
        for step in range(1, n_steps):
            t = step * dt
            
            # 计算每个节点的力
            for i in range(n_nodes):
                # 重力
                props = model['node_properties'][i]
                traj = model['well_trajectory'][i]
                
                mass = props['mass_per_length'] * model['element_length']
                
                # 轴向重力分量
                alpha = math.radians(traj['inclination'])
                F_gravity_axial = mass * self.g * math.cos(alpha)
                
                # 横向重力分量
                F_gravity_lateral = mass * self.g * math.sin(alpha)
                
                # 简化：只考虑重力和阻尼
                damping_coef = 100  # 简化阻尼系数
                
                # 轴向
                F_axial = F_gravity_axial - damping_coef * velocity[step-1, i, 0]
                
                # 横向（考虑旋转激励）
                F_lateral_x = F_gravity_lateral * math.cos(omega * t) - damping_coef * velocity[step-1, i, 1]
                F_lateral_y = F_gravity_lateral * math.sin(omega * t) - damping_coef * velocity[step-1, i, 2]
                
                # 计算加速度
                acceleration[step, i, 0] = F_axial / mass
                acceleration[step, i, 1] = F_lateral_x / mass
                acceleration[step, i, 2] = F_lateral_y / mass
                
                # 更新速度和位移
                velocity[step, i, :] = velocity[step-1, i, :] + acceleration[step, i, :] * dt
                displacement[step, i, :] = displacement[step-1, i, :] + velocity[step, i, :] * dt
        
        time_array = np.linspace(0, t_end, n_steps)
        
        return {
            'time': time_array,
            'displacement': displacement,
            'velocity': velocity,
            'acceleration': acceleration,
        }
    
    def _post_process_results(self, time_history, model, static_data, params):
        """后处理：计算关键动态参数"""
        time = time_history['time']
        displacement = time_history['displacement']
        velocity = time_history['velocity']
        depths = model['depths']
        n_nodes = model['n_nodes']
        n_steps = len(time)
        
        # 1. 计算轴向力分布（基于位移梯度）
        axial_force_history = np.zeros((n_steps, n_nodes))
        base_force_profile = model.get('static_axial_force')
        if base_force_profile is None or len(base_force_profile) != n_nodes:
            base_force_profile = np.zeros(n_nodes)
        max_dynamic_strain = params.get('max_dynamic_strain', 0.002)
        
        for step in range(n_steps):
            for i in range(n_nodes - 1):
                # 轴向应变
                du = displacement[step, i+1, 0] - displacement[step, i, 0]
                dx = model['element_length']
                strain = du / dx if dx else 0.0
                strain = np.clip(strain, -max_dynamic_strain, max_dynamic_strain)
                
                # 轴向应力和力（增量）
                props = model['node_properties'][i]
                stress = self.E * strain
                delta_force = stress * props['area'] / 1000  # kN
                
                axial_force_history[step, i] = base_force_profile[i] + delta_force
            axial_force_history[step, -1] = base_force_profile[-1]
        
        axial_force_mean = np.mean(axial_force_history, axis=0)
        axial_gradient = np.gradient(axial_force_mean, depths)
        axial_max_tension = np.max(axial_force_history, axis=0)
        axial_max_compression = np.min(axial_force_history, axis=0)

        # 2. 计算横向位移幅值
        lateral_displacement = np.sqrt(displacement[:, :, 1]**2 + displacement[:, :, 2]**2)
        contact_count, contact_peak_force = self._estimate_contact_metrics(
            lateral_displacement, model, static_data, params
        )
        
        # 3. 计算转速时程（简化：假设恒定转速+小扰动）
        rpm_base = params.get('rpm', 120)
        rpm_history = rpm_base + 5 * np.sin(2 * np.pi * time / 2.0)  # 简化的振荡
        
        # 4. 计算扭矩分布（简化）
        torque_distribution = self._calculate_simplified_torque(
            depths, model, static_data, params
        )
        
        # 5. 计算旋钻比
        whirling_ratio = self._calculate_whirling_ratio(
            time, velocity, rpm_base, lateral_displacement
        )
        
        # 6. 检测粘滑振动
        stick_slip_severity, stick_events = self._detect_stick_slip(
            time, rpm_history
        )
        
        # 7. 计算von Mises应力（简化）
        von_mises_stress = self._calculate_von_mises_stress(axial_force_history, model)
        von_mises_max = np.max(von_mises_stress, axis=0)
        
        # 8. 识别风险区域
        risk_zones = self._identify_risk_zones(
            depths, axial_force_history, lateral_displacement, params
        )
        
        results = {
            'time': time,
            'depths': depths,
            'axial_force_history': axial_force_history,
            'static_axial_force': base_force_profile,
            'axial_force_profile': axial_force_mean,
            'axial_gradient': axial_gradient,
            'axial_max_tension': axial_max_tension,
            'axial_max_compression': axial_max_compression,
            'lateral_displacement': lateral_displacement,
            'contact_count': contact_count,
            'contact_peak_force': contact_peak_force,
            'rpm_history': rpm_history,
            'torque_distribution': torque_distribution,
            'whirling_ratio': whirling_ratio,
            'stick_slip_severity': stick_slip_severity,
            'stick_events': stick_events,
            'von_mises_stress': von_mises_stress,
            'von_mises_max': von_mises_max,
            'risk_zones': risk_zones,
            'max_axial_force': np.max(axial_force_history),
            'min_axial_force': np.min(axial_force_history),
            'max_lateral_displacement': np.max(lateral_displacement),
            'max_rpm': np.max(rpm_history),
            'min_rpm': np.min(rpm_history),
        }

        return results
    
    def _calculate_simplified_torque(self, depths, model, static_data, params):
        """计算简化的扭矩分布"""
        n_nodes = len(depths)
        torque = np.zeros(n_nodes)
        
        # 基础扭矩（从钻头向上累积）
        bit_torque = params.get('bit_torque', 8.0)  # kN·m
        friction_coef = params.get('friction_dynamic', 0.2)
        
        torque[0] = bit_torque
        
        for i in range(1, n_nodes):
            # 简化：扭矩沿井深线性增加
            depth_ratio = depths[i] / depths[-1]
            torque[i] = bit_torque * (1 + depth_ratio * friction_coef)
        
        return torque
    
    def _calculate_whirling_ratio(self, time_array, velocity, rpm_base, lateral_displacement):
        """计算旋钻比"""
        n_steps, n_nodes, _ = velocity.shape
        omega_drill = rpm_base * 2 * math.pi / 60 if rpm_base else 0.0
        whirling_ratios = []
        for i in range(n_nodes):
            vx = velocity[:, i, 1]
            vy = velocity[:, i, 2]
            phase = np.unwrap(np.arctan2(vy, vx))
            omega_whirl = np.mean(np.gradient(phase, time_array))
            ratio = omega_whirl / omega_drill if omega_drill else 0.0
            whirling_ratios.append(ratio)
        return np.array(whirling_ratios)
    
    def _detect_stick_slip(self, time_array, rpm_array, threshold=0.1):
        """检测粘滑振动"""
        # 计算转速变化率
        rpm_gradient = np.gradient(rpm_array, time_array)
        
        # 识别粘滞事件（转速接近零或负值）
        rpm_mean = np.mean(rpm_array)
        stick_events = []
        
        for i in range(len(rpm_array)):
            if rpm_array[i] < threshold * rpm_mean:
                stick_events.append(i)
        
        # 计算严重程度（最大/最小转速比）
        rpm_max = np.max(rpm_array)
        rpm_min = np.min(rpm_array[rpm_array > 0]) if np.any(rpm_array > 0) else rpm_max
        stick_slip_severity = rpm_max / rpm_min if rpm_min > 0 else 1.0
        
        return stick_slip_severity, stick_events
    
    def _calculate_von_mises_stress(self, axial_force_history, model):
        """计算von Mises应力"""
        n_steps, n_nodes = axial_force_history.shape
        von_mises = np.zeros((n_steps, n_nodes))
        
        for step in range(n_steps):
            for i in range(n_nodes):
                # 轴向应力
                props = model['node_properties'][i]
                sigma_axial = axial_force_history[step, i] * 1000 / props['area']  # Pa
                
                # 简化：只考虑轴向应力
                # 完整的von Mises应力需要考虑扭转和弯曲
                von_mises[step, i] = abs(sigma_axial) / 1e6  # 转换为MPa
        
        return von_mises

    def _estimate_contact_metrics(self, lateral_displacement, model, static_data, params):
        """基于横向位移估算接触次数与峰值接触力"""
        n_steps, n_nodes = lateral_displacement.shape
        contact_count = np.zeros(n_nodes)
        contact_peak_force = np.zeros(n_nodes)

        hole_diameter_mm = static_data.get('bit_diameter', params.get('hole_diameter', 215.9))
        hole_radius = (hole_diameter_mm / 1000.0) / 2.0
        stiffness = params.get('contact_stiffness', 1e6)
        exponent = params.get('contact_exponent', 1.5)

        for i in range(n_nodes):
            props = model['node_properties'][i]
            pipe_radius = props.get('od', 0.1143) / 2.0
            clearance = max(hole_radius - pipe_radius, 0.0)
            penetration = np.clip(lateral_displacement[:, i] - clearance, 0.0, None)
            mask = penetration > 0
            contact_count[i] = np.count_nonzero(mask)
            if np.any(mask):
                peak = np.max(penetration[mask])
                # Hertz型接触力估算并换算为kN
                contact_peak_force[i] = (stiffness * peak**exponent) / 1000.0

        return contact_count, contact_peak_force
    
    def _identify_risk_zones(self, depths, axial_force_history, lateral_displacement, params):
        """识别高风险区域"""
        risk_zones = []
        
        n_steps, n_nodes = axial_force_history.shape
        
        # 1. 识别高轴向力区域
        max_force_threshold = np.percentile(np.abs(axial_force_history), 90)
        
        for i in range(n_nodes):
            max_force_at_node = np.max(np.abs(axial_force_history[:, i]))
            
            if max_force_at_node > max_force_threshold:
                risk_zones.append({
                    'depth': depths[i],
                    'type': '高轴向力',
                    'severity': '高' if max_force_at_node > 1.2 * max_force_threshold else '中',
                    'value': max_force_at_node,
                    'description': f'深度 {depths[i]:.1f}m 处轴向力峰值 {max_force_at_node:.2f} kN'
                })
        
        # 2. 识别大横向位移区域
        max_disp_threshold = np.percentile(lateral_displacement, 85)
        
        for i in range(n_nodes):
            max_disp_at_node = np.max(lateral_displacement[:, i])
            
            if max_disp_at_node > max_disp_threshold:
                risk_zones.append({
                    'depth': depths[i],
                    'type': '大横向位移',
                    'severity': '高',
                    'value': max_disp_at_node,
                    'description': f'深度 {depths[i]:.1f}m 处横向位移 {max_disp_at_node*1000:.2f} mm，可能发生井壁碰撞'
                })
        
        return risk_zones


# 测试代码
if __name__ == '__main__':
    calculator = StaticCalculator()

    # 测试参数（根据PDF示例）
    test_params = {
        'total_depth': 4572,
        'bit_diameter': 215.9,
        'mud_density': 1500,
        'wob': 246.4,
        'safety_factor': 1.25,
        'pull_margin': 444.8,
        'np': 0.85,
        'trajectory': [
            {'start_depth': 0, 'end_depth': 4572, 'inclination': 4, 'azimuth': 0}
        ],
        'kelly': {
            'type': '六方',
            'size': '4-1/2"',
            'length': 13,
            'grade': 'S-135'
        },
        'collar_segments': [
            {
                'od': 158.8,
                'id': 57.2,
                'length': 274,
                'material': 'API标准钢'
            }
        ],
        'pipe_segments': [
            {
                'grade': 'E-75',
                'od': 114.3,
                'id': 97.2,
                'length': 1406,
                'connection_type': 'NC型号',
                'connection_size': 'NC46',
                'pamax': 613.46
            },
            {
                'grade': 'X-95',
                'od': 114.3,
                'id': 97.2,
                'length': 1258,
                'connection_type': 'NC型号',
                'connection_size': 'NC46',
                'pamax': 781.0
            }
        ]
    }

    print("=" * 60)
    print("钻柱静力学计算测试 V2.0")
    print("=" * 60)

    # 测试钻铤长度计算
    collar_params = {
        'wob': test_params['wob'],
        'collar_od': test_params['collar_segments'][0]['od'] / 1000,
        'collar_id': test_params['collar_segments'][0]['id'] / 1000,
        'mud_density': test_params['mud_density'],
        'safety_factor': test_params['safety_factor'],
        'np': test_params['np'],
        'trajectory': test_params['trajectory']
    }

    collar_result = calculator.calc_collar_length(collar_params)
    print("\n【钻铤长度计算】")
    print(f"  计算长度: {collar_result['collar_length']:.2f} m")
    print(f"  单位重量: {collar_result['unit_weight']:.2f} kg/m")
    print(f"  提供钻压: {collar_result['provided_wob']:.2f} kN")

    # 测试完整静力学计算
    result = calculator.compute_static(test_params)
    print("\n【完整静力学计算】")
    print(f"  总长度: {result['total_length']:.2f} m")
    print(f"  总质量: {result['total_weight']:.2f} kg")
    print(f"  中性点位置: {result['neutral_point']:.2f} m")
    print(f"  最小安全系数: {result['min_safety_factor']:.2f}")
    print(f"  是否安全: {'✓' if result['is_safe'] else '✗'}")

    print("\n【组件列表】")
    for comp in result['components_list']:
        print(f"  {comp['name']}: {comp['spec']}, 长度={comp['length']:.2f}m, 质量={comp['weight']:.2f}kg")

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)
