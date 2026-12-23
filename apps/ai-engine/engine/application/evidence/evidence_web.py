"""Detect HTML template constructs and distinguish HTTP endpoint definitions from API clients."""

from html.parser import HTMLParser
import re
from engine.application.evidence.source_kind import is_test_path


_LOGIN_PATH = re.compile(r"/?(?:[\w-]+/)*(?:login|signin|sign-in)/?", re.I)


class _TemplateSignals(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = set()
        self.form_roles = ()
        self.form_id = None

    def handle_starttag(self, tag, attrs):
        if tag not in _HTML_ELEMENTS:
            return
        self.tags.update(("html", "source"))
        if any(name.startswith(("th:", "data-th-")) and value for name, value in attrs):
            self.tags.add("thymeleaf")
        fields = dict(attrs)
        if tag == "form":
            self.form_roles = ()
            self.form_id = fields.get("id")
            target = fields.get("th:action") or fields.get("data-th-action")
            method = fields.get("th:method") or fields.get("data-th-method") or fields.get("method") or ""
            if method.strip().lower() == "post":
                if target:
                    expression = re.fullmatch(r"@\{(/[^{}]*)\}", target.strip())
                    if expression and _LOGIN_PATH.fullmatch(expression[1]):
                        self.form_roles = ("role_html_login_form", "role_thymeleaf_login_form")
                elif _LOGIN_PATH.fullmatch((fields.get("action") or "").strip()):
                    self.form_roles = ("role_html_login_form",)
        elif (tag == "input" and (fields.get("type") or "").lower() == "password"
              and "disabled" not in fields and ("form" not in fields or fields.get("form") == self.form_id)):
            self.tags.update(self.form_roles)

    def handle_endtag(self, tag):
        if tag == "form":
            self.form_roles = ()
            self.form_id = None


_HTML_ELEMENTS = set("""html head body title meta link style script main header footer nav section article aside
div span p a h1 h2 h3 h4 h5 h6 form input button label select option textarea fieldset legend table thead tbody
tfoot tr td th ul ol li dl dt dd img picture source video audio canvas svg template slot noscript details summary
strong em b i code pre br hr figure figcaption time progress dialog iframe blockquote address small""".split())


def template_tags(text):
    parser = _TemplateSignals()
    try:
        parser.feed(text)
        parser.close()
    except (AssertionError, ValueError):
        # A partial fragment from a split file can have an incomplete declaration.
        pass
    return parser.tags


_PY_ROUTE = re.compile(r"@\w+(?:\.\w+)*\.(?:get|post|put|delete|patch|api_route|route)\s*\(")
_JS_VERB = r"\s*\.\s*(?:get|post|put|patch|delete|route)\s*\("
_JS_ROUTE = re.compile(r"\b(?:(?:app|\w*[rR]outer|routes|server|fastify)|(?:express\s*\.\s*)?Router\s*\(\s*\))" + _JS_VERB)


def express_handler(code):
    """A health check that returns a constant is a route, but it shows little about building an API."""
    if len(re.findall(_JS_VERB, code)) >= 2 or re.search(r"\breq(?:uest)?\s*\.|\bawait\b", code):
        return True
    return not re.search(r"=>|\bfunction\b", code)


def http_roles(path, lang, code, imports, *, spring_endpoint=False):
    if is_test_path(path):
        return set()
    path = path.lower()
    roles = set()
    if lang == "java":
        if spring_endpoint:
            roles.add("rest_server")
        if re.search(r"\b(?:jakarta|javax)\.ws\.rs\b", imports + "\n" + code) and re.search(r"@(?:[\w.]+\.)?(?:GET|POST|PUT|PATCH|DELETE|Path)\b", code):
            roles.add("rest_server")
        if re.search(r"org\.springframework\.web\..*(?:WebClient|RestTemplate|RestClient)", imports) and re.search(
            r"\.(?:retrieve|exchangeToMono|exchangeToFlux|getForObject|getForEntity|postForEntity)\s*\(", code
        ):
            roles.add("rest_client")
    elif lang == "python":
        if re.search(r"\b(?:from|import)\s+(?:fastapi|flask|starlette)\b", imports) and _PY_ROUTE.search(code):
            roles.add("rest_server")
        if re.search(r"\b(?:from|import)\s+(?:requests|httpx|aiohttp)\b", imports) and re.search(
            r"\b(?:requests|httpx|session|client)\.(?:get|post|put|patch|delete)\s*\(", code
        ):
            roles.add("rest_client")
    elif lang in ("javascript", "typescript"):
        if (re.search(r'''["'](?:express|koa-router|@koa/router|fastify|hono)["']''', imports) and _JS_ROUTE.search(code)
                or re.search(r"(?:^|/)app/(?:.+/)?route\.[jt]s$", path) and re.search(
                    r"\bexport\s+(?:(?:async\s+)?function|const)\s+(?:GET|POST|PUT|PATCH|DELETE)\b", code
                )
                or re.search(r"(?:^|/)pages/api/.+\.[jt]sx?$", path) and re.search(
                    r"\bres(?:ponse)?\s*(?:\.\s*status\s*\([^()]*\)\s*)?\.\s*(?:json|send|end|redirect)\s*\(", code)):
            roles.add("rest_server")
        if (re.search(r"\b(?:window\.)?fetch\s*\(", code)
                and (re.search(r"\.\s*json\s*\(|\bJSON\.stringify\s*\(", code)
                     or re.search(r"\bfetch\s*\(\s*HTTP_API_PATH\b", code))
                or re.search(r'''["']axios["']''', imports) and re.search(r"\b(?:axios|api|client|http)\.(?:get|post|put|delete|patch|request)\s*\(", code)):
            roles.add("rest_client")
    return roles
