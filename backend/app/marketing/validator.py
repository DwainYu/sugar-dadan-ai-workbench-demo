"""文案校验器：检查文案里的价格、优惠、日期是否都能在事实清单里找到依据。

与知识问答的校验器（`app/knowledge/guard.py`）是同一个思路——不信任模型的"自觉"，
用确定性的规则守住底线：

- **未核实事实**（`unverified`）：文案里出现了金额、折扣、日期或促销说法，但事实清单里
  没有对应的依据。出现任何一条，状态就是 `needs_review`。
- **风险词**（`risk`）：广告极限词（"最好吃"）、功效表述（"养胃"）。这些不是编造事实，
  而是合规风险，只提示、不拦截。

规则的边界（有意的取舍）：

- 数字核对是字面的——文案写"15 元"而事实里没有 15 这个数字，就是未核实。文案写
  "满 50 减 8"而事实是"满 50 元减 8 元"，可以通过，因为两个数字都有依据。
- 不理解语义。文案把"会员价"说成"特价"，只要数字有依据就拦不住；这类问题交给风险词
  与人工核对。原因同知识问答：语义级校验需要再调一次模型或维护一套规则引擎。
"""

import re
from dataclasses import dataclass, field
from typing import Literal

IssueKind = Literal["unverified", "risk"]
ValidationStatus = Literal["passed", "needs_review"]


@dataclass(frozen=True)
class FactSheet:
    """文案唯一允许使用的事实。每一项都是店员亲手填写的。"""

    product_name: str
    price: str = ""
    highlights: tuple[str, ...] = ()
    offer: str = ""
    period: str = ""
    note: str = ""

    def as_text(self) -> str:
        """所有字段合成一段文本，用于字面核对。"""
        return "\n".join(
            part
            for part in (
                self.product_name,
                self.price,
                *self.highlights,
                self.offer,
                self.period,
                self.note,
            )
            if part
        )


@dataclass(frozen=True)
class ValidationIssue:
    kind: IssueKind
    # 文案里的原文片段，以及它所在的位置
    text: str
    start: int
    end: int
    message: str
    # 事实的类别（价格、折扣、日期、促销）或风险的类别（极限词、功效表述）
    category: str = ""


@dataclass(frozen=True)
class ValidationResult:
    status: ValidationStatus
    issues: list[ValidationIssue] = field(default_factory=list)


# 事实性表述的模式：(正则, 类别)。事实清单与文案用同一组模式抽取，再按类别比对。
# 按顺序取第一个命中的类别；长的、具体的写在前。
_FACT_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # 买 2 送 1 / 买二送一 / 第二杯半价 / 半价
    (re.compile(r"买\s*[一二三四五六七八九十\d]+\s*送\s*[一二三四五六七八九十\d]+"), "促销"),
    (re.compile(r"第[一二三四五六七八九十\d]+[件杯份盒袋][^，。！？\s]{0,6}?半价"), "促销"),
    (re.compile(r"半价"), "促销"),
    # 金额：15 元 / 19.8元 / 12 块钱 / ￥15
    (re.compile(r"￥\s*\d+(?:\.\d+)?"), "价格"),
    (re.compile(r"\d+(?:\.\d+)?\s*元"), "价格"),
    (re.compile(r"\d+(?:\.\d+)?\s*块钱"), "价格"),
    # 折扣：5 折 / 8.5折
    (re.compile(r"\d+(?:\.\d+)?\s*折"), "折扣"),
    # 百分比：20%
    (re.compile(r"\d+(?:\.\d+)?\s*%"), "百分比"),
    # 日期：2026 年 12 月 31 日 / 12 月 24 日
    (re.compile(r"(?:\d{2,4}\s*年\s*)?\d{1,2}\s*月\s*\d{1,2}\s*[日号]"), "日期"),
)

# 不带数字的促销说法。出现即需核对：必须逐字出现在事实清单里。
_PROMOTION_PHRASES: tuple[str, ...] = (
    "免费续杯",
    "免费",
    "赠送",
    "进店有礼",
    "限时",
    "限量",
    "秒杀",
    "拼团",
    "直播间专属",
)

# 风险词表。长的在前，避免"增强免疫力"只命中较短的词。
_RISK_WORDS: tuple[tuple[str, str], ...] = (
    ("最好吃", "极限词"),
    ("最佳", "极限词"),
    ("最健康", "极限词"),
    ("最高级", "极限词"),
    ("第一", "极限词"),
    ("唯一", "极限词"),
    ("顶级", "极限词"),
    ("极品", "极限词"),
    ("全国之最", "极限词"),
    ("养胃", "功效表述"),
    ("助消化", "功效表述"),
    ("治疗", "功效表述"),
    ("美白", "功效表述"),
    ("减肥", "功效表述"),
    ("养生", "功效表述"),
    ("降血糖", "功效表述"),
    ("增强免疫力", "功效表述"),
)

# 完整数字。核对时用它切开事实清单，避免"19"在"19.8"里被算作有依据。
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass(frozen=True)
class _Claim:
    """文案里的一处事实性表述。"""

    text: str
    start: int
    end: int
    category: str


def extract_claims(text: str) -> list[_Claim]:
    """找出文案里所有事实性表述，按出现位置排序；重叠时只保留最先、最长的。"""
    found: list[_Claim] = []
    for pattern, category in _FACT_PATTERNS:
        for match in pattern.finditer(text):
            found.append(_Claim(match.group(), match.start(), match.end(), category))
    for phrase in _PROMOTION_PHRASES:
        for match in re.finditer(re.escape(phrase), text):
            found.append(_Claim(phrase, match.start(), match.end(), "促销"))
    # 同一段文字可能被多个模式命中（"买 2 送 1"里的"1"不是价格，但"第二杯半价"含"半价"）：
    # 按起点排序、长的优先，去掉与已保留区间重叠的
    claims: list[_Claim] = []
    for claim in sorted(found, key=lambda item: (item.start, -(item.end - item.start))):
        if any(claim.start < kept.end and kept.start < claim.end for kept in claims):
            continue
        claims.append(claim)
    return claims


def validate_copy(text: str, facts: FactSheet) -> ValidationResult:
    """校验一篇文案。未核实事实决定状态；风险词只提示。"""
    fact_text = facts.as_text()
    issues = _unverified(extract_claims(text), extract_claims(fact_text), fact_text) + _risks(text)
    issues.sort(key=lambda issue: issue.start)
    status: ValidationStatus = (
        "needs_review" if any(issue.kind == "unverified" for issue in issues) else "passed"
    )
    return ValidationResult(status, issues)


def _unverified(
    claims: list[_Claim], fact_claims: list[_Claim], fact_text: str
) -> list[ValidationIssue]:
    """逐类核对：价格对价格、折扣对折扣……数字不能跨类借用。

    事实里"满 50 元减 8 元"的 8 是金额，不能拿来支撑文案里的"8 折"。
    """
    by_category: dict[str, list[_Claim]] = {}
    for fact in fact_claims:
        by_category.setdefault(fact.category, []).append(fact)

    issues: list[ValidationIssue] = []
    for claim in claims:
        if _grounded(claim, by_category.get(claim.category, []), fact_text):
            continue
        issues.append(
            ValidationIssue(
                "unverified",
                claim.text,
                claim.start,
                claim.end,
                f"{claim.category}「{claim.text}」不在你填写的信息里",
                claim.category,
            )
        )
    return issues


def _grounded(claim: _Claim, facts: list[_Claim], fact_text: str) -> bool:
    if claim.category == "日期":
        return (
            _month_day(claim.text) is not None
            and any(_month_day(claim.text) == _month_day(fact.text) for fact in facts)
            and _year_ok(claim.text, facts)
        )
    if claim.category == "促销":
        # 促销说法比的是文字本身，允许空白上的差别（"买 2 送 1" 与 "买2送1"）
        squashed = re.sub(r"\s+", "", claim.text)
        return any(re.sub(r"\s+", "", fact.text) == squashed for fact in facts) or (
            squashed in re.sub(r"\s+", "", fact_text)
        )
    number = _NUMBER.search(claim.text)
    return number is not None and any(number.group() == _number(fact.text) for fact in facts)


_DATE = re.compile(
    r"(?:(?P<year>\d{2,4})\s*年\s*)?(?P<month>\d{1,2})\s*月\s*(?P<day>\d{1,2})\s*[日号]"
)


def _number(text: str) -> str | None:
    match = _NUMBER.search(text)
    return match.group() if match else None


def _month_day(text: str) -> tuple[str, str] | None:
    match = _DATE.search(text)
    return (match.group("month"), match.group("day")) if match else None


def _year_ok(text: str, facts: list[_Claim]) -> bool:
    """文案写了年份时，这个年份要出现在事实清单的某个日期里。"""
    match = _DATE.search(text)
    if match is None or match.group("year") is None:
        return True
    years = {
        found.group("year")
        for fact in facts
        if (found := _DATE.search(fact.text)) is not None and found.group("year")
    }
    return match.group("year") in years


def _risks(text: str) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    covered: list[tuple[int, int]] = []
    for word, category in _RISK_WORDS:
        for match in re.finditer(re.escape(word), text):
            # 词表长的在前；一处文字只报最先命中的那个词
            if any(match.start() < end and start < match.end() for start, end in covered):
                continue
            covered.append((match.start(), match.end()))
            issues.append(
                ValidationIssue(
                    "risk",
                    word,
                    match.start(),
                    match.end(),
                    f"「{word}」属于{category}，建议修改后再发布",
                    category,
                )
            )
    return issues
