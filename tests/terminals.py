import fcntl
import termios
from unittest.mock import Mock, patch

from pytest import mark

from invoke.terminals import WINDOWS, bytes_to_read, pty_size

# Skip on Windows CI, it may blow up on one of these tests
pytestmark = mark.skipif(
    WINDOWS, reason="Low level terminal tests only work well on POSIX"
)


# NOTE: 'with character_buffered()' tests are in runners.py as it's a lot
# easier to test some aspects in a non-unit sense (e.g. a keyboard-interrupting
# Runner subclass). MEH.


class terminals:
    class pty_size:
        @patch("fcntl.ioctl", wraps=fcntl.ioctl)
        def calls_fcntl_with_TIOCGWINSZ(self, ioctl):
            # Test the default (Unix) implementation because that's all we
            # can realistically do here.
            pty_size()
            assert ioctl.call_args_list[0][0][1] == termios.TIOCGWINSZ

        @patch("sys.stdout")
        @patch("fcntl.ioctl")
        def defaults_to_80x24_when_stdout_not_a_tty(self, ioctl, stdout):
            # Make sure stdout acts like a real stream (means failure is
            # more obvious)
            stdout.fileno.return_value = 1
            # Ensure it fails the isatty() test too
            stdout.isatty.return_value = False
            # Test
            assert pty_size() == (80, 24)

        @patch("sys.stdout")
        @patch("fcntl.ioctl")
        def uses_default_when_stdout_lacks_fileno(self, ioctl, stdout):
            # i.e. when accessing it throws AttributeError
            stdout.fileno.side_effect = AttributeError
            assert pty_size() == (80, 24)

        @patch("sys.stdout")
        @patch("fcntl.ioctl")
        def uses_default_when_stdout_triggers_ioctl_error(self, ioctl, stdout):
            ioctl.side_effect = TypeError
            assert pty_size() == (80, 24)

    class bytes_to_read_:
        @patch("invoke.terminals.fcntl")
        def happy_path_returns_FIONREAD_result_when_stream_is_a_tty(
            self, fcntl
        ):
            # The 'typical'/expected scenario of Unix + (seemingly) real
            # interactive stdin
            stream = Mock(isatty=lambda: True, fileno=lambda: 17)
            # 1234, packed as an integer using struct, is this bytestring.
            fcntl.ioctl.return_value = b"\xd2\x04\x00\x00"
            assert bytes_to_read(stream) == 1234
            # Expect use of int-sized buffer
            # TODO: are there any supported platforms where `int` /is not/ 4
            # bytes? if so, just accept the tautologicalness and use calcsize
            # here too, I guess...
            fcntl.ioctl.assert_called_once_with(
                stream, termios.FIONREAD, b"\x00\x00\x00\x00"
            )

        @patch("invoke.terminals.fcntl")
        def returns_1_when_stream_lacks_fileno(self, fcntl):
            # A fileno() that exists but returns a non-int is a quick way
            # to fail util.has_fileno().
            assert bytes_to_read(Mock(fileno=lambda: None)) == 1
            assert not fcntl.ioctl.called

        @patch("invoke.terminals.fcntl")
        def returns_1_when_stream_has_fileno_but_is_not_a_tty(self, fcntl):
            # It blows up otherwise anyways (struct.unpack gets mad because
            # result isn't a string of the right length) but let's make
            # ioctl die similarly to the real world case we're testing for
            # here (#425)
            fcntl.ioctl.side_effect = IOError(
                "Operation not supported by device"
            )
            stream = Mock(isatty=lambda: False, fileno=lambda: 17)  # arbitrary
            assert bytes_to_read(stream) == 1
            assert not fcntl.ioctl.called

        @patch("invoke.terminals.WINDOWS", True)
        @patch("invoke.terminals.fcntl")
        def returns_1_on_windows(self, fcntl):
            # Would-otherwise-trigger-fcntl properties, but note we patched
            # WINDOWS==True above.
            stream = Mock(isatty=lambda: True, fileno=lambda: 17)  # arbitrary
            assert bytes_to_read(stream) == 1
            assert not fcntl.ioctl.called

        @patch("invoke.terminals.isatty")
        def FIONREAD_should_not_buffer_overflow(
            self, isatty, tmp_path
        ) -> None:
            # Regression test re: #1070 where Python 3.14+ could experience
            # buffer overflow SystemErrors out of fcntl.ioctl() when we used a
            # short, instead of int, sized buffer.

            # Make underlying code think our temp file is a tty; we just want
            # to transit ioctl() for really reals.

            isatty.return_value = True
            temp_file = tmp_path / "myfile.txt"
            temp_file.write_text("doesn't really matter, apparently?")
            with temp_file.open() as fd:
                # When bug present, this explodes with SystemError("buffer
                # overflow")
                assert bytes_to_read(fd) == 34
