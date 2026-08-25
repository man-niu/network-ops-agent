INTENT_PROMPT = """将下面的网络运维问题归类为 command_lookup、troubleshooting、configuration_review 或 general_qa，只返回类别：
{query}"""

VENDOR_PROMPT = """从下面的问题中识别网络设备厂商，只返回 cisco、huawei、h3c、juniper、ruijie 或 unknown：
{query}"""

REWRITE_PROMPT = """将下面的问题改写成适合网络设备知识库检索的一句话，保留厂商、平台、协议和命令关键词：
{query}"""
