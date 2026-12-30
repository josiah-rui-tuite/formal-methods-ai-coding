import json

from hypothesis import given
from hypothesis import strategies as st


def save(held):
    return json.dumps(held)


def load(text):
    data = json.loads(text)
    return {int(member): n for member, n in data.items()}


@given(
    held=st.dictionaries(
        st.integers(1, 100), st.integers(1, 2)
    )
)
def test_save_and_load(held):
    assert load(save(held)) == held
