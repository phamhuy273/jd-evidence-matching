"""Read source-side requirement cues. Every matched mention keeps its original offsets."""

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass

from engine.application.evidence.evidence_scope import retrievable_skill_names, technology_mentions


_SENTENCES = re.compile(r"\n+|(?<=[.!?;])(?=\s|$)")
_PREFERRED = re.compile(r"\b(?:ưu tiên|điểm cộng|lợi thế|khuyến khích|nice[- ]to[- ]have|"
                        r"prefer(?:red|able)?|desirable|optional|a plus|a bonus)\b", re.I)
_NEGATIVE = re.compile(r"\b(?:không (?:yêu cầu|bắt buộc|đòi hỏi|cần)|"
                       r"(?:not|never) (?:an? )?(?:required|mandatory|requirement|needed)|"
                       r"(?:do|does) not (?:require|need)|no (?:prior )?experience (?:required|needed)|"
                       r"not (?:necessary|a prerequisite))\b", re.I)
_MANDATORY = re.compile(r"\b(?:bắt buộc|yêu cầu|cần (?:biết|có|thành thạo)|mandatory|required|"
                        r"must(?:[- ]have)?|requirements?|essential)\b", re.I)
_HISTORICAL = re.compile(r"\b(?:trước đây|trước kia|từng dùng|đã từng sử dụng|"
                         r"formerly used|previously used|used to use|previous stack)\b", re.I)
# "Work with the Frontend team (ReactJS)" names another team's technology.
_OTHER_TEAM = re.compile(r"\b(?:phối hợp|hợp tác|trao đổi|làm việc (?:chặt chẽ )?(?:với|cùng)|collaborat\w*|"
                         r"work(?:ing)? (?:closely )?(?:with|alongside)|partner(?:ing)? with)\b[^,;.]*?"
                         r"\b(?:đội ngũ|đội|nhóm|team|bộ phận|phòng|developers?|engineers?)\b[^,;.]*?"
                         r"\b(?:front[- ]?end|back[- ]?end|mobile|devops|data|qa|qc|tester|design(?:er)?|thiết kế|AI)\b"
                         r"(?:[- ](?:team|developers?|engineers?))?\s*(?:\(|dùng|sử dụng|using)?\s*$|"
                         r"\b(?:phối hợp|hợp tác|collaborat\w*|work(?:ing)? (?:closely )?(?:with|alongside))\b[^,;.]*?"
                         r"\b(?:front[- ]?end|back[- ]?end|mobile|devops|data|qa|qc|design)\s+"
                         r"(?:team|developers?|engineers?)\s*(?:\(|using)?\s*$", re.I)
NOT_REQUIRED = frozenset({"NEGATED", "HISTORICAL", "OTHER_TEAM"})
_SEPARATOR = re.compile(r"[,;]|\b(?:and|but|while|whereas|và|nhưng|còn)\b", re.I)
_CONTRAST = re.compile(r"\b(?:but|while|whereas|nhưng|còn)\b", re.I)
_CHOICE = r"(?:and/or|và/hoặc|hoặc(?: là)?|hay(?: là)?|or)"
_OR = re.compile(r"\b" + _CHOICE + r"\b", re.I)
_LIST_LINK = re.compile(r"\s*(?:v?\d+(?:\.\d+)*(?:\+)?\s*)?(,?\s*(?:" + _CHOICE + r"|và|and)|,|&|/)\s*", re.I)
_ONE_OF = re.compile(r"\b(?:(?:one|1|any)\s+of|(?:một|1)\s+trong(?:\s+số)?|"
                     r"ít nhất\s+(?:một|1)(?=\s+(?:hệ quản trị|cơ sở dữ liệu|ngôn ngữ|công nghệ|"
                     r"công cụ|thư viện|framework|database|CSDL)\b))\b", re.I)
# A project normally runs on one relational engine, so a slash between them means either.
_INTERCHANGEABLE = frozenset({"MySQL", "PostgreSQL", "MariaDB", "Oracle", "SQL Server"})
_KNOWN = frozenset(retrievable_skill_names())
# Collect the names on either side of commas/choice words even when Gemini
# omitted an unsupported option. These extra spans can mark a group for review;
# they can never create a scorable skill.
_CONNECTORS = re.compile(r",|\b" + _CHOICE + r"\b", re.I)
_PRODUCT = r"(?:SQL\s+Server|Redux\s+Toolkit|React\s+Query|[\w][\w#+/-]*(?:\.[\w-]+)*)"
_PRECEDING_PRODUCT = re.compile(r"(?<![\w.])(" + _PRODUCT + r")\s*$", re.I)
_FOLLOWING_PRODUCT = re.compile(r"\s*(" + _PRODUCT + r")", re.I)
_NON_PRODUCTS = frozenset("and or hoặc hay và với with require required cần ưu know "
                          "understand preferred experience have use dùng biết thành kinh có "
                          "ideally preferably build implement the a an familiarity etc v.v".split())
_BULLET_PRODUCT = re.compile(r"[ \t]*(?:[-*•]|\d+[.)])[ \t]+([\w#+./-]+(?:[ \t]+[\w#+./-]+){0,2}?)[ \t]*[,;.]?[ \t]*", re.I)
_HEADING = re.compile(r"(?:kỹ năng |yêu cầu |công nghệ |qualifications? |skills? )?"
                      r"(?:bắt buộc|ưu tiên|khuyến khích|yêu cầu|required|requirements?|"
                      r"mandatory|preferred|nice[- ]to[- ]have)(?: skills?| qualifications?)?\s*:?", re.I)


@dataclass(frozen=True)
class Mention:
    start: int
    end: int
    source: str
    importance: str | None
    alternatives: tuple[str, ...]
    unresolved: bool


def _choice_spans(sentence):
    spans = list(technology_mentions(sentence))
    if not spans or not (_OR.search(sentence) or _ONE_OF.search(sentence)):
        return spans
    extra = {}
    for link in _CONNECTORS.finditer(sentence):
        left = _PRECEDING_PRODUCT.search(sentence, 0, link.start())
        right = _FOLLOWING_PRODUCT.match(sentence, link.end())
        for item in (left, right):
            if item is None:
                continue
            start, end = item.span(1)
            name = sentence[start:end]
            if (name.casefold() in _NON_PRODUCTS or re.fullmatch(r"v?\d+(?:\.\d+)*\+?", name, re.I)
                    or any(lo < end and start < hi for lo, hi, _ in spans)):
                continue
            extra[start, end] = name
    return sorted(spans + [(lo, hi, name) for (lo, hi), name in extra.items()])


def _priority(words):
    if _PREFERRED.search(words):
        return "PREFERRED"
    if _NEGATIVE.search(words):
        return "NEGATED"
    if _MANDATORY.search(words):
        return "MANDATORY"
    if _HISTORICAL.search(words):
        return "HISTORICAL"
    return None


def alternative_id(names):
    digest = hashlib.sha256("|".join(sorted(names)).encode("utf-8")).hexdigest()[:16]
    return "any-" + digest


def exact_excerpt(quote, text):
    """Recover only whitespace variations, as an actual slice of the uploaded text."""
    if not quote or quote in text:
        return quote
    pattern = r"\s+".join(map(re.escape, quote.split()))
    matches = re.finditer(pattern, text)
    match = next(matches, None)
    if match and next(matches, None) is None and match.end() - match.start() <= 1000:
        return match.group()
    return None


def _source_sentences(text):
    start = 0
    for boundary in _SENTENCES.finditer(text):
        # Keep formatting-only wraps in one sourced clause ("Java or\nPython",
        # "Java\n17", "Spring\nBoot"). Headings, bullets and new priority cues start clauses.
        if boundary.group() in ("\n", "\r\n"):
            before = text[start:boundary.start()].rstrip()
            after = text[boundary.end():boundary.end() + 120].lstrip(" \t")
            if before.endswith(":") and _ONE_OF.search(before) and _CONNECTORS.search(after.split("\n", 1)[0]):
                continue
            if (before and before[-1] not in ".!?;:" and not _HEADING.fullmatch(before.strip())
                    and not re.match(r"[-*•]|\d+[.)]\s|(?:bắt buộc|yêu cầu|ưu tiên|không yêu cầu|"
                                     r"require[d]?|preferred|mandatory|nice[- ]to[- ]have)\b", after, re.I)):
                continue
        if boundary.start() > start:
            yield start, text[start:boundary.start()]
        start = boundary.end()
    if start < len(text):
        yield start, text[start:]


def _flatten_choice_bullets(text):
    """Read a one-of heading and bare product bullets as one list, preserving source offsets."""
    lines = text.splitlines(keepends=True)
    in_list = False
    for i, line in enumerate(lines):
        item = _BULLET_PRODUCT.fullmatch(line.rstrip("\r\n")) if in_list else None
        if item:
            # Remove the previous line break and replace only the bullet prefix.
            # The original text is still used for the displayed quote.
            previous = lines[i - 1]
            lines[i - 1] = previous.rstrip(" \t\r\n,;.").ljust(len(previous))
            prefix = " " if previous.rstrip().endswith(":") else ","
            lines[i] = prefix.ljust(item.start(1)) + line[item.start(1):]
        else:
            in_list = line.rstrip().endswith(":") and bool(_ONE_OF.search(line))
    return "".join(lines)


def _alternative_sets(names, links, one_of):
    groups = {}
    if one_of and len(set(names)) > 1 and not any(_OR.search(link) for link in links):
        # The heading gives "one of Java, Python and JavaScript" its choice semantics.
        return dict.fromkeys(range(len(names)), tuple(dict.fromkeys(names)))
    start = 0
    if not any(_OR.search(link) for link in links):
        # "relational database MySQL/PostgreSQL" asks for one engine, unlike "HTML/CSS".
        while start < len(names):
            end = start
            while end < len(links) and links[end] == "/" and {names[end], names[end + 1]} <= _INTERCHANGEABLE:
                end += 1
            group = tuple(dict.fromkeys(names[start:end + 1]))
            if len(group) > 1:
                groups.update(dict.fromkeys(range(start, end + 1), group))
            start = end + 1
        return groups
    while start < len(names):
        end = start
        # Leading commas can enumerate choices ("A, B or C"). A comma following
        # a finished choice starts another criterion ("A or B, C or D").
        while end < len(links) and links[end] in (",", "/"):
            end += 1
        first_choice = end
        # "A or B/C" is one choice of three; the slash joins the last option's equivalents.
        while end < len(links) and (_OR.search(links[end]) or end > first_choice and links[end] == "/"):
            end += 1
        if end > first_choice:
            group = tuple(dict.fromkeys(names[start:end + 1]))
            if len(group) > 1:
                groups.update(dict.fromkeys(range(start, end + 1), group))
        start = end + 1
    return groups


def _sentence_mentions(offset, sentence, spans, heading, source):
    # Read priority cues once per coordinated list, splitting independent predicates.
    # "Java and Python are mandatory, Docker is preferred" has two predicates.
    i = 0
    while i < len(spans):
        j = i + 1
        links = []
        while j < len(spans):
            gap = sentence[spans[j - 1][1]:spans[j][0]]
            link = _LIST_LINK.fullmatch(gap)
            if not link:
                break
            links.append(link.group(1).strip(", ").casefold() or ",")
            j += 1
        previous = spans[i - 1][1] if i else 0
        following = spans[j][0] if j < len(spans) else len(sentence)
        prefix = sentence[previous:spans[i][0]]
        suffix = sentence[spans[j - 1][1]:following]
        if i:
            prefix = _SEPARATOR.split(prefix)[-1]
        else:
            prefix = _CONTRAST.split(prefix)[-1]
        if j < len(spans):
            suffix = _SEPARATOR.split(suffix)[0]
        else:
            suffix = _CONTRAST.split(suffix)[0]
        initial, final = _priority(prefix), _priority(suffix)
        priority = _priority(prefix + " " + suffix) or heading
        if (re.search(r"\bno\s+(?:(?:prior|previous)\s*)?(?:(?:experience|knowledge)\s+(?:in|of|with)\s*)?$", prefix, re.I)
                and re.match(r"\s*(?:(?:experience|knowledge)\s+)?(?:is\s+)?(?:required|needed)\b", suffix, re.I)):
            priority = "NEGATED"
        if not initial and not final and _OTHER_TEAM.search(prefix):
            priority = "OTHER_TEAM"
        # An unsupported branch cannot silently turn the other branch into a must-have.
        left_unknown = re.search(r"\b" + _CHOICE + r"\s*$", prefix, re.I)
        right_unknown = re.match(r"\s*(?:v?\d+(?:\.\d+)*\+?\s*)?" + _CHOICE + r"\b", suffix, re.I)
        names = [name for _, _, name in spans[i:j]]
        groups = _alternative_sets(names, links, _ONE_OF.search(prefix))
        for k, (start, end, name) in enumerate(spans[i:j]):
            group = groups.get(k, ())
            touches_unknown = ((left_unknown and (k == 0 or names[0] in group))
                               or (right_unknown and (k == len(names) - 1 or names[-1] in group)))
            member_priority = priority
            if initial and final and initial != final and len(names) > 1:
                # In "require Java, Docker is preferred" each cue binds its nearest criterion.
                member_priority = final if k == len(names) - 1 or names[-1] in group else initial
            if name not in _KNOWN and not any(option in _KNOWN for option in group):
                continue
            unresolved = bool(touches_unknown) or any(option not in _KNOWN for option in group)
            yield name, Mention(offset + start, offset + end, source,
                                member_priority, group, unresolved)
        i = j


def source_mentions(text):
    by_name = defaultdict(list)
    heading = None
    for offset, sentence in _source_sentences(_flatten_choice_bullets(text)):
        line = sentence.strip()
        if not line:
            continue
        if _HEADING.fullmatch(line):
            heading = _priority(line)
            continue
        if line.endswith(":"):
            heading = None
        spans = _choice_spans(sentence)
        source = text[offset:offset + len(sentence)].strip()
        for name, mention in _sentence_mentions(offset, sentence, spans, heading, source):
            by_name[name].append(mention)
    return by_name


def in_excerpt(mentions, text, quote):
    if not quote:
        return mentions
    result = []
    pos = text.find(quote)
    for mention in mentions:
        while pos != -1 and pos + len(quote) < mention.end:
            pos = text.find(quote, pos + len(quote))
        if pos == -1:
            break
        if pos <= mention.start:
            result.append(mention)
    return result
