# 政企AI支撑协同工作台

此目录是独立的 Flask 版本。原有 Sites 链接是静态原型，不能运行这些账号、人员和工单后端。正式使用应部署到独立的 HTTPS 服务，并限制到公司内部网络或内部访问控制。

安装 requirements.txt，配置 SUPPORT_DESK_SECRET（至少32字符）和 SUPPORT_DESK_DB（持久化数据库路径）。用 flask --app server init-db 初始化，再用 flask --app server create-admin 交互创建首位管理员。生产运行 Gunicorn；仅本机 HTTP 调试时设置 SUPPORT_DESK_HTTPS=0。

总管理员在「账号管理」创建支撑人和其他管理员，并通过内部渠道发送临时密码；用户必须首次登录后修改。需求方自行注册，网格可不填。支撑人员资料在「支撑人员库」维护。

grid-directory.json 是 2026-11-27 从商机系统同步的有效区县和网格名称快照，不包含账号和电话，不是实时联动。派单可复制通知，未接入自动发送；附件暂只登记文件名。
