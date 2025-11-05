import sys
from collections.abc import Generator
from pathlib import Path

import pytest
from loguru import logger

from sync_service.file_monitor import FileMonitor
from sync_service.sync_service import SyncService
from sync_service.yandex_disk import YandexDisk


@pytest.mark.sync_service
class TestSyncService:
    @pytest.fixture
    def mock_env(self, mocker: Generator):
        """Mock environment variables."""
        mocker.patch("dotenv.load_dotenv")
        mocker.patch(
            "os.getenv",
            side_effect=lambda x: {
                "SYNC_FOLDER": "/tmp/sync",
                "CLOUD_FOLDER": "backup",
                "YANDEX_TOKEN": "test_token",
                "SYNC_INTERVAL": "60",
                "LOG_FILE": "sync.log",
            }[x],
        )

    @pytest.fixture
    def sync_service(self, mock_env: None):
        """Fixture for SyncService instance."""
        return SyncService()

    def test_load_config(self, sync_service: SyncService) -> None:
        assert sync_service.config["sync_folder"] == Path("/tmp/sync")
        assert sync_service.config["cloud_folder"] == "backup"
        assert sync_service.config["yandex_token"] == "test_token"
        assert sync_service.config["sync_interval"] == 60
        assert sync_service.config["log_file"] == "sync.log"

    def test_load_config_missing_sync_folder(self, mocker: Generator) -> None:
        """Test loading config with missing SYNC_FOLDER."""
        mocker.patch("dotenv.load_dotenv")

        def mock_getenv(key, default=None):
            values = {
                "SYNC_FOLDER": None,
                "CLOUD_FOLDER": "backup",
                "YANDEX_TOKEN": "test_token",
                "SYNC_INTERVAL": "60",
                "LOG_FILE": "sync.log",
            }
            print(f"Mock os.getenv called with key={key}, returning {values.get(key, default)}")
            return values.get(key, default)

        mocker.patch("os.getenv", side_effect=mock_getenv)

        # Мокаем _exit_with_error, чтобы он поднимал SystemExit
        def mock_exit_with_error(message):
            logger.error(message)
            print(f"Error: {message}")
            raise SystemExit(1)

        mocker.patch.object(SyncService, "_exit_with_error", side_effect=mock_exit_with_error)

        with pytest.raises(SystemExit):
            SyncService()

        SyncService._exit_with_error.assert_called_once_with("SYNC_FOLDER is not set in .env file")

    def test_setup_logging(self, sync_service: SyncService, mocker: Generator) -> None:
        mocker.patch("loguru.logger.add")
        mocker.patch("loguru.logger.info")
        sync_service._setup_logging()
        logger.add.assert_called_once_with(
            "sync.log",
            level="INFO",
            format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}",
            rotation="10 MB",
        )

    def test_exit_with_error(self, sync_service: SyncService, mocker: Generator) -> None:
        mocker.patch("loguru.logger.error")
        mocker.patch("builtins.print")
        mocker.patch("sys.exit")

        sync_service._exit_with_error("Test error")
        logger.error.assert_called_once_with("Test error")
        print.assert_called_once_with("Error: Test error")
        sys.exit.assert_called_once_with(1)

    def test_initialize_components_success(self, sync_service: SyncService, mocker: Generator, tmp_path: Path) -> None:
        """Test successful initialization of components."""
        mocker.patch("pathlib.Path.exists", return_value=True)
        mocker.patch("pathlib.Path.mkdir")
        mock_file_monitor = mocker.MagicMock(spec=FileMonitor)
        mocker.patch("sync_service.sync_service.FileMonitor", return_value=mock_file_monitor)
        mock_yandex_disk = mocker.MagicMock(spec=YandexDisk)
        mock_yandex_disk.get_info.return_value = {}
        mocker.patch("sync_service.sync_service.YandexDisk", return_value=mock_yandex_disk)
        assert sync_service._initialize_components()
        assert sync_service.monitor is mock_file_monitor
        assert sync_service.cloud_client is mock_yandex_disk

    def test_initialize_components_failed_connection(self, sync_service: SyncService, mocker: Generator) -> None:
        """Test initialization with failed cloud connection."""
        mocker.patch("pathlib.Path.exists", return_value=True)
        mocker.patch("pathlib.Path.mkdir")
        mock_file_monitor = mocker.MagicMock(spec=FileMonitor)
        mocker.patch("sync_service.sync_service.FileMonitor", return_value=mock_file_monitor)
        mock_yandex_disk = mocker.MagicMock(spec=YandexDisk)
        mock_yandex_disk.get_info.return_value = None
        mocker.patch("sync_service.sync_service.YandexDisk", return_value=mock_yandex_disk)

        assert not sync_service._initialize_components()

    def test_handle_file_changes(self, sync_service: SyncService, mocker: Generator) -> None:
        """Test handling file changes."""
        mocker.patch("pathlib.Path.exists", return_value=True)
        mocker.patch("pathlib.Path.mkdir")
        mocker.patch.object(FileMonitor, "__init__", return_value=None)
        mocker.patch.object(YandexDisk, "__init__", return_value=None)
        mocker.patch.object(YandexDisk, "get_info", return_value={})
        mocker.patch.object(YandexDisk, "load")
        mocker.patch.object(YandexDisk, "reload")
        mocker.patch.object(YandexDisk, "delete")
        mocker.patch.object(FileMonitor, "get_file_path", return_value="/tmp/sync/test.txt")
        sync_service._initialize_components()
        changes = {
            "test.txt": "created",
            "modified.txt": "modified",
            "deleted.txt": "deleted",
        }
        sync_service._handle_file_changes(changes)

        sync_service.cloud_client.load.assert_called_once_with("/tmp/sync/test.txt")
        sync_service.cloud_client.reload.assert_called_once_with("/tmp/sync/test.txt")
        sync_service.cloud_client.delete.assert_called_once_with("deleted.txt")

    def test_run_failed_initialization(self, sync_service: SyncService, mocker: Generator) -> None:
        """Test run method when initialization fails."""
        mocker.patch.object(sync_service, "_initialize_components", return_value=False)

        def mock_exit_with_error(message):
            logger.error(message)
            print(f"Error: {message}")
            raise SystemExit(1)

        mocker.patch.object(SyncService, "_exit_with_error", side_effect=mock_exit_with_error)

        with pytest.raises(SystemExit):
            sync_service.run()

        SyncService._exit_with_error.assert_called_once_with("Failed to initialize components")
