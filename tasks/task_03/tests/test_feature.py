import pytest
import click
from click.testing import CliRunner

# Test command aliasing with priority and fallback

def test_command_alias_invocation():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls", "list"])
    def show():
        click.echo("show called")

    result = runner.invoke(cli, ["ls"])
    assert result.exit_code == 0
    assert "show called" in result.output

    result = runner.invoke(cli, ["list"])
    assert result.exit_code == 0
    assert "show called" in result.output

    result = runner.invoke(cli, ["show"])
    assert result.exit_code == 0
    assert "show called" in result.output


def test_alias_priority_resolution():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["cmd"], alias_priority=1)
    def foo():
        click.echo("foo called")

    @cli.command(aliases=["cmd"], alias_priority=2)
    def bar():
        click.echo("bar called")

    # The alias 'cmd' should resolve to bar because it has higher priority
    result = runner.invoke(cli, ["cmd"])
    assert result.exit_code == 0
    assert "bar called" in result.output


def test_alias_fallback_false():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["alias"], alias_fallback=False)
    def real():
        click.echo("real called")

    # Using alias works
    result = runner.invoke(cli, ["alias"])
    assert result.exit_code == 0
    assert "real called" in result.output

    # Using primary name works
    result = runner.invoke(cli, ["real"])
    assert result.exit_code == 0
    assert "real called" in result.output

    # Using unknown name fails
    result = runner.invoke(cli, ["unknown"])
    assert result.exit_code != 0
    assert "No such command" in result.output


def test_alias_resolution_does_not_affect_help():
    runner = CliRunner()

    @click.group()
    def cli():
        pass

    @cli.command(aliases=["alias"])
    def real():
        """Real command help."""
        click.echo("real called")

    result = runner.invoke(cli, ["--help"])
    assert result.exit_code == 0
    # The help should show the primary command name, not aliases
    assert "real" in result.output
    assert "alias" not in result.output

    result = runner.invoke(cli, ["alias"])
    assert result.exit_code == 0
    assert "real called" in result.output
