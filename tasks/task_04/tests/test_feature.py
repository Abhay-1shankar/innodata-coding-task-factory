import pytest
from click import utils


def test_basic_parsing():
    result = utils.parse_key_value_pairs('a=1,b=2')
    assert result == {'a': '1', 'b': '2'}


def test_whitespace_trimming():
    result = utils.parse_key_value_pairs('  a = 1 , b= 2 ')
    assert result == {'a': '1', 'b': '2'}


def test_custom_separator():
    result = utils.parse_key_value_pairs('a=1;b=2', separator=';')
    assert result == {'a': '1', 'b': '2'}


def test_empty_value_disallowed():
    with pytest.raises(ValueError) as excinfo:
        utils.parse_key_value_pairs('a=1,b=')
    assert "Empty value for key 'b' is not allowed" in str(excinfo.value)


def test_empty_value_allowed():
    result = utils.parse_key_value_pairs('a=1,b=', allow_empty_values=True)
    assert result == {'a': '1', 'b': ''}


def test_missing_delimiter():
    with pytest.raises(ValueError) as excinfo:
        utils.parse_key_value_pairs('a=1,b')
    assert "Malformed pair 'b': missing '=' delimiter" in str(excinfo.value)


def test_duplicate_key():
    with pytest.raises(ValueError) as excinfo:
        utils.parse_key_value_pairs('a=1,a=2')
    assert "Duplicate key 'a' found" in str(excinfo.value)
