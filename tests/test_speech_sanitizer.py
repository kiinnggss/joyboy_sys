import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from speech_sanitizer import sanitize_for_speech


def test_strips_code_blocks():
    raw = "Here is the code:\n```python\nprint('hello world')\n```\nIt works."
    sanitized = sanitize_for_speech(raw)
    assert "print('hello world')" not in sanitized
    assert "code omitted" in sanitized
    assert "It works." in sanitized


def test_strips_urls_and_markdown_links():
    raw = "Check [our website](https://example.com/docs) for information."
    sanitized = sanitize_for_speech(raw)
    assert "https://example.com/docs" not in sanitized
    assert "our website" in sanitized


def test_strips_inline_code_and_asterisks():
    raw = "Run `git status` to see **changed** files."
    sanitized = sanitize_for_speech(raw)
    assert "`" not in sanitized
    assert "**" not in sanitized
    assert "Run git status to see changed files." == sanitized


def test_empty_and_whitespace():
    assert sanitize_for_speech("") == ""
    assert sanitize_for_speech("   ") == ""
    assert sanitize_for_speech(None) == ""


def test_strips_markdown_headers():
    raw = "# Heading 1\n## Heading 2\nSome content."
    sanitized = sanitize_for_speech(raw)
    assert "#" not in sanitized
    assert sanitized == "Heading 1 Heading 2 Some content."


def test_strips_bare_urls():
    raw = "Visit https://example.com/path?arg=1 for more details."
    sanitized = sanitize_for_speech(raw)
    assert "https://example.com" not in sanitized
    assert "details." in sanitized


def test_strips_italics_and_underscores():
    raw = "This is *italic* and _slanted_ and __bold__."
    sanitized = sanitize_for_speech(raw)
    assert sanitized == "This is italic and slanted and bold."


def test_strips_code_blocks_with_special_character_tags():
    raw_cpp = "Snippet:\n```c++\n#include <iostream>\nint main() {}\n```\nDone."
    sanitized_cpp = sanitize_for_speech(raw_cpp)
    assert "#include <iostream>" not in sanitized_cpp
    assert "(code omitted)" in sanitized_cpp
    assert "Done." in sanitized_cpp

    raw_shell = "Run this:\n```shell-session\n$ agy --continue\n```\nAll set."
    sanitized_shell = sanitize_for_speech(raw_shell)
    assert "$ agy --continue" not in sanitized_shell
    assert "(code omitted)" in sanitized_shell
    assert "All set." in sanitized_shell


def test_bare_url_retains_sentence_ending_punctuation():
    raw_period = "Check https://example.com/docs. It works."
    sanitized_period = sanitize_for_speech(raw_period)
    assert "https://example.com" not in sanitized_period
    assert sanitized_period == "Check . It works."

    raw_exclamation = "Visit https://example.com/app!"
    sanitized_exclamation = sanitize_for_speech(raw_exclamation)
    assert "https://example.com" not in sanitized_exclamation
    assert sanitized_exclamation == "Visit !"

    raw_comma = "See https://example.com/item, then decide."
    sanitized_comma = sanitize_for_speech(raw_comma)
    assert "https://example.com" not in sanitized_comma
    assert sanitized_comma == "See , then decide."


def test_snake_case_variables_retain_underscores():
    raw = "Use snake_case_variables and my_function_name with _italic_ and __bold__."
    sanitized = sanitize_for_speech(raw)
    assert "snake_case_variables" in sanitized
    assert "my_function_name" in sanitized
    assert "_italic_" not in sanitized
    assert "__bold__" not in sanitized
    assert sanitized == "Use snake_case_variables and my_function_name with italic and bold."
