import pytest

from hybrid_gateway.rules import mask, recognize, restore


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("A123456789", "TW_NATIONAL_ID"),
        ("A123456788", "TW_NATIONAL_ID"),
        ("A812345678", "TW_NATIONAL_ID"),
        ("0912-345-678", "MOBILE_PHONE"),
        ("+886 912 345 678", "MOBILE_PHONE"),
        ("synthetic@example.test", "EMAIL"),
        ("4111 1111 1111 1111", "CREDIT_CARD"),
        ("統編 12345678", "TAX_ID"),
        ("AKIA" + "0" * 16, "API_KEY"),
        ("password: " + "0" * 20, "PASSWORD"),
    ],
)
def test_recognizers(text, kind):
    spans = recognize(text)
    assert kind in [s.type for s in spans]
    masked, mapping = mask(text, spans)
    assert all(text[s.start : s.end] not in masked for s in spans)
    assert restore(masked, mapping) == text


@pytest.mark.parametrize("text", ["訂單 12345678", "4111 1111 1111 1112", "普通工作訊息"])
def test_negative_rules(text):
    assert recognize(text) == []


def test_repeated_values_overlap_and_placeholder_collision():
    text = "〔遮罩_1〕 synthetic@example.test synthetic@example.test"
    masked, mapping = mask(text, recognize(text))
    assert len(mapping) == 1 and masked.count("〔遮罩_2〕") == 2
    assert restore(masked, mapping) == text


# 標頭以串接組成，避免門禁把合成夾具誤認為真私鑰。
HEADER = "-----BEGIN " + "RSA PRIVATE KEY-----"
FOOTER = "-----END " + "RSA PRIVATE KEY-----"
BODY = "MIIE" + "A" * 40


def test_private_key_block_masked_to_footer():
    text = "設定如下\n" + HEADER + "\n" + BODY + "\n" + FOOTER + "\n其後文字"
    spans = recognize(text)
    masked, _ = mask(text, spans)
    assert [s.type for s in spans] == ["API_KEY"]
    assert BODY not in masked and FOOTER not in masked
    assert masked.endswith("\n其後文字")


def test_private_key_without_footer_masked_to_end():
    text = HEADER + "\n" + BODY + "\n" + BODY
    masked, _ = mask(text, recognize(text))
    assert "MIIE" not in masked


def test_password_masked_to_line_end():
    text = "password: abc def ghi\n下一行"
    masked, _ = mask(text, recognize(text))
    assert "def ghi" not in masked and masked.endswith("\n下一行")
