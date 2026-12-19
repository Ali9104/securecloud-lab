from dataclasses import replace
from uuid import uuid4

import pytest

from backend.config import settings
from backend.storage import (
    CloudStorage,
    ObjectNotFoundError,
)


@pytest.fixture(scope="module")
def storage():
    config = replace(
        settings,
        minio_bucket=f"securecloud-test-{uuid4().hex[:12]}",
    )

    instance = CloudStorage(config)

    yield instance

    for obj in instance.list_files():
        instance.delete(obj["object_name"])

    instance.client.remove_bucket(instance.bucket)


@pytest.fixture
def object_name(storage):
    name = f"tests/{uuid4().hex}"

    yield name

    storage.delete(name)


def test_bucket_exists(storage):
    assert storage.client.bucket_exists(storage.bucket)


def test_bucket_initialization_is_idempotent(storage):
    storage.ensure_bucket()

    assert storage.client.bucket_exists(storage.bucket)


def test_upload_and_download(storage, object_name):
    data = b"SecureCloud integration test"

    result = storage.upload(object_name, data)

    assert result["object_name"] == object_name
    assert result["size"] == len(data)
    assert storage.download(object_name) == data


def test_binary_file(storage, object_name):
    data = bytes(range(256)) * 4096

    storage.upload(object_name, data)

    assert storage.download(object_name) == data


def test_object_metadata(storage, object_name):
    data = b"Metadata test"

    storage.upload(
        object_name,
        data,
        content_type="text/plain",
    )

    info = storage.get_file_info(object_name)

    assert info["object_name"] == object_name
    assert info["size"] == len(data)
    assert info["content_type"] == "text/plain"
    assert info["etag"]


def test_list_objects(storage, object_name):
    storage.upload(object_name, b"Listing test")

    objects = storage.list_files()

    assert any(
        obj["object_name"] == object_name
        for obj in objects
    )


def test_delete_object(storage, object_name):
    storage.upload(object_name, b"Deletion test")

    storage.delete(object_name)

    with pytest.raises(ObjectNotFoundError):
        storage.download(object_name)


def test_missing_object(storage):
    with pytest.raises(ObjectNotFoundError):
        storage.download(uuid4().hex)


def test_missing_object_metadata(storage):
    with pytest.raises(ObjectNotFoundError):
        storage.get_file_info(uuid4().hex)


def test_delete_missing_object(storage):
    storage.delete(uuid4().hex)


@pytest.mark.parametrize(
    "name",
    ["", "   ", "a" * 1025, None],
)
def test_invalid_object_name(storage, name):
    with pytest.raises(ValueError):
        storage.upload(name, b"data")


def test_large_file(storage, object_name):
    data = b"A" * (10 * 1024 * 1024)

    storage.upload(object_name, data)

    assert storage.download(object_name) == data