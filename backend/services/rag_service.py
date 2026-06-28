
'''
AI Agent服务
'''

KEYWORDS = {
    '质量': '脑电质量评分综合考虑缺失值、平直通道、异常幅值、伪迹比例和频带分布。评分较低时，建议先重新采集或进行伪迹处理。',
    'alpha': 'Alpha 频段通常与放松和注意状态有关，但需要结合采集范式、眼动伪迹和个体差异解释。',
    '音乐': '音乐干预应结合当前情绪状态、唤醒度、用户偏好和干预反馈进行推荐，并在干预后进行效果追踪。',
    '报告': '报告应包含数据质量、情绪识别结果、风险等级、主要脑电特征、音乐干预建议和后续跟踪建议。',
}

def agent_answer(question, context=None):
    lower = (question or '').lower()
    matched = []
    for k, v in KEYWORDS.items():
        if k in question or k in lower:
            matched.append(v)
    if not matched:
        matched.append('我会先查看脑电数据质量、情绪识别结果和历史趋势，再给出解释。当前原型版使用本地规则知识库，后续可接入向量库和大模型。')
    return {
        'answer': '\n'.join(matched),
        'retrieved_docs': ['脑电质量评分说明', '音乐干预原则', '报告解释模板'],
        'next_actions': ['查看质量报告', '生成干预方案', '导出评估报告']
    }
