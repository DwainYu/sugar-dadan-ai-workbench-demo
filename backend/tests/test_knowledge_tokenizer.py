"""知识检索：中文分词。"""

from app.knowledge.tokenizer import readable_terms, tokenize


def test_chinese_text_is_split_into_overlapping_bigrams() -> None:
    assert tokenize("保质期") == ["保质", "质期"]


def test_latin_words_and_numbers_are_kept_whole_and_lowercased() -> None:
    assert tokenize("WiFi 0-4 C 19.8元") == ["wifi", "0", "4", "c", "19.8", "元"]


def test_punctuation_and_whitespace_split_runs() -> None:
    assert tokenize("价格：22 元/袋") == ["价格", "22", "元", "袋"]


def test_bigram_made_of_function_words_is_dropped() -> None:
    # 相邻两个字都是虚词字时整个词元是虚词：“多少”“可以”不参与检索
    assert tokenize("多少") == []
    assert tokenize("需要几个") == []


def test_stop_character_inside_a_content_word_is_kept() -> None:
    # 含虚词字但另一个字是实词的词元要保留：“可颂”“不得”“申请”
    assert tokenize("可颂") == ["可颂"]
    assert tokenize("不得销售") == ["不得", "得销", "销售"]
    assert tokenize("是否可以申请") == ["否可", "可以", "以申", "申请"]


def test_polite_filler_is_removed_before_splitting() -> None:
    # 先挖掉再切分，避免留下“问吐”这种跨过填充词的怪词元
    assert tokenize("请问吐司多少钱") == ["吐司", "司多", "少钱"]


def test_empty_text_yields_no_tokens() -> None:
    assert tokenize("") == []
    assert tokenize("？！") == []


def test_matched_tokens_are_joined_into_readable_words() -> None:
    assert readable_terms(["蛋糕", "糕卷", "保质", "质期"]) == ["蛋糕卷", "保质期"]


def test_unrelated_tokens_stay_separate() -> None:
    assert readable_terms(["打烊", "闭店", "检查"]) == ["打烊", "闭店", "检查"]
    assert readable_terms(["吐司", "价格"]) == ["吐司", "价格"]
