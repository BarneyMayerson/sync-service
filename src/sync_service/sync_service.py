import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger

from sync_service.file_monitor import FileMonitor
from sync_service.yandex_disk import YandexDisk


class SyncService:
    """File synchronization service."""

    def __init__(self):
        """Initialize the synchronization service."""
        self.config = self._load_config()
        self._setup_logging()
        self.monitor = None
        self.cloud_client = None

    def _load_config(self) -> dict:
        """
        Load configuration from .env file.

        Returns:
            Dictionary with configuration settings.

        Raises:
            SystemExit: If configuration is invalid.
        """
        load_dotenv()

        sync_folder = os.getenv("SYNC_FOLDER")
        if not sync_folder:
            self._exit_with_error("SYNC_FOLDER is not set in .env file")

        config = {
            "sync_folder": Path(sync_folder),
            "cloud_folder": os.getenv("CLOUD_FOLDER"),
            "yandex_token": os.getenv("YANDEX_TOKEN"),
            "sync_interval": os.getenv("SYNC_INTERVAL"),
            "log_file": os.getenv("LOG_FILE"),
        }

        # Validate required parameters
        if not config["cloud_folder"]:
            self._exit_with_error("CLOUD_FOLDER is not set in .env file")
        if not config["yandex_token"]:
            self._exit_with_error("YANDEX_TOKEN is not set in .env file")

        if not config["sync_interval"]:
            config["sync_interval"] = 60
        else:
            try:
                config["sync_interval"] = int(config["sync_interval"])
            except ValueError:
                self._exit_with_error("SYNC_INTERVAL must be a number")

        return config

    def _setup_logging(self):
        """Set up logging configuration."""
        if self.config["log_file"]:
            logger.add(
                self.config["log_file"],
                level="INFO",
                format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {message}",
                rotation="10 MB",
            )
        logger.info("Synchronization service started")
        logger.info(f"Sync folder: {self.config['sync_folder']}")

    def _exit_with_error(self, message: str):
        """
        Exit the program with an error message.

        Args:
            message: Error message to display.
        """
        logger.error(message)
        print(f"Error: {message}")
        sys.exit(1)

    def _initialize_components(self) -> bool:
        """
        Initialize service components.

        Returns:
            True if successful, False otherwise.
        """
        try:
            # Ensure sync folder exists
            if not self.config["sync_folder"].exists():
                self.config["sync_folder"].mkdir(parents=True, exist_ok=True)
                logger.info(f"Created sync folder: {self.config['sync_folder']}")

            # Initialize file monitor
            self.monitor = FileMonitor(self.config["sync_folder"])

            # Initialize cloud client
            self.cloud_client = YandexDisk(self.config["yandex_token"], self.config["cloud_folder"])

            # Verify cloud connection
            if self.cloud_client.get_info() is None:
                logger.error("Invalid Yandex.Disk token or connection issues")
                return False

            return True

        except Exception as e:
            logger.error(f"Initialization error: {e}")
            return False

    def _perform_initial_sync(self):
        """Perform initial synchronization."""
        logger.info("Starting initial synchronization")

        cloud_files = self.cloud_client.get_info()
        if cloud_files is None:
            self._exit_with_error("Failed to retrieve cloud file information")

        # Get local files
        local_files = set()
        for filename in self.config["sync_folder"].iterdir():
            if filename.is_file():
                local_files.add(filename.name)

        # Remove files from cloud that are not present locally
        for cloud_filename in cloud_files:
            if cloud_filename not in local_files:
                logger.info(f"Deleting from cloud: {cloud_filename}")
                self.cloud_client.delete(cloud_filename)

        # Upload local files to cloud
        for filename in local_files:
            filepath = self.monitor.get_file_path(filename)
            logger.info(f"Uploading to cloud: {filename}")
            self.cloud_client.load(filepath)

        logger.info("Initial synchronization completed")

    def _handle_file_changes(self, changes: dict):
        """
        Handle file changes.

        Args:
            changes: Dictionary of file changes (filename -> action).
        """
        for filename, action in changes.items():
            try:
                if action in ["created", "modified"]:
                    filepath = str(self.monitor.get_file_path(filename))
                    if action == "created":
                        self.cloud_client.load(filepath)
                    else:
                        self.cloud_client.reload(filepath)
                    logger.info(f"File {action}: {filename}")
                elif action == "deleted":
                    self.cloud_client.delete(filename)
                    logger.info(f"File deleted: {filename}")
            except Exception as e:
                logger.error(f"Error processing file {filename}: {e}")

    def run(self):
        """Run the main synchronization loop."""
        if not self._initialize_components():
            self._exit_with_error("Failed to initialize components")

        # Perform initial synchronization
        self._perform_initial_sync()

        logger.info(f"Synchronization service running. Interval: {self.config['sync_interval']}s")

        # Main loop
        try:
            while True:
                changes = self.monitor.get_changes()
                if changes:
                    self._handle_file_changes(changes)
                time.sleep(self.config["sync_interval"])
        except KeyboardInterrupt:
            logger.info("Synchronization service stopped by user")
        except Exception as e:
            logger.error(f"Unexpected error in main loop: {e}")
