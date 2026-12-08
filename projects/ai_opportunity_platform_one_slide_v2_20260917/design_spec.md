<!-- ppt-master-schema: design-spec/v1 -->
# AI商机管理平台单页介绍 - Design Spec

## I. Project Information

| Item | Value |
| --- | --- |
| Project Name | AI商机管理平台单页介绍 |
| Canvas Format | ppt169, 1280 × 720 |
| Page Count | 1 |
| Primary Language | zh-CN |
| Target Audience | 需要快速了解平台用途与功能的内部同事和管理人员 |
| Communication Intent | 在一页内介绍商机从录入、每周跟进、拜访反馈到市公司督办的完整工作流程，并说明分级权限、追溯与知识支撑能力 |
| Desired Audience Outcome | 听众能在短时间内看懂平台解决什么问题、日常如何使用，以及市公司、区县、网格分别能做什么 |
| Core Message / Ask / Action | 平台把分散的AI商机信息和持续跟进集中到同一工作台，并提供分级管理与过程追溯 |
| Delivery Context | 以汇报时投屏讲解为主，同时作为会后可独立阅读的单页介绍 |
| Artifact Afterlife | 用于内部介绍平台功能，可作为后续汇报材料中的单页复用 |
| Reading Mode | balanced |
| Content Strategy | 重新组织上一版内容，突出具体功能和使用流程；不添加未经验证的成效数字 |
| Design Style | 蓝白色信息图，中央以商机生命周期为主要视觉，配以可编辑图形和图标 |
| AI Image Acquisition Path | not applicable |
| Generation Mode | continuous |
| Spec Refinement | disabled |
| Speaker Notes | enabled — final Stage-2 proactive policy |
| Custom Animations | disabled — final Stage-2 proactive policy |
| Narration Audio | disabled — final Stage-2 proactive policy |
| Created Date | 2026-09-17 |

## II. Canvas Specification

| Property | Value |
| --- | --- |
| Format | ppt169 |
| Dimensions | 1280 × 720 |
| viewBox | `0 0 1280 720` |
| Margins | 56 px on each side; 42 px top and bottom |
| Content Area | 1168 × 636 px |

## III. Visual Theme

### Theme Style

- **Mode**: custom
- **Mode References**: instructional
- **Mode Behavior**: 先用一句话说明平台作用，再按实际使用顺序展示四步工作流程，最后交代权限、留痕与资源支撑，让听众能沿同一商机理解各功能关系。
- **Visual style**: custom
- **Visual Style References**: swiss-minimal
- **Visual Style Behavior**: 白底与蓝色主轴形成清晰信息层级；大块留白、精确对齐和少量青色重点标记承担视觉节奏。流程由连续的原生几何与图标承载，底部信息以轻量文字和细分隔线组织，避免重复卡片式排列。
- **Theme**: 平台现有深蓝、亮蓝与青色的视觉语言，结合单页信息图的顺序阅读。
- **Tone**: 专业、清晰、克制。

### Color Scheme

| Role | HEX | Purpose |
| --- | --- | --- |
| Background | #FFFFFF | 页面主体 |
| Secondary background | #F3F7FC | 流程底带与浅色信息区 |
| Primary | #0B63E5 | 主流程、重点标题 |
| Accent | #14B8D4 | 当前进展与关键连接点 |
| Secondary accent | #0849AD | 深蓝强调与管理层信息 |
| Body text | #14213A | 标题与正文 |
| Secondary text | #66758D | 说明及辅助标签 |
| Divider | #D7E3F2 | 轻分隔线 |

## IV. Typography System

### Font Plan

| Role | Character (Reference) | Primary | English if non-English | Fallback tail |
| --- | --- | --- | --- | --- |
| Title | 鲜明、现代的中文无衬线粗体 | Microsoft YaHei | Arial | sans-serif |
| Body | 中性、清晰的中文无衬线 | Microsoft YaHei | Arial | sans-serif |

- **Title stack**: Microsoft YaHei, Arial, sans-serif
- **Body stack**: Microsoft YaHei, Arial, sans-serif

### Font Size Hierarchy

| Purpose | Anchor Size (px) |
| --- | ---: |
| Body | 24 |
| Title | 54 |
| Subtitle | 30 |
| Annotation | 18 |

## V. Layout Principles

### Deck-wide Direction

- **Hierarchy direction**: 先读平台名称与定位，再沿主轴读四步流程，最后读分级权限、留痕、学习资源。
- **Composition tendency**: 一条连贯的生命周期主视觉占据页面中心，辅助能力沿下缘并列，但保持整体为一张信息图而不是组件网格。
- **Cross-page continuity**: 单页项目；主轴的蓝色连接线作为本页的统一视觉线索。
- **Spacing posture**: 主流程信息适中，周围保持足够留白；辅助能力密度稍高但不抢主视觉。
- **Spacing anchors**: page margin 56 px; block gap 22 px; column gutter 28 px; corner radius 8 px; body leading 31 px.

## VI. Icon Usage Specification

- **Primary bundled library**: tabler-filled

| Icon Path | Suitable Scenarios |
| --- | --- |
| tabler-filled/file-text | 商机建档与台账 |
| tabler-filled/calendar-week | 每周进展 |
| tabler-filled/messages | 拜访反馈 |
| tabler-filled/report-analytics | 督办分析 |
| tabler-filled/shield-check | 分级权限 |
| tabler-filled/file-diff | 历史版本与修改记录 |
| tabler-filled/book | 标准产品、优秀案例等学习资源 |

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Image pattern | Crop Policy | Acquire Via | Status | Reference | text_policy | page_role |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

## IX. Content Outline

### Part 1: 平台功能

#### Slide 01 - AI商机管理平台

- **Audience move**: 从只知道平台名称，转为理解一条商机的日常流转与三级管理能力。
- **Relationships**: 商机建档、每周进展、拜访反馈、督办分析之间存在日常工作的顺序和信息汇总关系；分级权限、历史追溯、学习资源共同支撑整条流程。
- **Composition**: 顶部为直接的产品名称与定位语；中央以一条连贯、清晰的生命周期路径承载四项主要操作；底部用轻量辅助层说明三类支撑能力。
- **Title**: AI商机管理平台
- **Core message**: 一条商机从录入到持续跟进与管理督办，都在同一平台留痕。
- **Content**:
  - 定位：商机录入、跟进、拜访和督办集中管理。
  - 商机建档：记录客户需求、预计金额、阶段、区县与网格归属、支撑单位。
  - 每周进展：填写本周进展、下周计划、问题风险和需市公司协调事项。
  - 拜访反馈：随时记录拜访对象、客户反馈、达成事项和下一步动作。
  - 督办分析：查看本周新增、未更新明细、连续两周未更新预警和区县完成情况。
  - 分级权限：市公司看全量，区县看本区县，网格看本网格。
  - 过程追溯：商机与跟进历史版本可查；回收站可恢复，数据可导出。
  - 知识支撑：AI标准产品学习、优秀案例、生态伙伴和产品经理培训。
- **Visualization**: 商机生命周期的四步顺序与三类横向支撑关系，以可编辑的定性信息图呈现。

## X. Speaker Notes Requirements

- **Generation**: enabled
- **Filename**: match each SVG filename under `notes/`
- **Content**: 用自然语言解释每一步的使用场景，并说明底部支撑能力；不引用真实客户数据，不虚构量化成效。
- **Total duration**: 约 60 秒
- **Notes style**: 简洁、专业、口语化
- **Presentation purpose**: 让内部同事和管理人员快速理解平台的功能流程与权限边界。
