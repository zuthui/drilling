#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
ANCF 动力学计算冒烟测试
验证 page.core.ANCFDynamicsCalculator.compute_dynamics 是否能返回完整结果且各数组维度一致
不依赖 GUI，便于快速排查计算与绘图数据结构问题
"""

import sys
import traceback

sys.path.append(".")

from page.core import ANCFDynamicsCalculator

def build_static_data():
    # 复用 core.py 结尾测试参数的结构，确保包含 compute_dynamics 所需键
    return {
        'total_depth': 4572,
        'bit_diameter': 215.9,
        'mud_density': 1500,   # kg/m^3
        'wob': 246.4,          # kN (未直接用到，但与整体场景一致)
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

def build_dynamic_params():
    return {
        'rpm': 120,
        'bit_torque': 8.0,   # kN·m
        'friction_static': 0.3,
        'friction_dynamic': 0.2,
        'element_length': 10.0,     # m
        'time_step': 0.01,          # s
        'simulation_time': 2.0,     # s（缩短以加快测试）
        'contact_stiffness': 1e6,
        'contact_damping': 1e3,
        'contact_exponent': 1.5,
    }

def main():
    try:
        static_data = build_static_data()
        dyn_params = build_dynamic_params()

        calc = ANCFDynamicsCalculator()
        results = calc.compute_dynamics(static_data, dyn_params)

        # 关键键检查
        expected_keys = [
            'time', 'depths', 'axial_force_history', 'lateral_displacement',
            'rpm_history', 'torque_distribution', 'whirling_ratio',
            'stick_slip_severity', 'stick_events', 'von_mises_stress', 'risk_zones',
            'max_axial_force', 'min_axial_force', 'max_lateral_displacement', 'max_rpm', 'min_rpm'
        ]
        missing = [k for k in expected_keys if k not in results]
        if missing:
            print("[✗] 结果缺少关键字段:", missing)
            return 2

        time = results['time']
        depths = results['depths']
        n_steps = len(time)
        n_nodes = len(depths)

        # 形状检查
        af = results['axial_force_history']
        lat = results['lateral_displacement']
        vm = results['von_mises_stress']
        rpm_hist = results['rpm_history']
        tq = results['torque_distribution']

        problems = []
        if af.shape != (n_steps, n_nodes):
            problems.append(f"axial_force_history 形状异常: {af.shape} != ({n_steps}, {n_nodes})")
        if lat.shape != (n_steps, n_nodes):
            problems.append(f"lateral_displacement 形状异常: {lat.shape} != ({n_steps}, {n_nodes})")
        if vm.shape != (n_steps, n_nodes):
            problems.append(f"von_mises_stress 形状异常: {vm.shape} != ({n_steps}, {n_nodes})")
        if len(rpm_hist) != n_steps:
            problems.append(f"rpm_history 长度异常: {len(rpm_hist)} != {n_steps}")
        if len(tq) != n_nodes:
            problems.append(f"torque_distribution 长度异常: {len(tq)} != {n_nodes}")

        if problems:
            print("[✗] 维度/长度检查失败：")
            for p in problems:
                print("   -", p)
            return 3

        # 打印统计信息
        print("=== ANCF 冒烟测试通过 ===")
        print(f"- 时间步数: {n_steps}")
        print(f"- 节点数:   {n_nodes}")
        print(f"- 扭矩范围: {tq.min():.3f} ~ {tq.max():.3f} kN·m")
        print(f"- 粘滑严重度: {results['stick_slip_severity']:.2f}")
        print(f"- 风险点数量: {len(results.get('risk_zones', []))}")
        print(f"- 最大横向位移: {results['max_lateral_displacement']*1000:.2f} mm")
        print(f"- 最大/最小转速: {results['max_rpm']:.1f} / {results['min_rpm']:.1f} rpm")
        return 0

    except Exception as e:
        print("[✗] 运行异常:", str(e))
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    sys.exit(main())
