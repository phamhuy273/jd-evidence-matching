"""Cite individual Spring Boot settings without indexing arbitrary configuration values."""

import re


_ENUM_VALUES = {
    "spring.main.web-application-type": {"none", "reactive", "servlet"},
    "spring.main.banner-mode": {"off", "console", "log"},
    "spring.jpa.hibernate.ddl-auto": {"none", "validate", "update", "create", "create-drop"},
    "spring.jpa.open-in-view": {"true", "false"},
    "spring.sql.init.mode": {"always", "embedded", "never"},
    "spring.main.lazy-initialization": {"true", "false"},
}
_DB_ENUM_VALUES = {
    "spring.datasource.driver-class-name": {
        "org.postgresql.driver": "postgresql",
        "com.mysql.cj.jdbc.driver": "mysql",
        "com.mysql.jdbc.driver": "mysql",
    },
    "spring.jpa.database": {
        "postgresql": "postgresql",
        "mysql": "mysql",
    },
    "spring.jpa.database-platform": {
        "org.hibernate.dialect.postgresqldialect": "postgresql",
        "org.hibernate.dialect.postgresql10dialect": "postgresql",
        "org.hibernate.dialect.mysqldialect": "mysql",
        "org.hibernate.dialect.mysql8dialect": "mysql",
        "org.hibernate.dialect.mysql57dialect": "mysql",
    },
}
_KEY_ONLY = {"spring.application.name", "spring.profiles.active", "spring.config.activate.on-profile",
             "spring.datasource.url"}
_SETTING = re.compile(r"^[ \t]*(spring\.[\w.-]+)[ \t]*[=:][ \t]*(\S.*)$")
_JDBC = re.compile(r"jdbc:(postgresql|mysql|mariadb|h2):", re.I)
_REDIS_KEY = re.compile(r"spring\.(?:data\.)?redis\.(?:host|port|url|database|cluster\.nodes|sentinel\.master)")
_REDIS_SCHEME = re.compile(r"rediss?://", re.I)


def properties_chunks(path, content):
    continued = False
    for number, line in enumerate(content.splitlines(), 1):
        if not continued and line.lstrip().startswith(("#", "!")):
            continue
        continuation_line = continued
        # In Java properties an odd number of trailing backslashes continues the value.
        continued = (len(line) - len(line.rstrip("\\"))) % 2 == 1
        if continuation_line or continued or not (match := _SETTING.match(line)):
            continue
        key, value = match.groups()
        end = match.end(1)
        tags = ["springboot", "spring"]
        if key in _ENUM_VALUES and value.strip().lower() in _ENUM_VALUES[key]:
            end = match.start(2) + len(value.rstrip())
        elif key in _DB_ENUM_VALUES and (db_tag := _DB_ENUM_VALUES[key].get(value.strip().lower())):
            end = match.start(2) + len(value.rstrip())
            tags.append(db_tag)
        elif key == "spring.datasource.url" and (scheme := _JDBC.match(value)):
            end = match.start(2) + scheme.end()
            if scheme[1].lower() in ("postgresql", "mysql"):
                tags.append(scheme[1].lower())
        elif _REDIS_KEY.fullmatch(key):
            tags.append("redis")
            if key.endswith(".url") and (scheme := _REDIS_SCHEME.match(value)):
                end = match.start(2) + scheme.end()
        elif key not in _KEY_ONLY:
            continue
        yield dict(file_path=path, class_name=None, method_name=None, start_line=number, end_line=number,
                   context_header=f"// File: {path}\n// Lines: {number}-{number}",
                   chunk_content=line[:end], chunk_type="CONFIG_SPRING_PROPERTIES", framework_tags=tags)
