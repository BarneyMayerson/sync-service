from pathlib import Path

import requests
from loguru import logger


class YandexDisk:
    """Class for working with Yandex.Disk"""

    BASE_URL = "https://cloud-api.yandex.net/v1/disk/resources"

    def __init__(self, token: str, cloud_folder: str) -> None:
        """Init Yandex.Disl client

        Args:
            token (str): OAuth-token
            cloud_folder (str): folder for syncronization
        """

        self.token = token
        self.cloud_folder = cloud_folder
        self.headers = {
            "Authorization": f"OAuth {token}",
            "Content-Type": "application/json",
        }

    def _make_request(self, method: str, url: str, **kwargs) -> requests.Response | None:
        """Make HTTP request with error handling

        Args:
            method (str)
            url (str):

        Returns:
            requests.Response | None
        """

        try:
            response = requests.request(method=method, url=url, timeout=10, **kwargs)

            if response.status_code not in [200, 201, 202]:
                logger.error(f"Error {response.status_code}: {response.text}")
                return None

            return response

        except requests.exceptions.RequestException as e:
            logger.error(f"Network exception: {e}")
            return None

    def _ensure_cloud_folder_exists(self) -> bool:
        """Create a folder in the cloud if in does't exist"""
        url = f"{self.BASE_URL}?path={self.cloud_folder}"
        response = self._make_request("GET", url, headers=self.headers)

        if response is None:
            response = self._make_request("PUT", url, headers=self.headers)
            return response is not None

        return True

    def load(self, local_path: str) -> bool:
        """
        Uploads a file to the cloud

        Args:
            local_path: local filepath

        Returns:
            True if success, False otherwise
        """
        if not Path(local_path).exists():
            logger.error(f"Local file does'n exist: {local_path}")
            return False

        filename = Path(local_path).name
        cloud_path = f"{self.cloud_folder}/{filename}"

        url = f"{self.BASE_URL}/upload?path={cloud_path}&overwrite=true"
        response = self._make_request("GET", url, headers=self.headers)

        if response is None:
            return False

        upload_url = response.json().get("href")

        try:
            with Path.open(local_path, "rb") as file:
                upload_response = requests.put(upload_url, files={"file": file}, timeout=10)

            if upload_response.status_code in [200, 201, 202]:
                logger.info(f"File has been uploaded: {filename}")
                return True

            logger.error(f"Uploading error: {upload_response.text}")
            return False
        except Exception as e:
            logger.error(f"Uploading file error {filename}: {e}")
            return False

    def reload(self, local_path: str) -> bool:
        """
        Overwrites a file in the cloud

        Args:
            local_path: local filepath

        Returns:
            True if success, False otherwise
        """
        # В API Яндекс.Диска перезапись происходит автоматически
        # при загрузке с тем же именем и параметром overwrite=true
        return self.load(local_path)

    def delete(self, filename: str) -> bool:
        """
        Deletes a file from the cloud

        Args:
            filename:

        Returns:
            True if success, False otherwise
        """
        cloud_path = f"{self.cloud_folder}/{filename}"
        url = f"{self.BASE_URL}?path={cloud_path}&permanently=true"
        response = self._make_request("DELETE", url, headers=self.headers)

        if response is not None:
            logger.info(f"File has been deleted: {filename}")
            return True

        return False

    def get_info(self) -> dict | None:
        """
        Gets information about files in the cloud

        Returns:
            A dictionary with information about the files, or None on error.
        """
        url = f"{self.BASE_URL}?path={self.cloud_folder}"
        response = self._make_request("GET", url, headers=self.headers)

        if response is None:
            return None

        data = response.json()
        files_info = {}

        if "_embedded" in data and "items" in data["_embedded"]:
            for item in data["_embedded"]["items"]:
                if item["type"] == "file":
                    files_info[item["name"]] = {
                        "path": item["path"],
                        "modified": item["modified"],
                        "size": item["size"],
                    }

        return files_info
