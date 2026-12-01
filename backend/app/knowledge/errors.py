class KnowledgeBaseError(Exception):
    """知识库文件缺失或不合法。只在启动时抛出：知识库有问题，应用就不应该启动。"""
