"""Build the judge-facing AI opportunity platform submission guide.

The test password is supplied only at runtime via COMPETITION_TEST_PASSWORD.
"""

from __future__ import annotations

import os
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor


OUTPUT = Path(__file__).parent / "output" / "AI商机管理平台参赛作品说明文档.docx"
URL = "https://czyd.online/login"
PASSWORD = os.environ["COMPETITION_TEST_PASSWORD"]

NAVY = RGBColor(20, 46, 83)
BLUE = RGBColor(22, 93, 255)
BODY = RGBColor(37, 51, 70)
MUTED = RGBColor(91, 107, 129)
BORDER = "D9D9D9"
PALE = "F3F7FD"


def set_font(run, size=None, bold=None, color=None):
    run.font.name = "Arial Unicode MS"
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.rFonts
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    for key, value in (("ascii", "Arial Unicode MS"), ("hAnsi", "Arial Unicode MS"), ("eastAsia", "Arial Unicode MS")):
        fonts.set(qn(f"w:{key}"), value)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def set_cell_fill(cell, color):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), color)


def set_cell_borders(cell):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right"):
        tag = qn(f"w:{edge}")
        node = borders.find(tag)
        if node is None:
            node = OxmlElement(f"w:{edge}")
            borders.append(node)
        node.set(qn("w:val"), "single")
        node.set(qn("w:sz"), "4")
        node.set(qn("w:color"), BORDER)


def set_cell_margin(cell, top=95, start=110, bottom=95, end=110):
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    margins = tc_pr.first_child_found_in("w:tcMar")
    if margins is None:
        margins = OxmlElement("w:tcMar")
        tc_pr.append(margins)
    for side, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        element = margins.find(qn(f"w:{side}"))
        if element is None:
            element = OxmlElement(f"w:{side}")
            margins.append(element)
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")


def table(doc, headers, rows, widths, font_size=9.4):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    header_props = t.rows[0]._tr.get_or_add_trPr()
    header_props.append(OxmlElement("w:tblHeader"))
    for col, width in zip(t.columns, widths):
        col.width = Inches(width)
    for i, heading in enumerate(headers):
        c = t.rows[0].cells[i]
        c.width = Inches(widths[i])
        c.text = heading
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
        set_cell_fill(c, "203F6D")
        set_cell_borders(c)
        set_cell_margin(c, top=115, bottom=115)
        for p in c.paragraphs:
            p.paragraph_format.space_after = Pt(0)
            for run in p.runs:
                set_font(run, size=font_size, bold=True, color=RGBColor(255, 255, 255))
    for row_i, values in enumerate(rows):
        row = t.add_row()
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        cells = row.cells
        for col_i, value in enumerate(values):
            c = cells[col_i]
            c.width = Inches(widths[col_i])
            c.text = str(value)
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            set_cell_borders(c)
            set_cell_margin(c)
            if row_i % 2:
                set_cell_fill(c, PALE)
            for p in c.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.14
                for run in p.runs:
                    set_font(run, size=font_size, color=BODY)
    doc.add_paragraph().paragraph_format.space_after = Pt(1)
    return t


def add_hyperlink(paragraph, text, url):
    part = paragraph.part
    rid = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    props = OxmlElement("w:rPr")
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "165DFF")
    props.append(color)
    run.append(props)
    text_node = OxmlElement("w:t")
    text_node.text = text
    run.append(text_node)
    hyperlink.append(run)
    paragraph._p.append(hyperlink)


def paragraph(doc, text="", *, lead=None, style=None):
    p = doc.add_paragraph(style=style)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.line_spacing = 1.24
    if lead:
        r = p.add_run(lead)
        set_font(r, size=10.4, bold=True, color=BODY)
    r = p.add_run(text)
    set_font(r, size=10.4, color=BODY)
    return p


LIST_COUNTER = 0


def numbered(doc, label, body):
    global LIST_COUNTER
    LIST_COUNTER += 1
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.28)
    p.paragraph_format.first_line_indent = Inches(-0.25)
    p.paragraph_format.space_after = Pt(5)
    p.paragraph_format.line_spacing = 1.18
    n = p.add_run(f"{LIST_COUNTER}. ")
    set_font(n, size=10.2, bold=True, color=BLUE)
    a = p.add_run(label)
    set_font(a, size=10.2, bold=True, color=BODY)
    b = p.add_run(body)
    set_font(b, size=10.2, color=BODY)


def heading(doc, title):
    global LIST_COUNTER
    LIST_COUNTER = 0
    p = doc.add_paragraph(title, style="Heading 1")
    p.paragraph_format.keep_with_next = True
    return p


doc = Document()
sec = doc.sections[0]
sec.page_width = Inches(8.5)
sec.page_height = Inches(11)
sec.top_margin = Inches(0.72)
sec.bottom_margin = Inches(0.67)
sec.left_margin = Inches(0.79)
sec.right_margin = Inches(0.79)

styles = doc.styles
normal = styles["Normal"]
normal.font.name = "Arial Unicode MS"
normal.font.size = Pt(10.4)
normal.font.color.rgb = BODY
normal.paragraph_format.line_spacing = 1.24
normal.paragraph_format.space_after = Pt(6)

title_style = styles["Title"]
title_style.font.name = "Arial Unicode MS"
title_style.font.size = Pt(21)
title_style.font.bold = True
title_style.font.color.rgb = RGBColor(0, 0, 0)
title_style.paragraph_format.space_after = Pt(8)

heading_style = styles["Heading 1"]
heading_style.font.name = "Arial Unicode MS"
heading_style.font.size = Pt(13.4)
heading_style.font.bold = True
heading_style.font.color.rgb = RGBColor(0, 0, 0)
heading_style.paragraph_format.space_before = Pt(13)
heading_style.paragraph_format.space_after = Pt(6)

# The bundled Word Title style can inherit a blue bottom rule. Explicitly clear it.
title_ppr = title_style.element.get_or_add_pPr()
title_borders = title_ppr.find(qn("w:pBdr"))
if title_borders is not None:
    title_ppr.remove(title_borders)
title_borders = OxmlElement("w:pBdr")
title_bottom = OxmlElement("w:bottom")
title_bottom.set(qn("w:val"), "nil")
title_borders.append(title_bottom)
title_ppr.append(title_borders)

doc.core_properties.title = "AI商机管理平台参赛作品说明文档"
doc.core_properties.subject = "AI Agent应用技能大赛工具类作品说明"
doc.core_properties.author = ""
doc.core_properties.keywords = "AI商机管理平台 商机管理 工具类"

p = doc.add_paragraph(style="Title")
p.add_run("AI商机管理平台参赛作品说明文档")
p = doc.add_paragraph()
p.paragraph_format.space_after = Pt(13)
r = p.add_run("AI Agent应用技能大赛  工具类作品")
set_font(r, size=10.5, color=MUTED)

paragraph(
    doc,
    "本作品是一套可独立访问的网页平台，服务于市公司、区县和网格三级AI商机经营管理。"
    "它把线索录入、持续跟进、拜访反馈、风险提示和经营分析连成一个可追踪的流程。"
    "评委可使用下方测试账号在线查看实际页面，并按文末路径核验主要功能。",
)

heading(doc, "作品访问方式")
t = table(doc, ["项目", "评审使用信息"], [
    ("网页入口", URL),
    ("测试账号", "ceshi"),
    ("测试密码", PASSWORD),
    ("使用说明", "浏览器打开网页后登录。测试账号可见范围以平台当前角色授权为准。"),
], [1.30, 5.62], font_size=9.7)
link_cell = t.rows[1].cells[1]
link_cell.text = ""
add_hyperlink(link_cell.paragraphs[0], URL, URL)

heading(doc, "一 业务问题与建设目标")
paragraph(
    doc,
    "基层发现AI需求后，信息常分散在表格、聊天记录和个人台账中。市公司需要反复催报才能掌握进度；"
    "人员变化后，拜访和方案交流记录难以连续交接；一条商机是否还在跟进、多久没有更新，也缺少统一口径。"
    "平台面向这类高频问题建立统一台账，让每一条商机都有责任单位、推进阶段、状态和时间记录。",
)
paragraph(
    doc,
    "目标是让网格方便填报、区县及时督办、市公司看到全市经营态势，同时让跨单位汇总不扩大商机明细权限。",
)

heading(doc, "二 平台的业务闭环")
numbered(doc, "发现并建档  ", "录入客户AI需求、所属区县及网格、预计金额、负责人和当前阶段，形成可筛选的商机记录。")
numbered(doc, "持续推进  ", "同一商机每周最多填报一条进展，记录本周动作、下步计划和协调事项；拜访情况单独留痕，已填记录可修改。")
numbered(doc, "自动识别风险  ", "首页汇总本周新增、未更新和连续两周未更新的重点商机，按预计金额及区县展示风险，提示管理人员优先跟进。")
numbered(doc, "按结果分流  ", "跟进中的商机继续周报；已签约停止周报与新增拜访；暂缓和失效独立展示并退出活跃统计，失效时必须填写原因。")
numbered(doc, "复盘与恢复  ", "商机、周进展、拜访的修改形成历史版本；误删进入回收站，由有权限的管理员恢复。")

heading(doc, "三 核心功能与解决的问题")
table(doc, ["功能", "主要操作与呈现", "解决的问题"], [
    ("商机台账", "新增、编辑、筛选、分页、导出；按阶段和状态管理。", "线索分散、查询慢、台账口径不一致。"),
    ("周进展与拜访", "按商机连续记录推进动作、拜访情况及协调事项；支持修改。", "过程只留在个人消息中，难交接、难督办。"),
    ("经营看板", "展示全市指标、常州区县地图、金额热力、趋势图、完成情况和最新动态；点击区县可联动筛选。", "人工汇总耗时，难以快速识别区域差异。"),
    ("风险提醒", "本周未更新明细、连续两周未更新重点商机、失效原因记录。", "停滞商机发现晚，失效后缺少复盘依据。"),
    ("版本与回收站", "查看谁在何时修改了什么；误删后按权限恢复。", "修改责任不清，误操作难纠正。"),
    ("业务资源库", "AI标准产品、优秀案例和生态伙伴集中展示；案例含行业、技术、区域等信息。", "产品与案例资料散落，基层学习和复用不便。"),
], [1.12, 3.15, 2.65], font_size=9.15)

heading(doc, "四 三级权限与统计口径")
table(doc, ["角色", "可见范围", "可维护范围"], [
    ("市公司管理员", "全市汇总和全部商机明细", "全市商机与账号"),
    ("区县管理员", "全市汇总、本区县商机明细", "本区县商机及本区账号"),
    ("网格管理员", "全市汇总、本网格商机明细", "本网格商机"),
], [1.45, 2.72, 2.75], font_size=9.35)
paragraph(
    doc,
    "首页允许所有账号查看全市汇总和非敏感的商机名称、区县及日期；商机详情仍由服务端按区县或网格权限核验。"
    "有效商机和预计金额排除暂缓、失效及已删除记录；本周新增按录入时间计算；没有应更新商机时，完成率显示0%，避免0条却显示100%。",
)

heading(doc, "五 AI使用方式与作品创新点")
numbered(doc, "AI辅助开发  ", "参赛者用自然语言描述业务需求，借助AI Agent完成需求拆解、页面设计、代码生成和问题排查，再通过真实使用反馈逐轮修正；制作过程另有录屏演示。")
numbered(doc, "经营分析嵌入业务  ", "首页AI经营助手根据商机、金额、周进展和停滞风险数据形成经营摘要，支持查看重点商机、风险、区县对比及周简报。当前摘要由明确规则生成，结论可追溯到台账数据。")
numbered(doc, "场景化交互  ", "地图按区县联动指标、图表与列表，金额决定区域色阶；本周新增以光点提示，已签约以星标表示。视觉提示对应真实数据，不是单纯装饰。")

heading(doc, "六 可验证的实际效果")
table(doc, ["原有工作方式", "平台提供的可核验改进"], [
    ("多张表格和聊天记录分散保存", "登录后在一个台账中查看商机、周进展和拜访记录。"),
    ("市公司按周催报并人工拼接统计", "首页即时展示全市及各区县数量、预计金额、完成情况和风险明细。"),
    ("商机失效或被改动后难解释", "失效原因、历史版本和回收站保留过程依据。"),
    ("跨区县共享信息与明细权限难兼顾", "所有账号能看全市经营概况，越权明细由服务端拒绝。"),
], [2.7, 4.22], font_size=9.3)
paragraph(
    doc,
    "平台已作为独立网页运行。评委可以通过测试账号现场核对页面、筛选、地图联动和不同状态的展示。"
    "目前未对节约工时或新增收入做统一量化统计，因此本说明以可复现的功能和流程改进作为效果依据。",
)

heading(doc, "七 安全稳定与推广条件")
paragraph(
    doc,
    "平台通过HTTPS访问，采用三级角色与服务端明细校验；登录连续失败10次会锁定10分钟。"
    "表单使用请求校验，上传文件检查类型和大小，附件通过受保护的下载入口获取。"
    "数据更新保留历史版本，删除进入回收站；数据库定期备份并验证可恢复，结构升级采用迁移机制，先在测试环境验证再发布。",
)
paragraph(
    doc,
    "平台以区县、网格、商机、过程记录和资源库为通用结构。其他经营团队复用时，可按本地组织划分、地图和账号权限进行配置；"
    "涉及客户资料的正式使用仍需遵循所在单位的数据管理要求。",
)

heading(doc, "八 评委建议体验路径")
numbered(doc, "登录  ", "打开文首链接，输入测试账号和密码，进入首页。")
numbered(doc, "看经营全貌  ", "查看四项核心指标、区县地图、近7日趋势、本周未更新和重点风险提示。")
numbered(doc, "看联动与口径  ", "点击地图上的一个区县，观察图表和列表变化，再恢复全市；留意暂缓、失效与已签约的不同处理。")
numbered(doc, "看业务过程  ", "进入商机台账，使用筛选和分页；打开权限范围内的商机，查看周进展、拜访和历史版本。")
numbered(doc, "看资源复用  ", "进入AI标准产品、优秀案例与生态伙伴栏目，查看产品介绍和案例的行业、技术、区域信息。")

heading(doc, "九 评审维度与作品对应")
table(doc, ["评审维度", "分值", "本作品的核验点"], [
    ("问题价值与场景契合", "20", "三级经营管理中的线索归集、周报督办、跨单位汇总；见第一、二节。"),
    ("功能完成度与稳定性", "25", "独立网页、完整台账与过程记录、异常状态处理、回收站；见第三、七、八节。"),
    ("创新性", "15", "AI辅助开发、数据驱动经营助手、常州地图联动与状态化管理；见第五节。"),
    ("用户体验", "15", "可视化首页、局部筛选与分页、直观风险提示、手机端表单；见第三、八节。"),
    ("实际效果与可验证性", "15", "可用测试账号现场复现的改进前后流程；见第六、八节。"),
    ("安全合规与可推广性", "10", "服务端权限、登录防护、历史留痕、备份迁移及通用组织模型；见第四、七节。"),
], [2.06, 0.55, 4.31], font_size=8.95)

footer = sec.footer.paragraphs[0]
footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
run = footer.add_run("AI商机管理平台  参赛作品说明  ·  ")
set_font(run, size=8, color=MUTED)
fld = OxmlElement("w:fldSimple")
fld.set(qn("w:instr"), "PAGE")
footer._p.append(fld)

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUTPUT)
print(OUTPUT)
