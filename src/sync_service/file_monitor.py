from pathlib import Path

from loguru import logger


class FileMonitor:
    """Class for monitoring file changes"""

    def __init__(self, sync_folder: Path):
        """
        Init

        Args:
            sync_folder: sync folder path
        """
        if not sync_folder.exists():
            sync_folder.mkdir(parents=True, exist_ok=True)
            logger.info(f"Created sync folder: {sync_folder}")

        self.sync_folder = sync_folder
        self.file_states = self._get_current_file_states()

    def _get_file_hash(self, filepath: Path) -> float:
        """
        Gets a file hash based on modification time and size

        Args:
            filepath:

        Returns:
            file hash
        """
        try:
            stat = Path.stat(filepath)
            return stat.st_mtime + stat.st_size
        except OSError as e:
            logger.error(f"Ошибка доступа к файлу {filepath}: {e}")
            return 0

    def _get_current_file_states(self) -> dict[str, float]:
        """
        Gets the current state of all files in a folder

        Returns:
            Dictionary with file states
        """
        if not Path.exists(self.sync_folder):
            return {}

        file_states = {}

        for filename in self.sync_folder.iterdir():
            try:
                if filename.is_file():
                    file_states[filename.name] = self._get_file_hash(filename)
            except OSError as e:
                logger.error(f"File handling error {filename}: {e}")

        return file_states

    def get_changes(self) -> dict[str, str]:
        """
        Detects changes in files.

        Returns:
            Dictionary with changes: filename -> action
        """
        current_states = self._get_current_file_states()
        previous_states = self.file_states

        changes = {}

        for filename, current_hash in current_states.items():
            if filename not in previous_states:
                changes[filename] = "created"
            elif previous_states[filename] != current_hash:
                changes[filename] = "modified"

        for filename in previous_states:
            if filename not in current_states:
                changes[filename] = "deleted"

        self.file_states = current_states

        return changes

    def get_file_path(self, filename: str) -> str:
        """
        Returns the full path to the file

        Args:
            filename:

        Returns:
            Full path
        """
        return str(Path(self.sync_folder) / filename)
