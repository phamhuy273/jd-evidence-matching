from unittest.mock import MagicMock

from engine.application.workflows import indexing
from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks
from engine.chunking.typescript.nest_jwt import file_jwt_evidence


PATH = "backend/auth.service.ts"
SOURCE = """import { JwtService as Tokens } from '@nestjs/jwt';
class AuthService {
  constructor(private readonly jwtService: Tokens, private readonly files: Storage) {}
  login() { return this.jwtService.signAsync({ subject: 1 }); }
  verify(token: string) { return this.jwtService.verifyAsync<Claims>(token); }
  upload() { return this.files.signAsync({}); }
  label() { return 'this.jwtService.verify(token)'; }
}
class Unrelated {
  constructor(private readonly jwtService: Storage) {}
  upload() { return this.jwtService.signAsync({}); }
}
"""


def test_nest_jwt_is_scoped_to_import_binding_class_member_and_call():
    witnesses = file_jwt_evidence(PATH, SOURCE)
    lines = SOURCE.splitlines()
    assert [(row, lines[row][col:end], tags[-1]) for (row, col), (_, end), tags in witnesses] == [
        (3, "this.jwtService.signAsync(", "nest_jwt_sign"),
        (4, "this.jwtService.verifyAsync<Claims>(", "nest_jwt_verify"),
    ]
    assert not file_jwt_evidence(PATH, SOURCE.replace("@nestjs/jwt", "@example/not-jwt"))
    assert not file_jwt_evidence(PATH, SOURCE.replace("JwtService as Tokens", "OtherService as Tokens"))


def test_scoped_jwt_receivers_config_operations_and_shadowing():
    source = """import * as auth from '@nestjs/jwt';
import type { JwtService as Tokens } from '@nestjs/jwt';
const setup = auth.JwtModule.registerAsync({});
const factory = (tokens: Tokens) => tokens.verifyAsync('x');
class Test {
  constructor(private readonly tokens: auth.JwtService) {}
  private readonly explicit = new auth.JwtService();
  decode() { return this.explicit.decode('x'); }
  ok() { const signer = this.tokens; return () => signer.sign({}); }
  okArrow() { return () => this.tokens.sign({}); }
  nested() { return function () { return this.tokens.verify('x'); }; }
  objectMethod() { return { run() { return this.tokens.verify('x'); } }; }
  static other() { return this.tokens.sign({}); }
  local() { const auth = other; return auth.JwtModule.register({}); }
}
function shadow<Tokens>(fake: Tokens) { return fake.sign({}); }
"""
    found = [(start[0] + 1, tags[-1]) for start, _, tags in file_jwt_evidence(PATH, source)]
    assert found == [(3, "nest_jwt_config"), (4, "nest_jwt_verify"), (8, "nest_jwt_decode"),
                     (9, "nest_jwt_sign"), (10, "nest_jwt_sign")]


def test_generic_javascript_jwt_requires_correct_bound_operation():
    source = """import * as crypto from 'jose';
const {sign: issue} = require('jsonwebtoken');
const verify = crypto.jwtVerify;
function check(t) { return verify(t); }
const token = issue({});
function wrong(verify) { return verify('x'); }
const unused = crypto.importJWK({});
const storage = {sign() {}};
storage.sign({});
const signed = new crypto.SignJWT({}).setIssuedAt().sign(key);
"""
    found = [(start[0] + 1, tags) for start, _, tags in file_jwt_evidence("src/auth.js", source)]
    assert sorted(found) == [(4, ("jwt", "jwt_verify")), (5, ("jwt", "jwt_sign")),
                             (10, ("jwt",)), (10, ("jwt", "jwt_sign"))]
    raw = {"file_path": "src/auth.js", "chunk_type": "AST_FUNCTION", "source_imports": ["import * as crypto from 'jose';"],
           "chunk_content": "const signed = storage.sign({});"}
    assert "jwt" not in chunk_evidence_tags(raw)
    assert "jwt_sign" in chunk_evidence_tags({**raw, "source_imports": (),
           "chunk_content": "const jwt = require('jsonwebtoken'); jwt.sign({});"})


def test_named_function_shadowing_and_constructor_field_writes():
    source = """import {JwtService} from '@nestjs/jwt';
import jwt from 'jsonwebtoken';
const worker = function jwt() { return jwt.verify('x'); };
class Using {
  constructor(tokens: JwtService) { this.tokens = tokens; }
  sign() { return this.tokens.sign({}); }
}
class Replaced {
  constructor(private tokens: JwtService) {}
  change(other: Store) { this.tokens = other; }
  sign() { return this.tokens.sign({}); }
}"""
    found = [(start[0] + 1, tags[-1]) for start, _, tags in file_jwt_evidence(PATH, source)]
    assert found == [(6, "nest_jwt_sign")]


def test_passport_jwt_strategy_configuration_requires_both_bound_imports():
    source = """import { PassportStrategy as Using } from '@nestjs/passport';
import { Strategy as Tokens } from 'passport-jwt';
import { Strategy as Basic } from 'passport-local';
class Auth extends Using(Tokens) {}
class Login extends Using(Basic) {}
"""
    found = [(start[0] + 1, tags) for start, _, tags in file_jwt_evidence(PATH, source)]
    assert found == [(4, ("jwt", "nestjs", "jwt_config", "nest_jwt_config"))]


def test_explicit_injection_token_overrides_annotation():
    source = """import {JwtService} from '@nestjs/jwt';
import {Inject as Use} from '@nestjs/common';
class Auth {
  constructor(@Use(JwtService) private jwt: unknown, @Use('storage') private ambiguous: JwtService) {}
  sign() { return this.jwt.sign({}); }
  other() { return this.ambiguous.verify('x'); }
}"""
    assert [(start[0] + 1, tags[-1]) for start, _, tags in file_jwt_evidence(PATH, source)] == [(5, "nest_jwt_sign")]


def test_multibyte_same_line_neighbour_is_not_jwt_evidence():
    line = "  label() {return 'éthis.tokens.sign(';} real() {return this.tokens.sign({});}"
    source = "\n".join(["import {JwtService} from '@nestjs/jwt';", "class Auth {",
                        "  constructor(private readonly tokens: JwtService) {}", line, "}"])
    chunks = enterprise_chunks(PATH, source, "typescript")
    assert {c["method_name"] for c in chunks if "jwt" in chunk_evidence_tags(c)} == {"real"}


def test_index_marks_only_chunks_containing_nest_token_operations(monkeypatch):
    db = MagicMock()
    db.lock_snapshot.return_value = ("repo", None)
    db.indexed_paths.return_value = set()
    monkeypatch.setattr(indexing, "postgres", db)
    monkeypatch.setattr(indexing, "fetch_repo_files", lambda *a, **kw: [{"file_path": PATH, "content": SOURCE,
                                                                      "language": "typescript"}])
    batches = []
    monkeypatch.setattr(indexing.ollama, "embedding_fingerprint", lambda: "test-model")
    def capture(cur, repo, chunks, fingerprint):
        batches.extend(chunks)
        return len(chunks)
    monkeypatch.setattr(indexing, "_embed_and_store", capture)
    indexing.index_snapshot(object(), "owner", "repo", "a"*40, "https://github.com/owner/repo", enterprise=True)
    assert {c["method_name"] for c in batches if "jwt" in chunk_evidence_tags(c)} == {"login", "verify"}
