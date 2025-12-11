"""
| 阶段       | 模块名称                  | 用户输入 / 选择项                                                                                                                                | 显示 / 输出                                                                                            | 注意要素 / 校验                                                                                                                |
| -------- | --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------ |
| **第一阶段** | **材料选择 / 材料库管理**      | - 预设材料列表（例如 API 标准材质如 S-135, G-105 等）<br> - 用户自定义材料（名称、屈服强度 σ_y、弹性模量 E、泊松比 ν、密度、疲劳极限等）<br> - 材料属性查看、对比、搜索功能<br> - 材料导入 / 导出（Excel / JSON） | - 当前选中材料的参数概览<br> - 历史已选材料对比表                                                                      | - 输入校验（例如屈服强度不能为空 / 必须为正数）<br> - 材料单位制切换（MPa / psi 等）<br> - 提示材料属性不合理（如 σ_y 太低，可能导致校核失败）<br> - “确认 / 提交”按钮，用于锁定材料并进入下一阶段 |
| **第二阶段** | **摩阻 & 扭矩 计算 / 分析**   | - 井深 / 井径 / 井斜角 / 井眼轨迹（若简化可为段落输入）<br> - 摩阻系数 / 粘滑模型参数<br> - 转速 / 扭矩起始值 / 边界条件<br> - 是否考虑流体粘性摩阻 / 动摩阻模型选项                                  | - 摩阻力沿井深分布曲线<br> - 扭矩沿井深分布曲线<br> - 表格显示每个深度点：T(z), F_drag(z)<br> - 分段统计 / 区域高风险点标识                 | - 校验输入（如深度正数、角度合法）<br> - 若输入变更需重新计算提示<br> - 允许用户调整扭矩 / 摩阻模型参数并重新生成结果<br> - “确认 / 下一步”按钮，用于把摩阻 / 扭矩结果提交给强度模块              |
| **第三阶段** | **钻柱强度 / 动载 校核 & 设计** | - 选定材料（继承自阶段一）<br> - 承受载荷条件（拉伸载荷 / 压载 / 额外载荷）<br> - 动载 / 疲劳分析设定（如循环次数、应力幅、载荷谱）<br> - 安全系数设定 / 校核标准选择                                      | - 轴向应力曲线、扭转载荷对应应力曲线、等效应力 / 安全系数曲线<br> - 异常区域高亮 / 警告提示（如某深度点超出屈服强度）<br> - 结果表格汇总（最大应力、最小安全系数、关键深度点） | - 如果设计失败 / 校核不通过，提示原因与建议调整方向<br> - 用户可以调整参数重新计算<br> - “确认 / 生成报告”按钮，跳转到输出结果页面或报告模块                                       |
| **第四阶段** | **图表展示 + 报表导出**       | - 选择导出格式（Word / PDF / Excel / 图片）<br> - 报告标题 / 作者 / 日期等元信息填写<br> - 可选择导出哪些图表 / 哪些表格                                                       | - 预览报告或图表样式<br> - 显示导出进度 / 成功 / 失败提示                                                               | - 校验报告路径 / 文件名合法性<br> - 若数据尚未提交或计算未完成，则禁用导出按钮<br> - 导出完成提示用户打开或跳转到文件 <br> - 保存项目 / 日志信息                                  |
  | 界面说明文档简洁；设计说明书集中在 核心算法与模块功能，不写太多细枝末节     | **2 人·天** |

"""
import os

from PyQt6.QtCore import QUrl
from PyQt6.QtWidgets import QApplication, QMainWindow, QMessageBox,QMenu
from PyQt6.QtGui import QAction
from PyQt6.QtCore import QUrl  # QUrl 在 QtCore 中
from PyQt6.QtGui import QDesktopServices  # ✅ QDesktopServices 在 QtGui

from page.material import PageMaterial
from ui_py.main import Ui_MainWindow
from page.report import PageReport
from page.torque import PageTorque
from page.string import PageString
import sys

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.ui = Ui_MainWindow()
        self.ui.setupUi(self)

        # 实例化子页面
        self.page_material = PageMaterial()
        self.page_report = PageReport()
        self.page_torque = PageTorque()
        self.page_string = PageString()

        # 子页面添加
        self.ui.stackedWidget.addWidget(self.page_material)
        self.ui.stackedWidget.addWidget(self.page_report)
        self.ui.stackedWidget.addWidget(self.page_torque)
        self.ui.stackedWidget.addWidget(self.page_string)

        # 绑定导航栏
        self.ui.btn_material.clicked.connect(
            lambda: self.ui.stackedWidget.setCurrentWidget(self.page_material)
        )
        self.ui.btn_report.clicked.connect(
            lambda: self.ui.stackedWidget.setCurrentWidget(self.page_report)
        )
        self.ui.btn_torque.clicked.connect(
            lambda: self.ui.stackedWidget.setCurrentWidget(self.page_torque)
        )
        self.ui.btn_string.clicked.connect(
            lambda: self.ui.stackedWidget.setCurrentWidget(self.page_string)
        )
        self.setup_toolbutton_actions()
        # 接受子页面的信号
        # 静力学完成后将结果传入动力学页
        self.page_material.static_completed.connect(self.on_static_result_ready)
        # 可选：参数更新时也同步（便于预填）
        self.page_material.parameter_updated.connect(self.on_static_result_ready)
        # 动力学完成后结果传入强度校核页并切换
        self.page_torque.torque_completed.connect(self.on_torque_completed)

        # 菜单栏动作绑定
    def setup_toolbutton_actions(self):
        menu_file = QMenu(self)
        act_open = QAction('打开', self)
        act_save = QAction('保存', self)
        menu_file.addAction(act_open)
        menu_file.addAction(act_save)
        menu_file.addSeparator()

        # 工具栏菜单
        menu_file_1 = QMenu(self)
        act_change = QAction('进制转换', self)
        act_clear = QAction('清除', self)
        menu_file_1.addAction(act_change)
        menu_file_1.addAction(act_clear)
        menu_file_1.addSeparator()
        # 帮助栏菜单
        menu_file_2  = QMenu(self)
        act_help = QAction('关于', self)
        menu_file_2.addAction(act_help)

  
        # 给按钮设置菜单
        self.ui.tool_file.setMenu(menu_file)
        self.ui.tool_tool.setMenu(menu_file_1)
        self.ui.tool_help.setMenu(menu_file_2)

        # 设置popup模式
        self.ui.tool_file.setPopupMode(self.ui.tool_file.ToolButtonPopupMode.InstantPopup)
        self.ui.tool_tool.setPopupMode(self.ui.tool_tool.ToolButtonPopupMode.InstantPopup)
        self.ui.tool_help.setPopupMode(self.ui.tool_help.ToolButtonPopupMode.InstantPopup)

        # 连接动作
        act_open.triggered.connect(self.on_open)
        act_save.triggered.connect(self.on_save)
        act_change.triggered.connect(self.on_change)
        act_clear.triggered.connect(self.on_clear)
        act_help.triggered.connect(self.on_help)

        # 槽函数
        self.ui.tool_exit.clicked.connect(self.action_exit)


    def action_exit(self):
        reply = QMessageBox.information(self, '提示', '确定要退出吗？')
        if reply == QMessageBox.StandardButton.Ok:
            QApplication.quit()

    def on_open(self):
            print("打开文件")

    def on_save(self):
            print("保存文件")

    def on_change(self):
            print("进制转换")

    def on_clear(self):
            print("清除")

    def on_static_result_ready(self , result: dict):
        """接收静力学结果并传给动力学模块，然后切换到动力学页"""
        try:
            # 合并静力学输入与输出，确保ANCF具备必须字段
            # current_data 包含 total_depth/bit_diameter/mud_density/trajectory/collar_segments/pipe_segments 等
            static_full = {}
            try:
                static_full = {**getattr(self.page_material, "current_data", {}), **(result or {})}
            except Exception:
                static_full = result or {}

            # 将静力学结果传入动力学页面
            self.page_torque.update_from_static(static_full)

            # 自动切换到动力学分析页面
            self.ui.stackedWidget.setCurrentWidget(self.page_torque)
        except Exception as e:
            QMessageBox.warning(self, "数据传递错误", f"静力学结果传递失败：{str(e)}")

    def on_torque_completed(self, result: dict):
        try:
            # 接收动力学结果并切换到强度校核页面
            self.page_string.update_from_data(result)
            self.page_report.update_from_data(result)
            self.ui.stackedWidget.setCurrentWidget(self.page_string)
        except Exception as e:
            QMessageBox.warning(self, "跳转错误", f"动力学结果传递到强度校核失败：{str(e)}")

    def on_help(self):
        help_file_name = "README.md"  # <-- 修改为你的实际文件名
        # 获取当前脚本所在目录 (更稳健)
        # current_dir = os.path.dirname(os.path.abspath(__file__))
        # help_file_path = os.path.join(current_dir, help_file_name)

        # 或者使用相对路径 (假设文件在项目根目录或与 main.py 同级)
        help_file_path = help_file_name

        # 2. (可选) 检查文件是否存在
        if not os.path.exists(help_file_path):
            QMessageBox.warning(
                self,
                "文件未找到",
                f"找不到帮助文档: {help_file_path}\n请确认文件是否存在。"
            )
            return  # 如果文件不存在，则不继续

        # 3. 使用系统默认程序打开文件
        #    QUrl.fromLocalFile 用于正确处理本地文件路径，尤其是包含空格或特殊字符的情况
        url = QUrl.fromLocalFile(os.path.abspath(help_file_path))
        success = QDesktopServices.openUrl(url)

        # 4. 检查打开是否成功
        if not success:
            QMessageBox.warning(
                self,
                "打开失败",
                f"无法打开帮助文档: {help_file_path}\n请检查文件关联或手动打开。"
            )


if __name__ == '__main__':
    app = QApplication(sys.argv)
    window = MainWindow()
    window.setWindowTitle('software')
    window.show()
    sys.exit(app.exec())
