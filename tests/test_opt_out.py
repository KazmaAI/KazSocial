"""Opt-out words, after the one text fold."""

from __future__ import annotations

from kazsocial.kernel.text import fold
from kazsocial.modules.conversations.opt_out import is_opt_out


def test_fold_matches_case_arabic_forms_and_full_width() -> None:
    assert fold("STOP") == "stop"
    assert fold("ｓｔｏｐ") == "stop"
    assert fold("إيقاف") == fold("ايقاف")
    assert fold("  Stop  ") == "stop"


def test_an_opt_out_is_the_word_or_the_start_of_the_message() -> None:
    assert is_opt_out("stop")
    assert is_opt_out("STOP")
    assert is_opt_out("unsubscribe now")
    assert is_opt_out("cancel")
    assert is_opt_out("إيقاف")
    assert is_opt_out("ايقاف")
    assert is_opt_out("ｓｔｏｐ")
    assert not is_opt_out("please stop")
    assert not is_opt_out("stopwatch")
    assert not is_opt_out("I will not cancel the meeting")


def test_format_characters_do_not_hide_an_arabic_opt_out() -> None:
    """A phone often puts U+200F first. U+200C is dropped with the other marks."""
    assert fold("\u200fإلغاء") == fold("إلغاء")
    assert "\u200c" not in fold("ا\u200cيقاف")
    assert is_opt_out("\u200fإلغاء")
    assert is_opt_out("\u200eالغاء")
    assert is_opt_out("\ufeffإيقاف")
    assert is_opt_out("ا\u200cيقاف")
    assert is_opt_out("stop\u00ad")
    assert is_opt_out("un\u200bsubscribe")
