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
