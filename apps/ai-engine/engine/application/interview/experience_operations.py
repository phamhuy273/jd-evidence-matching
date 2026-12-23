"""Conservative operation signatures for public examples and interview anchors."""
import re

# Ignore quoted payloads and comments before looking for annotations or calls.
_NOISE = re.compile(r'''//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`''', re.S)
_VERB = re.compile(r'@(Get|Post|Put|Patch|Delete)Mapping\b|@(Get|Post|Put|Patch|Delete)\s*\(|'
                   r'\bRequestMethod\.(GET|POST|PUT|PATCH|DELETE)\b|'
                   r'@\w+\.(get|post|put|patch|delete)\s*\(')
_ACTION = re.compile(r'\b(create|insert|add|save|register|update|change|edit|replace|delete|remove|clear|'
                     r'list|find|get|load|search|read|fetch|query|select|map|convert|normalize|validate)'
                     r'(?=[A-Z_(]|\s*\()')
_GROUPS = {
    "delete": "delete remove clear", "update": "update edit change replace",
    "create": "add create register insert", "save": "save",
    "read": "list find get load search read fetch query select",
    "map": "map convert normalize", "validate": "validate",
}
_ACTIONS = {v: k for k, words in _GROUPS.items() for v in words.split()}
_DECORATOR = re.compile(r'@[\w.]+(?:\s*\((?:[^()]|\([^()]*\))*\))?')


def operation_for(source):
    code = _NOISE.sub(" ", source["code"])
    # Metadata such as @Endpoint({ ... }) contains braces before the method body.
    signature = _DECORATOR.sub(" ", code).split("{", 1)[0]
    verbs = {match[match.lastindex].lower() for match in _VERB.finditer(code)}
    if len(verbs) > 1:
        return "unknown"
    if verbs:
        verb = verbs.pop()
        if re.search(r'\b(?:MultipartFile|UploadedFile|FileInterceptor|upload\w*|download\w*|serveFile|completeUpload)\b', code):
            return "http_" + verb + "_file"
        for action in ("retry", "restore", "cancel", "receive", "copy", "alloc"):
            if re.search(r"\b"+action+r"(?:[A-Z]\w*)?\s*\(",signature):
                return "http_" + verb + "_" + action
        if verb == "get":
            if re.search(r'\b(?:delete|remove)\w*\s*\(', signature):
                return "http_get_delete"
            if re.search(r'\b(?:Pageable|PageRequest|PageResult|Page|page|pageNum|offset|limit)\b', signature):
                return "http_get_page"
            if re.search(r'\b(?:List|Set|Collection|Array|Flux)\s*<|\[\]|'
                         r'\b(?:getAll|findAll|list|\w+List)\w*\s*\(', signature):
                return "http_get_list"
            if re.search(r'@(?:PathVariable|Param)\b|\b(?:detail|findOne|\w+Id|id)\b',code):
                return "http_get_detail"
        # POST endpoints can also perform updates/deletions. Keep them distinct.
        if verb == "post":
            action = _ACTION.search(signature)
            if re.search(r'\bprocessUpdate\w*\s*\(', signature):
                return "http_post_update"
            if re.search(r'\bprocess(?:Creation|New)\w*\s*\(', signature):
                return "http_post_create"
            if action and _ACTIONS[action[1]] in ("delete", "update", "create"):
                return "http_post_" + _ACTIONS[action[1]]
            if action and action[1] in ("search", "find", "query"):
                return "http_post_search"
        return "http_" + verb
    if re.search(r'\b(?:ApplicationRunner|CommandLineRunner)\b', code):
        return "startup"
    if re.search(r'\bsignIn\s*\(', code):
        return "sign_in"
    if re.search(r'\btoValidate\s*\(', code):
        return "validate"
    if re.search(r'\b(?:clear|invalidate|evict)\w*Cache\w*\s*\(', signature, re.I):
        return "cache_invalidate"
    if re.search(r'\b(?:WebClient|RestTemplate|HttpClient|RestClient|webClient|restTemplate|axios)\b'
                 r'|\.retrieve\s*\(\s*\)|\.exchangeToMono\s*\(', code):
        return "http_client"
    if re.search(r'@Transactional\s*\(\s*readOnly\s*=\s*true', code):
        return "read"
    if re.search(r'\baddPaginationModel\s*\(', signature):
        return "pagination"
    if re.search(r'\b(?:toDto\w*|\w+To\w+|mapRow)\s*\(', signature):
        return "map"
    action = _ACTION.search(signature)
    if action:
        return _ACTIONS[action[1]]
    if re.search(r'\breturn\s+[^;]*\.map\s*\(', code):
        return "map"
    return "unknown"
