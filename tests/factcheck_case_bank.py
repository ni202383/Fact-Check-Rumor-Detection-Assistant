"""Reusable fact-checking case bank for offline regression and report tables."""

from __future__ import annotations


def _case(
    case_id: str,
    family: str,
    text: str,
    title: str | None = None,
    source_url: str | None = None,
) -> dict[str, str | None]:
    return {
        "case_id": case_id,
        "family": family,
        "text": text,
        "title": title,
        "source_url": source_url,
    }


SUPPORTED_CASES = [
    "文章称，中国高速铁路营业里程到2023年底超过4.5万公里，并继续保持全球领先规模。",
    "文章称，世界卫生组织在2023年5月宣布新冠不再构成国际关注的突发公共卫生事件。",
    "文章称，联合国教科文组织总部位于法国巴黎，并负责推动教育、科学和文化合作。",
    "文章称，日本现行行政首都通常被认为是东京，中央政府主要机构也集中在东京。",
    "文章称，水在标准大气压下通常在0摄氏度结冰，在100摄氏度沸腾。",
    "文章称，太阳系有八大行星，冥王星在2006年被重新分类为矮行星。",
    "文章称，Python 是一种广泛使用的解释型高级编程语言，可用于数据分析和Web开发。",
    "文章称，欧盟通用数据保护条例 GDPR 于2018年5月25日开始适用。",
    "文章称，长江是中国长度最长的河流，流经多个省级行政区。",
    "文章称，国际奥委会总部位于瑞士洛桑，并负责协调现代奥林匹克运动相关事务。",
    "文章称，诺贝尔奖包括物理学、化学、生理学或医学、文学、和平和经济学相关奖项。",
    "文章称，地球绕太阳公转一周大约需要365天。",
]

REFUTED_CASES = [
    "文章称，日本的首都是大阪，并且大阪是日本中央政府所在地。",
    "文章称，富士山位于北海道，并且是日本最低的山峰。",
    "文章称，长城位于南美洲，是古罗马帝国修建的防御工程。",
    "文章称，地球是太阳系中距离太阳最近的行星。",
    "文章称，水的化学式是CO2，因此水由碳和氧组成。",
    "文章称，法国首都是柏林，德国首都是巴黎。",
    "文章称，Python 最早由微软在2020年发布，不能用于服务器端开发。",
    "文章称，联合国总部位于悉尼，并且只有10个会员国。",
    "文章称，珠穆朗玛峰位于非洲，是世界上海拔最低的山。",
    "文章称，互联网最早出现于18世纪，并由蒸汽机驱动。",
    "文章称，奥运会每年举办一次，从未出现过延期。",
    "文章称，月球是恒星，可以自行发光照亮地球。",
]

MISLEADING_CASES = [
    "文章称，某研究发现每天喝咖啡能让所有癌症风险归零，因此所有人都应大量饮用咖啡。",
    "文章称，一项小样本调查显示某城市满意度较高，所以全国所有城市满意度都达到99%。",
    "文章称，某公司季度收入增长5%，因此该公司已经永久垄断全球市场。",
    "文章称，某地一次降雨后空气质量改善，所以该地污染问题已经被彻底解决。",
    "文章称，某疫苗在临床试验中有效，因此接种后绝对不会感染任何病毒。",
    "文章称，某论文讨论了AI辅助诊断，所以AI已经完全取代所有医生。",
    "文章称，某政策覆盖试点地区，因此全国所有地区都已经全面实施。",
    "文章称，某产品通过一项安全测试，所以在任何条件下都绝对安全。",
    "文章称，某城市新增地铁线路后，居民通勤时间全部缩短到5分钟以内。",
    "文章称，某高校论文数量增加，因此教学质量必然排名全球第一。",
    "文章称，某地区新能源占比提高，所以当地已经完全不使用化石能源。",
    "文章称，某手机续航提升10%，因此可以连续使用一个月不充电。",
]

OUTDATED_CASES = [
    "某科技文章在2026年称，GPT-4仍然是OpenAI发布的最新模型，并且所有主流AI产品只能处理文本。",
    "文章在2026年称，英国仍是欧盟成员国，并参与欧盟日常立法投票。",
    "文章在2026年称，Windows 7 仍然处于微软面向普通用户的主流支持期。",
    "文章在2026年称，2020年东京奥运会尚未举办，仍在等待开幕。",
    "文章在2026年称，印度人口仍明显低于10亿，是世界第三人口大国。",
    "文章在2026年称，Twitter 的品牌名称从未发生变化，仍没有改名为 X。",
    "文章在2026年称，詹姆斯·韦布空间望远镜还没有发射。",
    "文章在2026年称，Python 2 仍是官方推荐的主要 Python 版本。",
    "文章在2026年称，HTTPS 仍然很少被主流网站采用。",
    "文章在2026年称，欧盟 GDPR 还没有正式适用。",
    "文章在2026年称，5G 网络仍停留在实验室阶段，没有商用部署。",
    "文章在2026年称，2022年卡塔尔世界杯尚未开始。",
]

NUMERIC_CASES = [
    "文章称，某市2024年新能源汽车销量同比增长35%，公共充电桩数量超过120000个。",
    "文章称，某公司年报披露营收为100亿元，但同文又称营收只有10万元。",
    "文章称，某地区人口为500万人，随后又称该地区人口超过5000万人。",
    "文章称，某政策补贴上限为3000元，但标题写成每人最高30万元。",
    "文章称，某考试通过率为90%，但正文样本中只有100人里的45人通过。",
    "文章称，某项目投资总额为2亿美元，但摘要写成2万元人民币。",
    "文章称，某城市空气优良天数为320天，占全年超过95%。",
    "文章称，某疫苗有效率为70%，标题却宣称有效率达到100%。",
    "文章称，某报告发布于2019年，但文中将其称为2026年最新数据。",
    "文章称，某河流长度为6300公里，却又称只有63公里。",
    "文章称，某产品重量为500克，宣传页写成500千克。",
    "文章称，某地GDP增长5%，但结论写成经济规模翻了十倍。",
]

INSUFFICIENT_CASES = [
    "匿名专家称，未来三个月内一种未公开材料将彻底取代所有锂电池，但没有论文、实验数据或厂商信息。",
    "网传某神秘组织已经控制全球天气，文章未提供任何可核查来源。",
    "某账号称内部人士透露一家公司明天一定破产，但没有公告、法院文件或财务资料。",
    "文章称某草药能治疗所有疾病，但没有给出研究机构、样本量或发表渠道。",
    "帖子称某城市地下存在大型秘密基地，信息来自无法验证的聊天截图。",
    "文章称某人私下承认重大违法行为，但没有录音、文件、采访或司法材料。",
    "传言称某学校即将全部停课一年，来源是匿名群消息。",
    "文章称某品牌产品含有未知危险物质，但没有检测报告和检测机构。",
    "某短视频称某地区今晚会发生无法解释的自然灾害，但没有气象或地震部门来源。",
    "帖子称某新算法已经证明所有密码都可在一秒内破解，但没有论文或代码。",
    "文章称某明星已经购买月球土地并建立城市，未提供任何合同或权威来源。",
    "传闻称某未上市药物已经让所有患者完全康复，没有临床试验信息。",
]

MIXED_CASES = [
    "According to a viral post, China's high-speed rail network exceeded 45,000 kilometers by the end of 2023. 该文章还声称，中国高铁已经覆盖全球所有国家。",
    "The article says WHO ended the COVID-19 PHEIC in May 2023, but it also claims COVID-19 disappeared forever after that date.",
    "A post claims Tokyo is often treated as Japan's capital, but then says Osaka hosts all central government institutions.",
    "文章称 GDPR started applying on May 25, 2018，并进一步声称所有企业因此再也不会发生数据泄露。",
    "The article says water boils near 100 degrees Celsius at standard pressure, 又说水在任何海拔都精确100摄氏度沸腾。",
    "文章称 Python is widely used in data science，但又称 Python 不能运行在 Linux 服务器上。",
    "The post says the James Webb Space Telescope was launched in 2021, 但又称它至今没有传回任何图像。",
    "文章称 EU has 27 member states, but it also says the UK still votes in EU legislation in 2026.",
    "The report says one city had 320 good-air days, 但标题写成全年365天全部优良。",
    "文章称 one clinical trial showed improvement in a small group, but the headline says the treatment cures everyone.",
    "The article states Mount Everest is the world's highest mountain above sea level, 又说它位于南美洲。",
    "文章称 OpenAI models can process multimodal inputs, 但又说主流AI产品只能处理纯文本。",
]


CASE_BANK = [
    *[
        _case(f"S{i:02d}", "supported", text, title=f"支持类用例 {i}" if i % 3 == 0 else None, source_url="https://example.com/supported" if i % 4 == 0 else None)
        for i, text in enumerate(SUPPORTED_CASES, start=1)
    ],
    *[
        _case(f"R{i:02d}", "refuted", text, title=f"反驳类用例 {i}" if i % 3 == 1 else None, source_url="https://example.com/refuted" if i % 4 == 1 else None)
        for i, text in enumerate(REFUTED_CASES, start=1)
    ],
    *[
        _case(f"M{i:02d}", "misleading", text, title=f"误导类用例 {i}" if i % 3 == 2 else None, source_url="https://example.com/misleading" if i % 4 == 2 else None)
        for i, text in enumerate(MISLEADING_CASES, start=1)
    ],
    *[
        _case(f"O{i:02d}", "outdated", text, title=f"过时类用例 {i}" if i % 3 == 0 else None, source_url="https://example.com/outdated" if i % 4 == 3 else None)
        for i, text in enumerate(OUTDATED_CASES, start=1)
    ],
    *[
        _case(f"N{i:02d}", "numeric", text, title=f"数字类用例 {i}" if i % 3 == 1 else None, source_url="https://example.com/numeric" if i % 4 == 0 else None)
        for i, text in enumerate(NUMERIC_CASES, start=1)
    ],
    *[
        _case(f"I{i:02d}", "insufficient", text, title=f"证据不足类用例 {i}" if i % 3 == 2 else None, source_url="https://example.com/insufficient" if i % 4 == 1 else None)
        for i, text in enumerate(INSUFFICIENT_CASES, start=1)
    ],
    *[
        _case(f"X{i:02d}", "mixed", text, title=f"中英混合类用例 {i}" if i % 3 == 0 else None, source_url="https://example.com/mixed" if i % 4 == 2 else None)
        for i, text in enumerate(MIXED_CASES, start=1)
    ],
]
