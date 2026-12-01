"""知识库：启动时校验并载入模拟知识，提供可解释的词法检索。

分层：`models`（数据形状与字段校验）→ `loader`（读文件并校验）
→ `tokenizer` / `synonyms`（把问题变成检索词）→ `index`（打分）
→ `retriever`（决定哪些条目可以作为回答依据）。
`base.KnowledgeBase` 把它们组装起来对外提供。
"""
