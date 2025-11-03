from collections.abc import Generator
from pathlib import Path

import pytest

from sync_service.file_monitor import FileMonitor


@pytest.mark.file_monitor
class TestFileMonitor:
    @pytest.fixture
    def sync_folder(self, tmp_path: Path) -> Path:
        """Fixture for a temporary sync folder."""
        return tmp_path / "sync_folder"

    @pytest.fixture
    def file_monitor(self, sync_folder: Path) -> FileMonitor:
        """Fixture for a FileMonitor instance."""
        return FileMonitor(sync_folder)

    def test_init_existing_folder(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        assert file_monitor.sync_folder == sync_folder
        assert file_monitor.file_states == {}
        assert sync_folder.exists()

    def test_init_non_existing_folder(self, sync_folder: Path) -> None:
        file_monitor = FileMonitor(sync_folder)
        assert file_monitor.sync_folder == sync_folder
        assert file_monitor.file_states == {}
        assert sync_folder.exists()  # Folder should be created

    def test_get_file_hash(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        """Test file hash calculation."""
        file_path = sync_folder / "test.txt"
        file_path.write_text("test content")
        stat = file_path.stat()
        expected_hash = stat.st_mtime + stat.st_size
        assert file_monitor._get_file_hash(file_path) == expected_hash

    def test_get_file_hash_error(self, sync_folder: Path, file_monitor: FileMonitor, mocker: Generator) -> None:
        file_path = sync_folder / "test.txt"
        mocker.patch("pathlib.Path.stat", side_effect=OSError("Permission denied"))
        mocker.patch("loguru.logger.error")  # Mock logger to avoid console output
        assert file_monitor._get_file_hash(file_path) == 0

    def test_get_current_file_states(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        file1 = sync_folder / "file1.txt"
        file2 = sync_folder / "file2.txt"
        file1.write_text("content1")
        file2.write_text("content2")

        states = file_monitor._get_current_file_states()
        assert len(states) == 2
        assert "file1.txt" in states
        assert "file2.txt" in states
        assert isinstance(states["file1.txt"], float)

    def test_get_current_file_states_empty(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        states = file_monitor._get_current_file_states()
        assert states == {}

    def test_get_changes_created(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        file1 = sync_folder / "file1.txt"
        file1.write_text("content1")

        changes = file_monitor.get_changes()
        assert changes == {"file1.txt": "created"}
        assert file_monitor.file_states["file1.txt"] == file_monitor._get_file_hash(file1)

    def test_get_changes_modified(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        file1 = sync_folder / "file1.txt"
        file1.write_text("content1")
        file_monitor.get_changes()  # Update initial state
        file1.write_text("content2")  # Modify file

        changes = file_monitor.get_changes()
        assert changes == {"file1.txt": "modified"}

    def test_get_changes_deleted(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        file1 = sync_folder / "file1.txt"
        file1.write_text("content1")
        file_monitor.get_changes()  # Update initial state
        file1.unlink()  # Delete file

        changes = file_monitor.get_changes()
        assert changes == {"file1.txt": "deleted"}

    def test_get_file_path(self, sync_folder: Path, file_monitor: FileMonitor) -> None:
        assert file_monitor.get_file_path("test.txt") == str(sync_folder / "test.txt")
