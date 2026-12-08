from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.shared import Cm, Pt, RGBColor


OUT = Path(__file__).parent / "output" / "AI商机管理平台建设及应用情况汇报.docx"


def set_font(run, size=11, bold=False, color=None):
    run.font.name = "Arial Unicode MS"
    r_pr = run._element.get_or_add_rPr()
    r_pr.rFonts.set(qn("w:eastAsia"), "Arial Unicode MS")
    hint = OxmlElement("w:lang")
    hint.set(qn("w:eastAsia"), "zh-CN")
    r_pr.append(hint)
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(*(color or (38, 49, 65)))


def paragraph(doc, text, *, first_line=True, spacing=8):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.space_after = Pt(spacing)
    if first_line:
        p.paragraph_format.first_line_indent = Cm(0.75)
    set_font(p.add_run(text))
    return p


def heading(doc, text):
    p = doc.add_paragraph(style="Heading 1")
    p.paragraph_format.space_before = Pt(11)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    set_font(p.add_run(text), 12.5, True, (24, 57, 92))


def labeled(doc, label, body):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.1)
    p.paragraph_format.line_spacing = 1.35
    p.paragraph_format.space_after = Pt(7)
    set_font(p.add_run(label), 11, True)
    set_font(p.add_run(body))


doc = Document()
section = doc.sections[0]
section.top_margin = Cm(2.25)
section.bottom_margin = Cm(2.15)
section.left_margin = Cm(2.45)
section.right_margin = Cm(2.45)

normal = doc.styles["Normal"]
normal.font.name = "Arial Unicode MS"
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial Unicode MS")
normal.font.size = Pt(11)

title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
title.paragraph_format.space_after = Pt(15)
set_font(title.add_run("AI商机管理平台建设及应用情况汇报"), 18, True, (20, 39, 64))

paragraph(
    doc,
    "围绕AI业务商机分散填报、过程跟进不易汇总、资料难以复用等实际需求，"
    "我们建设了AI商机管理平台。平台以商机台账为主线，将区县和网格填报、每周进展、"
    "拜访反馈及市公司督办集中到同一入口，便于持续掌握商机变化和推进情况。",
)

heading(doc, "一  建设定位")
paragraph(
    doc,
    "平台面向七个区县和战客中心，按市公司、区县、网格三级设置使用权限。"
    "市公司可查看全量商机，区县管理员查看本区县商机，网格账号查看本网格商机。"
    "各级人员在各自权限范围内填报和维护数据，减少重复汇总，明确商机归属。",
)

heading(doc, "二  已实现的主要功能")
labeled(
    doc,
    "商机全过程记录。",
    "支持新建商机，登记客户需求、预计金额、所属区县和网格、支撑单位等信息；"
    "按周填报进展、下步计划和需市公司协调事项，并随时补充拜访情况。"
    "商机状态、失效原因和历史修改记录可追溯，失效商机保留在库中但不计入有效商机统计。",
)
labeled(
    doc,
    "管理看板与督办。",
    "工作台展示本周新增商机的数量、金额及区县分布，汇总各区县有效商机和更新情况；"
    "商机台账可筛选本周未更新明细，对连续两周未更新的商机作醒目标识。"
    "管理人员可直接查看明细、导出数据，及时安排跟进。",
)
labeled(
    doc,
    "分级账号与数据留痕。",
    "市公司和区县管理员可按权限维护账号；网格账号首次登录需修改初始密码。"
    "商机、每周进展和拜访记录保留修改历史，误删商机可通过回收站恢复。",
)
labeled(
    doc,
    "业务资料集中展示。",
    "平台设有AI标准产品、优秀案例展示、生态伙伴库和AI产品经理培训入口。"
    "产品信息、案例介绍及伙伴能力等资料可供内部查询，为商机交流和方案准备提供参考。",
)

heading(doc, "三  应用价值")
paragraph(
    doc,
    "平台将商机数量与推进质量放在一起看：既能掌握新增商机及预计金额，也能发现未按周更新、"
    "需要协调的具体事项。对区县的展示侧重有效商机、更新完成情况和预计金额，避免只按数量比较。"
    "同时，统一的历史记录和资料库有助于交接、复盘与经验复用。"
    "上述价值主要体现在管理方式和信息透明度上，实际效率提升仍需结合持续使用情况评估。",
)

heading(doc, "四  下一步工作")
paragraph(
    doc,
    "下一步重点推动区县和网格按周更新，完善必填信息与数据核对，确保看板反映真实业务状态；"
    "根据使用反馈继续优化手机端填报和筛选体验。待数据积累和管理规则稳定后，"
    "再评估引入进展摘要、风险提示等AI辅助能力，并同步做好权限与数据安全审查。",
    spacing=0,
)

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print(OUT)
