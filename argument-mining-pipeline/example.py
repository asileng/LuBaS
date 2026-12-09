"""示例：使用论点挖掘流水线处理任意文本"""

from argument_mining import get_prompt, parse_json
from argument_mining_cn import get_prompt as get_prompt_cn

# 任意文本材料
sample_text = """
远程办公提高了员工的工作效率，因为减少了通勤时间。
然而，团队协作效率可能下降，因为缺乏面对面交流。
公司应该采用混合办公模式，结合两者优势。
"""

# 英文版提示词
print("=== 英文版 Step 1 ===")
prompt_en = get_prompt(1, input_text=sample_text)
print(prompt_en[:150] + "...\n")

# 中文版提示词
print("=== 中文版 Step 1 ===")
prompt_cn = get_prompt_cn(1, input_text=sample_text)
print(prompt_cn[:150] + "...\n")

# 将prompt发送给LLM后，解析返回结果
# components = parse_json(llm_response)

# 后续步骤示例：
# prompt = get_prompt_cn(2, components_json=components_to_json(components))
# prompt = get_prompt_cn(3, input_text=sample_text, components_json=...)
# ...