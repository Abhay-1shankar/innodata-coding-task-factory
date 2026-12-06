import sys
import io
import pytest
import click
from click.exceptions import ContextualTracebackException

def test_contextual_traceback_exception_message_only(capsys):
    exc = ContextualTracebackException("Something went wrong", show_traceback=False)
    with pytest.raises(ContextualTracebackException) as e:
        raise exc
    # Show should only print the message
    e.value.show()
    out = capsys.readouterr().err
    assert "Something went wrong" in out
    assert "Traceback" not in out

def test_contextual_traceback_exception_with_traceback(capsys):
    def fail():
        raise ValueError("fail!")
    try:
        fail()
    except Exception:
        exc_info = sys.exc_info()
        exc = ContextualTracebackException(
            "Failed with traceback", exc_info=exc_info, show_traceback=True
        )
        with pytest.raises(ContextualTracebackException) as e:
            raise exc
        e.value.show()
        out = capsys.readouterr().err
        assert "Failed with traceback" in out
        assert "Traceback (most recent call last):" in out
        assert "ValueError: fail!" in out

def test_contextual_traceback_exception_show_traceback_without_exc_info(capsys):
    exc = ContextualTracebackException("No traceback info", exc_info=None, show_traceback=True)
    with pytest.raises(ContextualTracebackException) as e:
        raise exc
    e.value.show()
    out = capsys.readouterr().err
    assert "No traceback info" in out
    assert "Traceback" not in out

def test_contextual_traceback_exception_is_click_exception():
    exc = ContextualTracebackException("msg")
    assert isinstance(exc, click.ClickException)
    assert isinstance(exc, ContextualTracebackException)


def test_contextual_traceback_exception_show_to_custom_file(tmp_path):
    file_path = tmp_path / "err.txt"
    f = file_path.open("w", encoding="utf-8")
    try:
        try:
            raise RuntimeError("boom")
        except Exception:
            exc_info = sys.exc_info()
            exc = ContextualTracebackException(
                "Custom file output", exc_info=exc_info, show_traceback=True
            )
            exc.show(file=f)
    finally:
        f.close()
    content = file_path.read_text(encoding="utf-8")
    assert "Custom file output" in content
    assert "Traceback (most recent call last):" in content
    assert "RuntimeError: boom" in content
