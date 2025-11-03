from collections.abc import Generator
from http import HTTPStatus
from pathlib import Path

import pytest

from sync_service.yandex_disk import YandexDisk


@pytest.fixture
def test_disk() -> YandexDisk:
    """Fixture for a standard YandexDisk instance."""
    return YandexDisk(token="test_token", cloud_folder="backup")


@pytest.fixture
def mock_put_success(mocker: Generator) -> Generator:
    """Fixture for mocking requests.put with successful response."""
    mock_put = mocker.patch("sync_service.yandex_disk.requests.put")
    mock_put_response = mocker.Mock()
    mock_put_response.status_code = HTTPStatus.OK
    mock_put.return_value = mock_put_response
    yield mock_put


@pytest.fixture
def sample_temp_file(tmp_path: Path) -> Path:
    """Fixture for a sample temporary file 'test.txt' with content."""
    temp_file = tmp_path / "test.txt"
    temp_file.write_text("test content")
    return temp_file
