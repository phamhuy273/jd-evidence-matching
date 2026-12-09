"""Database server images as evidence in deployment configuration."""

import re

import yaml
from yaml.nodes import MappingNode, ScalarNode


_IMAGES = {
    "mysql": "mysql", "library/mysql": "mysql", "mysql/mysql-server": "mysql", "bitnami/mysql": "mysql",
    "redis": "redis", "library/redis": "redis", "bitnami/redis": "redis",
    "redis/redis-stack": "redis", "redis/redis-stack-server": "redis",
}
_FROM = re.compile(r"(?im)^[ \t]*FROM[ \t]+(?:--platform=\S+[ \t]+)?([^\s#]+)")
_REFERENCE = re.compile(r"(?:docker\.io/)?([a-z0-9/-]+)(?::[\w][\w.-]{0,127})?(?:@sha256:[a-f0-9]{64})?", re.ASCII)


def _entry(mapping, name):
    if isinstance(mapping, MappingNode):
        entries = [(key, value) for key, value in mapping.value if isinstance(key, ScalarNode) and key.value == name]
        return entries[0] if len(entries) == 1 else None
    return None


def _images(language, text):
    if language == "dockerfile":
        for line, source in enumerate(text.splitlines(), 1):
            if match := _FROM.match(source):
                yield line, match[0], match[1]
        return
    try:
        entry = _entry(yaml.compose(text, Loader=yaml.BaseLoader), "services")
    except (yaml.YAMLError, RecursionError):
        return
    if not entry or not isinstance(entry[1], MappingNode):
        return
    for _, service in entry[1].value:
        image = _entry(service, "image")
        if image:
            key, value = image
            if (isinstance(value, ScalarNode) and key.start_mark.line == value.end_mark.line
                    and key.end_mark.index < value.start_mark.index):
                yield key.start_mark.line + 1, text[key.start_mark.index:value.end_mark.index], value.value


def add_database_image_chunks(path, language, content, chunks):
    """Cite only the actual service image, excluding credentials elsewhere in the configuration."""
    if "mysql" not in content and "redis" not in content:
        return
    existing = {(c["start_line"], c["chunk_content"]): c for c in chunks if c["start_line"] == c["end_line"]}
    for line, snippet, image in _images(language, content):
        ref = _REFERENCE.fullmatch(image)
        tag = _IMAGES.get(ref[1]) if ref else None
        if not tag:
            continue
        if (line, snippet) in existing:
            existing[line, snippet]["database_tags"] = [tag]
        else:
            chunk = dict(file_path=path, class_name=None, method_name=None, start_line=line, end_line=line,
                         context_header=f"// File: {path}\n// Lines: {line}-{line}",
                         chunk_content=snippet, chunk_type="CONFIG_DATABASE_IMAGE", database_tags=[tag])
            existing[line, snippet] = chunk
            chunks.append(chunk)
