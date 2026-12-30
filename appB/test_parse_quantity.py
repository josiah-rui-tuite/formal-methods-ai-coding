from hypothesis import given
from hypothesis import strategies as st


class InputError(Exception):
    pass


def parse_quantity(text):
    try:
        n = int(text)
    except ValueError:
        raise InputError("枚数は数字で入力してください")
    if not 1 <= n <= 2:
        raise InputError("枚数は1枚か2枚にしてください")
    return n


@given(text=st.text())
def test_only_input_error(text):
    try:
        n = parse_quantity(text)
    except InputError:
        return
    assert 1 <= n <= 2
