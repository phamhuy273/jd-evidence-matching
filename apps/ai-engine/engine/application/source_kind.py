"""Classify the context of a citation using its snapshot path and chunk type."""

import re


_TEST_DIRECTORY = re.compile(r"(?:^|/)(?:tests?|__tests__|e2e|cypress|playwright|androidTest|integrationTest|testFixtures)(?:/|$)", re.I)
_JS_PY_TEST = re.compile(r"(?:\.(?:spec|test)\.[jt]sx?$|^(?:test_.+|.+_test|conftest)\.py$)", re.I)
_JVM_TEST = re.compile(r"(?:Test|Tests|IT)\.(?i:java|kt)$")


def is_test_path(path):
    filename = path.rsplit("/", 1)[-1]
    return bool(_TEST_DIRECTORY.search(path) or _JS_PY_TEST.search(filename) or _JVM_TEST.search(filename))


def source_kind(path, chunk_type):
    is_config = chunk_type.startswith("CONFIG_")
    if is_test_path(path) or is_config and re.fullmatch(r"application-tests?\.(?:properties|ya?ml)", path.rsplit("/", 1)[-1], re.I):
        return "test_configuration" if is_config else "test"
    return "configuration" if is_config else "application"
