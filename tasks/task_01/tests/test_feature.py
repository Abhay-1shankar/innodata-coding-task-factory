import pytest
import click
from click.testing import CliRunner
from click import RegexParamType


def test_regex_paramtype_accepts_matching():
    runner = CliRunner()
    @click.command()
    @click.option('--email', type=RegexParamType(r'^\S+@\S+\.\S+$'))
    def cli(email):
        click.echo(f"Email: {email}")
    result = runner.invoke(cli, ['--email', 'foo@bar.com'])
    assert result.exit_code == 0
    assert 'Email: foo@bar.com' in result.output


def test_regex_paramtype_rejects_nonmatching():
    runner = CliRunner()
    @click.command()
    @click.option('--email', type=RegexParamType(r'^\S+@\S+\.\S+$'))
    def cli(email):
        click.echo(email)
    result = runner.invoke(cli, ['--email', 'not-an-email'])
    assert result.exit_code != 0
    assert 'does not match the required pattern' in result.output


def test_regex_paramtype_custom_error_message():
    runner = CliRunner()
    @click.command()
    @click.option('--code', type=RegexParamType(r'^[A-Z]{3}-\d{4}$', error_message="Code must be in format AAA-1234"))
    def cli(code):
        click.echo(code)
    result = runner.invoke(cli, ['--code', 'abc-1234'])
    assert result.exit_code != 0
    assert 'Code must be in format AAA-1234' in result.output


def test_regex_paramtype_flags_ignorecase():
    runner = CliRunner()
    @click.command()
    @click.option('--word', type=RegexParamType(r'^hello$', flags=2))  # re.IGNORECASE == 2
    def cli(word):
        click.echo(word)
    result = runner.invoke(cli, ['--word', 'HELLO'])
    assert result.exit_code == 0
    assert 'HELLO' in result.output


def test_regex_paramtype_argument():
    runner = CliRunner()
    @click.command()
    @click.argument('phone', type=RegexParamType(r'^\d{3}-\d{3}-\d{4}$'))
    def cli(phone):
        click.echo(phone)
    result = runner.invoke(cli, ['123-456-7890'])
    assert result.exit_code == 0
    assert '123-456-7890' in result.output
    result2 = runner.invoke(cli, ['1234567890'])
    assert result2.exit_code != 0
    assert 'does not match the required pattern' in result2.output


def test_regex_paramtype_invalid_pattern_raises():
    with pytest.raises(ValueError):
        RegexParamType(r'[')  # Invalid regex pattern
