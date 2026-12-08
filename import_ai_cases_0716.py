"""One-time, non-destructive import of curated cases from the 0716 AI practice deck."""

import argparse
import json
import os
import sqlite3


IMPORT_KEY = "excellent_cases_from_ai_practice_0716_v1"


CASES = [
    dict(page=43, title="警务智能体中台1.0", industry="公安政法", scene="警务智能体中台", region="常州市", tech="大语言模型,智能体,知识库,RAG", intro="面向警务场景建设统一智能体中台，为多警种应用提供模型、知识、工具和流程编排能力。", pain="警务智能应用分散建设，知识与能力难以复用。", solution="以统一智能体平台沉淀警务知识库、模型能力和业务工具，支撑多场景快速构建。", outcomes="形成可扩展的警务AI能力底座，为后续场景规模化上线提供支撑。"),
    dict(page=44, title="警务全流程智能分析", industry="公安政法", scene="警情分析", region="常州市", tech="大语言模型,自然语言处理,风险识别,智能打标", intro="围绕警情受理、处置和复盘开展全流程智能分析，覆盖自动打标、敏感警情识别、处置建议、内容校对和风险研判。", pain="警情数量大、人工标注耗时，敏感信息和风险苗头发现不够及时。", solution="利用大模型提取时间、地点、原因和手段等要素，并结合规则与历史警情完成风险评估。", outcomes="提升警情分类、处置审核和风险苗头挖掘效率。"),
    dict(page=45, title="校园安防护学岗智能分析", industry="公安政法", scene="校园安防", region="常州市", tech="视觉多模态大模型,计算机视觉,视频分析", intro="定时抽取学校周边监控画面，智能判断民警、辅警和志愿者在岗情况及执勤质态。", pain="护学岗覆盖点位多，人工巡查难以持续、客观地核验在岗情况。", solution="对接视频联网平台，按上下学时段自动抓拍分析并形成学校、区域、派出所和识别结果台账。", outcomes="实现护学岗在岗与执勤质态的自动核验和可视化管理。"),
    dict(page=46, title="AI虚拟警察", industry="公安政法", scene="智能咨询与宣传", region="常州市", tech="数字人,大语言模型,语音识别,语音合成", intro="面向公安宣传和政务服务打造可文字、可语音交互的AI虚拟警察，提供全天候业务咨询。", pain="公安业务咨询量大、领域多，基层警力被重复咨询占用。", solution="构建公安政务知识库，结合本地大模型、语音识别与语音合成完成多轮问答。", outcomes="提高交管、户政、出入境等咨询效率，并支持宣传内容精准触达。"),
    dict(page=47, title="法律法规智能交互和问答", industry="公安政法", scene="法规检索问答", region="常州市", tech="大语言模型,RAG,语义检索,知识库", intro="为公安人员提供案例、法规和业务资料的智能检索、推荐、总结及问答能力。", pain="法规和案例资料规模大，传统关键词检索难以快速定位与案件最相关的信息。", solution="对法规知识库进行语义检索和内容提炼，结合案件问题生成有依据的回答。", outcomes="缩短资料查询时间，为调查研判和业务决策提供辅助。"),
    dict(page=48, title="全场景RPA自动化机器人", industry="公安政法", scene="流程自动化", region="常州市", tech="RPA,大语言模型,流程编排,分布式调度", intro="构建覆盖反诈、校园安防、舆情、户籍、情报和交管等业务的RPA数字员工矩阵。", pain="跨系统重复操作多，人工处理成本高，任务调度和过程监测不统一。", solution="建设任务中心、机器人集群和动态分配机制，并融合AI与语言分析能力。", outcomes="替代重复性操作，提升业务与IT协同效率，形成可复用自动化能力。"),
    dict(page=49, title="苏超交通指挥机器人", industry="交通与赛事", scene="赛事交通保障", region="天宁区", tech="5G毫米波,机器人,计算机视觉,语音交互", intro="在大型赛事核心路口部署交通指挥机器人，提供信号同步指挥、文明劝导、视频监控和语音问答。", pain="赛事期间瞬时客流和车流大，路口持续疏导与文明劝导占用大量警力。", solution="机器人实时获取信号灯相位，执行标准手势，并用AI视觉识别违规通行行为。", outcomes="形成事前预防、事中干预的人机协同交通治理模式。"),
    dict(page=50, title="机器人护学岗", industry="教育", scene="校园交通安全", region="天宁区", tech="机器人,计算机视觉,语音交互,远程视频", intro="在中小学上下学高峰期设置智能护学岗，通过机器人指挥、播报和监控改善校门口交通秩序。", pain="校门口高峰期拥堵、人车混行，安全风险高且现场保障压力大。", solution="机器人模拟交警手势、循环安全提醒、回传实时视频并提供简单咨询。", outcomes="材料显示试点高峰期通行效率提升约20%，并探索机器人与人力协同管理。"),
    dict(page=51, title="苏超百事通", industry="文旅与赛事", scene="赛事智能服务", region="常州市", tech="智能体,RAG,AR导览,小程序", intro="面向球迷提供赛事资讯、观赛规则、交通出行、AR实景导览和本地生活的一站式AI服务。", pain="赛事信息、入场导览、交通和文旅服务分散，用户需要在多个渠道查询。", solution="通过小程序聚合赛程问答、分色实景导览、智能出行规划和本地生活指南。", outcomes="以轻量入口覆盖观赛前、中、后的主要服务需求。"),
    dict(page=53, title="政务OA智能体", industry="政务", scene="智能办公", region="常州市", tech="大语言模型,RAG,向量知识库,语音转写", intro="将会议速记、公文写作和文件检索等智能体融入政务OA，支持电脑与手机双端使用。", pain="政务资料分散、检索与写作耗时，会议内容整理依赖人工且数据安全要求高。", solution="在本地化算力底座构建部门知识库，实现精准与语义检索、引用溯源、公文生成和会议转写。", outcomes="覆盖办文、办事、办会场景，提升资料检索、文稿编写和会议整理效率。"),
    dict(page=56, title="政府办AI办公智能体", industry="政务", scene="机关智能办公", region="常州市", tech="大语言模型,智能体,RAG,知识库", intro="面向政府办公室日常办文办会需求建设专属AI办公智能体。", pain="机关办公资料多、时效要求高，重复检索与文字处理工作量大。", solution="将专属知识库、大模型和办公流程结合，提供检索、问答、写作与材料辅助。", outcomes="推动办公知识沉淀和常用工作环节智能化。"),
    dict(page=57, title="AI智能语音助手", industry="政务与医疗", scene="智能外呼与客服", region="常州市", tech="语音智能体,ASR,TTS,5G,RPA", intro="融合智能外呼、智能客服和坐席管理，为政务、医疗等单位提供统一热线、规模化触达和工单管理。", pain="通知随访、政策宣传和咨询服务量大，人工外呼覆盖率与服务效率受限。", solution="通过高拟人语音对话、定向转接和工单一体化管理，支撑多行业通知、核验、调研和咨询。", outcomes="材料显示已服务多类政务单位及大量卫生健康机构，提升触达规模与响应效率。"),
    dict(page=58, title="武进高新区人民医院智能外呼", industry="医疗健康", scene="医疗随访外呼", region="武进区", tech="语音智能体,自动外呼,数据分析,可视化报表", intro="围绕居民健康档案、老年人体检、慢病随访等基层公卫业务提供智能外呼服务。", pain="公卫考核任务多、人力不足，随访和档案核验挤占诊疗时间。", solution="自动核对档案、通知异常结果、复核随访真实性并生成统计报表。", outcomes="提高服务覆盖率和信息核验效率，降低重复人工外呼成本。"),
    dict(page=60, title="建审千询工程审计大模型", industry="工程审计", scene="工程智能审计", region="常州市", tech="DeepSeek,知识图谱,无人机,三维点云,XR", intro="以九天与DeepSeek双引擎构建工程审计专业大模型，覆盖踏勘、算量、知识查询、报告和风险管理。", pain="高空与隐蔽工程踏勘风险高，工程资料复杂，审计知识和经验难以统一复用。", solution="融合无人机巡检、三维点云、XR测量、知识图谱和智能报告能力。", outcomes="将AI能力嵌入工程审计全流程，提升踏勘安全性、风险发现与管理效率。"),
    dict(page=62, title="AI广告审查", industry="市场监管", scene="广告合规审查", region="常州市", tech="垂直大模型,多模态分析,OCR,法规知识库", intro="面向网页、视频、图片等广告内容提供统一的多模态合规审核和风险报告。", pain="广告形式多样、发布量大，人工审查覆盖不足且法规匹配耗时。", solution="自动抓取内容，结合OCR、图像识别、语音转写和法规库完成风险判断与修改建议。", outcomes="材料展示覆盖七类违规识别、六类审核工具，并实现秒级响应。"),
    dict(page=65, title="常州二院AI质控智能体矩阵", industry="医疗健康", scene="诊疗质控", region="常州市", tech="GraphRAG,知识图谱,ASR,MCP,NER", intro="围绕预问诊、智能导诊、病历内涵质控和DRG管理建设医疗智能体矩阵。", pain="问诊采集效率低、病历文书质控滞后，医疗质量与运营问题定位困难。", solution="基于结构化医疗数据、知识图谱和专业模型贯通诊前、诊中与诊后业务。", outcomes="提升就诊体验和病历质量，支持DRG动态监测与医疗运营分析。"),
    dict(page=69, title="常享游AI导游智能体", industry="文旅", scene="智能导游", region="常州市", tech="智能体,RAG,推荐算法,H5,API", intro="依据用户偏好、人数和时间生成个性化旅游线路，并结合交通、客流、天气与活动动态优化。", pain="文旅信息分散、线路同质化，游客难以快速获得可信且个性化的行程。", solution="建设文旅知识库和推荐能力，提供多轮引导、多方案对比、H5分享及开放接口。", outcomes="形成可嵌入多平台的一站式智能导游服务。"),
    dict(page=70, title="常宝AI文旅玩偶", industry="文旅", scene="智能文创与导览", region="常州市", tech="大语言模型,情感识别,语音合成,推荐算法", intro="将地方文化形象与AI深度融合，打造可多轮对话、个性化成长并提供智慧导览的文旅智能玩偶。", pain="传统文创互动性弱，难以持续提供个性化文化内容和旅行服务。", solution="利用自然语言交互、情绪表达、深度学习和本地文旅推荐构建智能伙伴。", outcomes="拓展文旅IP的互动体验和文化传播方式。"),
    dict(page=72, title="金融OA场景智能体", industry="金融", scene="OA智能办公", region="常州市", tech="ASR,RAG,VAD,FSMN,大语言模型", intro="为金融企业OA建设请假、加班、用品申请等七类智能体，实现语音化发起与知识检索。", pain="OA菜单层级深、流程入口难找，企业知识检索和工单发起效率低。", solution="融合语音识别、人声分离、端点检测和私域知识库，实现无菜单交互和多轮语音办公。", outcomes="减少逐级点击操作，提升办公流程发起和知识查询体验。"),
    dict(page=73, title="AI听障康复智能体", industry="民生服务", scene="无障碍沟通与康复", region="常州市", tech="5G,大语言模型,语音识别,语音合成,个性化模型", intro="面向听障人士提供电话实时转写、面对面字幕和语言康复训练等智能服务。", pain="听障用户在通话、面聊和康复训练中存在沟通障碍，传统方案个性化不足。", solution="为用户训练专属语音模型，以轻量化小程序连接实时转写、语音合成和AI陪练。", outcomes="覆盖日常沟通与康复训练，帮助用户提升交流能力和社会融入体验。"),
    dict(page=74, title="AI就业服务平台", industry="人力资源", scene="智能就业服务", region="常州市", tech="大语言模型,对话式采集,岗位匹配,推荐算法", intro="围绕求职全生命周期提供信息采集、能力诊断、简历优化、岗位匹配、职业规划和技能培训。", pain="求职者画像不完整，简历质量、岗位匹配和职业规划缺少个性化指导。", solution="通过自然语言对话采集信息并形成诊断，结合岗位与课程数据提供持续推荐。", outcomes="为高校毕业生、再就业人员和基层劳动者提供移动端全链路服务。"),
    dict(page=75, title="校园哨兵", industry="教育", scene="校园安全监管", region="常州市", tech="视觉多模态大模型,物联网,视频检索,语音识别", intro="聚焦校园人员、重点场所和设施设备安全，构建预防、监测、处置和协同的全流程监管体系。", pain="重点区域脱岗、禁入、霸凌和设施隐患难以及时发现，事后回溯效率低。", solution="对视频和音频进行目标、异常、敏感词与分贝识别，并对设备维保流程留痕核验。", outcomes="实现校园关键风险自动发现、告警和音视频快速检索。"),
    dict(page=78, title="火焰快速识别安全管理平台", industry="教育与消防", scene="火焰识别预警", region="新北区、钟楼区", tech="计算机视觉,火焰识别,视频分析,实时预警", intro="通过视频AI快速识别火焰并触发安全预警，已在多所学校场景落地。", pain="校园火情需要尽早发现，传统视频监控依赖人员持续值守。", solution="在现有监控基础上部署火焰识别模型，对疑似事件实时分析和提醒。", outcomes="材料显示已在龙城中学、清潭中学、飞龙中学等项目应用。"),
    dict(page=80, title="食堂AI运营监管", industry="教育与餐饮", scene="食品安全监管", region="常州市", tech="计算机视觉,深度学习,人脸识别,行为识别", intro="覆盖验菜、公示、后厨巡查、人员晨检和库房管理的食堂AI运营监管体系。", pain="食堂流程环节多，人员到岗、操作规范、环境卫生和食材流转难以持续监管。", solution="识别验菜角色与停留时长，检测后厨异常行为，结合晨检设备和重点区域视频实现闭环管理。", outcomes="支持多端查看、异常推送和全过程留痕，提高食安监管透明度。"),
    dict(page=86, title="AI招生助手", industry="教育", scene="招生智能问答", region="常州市", tech="大语言模型,RAG,私有知识库,语音交互", intro="基于院校招生资料提供智能问答、问题联想和语音交互服务。", pain="招生季咨询集中，重复问题多，人工答复压力大且回答准确性要求高。", solution="仅在学校私有知识库范围内检索生成答案，并提供相关问题联想和语音输入输出。", outcomes="为江苏理工大学、常州工业职业技术学院等招生咨询提供智能服务入口。"),
    dict(page=88, title="城市数字时空底座", industry="城市治理", scene="全空间数字治理", region="常州市", tech="时空大数据,多模态感知,5G-A,数字地图", intro="融合地面与低空数据，支撑交通治理、公路养护、枢纽管理、无人车监管和公共交通监测。", pain="城市人流、车流、产业和低空数据分散，跨领域决策缺少统一时空视图。", solution="联合地图数据与5G-A感知能力，将多源数据汇聚上图并开放给业务系统使用。", outcomes="形成持续更新的城市活地图，为治理决策和新型交通服务提供底座。"),
    dict(page=90, title="无人物流试点运营示范", industry="物流与交通", scene="无人物流监管", region="新北区", tech="无人车,电子围栏,智能调度,动态路权", intro="以新北区为首批承载区域，探索邮政末端、园区、商圈和政务民生等无人物流配送。", pain="无人配送设备规模化上路需要解决备案审批、动态监管和运行安全问题。", solution="统一接入无人装备动态路权监管平台，管理轨迹、状态、电子围栏和风险预警。", outcomes="形成可视、可控、可溯的试点运营模式，并为全域复制积累经验。"),
    dict(page=92, title="路政执法协同平台", industry="交通执法", scene="公路智能执法", region="常州市", tech="计算机视觉,视频分析,事件识别,协同处置", intro="整合路网监控资源，自动识别车辆抛洒滴漏、违规摆摊和涉路施工等事件。", pain="路网范围广，违法与异常事件依赖人工巡查，发现和协同处置不够及时。", solution="利用AI持续分析全域视频，将识别结果推送到执法协同流程。", outcomes="提升路政事件发现效率和精准执法能力。"),
    dict(page=93, title="水路执法智慧化平台", industry="交通执法", scene="水上智能执法", region="常州市", tech="计算机视觉,视频监控,船舶行为识别", intro="在高等级航道监控体系中接入AI，识别未按规定封舱和船舶违章停靠等行为。", pain="航道监管范围大，违法行为发现多依赖人工查看视频和现场巡查。", solution="训练水路违法行为模型，对航道视频持续分析并形成主动预警。", outcomes="推动水上执法由被动响应向主动预防转变。"),
    dict(page=94, title="执法全过程智能监管", industry="交通执法", scene="执法规范监管", region="常州市", tech="多模态大模型,视频分析,行为识别,智能质检", intro="对执法突发事件、录制合规性和不规范行为开展全过程智能识别与监督。", pain="执法过程资料量大，人工抽查覆盖有限，问题追溯和复盘成本高。", solution="利用音视频智能分析对关键行为和规范要求进行实时监测与筛查。", outcomes="提升执法过程可追溯、可复盘和监督管理效能。"),
    dict(page=95, title="船闸安全预警与智能服务", industry="港航", scene="船闸运行安全", region="常州市", tech="视频分析,智能感知,事件预警,小程序", intro="识别碍航物、未穿救生衣、人员落水等事件，并提供过闸信息智能服务。", pain="船闸运行涉及水域、人员和净高等多类风险，船民查询过闸信息不够便捷。", solution="融合视频和感知设备构建全天候预警，并建设过闸助手提供通航研判查询。", outcomes="增强闸区风险早发现能力并改善船民服务体验。"),
    dict(page=96, title="两网融合线网分析优化平台", industry="公共交通", scene="公交地铁协同优化", region="常州市", tech="时空大数据,客流分析,仿真模拟,数据融合", intro="融合公交和地铁运营、客流、线路与站点数据，支撑线网、接驳、时刻表和票价协同优化。", pain="公交与地铁数据分散，线网调整缺乏统一分析和方案仿真支撑。", solution="构建两网融合分析平台，形成多源数据指标和优化模拟能力。", outcomes="为公共交通资源配置和一体化运营提供数据依据。"),
    dict(page=97, title="公交安全管理智能化体系", industry="公共交通", scene="公交安全监管", region="常州市", tech="多模态大模型,视频分析,驾驶行为识别,风险预警", intro="整合车辆、场站和驾驶员行为视频，构建公交安全事前预警、事中处置和事后溯源体系。", pain="公交安全视频来源多、人工查看压力大，风险发现与复盘效率不足。", solution="以多模态大模型识别车辆、驾驶员、场站和道路环境异常。", outcomes="提升公交运营风险的主动识别和闭环处置能力。"),
    dict(page=98, title="低空空域智能管控", industry="低空经济", scene="低空安全监管", region="常州市", tech="5G-A通感一体,多模态感知,轨迹分析,风险预警", intro="对超高超远、未报备测绘和管制区域飞行等无人机违规行为进行识别和闭环处置。", pain="低空飞行设备增多，传统监管手段难以及时发现和定位违规行为。", solution="利用通感一体与多模态融合实现感知、分析、预警、处置和评估。", outcomes="建立低空违规行为早识别和全过程管理能力。"),
    dict(page=99, title="机场围界入侵精准预警", industry="民航", scene="机场周界安防", region="常州市", tech="计算机视觉,智能体,入侵检测,实时预警", intro="通过围界入侵预警智能体自动识别机场周界异常事件并快速响应。", pain="机场围界范围大，对识别准确率与响应速度要求高。", solution="以视频AI持续监测围界，对入侵目标进行精准判断和告警。", outcomes="材料显示识别准确率超过95%并实现秒级响应。"),
    dict(page=100, title="飞行区鸟情探测及智慧驱鸟", industry="民航", scene="机场鸟害防控", region="常州市", tech="雷达探测,光电跟踪,智能决策,机器人", intro="建设鸟情探测与智慧驱鸟系统，实现雷达搜索、光电跟踪、鸟情分析和地面机器人联动。", pain="鸟击风险具有突发性，人工巡查和传统驱鸟方式难以持续覆盖。", solution="融合雷达、光电和智能决策能力，自动记录鸟情并联动机器人主动驱鸟。", outcomes="形成飞行区鸟害防控的自动化运行体系。"),
    dict(page=102, title="AI执法影像分析", industry="消防执法", scene="执法影像智能分析", region="常州市", tech="多模态大模型,专家模型,视频检索,智能摘要", intro="面向消防执法影像提供智能摘要、标注、检索、问答和检查报告生成。", pain="执法视频规模大，规范抽查、隐患识别和报告整理依赖大量人工。", solution="结合大模型与专家模型识别双人执法、着装、规范用语和消防设施检查等场景。", outcomes="材料规划覆盖33类识别场景，提升检查复盘和报告生成效率。"),
    dict(page=104, title="智慧服务数字人标杆案例", industry="政务与医疗", scene="数字人服务", region="常州市", tech="数字人,DeepSeek,语音交互,行业知识库", intro="在公积金和中医服务领域落地数字人，为群众提供政策咨询、办理引导和数字中医服务。", pain="专业政策与医疗知识理解门槛高，线下服务窗口重复咨询量大。", solution="结合大模型、行业知识库和交互大屏，打造公积金“小金”与中医“Dr.孟”等数字人。", outcomes="形成可向公安、卫健等更多场景拓展的智慧服务模式。"),
    dict(page=105, title="博瑞电力AI机箱视觉质检", industry="工业制造", scene="工业视觉质检", region="常州市", tech="机器视觉,边缘AI,OneNET,OneOS,模型融合", intro="对机箱产品型号、外观、丝印和插件槽位进行自动检验，并统计和留存质量数据。", pain="人工检验强度高、漏检风险大，质量问题追溯缺少结构化数据。", solution="搭建固定自动化检测平台，利用机器视觉和边缘AI逐项识别并反馈结果。", outcomes="提高检验覆盖率和准确性，支撑质量统计与上游工序追溯。"),
    dict(page=106, title="翔云运维知识助手", industry="工业制造", scene="设备运维知识问答", region="常州市", tech="大语言模型,RAG,知识库,语音交互", intro="对接企业故障文档和操作手册，为不同型号设备提供差异化故障诊断与解决建议。", pain="设备故障定位依赖个人经验，解决周期长，维修知识难以沉淀复用。", solution="同步企业知识库并绑定设备编号，利用云端大模型提供文本和语音问答。", outcomes="缩短故障定位周期，降低人工派单依赖并改善售后响应。"),
    dict(page=107, title="5G-A低空创新服务", industry="低空经济", scene="低空配送与巡检", region="常州市", tech="5G-A,无人机,通感一体,AI视觉,自动调度", intro="围绕医疗物资配送、运河船舶补给和政务巡检探索一飞多用的低空服务。", pain="医疗物资、船舶补给和基层巡检存在时效、覆盖与人力成本问题。", solution="建设通感网络、无人机机库与统一巡检平台，支持自动排期、远程飞行和算法分析。", outcomes="落地常态化医疗航线、运河配送及政务巡检，并构建快速响应覆盖。"),
    dict(page=108, title="政务飞行服务新模式", industry="政务", scene="无人机政务服务", region="常州市", tech="无人机,智能调度,AI识别,低空平台", intro="以统一低空设备和政务巡检平台支撑多部门共享飞行资源和任务能力。", pain="各部门单独建设无人机资源成本高，数据和任务难以协同。", solution="统一管理设备、任务、航线和算法能力，按需开展自动化政务巡检。", outcomes="推动低空资源集约使用和基层治理问题快速发现。"),
    dict(page=109, title="AI能力平台生态体系", industry="综合服务", scene="AI开发实训与应用分发", region="常州市", tech="DeepSeek,通义千问,零代码,智能体工作流", intro="构建开发实训、视觉能力和应用分发平台，并以产学研联盟连接政府、高校、科研机构和企业。", pain="AI开发门槛高，算力、模型、工具和产业资源缺少统一协同载体。", solution="提供主流开源模型、实训资源、零代码开发和智能体工作流，并组织生态合作。", outcomes="形成从人才实训、应用开发到成果分发的AI生态服务体系。"),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--database", required=True)
    parser.add_argument("--cover-root", default="case-covers/imported0716")
    args = parser.parse_args()
    path = os.path.realpath(args.database)
    if not os.path.isfile(path):
        raise SystemExit("数据库不存在，已拒绝创建或初始化")
    db = sqlite3.connect(path, timeout=60)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        if db.execute("SELECT 1 FROM data_imports WHERE import_key=?", (IMPORT_KEY,)).fetchone():
            print(f"IMPORT_ALREADY_APPLIED key={IMPORT_KEY}")
            return
        columns = {row[1] for row in db.execute("PRAGMA table_info(excellent_cases)")}
        required = {"region", "key_technologies"}
        if not required.issubset(columns):
            raise RuntimeError("请先执行数据库迁移，再导入案例")
        creator = db.execute("SELECT id FROM users WHERE role='city' AND active=1 ORDER BY id LIMIT 1").fetchone()
        owner_org = db.execute("SELECT id FROM organizations WHERE code='zhanke'").fetchone()
        if not creator or not owner_org:
            raise RuntimeError("缺少可用的市公司账号或战客中心组织")
        collisions = [row[0] for row in db.execute("SELECT code FROM excellent_cases WHERE code LIKE 'CASE-PDF-0716-%'")]
        if collisions:
            raise RuntimeError("发现同批次案例编号但没有导入登记，已停止以避免重复数据")
        db.execute("BEGIN IMMEDIATE")
        sql = """INSERT INTO excellent_cases(
            code,title,organization_id,customer_name,industry,ai_scene,region,key_technologies,
            introduction,pain_points,solution,outcomes,amount,completed_date,support_units,
            support_contact,support_phone,tags,status,cover_image,cover_original_name,created_by
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,0,NULL,'','','',?,'已发布',?,?,?)"""
        for item in CASES:
            code = f"CASE-PDF-0716-{item['page']:03d}"
            cover = f"{args.cover_root}/case-{item['page']:03d}.jpg"
            tags = ",".join([item["industry"], item["scene"], *item["tech"].split(",")])
            db.execute(sql, (
                code, item["title"], owner_org[0], "", item["industry"], item["scene"],
                item["region"], item["tech"], item["intro"], item["pain"], item["solution"],
                item["outcomes"], tags, cover, f"案例材料第{item['page']}页.jpg", creator[0],
            ))
        db.execute(
            "INSERT INTO data_imports(import_key,details) VALUES (?,?)",
            (IMPORT_KEY, json.dumps({"source": "常州移动AI赋能探索与实践0716.pdf", "count": len(CASES)}, ensure_ascii=False)),
        )
        db.commit()
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("导入后数据库完整性检查失败")
        print(f"IMPORT_OK key={IMPORT_KEY} count={len(CASES)}")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
