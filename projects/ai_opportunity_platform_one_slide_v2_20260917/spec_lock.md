<!-- ppt-master-schema: spec-lock/v1 -->
# Execution Lock

## canvas
- viewBox: 0 0 1280 720
- format: PPT 16:9

## communication
- primary_language: zh-CN
- audience: 需要快速了解平台用途与功能的内部同事和管理人员
- objective: 用一页说明商机的录入、跟进、拜访、督办流程及其分级管理，使听众能理解平台的日常使用和权限边界。
- core_message: 一条商机从录入到持续跟进与管理督办，都在同一平台留痕。
- consumption_mode: balanced

## mode
- mode: custom
- mode_references: instructional
- mode_behavior: 先交代平台作用，再顺着商机的实际工作顺序讲四步流程，最后说明权限、留痕和知识支撑。

## visual_style
- visual_style: custom
- visual_style_references: swiss-minimal
- visual_style_behavior: 白底与蓝色主轴建立清晰层级；连续的原生几何承载流程，少量青色标记关键连接，底部以文字和细分隔线组织辅助能力。

## colors
- background: #FFFFFF
- secondary_bg: #F3F7FC
- primary: #0B63E5
- accent: #14B8D4
- secondary_accent: #0849AD
- body_text: #14213A
- secondary_text: #66758D
- divider: #D7E3F2

## typography
- font_family: Microsoft YaHei, Arial, sans-serif
- title_family: Microsoft YaHei, Arial, sans-serif
- body_family: Microsoft YaHei, Arial, sans-serif
- body: 24
- title: 54
- subtitle: 30
- annotation: 18

## icons
- library: tabler-filled
- inventory: tabler-filled/file-text, tabler-filled/calendar-week, tabler-filled/messages, tabler-filled/report-analytics, tabler-filled/shield-check, tabler-filled/file-diff, tabler-filled/book

## page_rhythm
- P01: anchor

## pptx_structure
- mode: flat

## forbidden
- `mask`, `<style>`, `class`, external CSS, `<foreignObject>`, `textPath`, `@font-face`, `<animate*>`, `<set>`, `<script>` / event attributes, `<iframe>`
- HTML named entities in text; write typography as raw Unicode and escape XML reserved characters
