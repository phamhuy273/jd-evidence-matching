import pytest

from engine.application.evidence.evidence_signals import chunk_evidence_tags
from engine.chunking.core.enterprise import enterprise_chunks


def hits(source, criterion, path="src/catalog.ts"):
    return [part["chunk_content"] for part in enterprise_chunks(path, source, "typescript")
            if criterion in chunk_evidence_tags(part)]


@pytest.mark.parametrize(("binding", "hint", "receiver"), [
    ("{ HttpService }", "HttpService", "this.http"),
    ("{ HttpService as Client }", "Client", "this.http"),
    ("* as clients", "clients.HttpService", "this.http.axiosRef"),
])
def test_call_from_imported_nest_http_service(binding, hint, receiver):
    source = f"""import {binding} from '@nestjs/axios';
export class Catalog {{
  constructor(private readonly http: {hint}) {{}}
  load() {{ return {receiver}.get('/books'); }}
  label() {{ return '{receiver}.get('; }}
}}"""
    result = hits(source, "rest_client")
    assert result and all("load()" in snippet and ".get('/books')" in snippet for snippet in result)
    assert not hits(source, "rest_client", path="src/catalog.spec.ts")


@pytest.mark.parametrize(("binding", "receiver", "options"), [
    ("{ TypeOrmModule }", "TypeOrmModule", "forRoot({ type: 'postgres' })"),
    ("{ TypeOrmModule as Db }", "Db", "forRoot({ ...defaults, 'type': 'postgres' } as const)"),
    ("* as orm", "orm.TypeOrmModule", "forRootAsync({ useFactory: async () => ({ type: 'postgres' }) })"),
])
def test_explicit_postgres_driver_in_nest_typeorm(binding, receiver, options):
    source = f"""import {binding} from '@nestjs/typeorm';
export function register() {{
  return {receiver}.{options};
}}"""
    result = hits(source, "postgresql")
    assert result and all(receiver + ".forRoot" in snippet and "'postgres'" in snippet for snippet in result)


@pytest.mark.parametrize("options", [
    "forRoot({ type: 'mysql' })",
    "forRoot({ type: 'postgres', ...overrides })",
    "forRoot({ type: 'postgres', type: 'sqlite' })",
    "forRoot({ type: 'postgres', [driverKey]: engine })",
    "forRoot({ type: process.env.DRIVER })",
    "forRoot({ extra: { type: 'postgres' } })",
    "forRootAsync({ useFactory: () => condition ? {type: 'postgres'} : {type: 'mysql'} })",
    "forFeature([{ type: 'postgres' }])",
])
def test_missing_or_ambiguous_driver_does_not_count(options):
    source = f"import {{ TypeOrmModule }} from '@nestjs/typeorm';\nexport const db = TypeOrmModule.{options};"
    assert not hits(source, "postgresql")


def test_wrong_packages_and_strings_do_not_count():
    source = """import { HttpService } from './local-client';
import { TypeOrmModule } from './fake-orm';
import { Injectable } from '@nestjs/common';
@Injectable()
class Catalog {
  constructor(private readonly http: HttpService) {}
  load() { return this.http.get('/books'); }
  db() { return TypeOrmModule.forRoot({type: 'postgres'}); }
  example() { return "this.http.get('/books')"; }
}"""
    assert not hits(source, "rest_client")
    assert not hits(source, "postgresql")


def test_local_parameter_shadows_imported_typeorm_module():
    source = """import { TypeOrmModule as Db } from '@nestjs/typeorm';
export function register(Db: Registry) { return Db.forRoot({ type: 'postgres' }); }"""
    assert not hits(source, "postgresql")


def test_multiline_typeorm_for_root_async_allows_single_unconditional_return_only():
    valid = """import { TypeOrmModule } from '@nestjs/typeorm';
import { ConfigService } from '@nestjs/config';
export const db = TypeOrmModule.forRootAsync({
  inject: [ConfigService],
  useFactory: (config: ConfigService) => {
    const url = config.get<string>('DATABASE_URL');
    const clean = (v: string) => { return v.trim(); };
    return {
      type: 'postgres',
      url: clean(url),
      autoLoadEntities: true,
    };
  },
});"""
    assert hits(valid, "postgresql")
    assert hits(valid, "role_postgresql_connection")

    conditional_early = """import { TypeOrmModule } from '@nestjs/typeorm';
export const db = TypeOrmModule.forRootAsync({
  useFactory: (config: any) => {
    if (config.get('USE_MYSQL')) { return { type: 'mysql' }; }
    return { type: 'postgres' };
  },
});"""
    assert not hits(conditional_early, "postgresql")
    assert not hits(conditional_early, "mysql")

    nested_only = """import { TypeOrmModule } from '@nestjs/typeorm';
export const db = TypeOrmModule.forRootAsync({
  useFactory: (flag: boolean) => {
    if (flag) { return { type: 'postgres' }; }
  },
});"""
    assert not hits(nested_only, "postgresql")

    spread_override = """import { TypeOrmModule } from '@nestjs/typeorm';
export const db = TypeOrmModule.forRootAsync({
  useFactory: (extra: any) => {
    const base = { host: 'localhost' };
    return { type: 'postgres', ...extra, ...base };
  },
});"""
    assert not hits(spread_override, "postgresql")


def test_nest_config_module_and_passport_strategy_integrations():
    config_src = """import { ConfigModule } from '@nestjs/config';
export const configSetup = ConfigModule.forRoot({ isGlobal: true });"""
    assert hits(config_src, "nestjs")
    assert hits(config_src, "role_nest_configuration")
    assert not hits(config_src, "role_nest_configuration", path="src/config.spec.ts")
    assert not hits(config_src.replace("@nestjs/config", "./fake-config"), "nestjs")

    passport_src = """import { PassportStrategy, AuthGuard } from '@nestjs/passport';
export class JwtAuthGuard extends AuthGuard('jwt') {}
export class JwtStrategy extends PassportStrategy(Strategy) {
  async validate(payload: any) {
    if (!payload.sub) { throw new Error('unauthorized'); }
    return this.usersService.findById(payload.sub);
  }
  noop() { return true; }
}"""
    assert hits(passport_src, "nestjs")
    service_hits = hits(passport_src, "impl_nest_service")
    assert len(service_hits) == 1 and "validate(" in service_hits[0]
    assert not hits(passport_src, "jwt")
    assert not hits(passport_src, "rest_server")
    assert not hits(passport_src.replace("@nestjs/passport", "./fake-passport"), "nestjs")
    assert not hits(passport_src.replace("@nestjs/passport", "./fake-passport"), "impl_nest_service")

