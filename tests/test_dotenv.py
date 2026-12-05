"""Tests for dotenv parsing. Values from a real env file are not retained."""

from envsync.dotenv import parse_dotenv, parse_value, read_env_names, render_assignment


def test_read_env_names_drops_values():
    text = (
        "# comment\n"
        "\n"
        "export API_TOKEN=do-not-leak-api-token-value\n"
        "PORT=3000 # web\n"
        "NAME='hash # stays'\n"
        'QUOTED="a\\"b"\n'
        "BARE\n"
        "not a key\n"
    )
    names = read_env_names(text)
    assert names == ["API_TOKEN", "PORT", "NAME", "QUOTED", "BARE"]
    assert "do-not-leak-api-token-value" not in repr(names)


def test_parse_values_and_preserve_raw_lines():
    lines = parse_dotenv('export PORT="3000"\nSECRET=keep-out\n')
    assert lines[0].export is True
    assert lines[0].name == "PORT"
    assert lines[0].value == "3000"
    assert lines[0].raw == 'export PORT="3000"'
    assert lines[1].name == "SECRET"
    assert lines[1].value == "keep-out"


def test_parse_value_forms():
    assert parse_value("plain") == "plain"
    assert parse_value("plain # comment") == "plain"
    assert parse_value("'hash # stays'") == "hash # stays"
    assert parse_value('"a\\"b"') == 'a"b'
    assert parse_value('""') == ""


def test_render_assignment():
    assert render_assignment("PORT", "3000") == "PORT=3000"
    assert render_assignment("SECRET", "") == "SECRET="
    assert render_assignment("GREETING", "hello world") == 'GREETING="hello world"'
    assert render_assignment("PORT", "3000", export=True) == "export PORT=3000"
