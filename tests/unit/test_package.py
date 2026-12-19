import pytest

import pipetec


@pytest.mark.unit
def test_package_is_importable() -> None:
    assert pipetec.__name__ == "pipetec"
