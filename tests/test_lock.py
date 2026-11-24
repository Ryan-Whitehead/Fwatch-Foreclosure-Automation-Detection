import pytest

from fwatch.lock import AlreadyRunning, single_instance


def test_second_holder_is_refused_while_the_first_holds_it(tmp_path):
    path = tmp_path / "fwatch.lock"
    with single_instance(path):
        with pytest.raises(AlreadyRunning):
            with single_instance(path):
                pass


def test_lock_is_free_again_after_release(tmp_path):
    path = tmp_path / "fwatch.lock"
    with single_instance(path):
        pass
    with single_instance(path):          # no error
        pass


def test_lock_is_released_even_if_the_work_crashes(tmp_path):
    path = tmp_path / "fwatch.lock"
    with pytest.raises(ZeroDivisionError):
        with single_instance(path):
            1 / 0
    with single_instance(path):          # not stuck
        pass


def test_missing_folder_is_created(tmp_path):
    path = tmp_path / "deep" / "er" / "fwatch.lock"
    with single_instance(path):
        assert path.exists()