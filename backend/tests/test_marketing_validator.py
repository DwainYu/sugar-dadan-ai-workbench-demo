"""文案校验器：从文案里找出金额、折扣、日期、促销表述，逐条与事实清单比对。

这是"不编造优惠"的硬约束所在，所以每一类事实都要有正例和反例。
"""

from app.marketing.validator import FactSheet, ValidationIssue, validate_copy

TOAST = FactSheet(
    product_name="云朵芝士吐司",
    price="22 元/袋，会员价 19.8 元",
    highlights=["每袋 6 片", "含芝士"],
    offer="周末满 50 元减 8 元",
    period="2026 年 12 月 1 日至 12 月 31 日",
)


def issues(text: str, facts: FactSheet = TOAST) -> list[ValidationIssue]:
    return validate_copy(text, facts).issues


def test_copy_using_only_the_given_facts_passes() -> None:
    result = validate_copy(
        "云朵芝士吐司上新。22 元一袋，会员价 19.8 元。周末满 50 元减 8 元，活动到 12 月 31 日。",
        TOAST,
    )

    assert result.status == "passed"
    assert result.issues == []


def test_price_not_in_the_facts_is_an_unverified_fact() -> None:
    found = issues("云朵芝士吐司特价 15 元，速来。")

    assert len(found) == 1
    assert found[0].kind == "unverified"
    assert found[0].text == "15 元"
    assert found[0].message == "价格「15 元」不在你填写的信息里"


def test_member_price_from_the_facts_is_allowed() -> None:
    assert issues("会员价 19.8 元，周三会员日更划算。") == []


def test_discount_not_in_the_facts_is_an_unverified_fact() -> None:
    found = issues("全场 5 折，买三送一。")

    texts = [(issue.kind, issue.text) for issue in found]
    assert texts == [("unverified", "5 折"), ("unverified", "买三送一")]


def test_date_not_in_the_facts_is_an_unverified_fact() -> None:
    found = issues("活动时间：2027 年 1 月 5 日开始。")

    assert [issue.text for issue in found] == ["2027 年 1 月 5 日"]


def test_given_date_is_allowed() -> None:
    assert issues("活动时间：2026 年 12 月 1 日至 12 月 31 日，不要错过。") == []


def test_numbers_that_are_not_facts_are_ignored() -> None:
    """片数、重量这类数量不是价格、折扣或日期，文案里出现数字不等于编造。"""
    text = "一袋有 6 片，约 400 克，早上吃两片刚刚好。"

    assert issues(text) == []


def test_promotion_words_without_numbers_are_flagged() -> None:
    found = issues("今日买一送一，免费续杯，进店有礼。")

    kinds = {issue.kind for issue in found}
    assert kinds == {"unverified"}
    assert {issue.text for issue in found} == {"买一送一", "免费续杯", "进店有礼"}


def test_promotion_word_that_is_in_the_facts_is_allowed() -> None:
    assert issues("周末满 50 减 8，结账自动减免。") == []


# ---- 风险词 ----


def test_superlative_is_a_risk_warning_not_a_failure() -> None:
    result = validate_copy("全市最好吃的吐司，没有之一。22 元一袋。", TOAST)

    assert result.status == "passed"
    assert [(issue.kind, issue.text, issue.category) for issue in result.issues] == [
        ("risk", "最好吃", "极限词")
    ]


def test_health_claims_are_risk_warnings() -> None:
    result = validate_copy("每天一片，养胃又助消化。22 元一袋。", TOAST)

    # 文案里有两个功效词，各报一条
    assert [(issue.text, issue.category) for issue in result.issues] == [
        ("养胃", "功效表述"),
        ("助消化", "功效表述"),
    ]


def test_risk_words_report_location() -> None:
    text = "养胃 22 元一袋。"
    result = validate_copy(text, TOAST)

    assert result.issues[0].start == 0
    assert result.issues[0].end == 2
    assert text[result.issues[0].start : result.issues[0].end] == "养胃"


# ---- 状态 ----


def test_status_is_needs_review_only_when_unverified_facts_exist() -> None:
    assert validate_copy("22 元一袋。", TOAST).status == "passed"
    assert validate_copy("15 元一袋。", TOAST).status == "needs_review"
    # 只有风险词时仍然通过：风险词是提示，不是错误
    assert validate_copy("最好吃的吐司，22 元一袋。", TOAST).status == "passed"


def test_facts_are_read_as_one_text() -> None:
    """事实清单的各个字段合起来算，价格写在"优惠"里、日期写在"备注"里都算有依据。"""
    facts = FactSheet(product_name="蛋挞", offer="2026 年 12 月 24 日当天 5 元 2 个")

    assert issues("12 月 24 日当天 5 元 2 个。", facts) == []


# ---- 数字只在同类事实之间通用 ----


def test_a_price_number_cannot_be_borrowed_as_a_discount() -> None:
    """事实里"满 50 元减 8 元"的 8 是金额，不能拿来支撑"8 折"。"""
    assert [issue.text for issue in issues("全场 8 折！", TOAST)] == ["8 折"]


def test_a_price_number_cannot_be_borrowed_as_a_date() -> None:
    assert [issue.text for issue in issues("8 月 50 日开门。", TOAST)] == ["8 月 50 日"]


def test_discount_in_the_facts_is_allowed() -> None:
    facts = FactSheet(product_name="蛋挞", offer="第二件 5 折")

    assert issues("第二件 5 折。", facts) == []


def test_percentage_in_the_facts_is_allowed_and_otherwise_not() -> None:
    facts = FactSheet(product_name="蛋挞", offer="会员立减 20%")

    assert issues("会员立减 20%。", facts) == []
    assert [issue.text for issue in issues("会员立减 30%。", facts)] == ["30%"]


def test_year_in_the_copy_must_match_too() -> None:
    assert [issue.text for issue in issues("2027 年 12 月 1 日开始。", TOAST)] == [
        "2027 年 12 月 1 日"
    ]


# ---- 更多优惠说法 ----


def test_more_promotion_patterns_are_flagged() -> None:
    assert [issue.text for issue in issues("买 2 送 1。", TOAST)] == ["买 2 送 1"]
    assert [issue.text for issue in issues("第二杯半价。", TOAST)] == ["第二杯半价"]
    assert [issue.text for issue in issues("全场半价。", TOAST)] == ["半价"]


def test_buy_get_free_in_the_facts_is_allowed() -> None:
    facts = FactSheet(product_name="蛋挞", offer="买 2 送 1")

    assert issues("买 2 送 1，数量有限。", facts) == []
