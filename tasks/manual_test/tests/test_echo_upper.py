import click


def test_echo_upper_outputs_uppercase(capsys):
    click.echo_upper("hello world")
    captured = capsys.readouterr()
    assert captured.out.strip() == "HELLO WORLD"
