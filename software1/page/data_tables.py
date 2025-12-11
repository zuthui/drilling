# -*- coding: utf-8 -*-
"""
数据字典：套管、钻铤、钻杆、卡瓦设计系数

来源说明：
- 套管 / 接箍外径：根据 API 5CT 常见规格和《石油工程设计》常用组合整理
- 钻铤、钻杆规格：选取现场常用规格，单位、尺寸均转为公制
- 卡瓦设计系数：参考《石油钻井工程》关于卡瓦承载表，将设计系数离散到尺寸区间

所有数据均可在后续版本中扩充，这里只列出典型井眼/参数以支撑静力学校核流程。
"""
from dataclasses import dataclass
from typing import List, Tuple


@dataclass(frozen=True)
class CasingSpec:
    name: str
    bit_range_mm: Tuple[float, float]
    casing_od_mm: float
    drift_id_mm: float
    coupling_od_mm: float
    coupling_clearance_mm: float
    drift_clearance_mm: float


CASING_LIBRARY: List[CasingSpec] = [
    # hole 17-1/2"
    CasingSpec(
        name='13-3/8" BTC 68ppf',
        bit_range_mm=(406.0, 470.0),
        casing_od_mm=339.7,
        drift_id_mm=314.5,
        coupling_od_mm=396.9,
        coupling_clearance_mm=12.7,
        drift_clearance_mm=6.0
    ),
    # hole 12-1/4"
    CasingSpec(
        name='9-5/8" BTC 53.5ppf',
        bit_range_mm=(286.0, 330.0),
        casing_od_mm=244.5,
        drift_id_mm=222.3,
        coupling_od_mm=292.1,
        coupling_clearance_mm=11.0,
        drift_clearance_mm=5.0
    ),
    # hole 8-1/2"
    CasingSpec(
        name='7" BTC 29ppf',
        bit_range_mm=(200.0, 230.0),
        casing_od_mm=177.8,
        drift_id_mm=154.8,
        coupling_od_mm=215.9,
        coupling_clearance_mm=10.0,
        drift_clearance_mm=4.5
    ),
    # hole 6-3/4"
    CasingSpec(
        name='5" LTC 23ppf',
        bit_range_mm=(160.0, 190.0),
        casing_od_mm=127.0,
        drift_id_mm=112.8,
        coupling_od_mm=152.4,
        coupling_clearance_mm=8.0,
        drift_clearance_mm=3.5
    ),
]


@dataclass(frozen=True)
class DrillCollarSpec:
    name: str
    od_mm: float
    id_mm: float


DRILL_COLLAR_LIBRARY: List[DrillCollarSpec] = [
    DrillCollarSpec(name='9-1/2"×3-1/8" (241×79mm)', od_mm=241.3, id_mm=79.4),
    DrillCollarSpec(name='8"×3" (203×76mm)', od_mm=203.2, id_mm=76.2),
    DrillCollarSpec(name='7"×2-13/16" (178×71mm)', od_mm=177.8, id_mm=71.4),
    DrillCollarSpec(name='6-1/2"×2-1/2" (165×64mm)', od_mm=165.1, id_mm=63.5),
    DrillCollarSpec(name='6-1/4"×2-1/4" (159×57mm)', od_mm=158.8, id_mm=57.2),
    DrillCollarSpec(name='5-1/2"×2-1/4" (140×57mm)', od_mm=139.7, id_mm=57.2),
]


@dataclass(frozen=True)
class DrillPipeSpec:
    name: str
    od_mm: float
    id_mm: float
    unit_weight_kg_m: float
    connection_type: str
    connection_size: str


DRILL_PIPE_LIBRARY: List[DrillPipeSpec] = [
    DrillPipeSpec(
        name='5" FH 19.5ppf Range2',
        od_mm=127.0,
        id_mm=108.6,
        unit_weight_kg_m=29.0,
        connection_type='NC型号',
        connection_size='NC50'
    ),
    DrillPipeSpec(
        name='5" FH 25.6ppf Range2',
        od_mm=127.0,
        id_mm=101.6,
        unit_weight_kg_m=38.1,
        connection_type='NC型号',
        connection_size='NC50'
    ),
    DrillPipeSpec(
        name='5-1/2" FH 21.9ppf Range2',
        od_mm=139.7,
        id_mm=120.7,
        unit_weight_kg_m=32.6,
        connection_type='NC型号',
        connection_size='NC56'
    ),
    DrillPipeSpec(
        name='4-1/2" FH 16.6ppf Range2',
        od_mm=114.3,
        id_mm=99.7,
        unit_weight_kg_m=24.7,
        connection_type='NC型号',
        connection_size='NC46'
    ),
    DrillPipeSpec(
        name='3-1/2" FH 13.3ppf Range2',
        od_mm=88.9,
        id_mm=77.8,
        unit_weight_kg_m=19.8,
        connection_type='NC型号',
        connection_size='NC38'
    ),
]


SLIP_TYPES = [
    "常规卡瓦 (SDML/SDXL)",
    "加强卡瓦 (HDS/HDS-R)",
    "重载卡瓦 (CMS-XL)"
]


SLIP_DESIGN_FACTORS = {
    "常规卡瓦 (SDML/SDXL)": [
        (0, 101.6, 1.70),
        (101.6, 127.0, 1.65),
        (127.0, 177.8, 1.60),
    ],
    "加强卡瓦 (HDS/HDS-R)": [
        (0, 101.6, 1.60),
        (101.6, 127.0, 1.55),
        (127.0, 177.8, 1.50),
    ],
    "重载卡瓦 (CMS-XL)": [
        (0, 127.0, 1.55),
        (127.0, 177.8, 1.45),
        (177.8, 203.2, 1.40),
    ],
}

