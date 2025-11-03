from collections.abc import Generator
from http import HTTPStatus
from pathlib import Path

import pytest
import requests

from sync_service.yandex_disk import YandexDisk


@pytest.mark.yandex_disk
class TestYandexDisk:
    def test_with_mocker_fixture(self, mocker: Generator) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock()
        mock_response.status_code = HTTPStatus.OK
        mock_response.json.return_value = {"test": "data"}
        mock_request.return_value = mock_response

        disk = YandexDisk("test_token", "backup")
        response = disk._make_request("GET", "https://upload.url")

        assert response is not None

        # Method was called exactly once
        assert mock_request.call_count == 1

        # Correct URL was passed
        call_kwargs = mock_request.call_args.kwargs
        assert call_kwargs["url"] == "https://upload.url"
        assert call_kwargs["method"] == "GET"

    def test_initialization(self, test_disk: YandexDisk) -> None:
        assert test_disk.token == "test_token"
        assert test_disk.cloud_folder == "backup"
        assert test_disk.headers["Authorization"] == "OAuth test_token"
        assert test_disk.headers["Content-Type"] == "application/json"

    def test_make_request_success(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock()
        mock_response.status_code = HTTPStatus.OK
        mock_response.json.return_value = {"test": "data"}
        mock_request.return_value = mock_response

        response = test_disk._make_request("GET", "https://upload.url")

        assert response is not None
        assert response.status_code == HTTPStatus.OK
        mock_request.assert_called_once()

    def test_make_request_error_status(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock()
        mock_response.status_code = HTTPStatus.BAD_REQUEST
        mock_response.text = "Bad Request"
        mock_request.return_value = mock_response

        response = test_disk._make_request("GET", "https://upload.url")

        assert response is None

    def test_make_request_network_error(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mocker.patch(
            "sync_service.yandex_disk.requests.request",
            side_effect=requests.exceptions.ConnectionError("Network error"),
        )

        response = test_disk._make_request("GET", "https://upload.url")

        assert response is None

    def test_load_file_success(
        self, mocker: Generator, test_disk: YandexDisk, sample_temp_file: Path, mock_put_success
    ) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock()
        mock_response.status_code = HTTPStatus.OK
        mock_response.json.return_value = {"href": "https://upload.url"}
        mock_request.return_value = mock_response

        result = test_disk.load(str(sample_temp_file))

        assert result is True
        mock_request.assert_called_once_with(
            method="GET",
            url="https://cloud-api.yandex.net/v1/disk/resources/upload?path=backup/test.txt&overwrite=true",
            headers=test_disk.headers,
            timeout=10,
        )
        mock_put_success.assert_called_once()

    def test_ensure_cloud_folder_exists_new(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")

        # First GET fails (folder doesn't exist)
        mock_get_response = mocker.Mock(status_code=HTTPStatus.NOT_FOUND, text="Folder not found")
        # PUT succeeds
        mock_put_response = mocker.Mock(status_code=HTTPStatus.CREATED)

        mock_request.side_effect = [mock_get_response, mock_put_response]

        result = test_disk._ensure_cloud_folder_exists()

        assert result is True
        assert mock_request.call_count == 2
        assert mock_request.call_args_list[0].kwargs["method"] == "GET"
        assert mock_request.call_args_list[1].kwargs["method"] == "PUT"

    def test_ensure_cloud_folder_exists_already(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock(status_code=HTTPStatus.OK)
        mock_request.return_value = mock_response

        result = test_disk._ensure_cloud_folder_exists()

        assert result is True
        mock_request.assert_called_once_with(
            method="GET",
            url="https://cloud-api.yandex.net/v1/disk/resources?path=backup",
            headers=test_disk.headers,
            timeout=10,
        )

    def test_delete_file_success(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock(status_code=HTTPStatus.OK)
        mock_request.return_value = mock_response

        result = test_disk.delete("test.txt")

        assert result is True
        mock_request.assert_called_once_with(
            method="DELETE",
            url="https://cloud-api.yandex.net/v1/disk/resources?path=backup/test.txt&permanently=true",
            headers=test_disk.headers,
            timeout=10,
        )

    def test_delete_file_not_found(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock(status_code=HTTPStatus.NOT_FOUND, text="File not found")
        mock_request.return_value = mock_response

        result = test_disk.delete("non_existent.txt")

        assert result is False

    def test_get_info_success(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock(status_code=HTTPStatus.OK)
        mock_response.json.return_value = {
            "_embedded": {
                "items": [
                    {
                        "type": "file",
                        "name": "test.txt",
                        "path": "disk:/backup/test.txt",
                        "modified": "2023-10-01",
                        "size": 100,
                    },
                    {"type": "dir", "name": "subfolder"},
                ]
            }
        }
        mock_request.return_value = mock_response

        result = test_disk.get_info()

        assert result == {"test.txt": {"path": "disk:/backup/test.txt", "modified": "2023-10-01", "size": 100}}
        mock_request.assert_called_once()

    def test_get_info_empty_folder(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock(status_code=HTTPStatus.OK)
        mock_response.json.return_value = {"_embedded": {"items": []}}
        mock_request.return_value = mock_response

        result = test_disk.get_info()

        assert result == {}

    def test_get_info_error(self, mocker: Generator, test_disk: YandexDisk) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock(status_code=HTTPStatus.BAD_REQUEST, text="Bad request")
        mock_request.return_value = mock_response

        result = test_disk.get_info()

        assert result is None

    def test_load_file_rate_limit(self, mocker: Generator, test_disk: YandexDisk, sample_temp_file) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock(status_code=HTTPStatus.TOO_MANY_REQUESTS, text="Rate limit exceeded")
        mock_request.return_value = mock_response

        result = test_disk.load(str(sample_temp_file))

        assert result is False

    def test_reload_file_success(
        self, mocker: Generator, test_disk: YandexDisk, sample_temp_file: Path, mock_put_success
    ) -> None:
        mock_request = mocker.patch("sync_service.yandex_disk.requests.request")
        mock_response = mocker.Mock()
        mock_response.status_code = HTTPStatus.OK
        mock_response.json.return_value = {"href": "https://upload.url"}
        mock_request.return_value = mock_response

        result = test_disk.reload(str(sample_temp_file))

        assert result is True

        mock_request.assert_called_once_with(
            method="GET",
            url="https://cloud-api.yandex.net/v1/disk/resources/upload?path=backup/test.txt&overwrite=true",
            headers=test_disk.headers,
            timeout=10,
        )

        mock_put_success.assert_called_once()

    def test_reload_file_not_exists(self, test_disk: YandexDisk) -> None:
        result = test_disk.reload("non_existent.txt")

        assert result is False
