import pytest

from engine.application.evidence.evidence_intent import evidence_intent
from engine.application.evidence.evidence_selection import select_evidence
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks
from engine.infrastructure.purpose_query import Candidate


def roles(code, path="src/contracts.ts"):
    lang = "tsx" if path.endswith(".tsx") else "typescript"
    chunks = enterprise_chunks(path, code, lang)
    return {t for chunk in chunks for t in chunk_evidence_tags(chunk) if t.startswith("role_ts_")}


def test_contract_requires_named_typed_members_in_the_citation():
    assert roles("export interface InvoiceResponse { id: string }") == {"role_ts_response_contract"}
    assert roles("export type InvoiceRequestDto = { id?: number; }") == {"role_ts_request_contract"}
    for code in ('const text = "interface XRequest { id: string }";',
                 "/* interface XRequest { id: string } */ export const n = 2;",
                 "interface XResponse {}", "type XResponse = unknown;",
                 "type XResponse = { data: any }", "interface PanelProps { title: string }"):
        assert not roles(code)
    assert not roles("export const Card = () => <b>Response</b>", "src/Card.tsx")
    assert not roles("export interface InvoiceResponse { id: string }", "tests/stub.ts")


def test_response_is_cited_as_its_own_declaration_between_unrelated_types():
    decl = "export interface InvoiceResponse { id: string }"
    source = "export type Other = number;\n" + decl + "\nexport type More = string;"
    chunks = enterprise_chunks("api/types.ts", source, "typescript")
    matches = [c for c in chunks if "role_ts_response_contract" in chunk_evidence_tags(c)]
    assert [(c["start_line"], c["end_line"], c["chunk_content"]) for c in matches] == [(2, 2, decl)]


def test_request_payload_needs_same_typed_parameter_and_a_real_http_options_shape():
    route = """export async function approve(payload: InvoicePayload) {
        return send("/invoices", {method: "POST", body: JSON.stringify(payload)});
    }"""
    wrapper = "function send(path: string, options: RequestInit) { return fetch(path, options); }\n"
    assert roles(wrapper + route) == {"role_ts_request_contract"}
    assert roles(route.replace("send(", "fetch(")) == {"role_ts_request_contract"}
    assert not roles(route)
    assert not roles(wrapper + route.replace("JSON.stringify(payload)", "JSON.stringify(other)"))
    assert not roles(wrapper + route.replace("payload: InvoicePayload", "payload: any"))
    assert not roles(wrapper + route.replace("return send(", "const send = mockClient; return send("))
    assert not roles(wrapper + "send = otherClient;\n" + route)
    assert not roles("type RequestInit = { value: string };\n" + wrapper + route)


@pytest.mark.parametrize(("phrase", "intent"), [
    ("Implement typed request and response contracts with TypeScript.", "api_contracts"),
    ("Định nghĩa kiểu dữ liệu đầu vào bằng TypeScript.", "request_contract"),
    ("Thiết kế kiểu phản hồi bằng TypeScript.", "response_contract"),
    ("Call an API using TypeScript.", "technology"),
])
def test_query_intent(phrase, intent):
    assert evidence_intent("TypeScript", "LANGUAGE", phrase) == intent


def test_combined_contract_requires_both_sides_within_visible_top_five():
    def candidate(i, side):
        return Candidate(1, "app/contracts.ts", i, i, "AST_INTERFACE", f"source-{i}", .95 - i * .01,
                         ["typescript", f"role_ts_{side}_contract"], None, False)

    rows = [candidate(i, "response") for i in range(6)]
    sources = {1: ("https://github.com/example/example", "abc")}
    hits, level = select_evidence("TypeScript", "api_contracts", rows, sources, .35)
    assert level == "technology_only" and {h["evidence_role"] for h in hits} == {"response_contract"}
    hits, level = select_evidence("TypeScript", "api_contracts", rows + [candidate(6, "request")], sources, .35)
    assert level == "intent_match" and len(hits) == 5
    assert [h["evidence_role"] for h in hits[:2]] == ["response_contract", "request_contract"]
