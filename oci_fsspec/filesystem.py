import fsspec
from oras.client import OrasClient
import tarfile
import io
from typing import List, Dict


class OCIFileSystem(fsspec.AbstractFileSystem):
    def __init__(self, registry: str, repo: str, tag: str = "latest", **kwargs):
        super().__init__(**kwargs)
        self.registry = registry
        self.repo = repo
        self.tag = tag
        self.client = OrasClient()
        self.layers = self._fetch_layers()

    def _fetch_layers(self) -> List[Dict]:
        """Fetch the manifest and return ordered layers."""
        manifest = self.client.get_manifest(f"{self.registry}/{self.repo}:{self.tag}")
        return manifest.get("layers", [])

    def ls(self, path: str) -> List[str]:
        """List files in the given OCI registry path."""
        file_list = []
        for layer in reversed(self.layers):  # Apply layers top-down
            blob = self.client.pull(layer["digest"])
            with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
                file_list.extend(tar.getnames())
        return list(set(file_list))  # Remove duplicates

    def info(self, path: str) -> Dict:
        """Get file metadata."""
        for layer in reversed(self.layers):
            blob = self.client.pull(layer["digest"])
            with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
                try:
                    tarinfo = tar.getmember(path)
                    return {"name": path, "size": tarinfo.size, "mtime": tarinfo.mtime}
                except KeyError:
                    continue
        raise FileNotFoundError(f"File {path} not found.")

    def open(self, path: str, mode: str = "rb"):
        """Open a file from the OCI registry."""
        for layer in reversed(self.layers):
            blob = self.client.pull(layer["digest"])
            with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
                try:
                    file_obj = tar.extractfile(path)
                    if file_obj:
                        return io.BytesIO(file_obj.read())  # Stream file content
                except KeyError:
                    continue
        raise FileNotFoundError(f"File {path} not found.")
