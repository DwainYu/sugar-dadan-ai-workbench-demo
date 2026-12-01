"""知识检索：口语化的问题如何命中正确的条目，以及如何解释命中的词。"""

from app.knowledge.base import KnowledgeBase
from app.knowledge.retriever import RetrievedDocument, SearchResult


def titles(items: list[RetrievedDocument]) -> list[str]:
    return [hit.document.title for hit in items]


def expansions(result: SearchResult) -> list[tuple[str, str]]:
    return [(expansion.term, expansion.trigger) for expansion in result.query.expansions]


def test_shelf_life_question_in_everyday_words_finds_the_shelf_life_entries(
    real_knowledge_base: KnowledgeBase,
) -> None:
    result = real_knowledge_base.search("蛋糕卷能放几天")

    # “能放几天”在条目里写作“保质期”，靠同义词扩展才能命中
    assert expansions(result) == [("保质期", "能放几天")]
    assert titles(result.hits) == ["原味瑞士蛋糕卷", "抹茶瑞士蛋糕卷"]
    assert {"蛋糕", "糕卷", "保质", "质期"} <= set(result.hits[0].matched_terms)


def test_product_price_question_finds_that_product(real_knowledge_base: KnowledgeBase) -> None:
    result = real_knowledge_base.search("云朵芝士吐司多少钱")

    assert titles(result.hits) == ["云朵芝士吐司"]
    assert expansions(result) == [("价格", "多少钱")]


def test_products_of_the_same_kind_are_all_offered(real_knowledge_base: KnowledgeBase) -> None:
    # 同类商品得分接近，都作为依据提供给模型，由模型在回答里分别说明
    result = real_knowledge_base.search("吐司多少钱")

    assert sorted(titles(result.hits)) == sorted(["云朵芝士吐司", "全麦吐司", "生吐司（厚切）"])


def test_procedure_question_finds_the_procedure(real_knowledge_base: KnowledgeBase) -> None:
    result = real_knowledge_base.search("打烊之后要检查什么")

    # 闭店流程排第一；临期检查条目写明了“闭店前检查一次”，作为第二条依据
    assert titles(result.hits)[:2] == ["闭店检查流程", "临期与过期商品处理"]
    assert expansions(result) == [("闭店", "打烊")]


def test_the_entry_named_after_the_expanded_term_is_offered_as_evidence(
    real_knowledge_base: KnowledgeBase,
) -> None:
    """“拉肚子”被理解为“食物中毒”后，标题就叫这个名字的条目必须在依据里。

    它和问题字面上一个词都不重合，修复前会被标题里碰巧带“顾客”的条目挤出候选。
    它排在“顾客反映吃出异物的处理”之后：那条也写了身体不适按食物中毒处理，
    作为依据同样成立。让同义词的分量压过字面命中的尝试，会把“打烊之后要检查什么”的
    第二条依据挤掉，所以没有采用，见 ticket 04 的已知局限。
    """
    result = real_knowledge_base.search("顾客说吃了拉肚子怎么办")

    assert expansions(result) == [("食物中毒", "拉肚子")]
    assert "疑似食物中毒事件处理" in titles(result.hits)
    assert result.hits[-1].document.title == "疑似食物中毒事件处理"


def test_question_about_something_not_in_the_base_has_no_hits(
    real_knowledge_base: KnowledgeBase,
) -> None:
    result = real_knowledge_base.search("榴莲披萨多少钱")

    assert result.hits == []


def test_too_broad_question_has_no_hits_but_reports_what_was_checked(
    real_knowledge_base: KnowledgeBase,
) -> None:
    result = real_knowledge_base.search("多少钱")

    assert result.hits == []
    assert 1 <= len(result.checked) <= 3


def test_blank_question_has_no_hits(real_knowledge_base: KnowledgeBase) -> None:
    result = real_knowledge_base.search("   ")

    assert result.hits == []
    assert result.checked == []


def test_browse_search_is_lenient_and_explains_matches(real_knowledge_base: KnowledgeBase) -> None:
    found = real_knowledge_base.browse(category=None, q="保质期")

    assert len(found) >= 12
    assert all("保质" in item.matched_terms for item in found)


def test_browse_by_category_keeps_file_order(real_knowledge_base: KnowledgeBase) -> None:
    found = real_knowledge_base.browse(category="promotions", q=None)

    assert [item.document.id for item in found] == [
        "promo-member-points",
        "promo-member-day",
        "promo-weekend-discount",
        "promo-birthday-gift",
        "promo-coupon-rules",
        "promo-gift-card",
    ]
    assert all(item.matched_terms == () for item in found)


def test_browse_search_within_a_category(real_knowledge_base: KnowledgeBase) -> None:
    found = real_knowledge_base.browse(category="products", q="冷藏")

    assert found
    assert all(item.document.category == "products" for item in found)
