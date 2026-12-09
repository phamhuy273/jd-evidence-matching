import pytest

from engine.chunking.core.enterprise import enterprise_chunks
from engine.chunking.core.tree_sitter_loader import ast_loader


def tagged(source, tag="rest_server", path="src/catalog.ts", language="typescript"):
    return [c for c in enterprise_chunks(path, source, language) if tag in c["nest_tags"]]


@pytest.mark.parametrize("language", ["javascript", "jsx", "typescript", "tsx"])
def test_namespace_and_aliased_http_decorators_share_exact_pinned_method(language):
    # Same-line declarations and a multibyte prefix distinguish byte offsets from string offsets.
    source = (
        "import { Controller as C } from '@nestjs/common';\n"
        "import * as http from '@nestjs/common';\n"
        "@C() export class Catalog { /* Vé */ @http.Get() one(){return 'é';} two(){}\n"
        " @http.RequestMapping({path: 'more'})\n"
        " three() {\n  return 3;\n }\n}"
    )
    matches = tagged(source, language=language)
    assert [c["method_name"] for c in matches] == ["one", "three"]
    rows = source.encode().splitlines(keepends=True)
    for c in matches:
        first = sum(map(len, rows[:c["start_line"] - 1])) + c["start_column"]
        last = sum(map(len, rows[:c["end_line"] - 1])) + c["end_column"]
        assert source.encode()[first:last].decode() == c["chunk_content"]
        assert c["chunk_content"].startswith("@http.") and c["chunk_content"].endswith("}")


@pytest.mark.parametrize("verb", ["Get", "Put", "Post", "Delete", "Patch", "Head", "Options", "All", "RequestMapping",
                                  "QueryMethod", "Search", "Propfind", "Proppatch", "Mkcol", "Copy", "Move", "Lock", "Unlock"])
def test_http_method_implementations(verb):
    source = (f"import {{Controller,{verb} as Route}} from '@nestjs/common';\n"
              "@Controller() export class Api {\n @Route()\n async handle() { return 1; }\n}")
    assert [c["method_name"] for c in tagged(source)] == ["handle"]


def test_commonjs_imports_and_sse_or_query_do_not_become_rest_implementations():
    source = """const api = require('@nestjs/common');
const { Get: Read, Query } = require('@nestjs/common');
@api.Controller() class Routes {
 @Read() fetch(@Query() query) { return query; }
 @api.Sse() events() { return interval(1000); }
}
"""
    assert [c["method_name"] for c in tagged(source)] == ["fetch"]
    assert "events" in [c["method_name"] for c in tagged(source, "nestjs")]


def test_valid_framework_roles_and_false_http_markers():
    source = """import { Controller, Module, Injectable, Get as ValidGet } from '@nestjs/common';
import { Get } from './my-annotations';
import { MessagePattern } from '@nestjs/microservices';
import { NestFactory as Bootstrap } from '@nestjs/core';
@Module({}) class App {}
@Injectable() class Worker { @ValidGet() nope() {} }
@Controller() class Events {
 @MessagePattern('queue') receive() { return 'hello'; }
 @Get() custom() { return '@Get()'; }
 @ValidGet() static staticHandler() {}
}
export async function start(){ return Bootstrap.create(App); }
function documentation(){ return "NestFactory.create(App)"; }
function local(Bootstrap) { return Bootstrap.create(App); }
"""
    assert tagged(source) == []
    assert {c["method_name"] or c["class_name"] for c in tagged(source, "nestjs")} == {
        "App", "Worker", "Events", "receive", "start",
    }


@pytest.mark.parametrize("path", ["src/jobs.spec.ts", "backend/e2e/jobs.controller.ts"])
def test_test_controllers_do_not_supply_production_routes(path):
    source = "import { Controller, Get } from '@nestjs/common';\n@Controller() class C { @Get() read(){} }"
    assert tagged(source, path=path) == []


def test_large_handler_only_first_window_contains_endpoint_witness():
    source = (
        "import {Controller, Get} from '@nestjs/common';\n@Controller() class C {\n @Get() read() {\n"
        + "  record(item);\n" * 145 + " }\n}\n"
    )
    windows = [c for c in enterprise_chunks("src/controller.ts", source, "typescript") if c["method_name"] == "read"]
    assert len(windows) > 1
    assert ["rest_server" in c["nest_tags"] for c in windows] == [True] + [False] * (len(windows) - 1)


def test_legacy_ts_method_still_starts_at_signature():
    source = "import {Controller,Get} from '@nestjs/common';\n@Controller() class C {\n @Get()\n read(){}\n}"
    (method,) = ast_loader.parse_and_chunk("src/c.ts", source, "typescript")
    assert method["chunk_type"] == "AST_METHOD" and method["chunk_content"] == "read(){}"


def test_injectable_service_workflows_and_trivial_method_exclusions():
    source = """import { Injectable, NotFoundException } from '@nestjs/common';
@Injectable()
export class OrdersService {
  constructor(private readonly repo: OrdersRepo, private readonly billing: BillingService) {}
  async createOrder(dto: CreateOrderDto) {
    const order = await this.repo.create(dto);
    await this.billing.charge(order.id);
    return order;
  }
  async findOne(id: string) {
    return this.repo.findOne(id);
  }
  validate(id: string) {
    if (!id) {
      throw new NotFoundException();
    }
    return this.repo.exists(id);
  }
  getLabel() { return this.label; }
  echo(v: string) { return v; }
  logOnly(msg: string) { this.logger.log(msg); }
  empty() {}
  static helper() { return other.run(); }
}"""
    service_methods = [c["method_name"] for c in tagged(source, "impl_nest_service", path="src/orders.service.ts")]
    assert service_methods == ["createOrder", "findOne", "validate"]
    assert tagged(source, "rest_server", path="src/orders.service.ts") == []
    assert tagged(source, "impl_http_handler", path="src/orders.service.ts") == []
    assert tagged(source, "impl_nest_handler", path="src/orders.service.ts") == []
    for excluded_path in ("src/orders.service.spec.ts", "src/fixtures/orders.service.ts", "src/orders.dto.ts"):
        assert tagged(source, "impl_nest_service", path=excluded_path) == []
    fake = source.replace("@nestjs/common", "./local-di")
    assert tagged(fake, "impl_nest_service", path="src/orders.service.ts") == []
    assert tagged(fake, "nestjs", path="src/orders.service.ts") == []


def test_non_http_handlers_pipeline_hooks_module_config_and_abstract_class():
    source = """import { Module, Injectable, Catch, CanActivate, PipeTransform, NestInterceptor, ExceptionFilter, NestMiddleware } from '@nestjs/common';
import { WebSocketGateway, SubscribeMessage } from '@nestjs/websockets';
import { MessagePattern, EventPattern } from '@nestjs/microservices';
import { Resolver, Query, Mutation } from '@nestjs/graphql';
import { Cron } from '@nestjs/schedule';
@Module({ imports: [UsersModule], providers: [OrdersService] })
export class AppModule {}
@Module({})
export class EmptyModule {}
@WebSocketGateway()
export class ChatGateway {
  @SubscribeMessage('chat')
  handleChat(client: any, payload: any) { return this.chatService.broadcast(payload); }
  @SubscribeMessage('ping')
  ping() { return 'pong'; }
}
@Resolver(() => User)
export class UserResolver {
  @Query(() => [User])
  users() { return this.userService.findAll(); }
  @Mutation(() => User)
  createUser(input: any) { return this.userService.create(input); }
}
@Injectable()
export class Workers {
  @MessagePattern('orders.created')
  onOrder(data: any) { return this.orderService.process(data); }
  @EventPattern('audit')
  onAudit(data: any) { this.auditService.record(data); }
  @Cron('0 * * * *')
  cleanup() { return this.tokenService.purgeExpired(); }
}
@Injectable()
export class JwtGuard implements CanActivate {
  canActivate(ctx: any) { return this.authService.verify(ctx.switchToHttp().getRequest()); }
}
export class TrimPipe implements PipeTransform<string, string> {
  transform(value: string) { if (!value) throw new Error('empty'); return value.trim(); }
}
@Catch()
export class AllErrorsFilter implements ExceptionFilter {
  catch(ex: any, host: any) { host.switchToHttp().getResponse().status(500).json(ex); }
}
export class LoggingInterceptor implements NestInterceptor {
  intercept(ctx: any, next: any) { return next.handle(); }
}
export class TraceMiddleware implements NestMiddleware {
  use(req: any, res: any, next: any) { req.traceId = makeId(); next(); }
}
@Injectable()
export abstract class BaseService {
  abstract key(): string;
  async loadAll() { return this.repo.findAll(); }
}"""
    assert tagged(source, "rest_server", path="src/app.ts") == []
    assert [c["class_name"] for c in tagged(source, "role_nest_configuration", path="src/app.ts")] == ["AppModule"]
    assert tagged(source, "role_nest_configuration", path="src/app.spec.ts") == []
    service_methods = {c["method_name"] for c in tagged(source, "impl_nest_service", path="src/app.ts")}
    assert service_methods == {
        "handleChat", "users", "createUser", "onOrder", "onAudit", "cleanup",
        "canActivate", "transform", "catch", "intercept", "use", "loadAll",
    }
    assert "ping" not in service_methods

    fake_guard = """interface CanActivate { canActivate(ctx: any): boolean; }
export class FakeGuard implements CanActivate {
  canActivate(ctx: any) { return this.auth.check(ctx); }
}"""
    assert tagged(fake_guard, "impl_nest_service", path="src/fake.ts") == []


def test_nest_top5_selection_prefers_http_handlers_for_rest_and_allows_services_for_general_backend():
    from engine.application.evidence.evidence_intent import evidence_intent
    from engine.application.evidence.evidence_selection import select_evidence
    from engine.infrastructure.purpose_query import Candidate

    sources = {"r1": ("https://github.com/org/nest-app", "a" * 40)}
    controller = Candidate("r1", "src/orders.controller.ts", 10, 14, "AST_METHOD",
                           "@Get() list() { return this.orders.list(); }", 0.62,
                           ["nestjs", "rest_server", "impl_http_handler", "impl_nest_handler"], None, False)
    service = Candidate("r1", "src/orders.service.ts", 20, 26, "AST_METHOD",
                        "async createOrder(dto) { return await this.repo.save(dto); }", 0.91,
                        ["nestjs", "impl_nest_service"], None, False)
    module_cfg = Candidate("r1", "src/app.module.ts", 1, 5, "AST_CLASS",
                           "@Module({ imports: [OrdersModule], providers: [OrdersService] }) export class AppModule {}", 0.88,
                           ["nestjs", "role_nest_configuration"], None, False)

    rest_ctx = "Build REST endpoints with NestJS."
    rest_intent = evidence_intent("NestJS", "FRAMEWORK", rest_ctx)
    assert rest_intent == "http_server"
    rest_hits, rest_level = select_evidence("NestJS", rest_intent,
                                            [service, controller, module_cfg], sources, 0.35, context=rest_ctx)
    assert rest_level == "intent_match"
    assert [h["file_path"] for h in rest_hits] == ["src/orders.controller.ts"]
    assert rest_hits[0]["evidence_role"] == "http_server"

    # A service-only NestJS worker without HTTP controllers must not claim intent_match for REST endpoints.
    rest_worker_hits, rest_worker_level = select_evidence("NestJS", rest_intent,
                                                          [service], sources, 0.35, context=rest_ctx)
    assert rest_worker_level == "technology_only"
    assert [h["file_path"] for h in rest_worker_hits] == ["src/orders.service.ts"]

    backend_ctx = "Phát triển hệ thống backend bằng NestJS."
    backend_intent = evidence_intent("NestJS", "FRAMEWORK", backend_ctx)
    assert backend_intent == "implementation"
    backend_hits, backend_level = select_evidence("NestJS", backend_intent,
                                                  [service, controller, module_cfg], sources, 0.35, context=backend_ctx)
    assert backend_level == "intent_match"
    assert [h["file_path"] for h in backend_hits] == ["src/orders.service.ts", "src/orders.controller.ts"]

    worker_hits, worker_level = select_evidence("NestJS", "implementation", [service], sources, 0.35, context=backend_ctx)
    assert worker_level == "intent_match"
    assert len(worker_hits) == 1 and worker_hits[0]["evidence_role"] == "implementation"

    cfg_ctx = "Configure modules in NestJS."
    cfg_hits, cfg_level = select_evidence("NestJS", evidence_intent("NestJS", "FRAMEWORK", cfg_ctx),
                                          [service, controller, module_cfg], sources, 0.35, context=cfg_ctx)
    assert cfg_level == "intent_match"
    assert [h["file_path"] for h in cfg_hits] == ["src/app.module.ts"]
    assert cfg_hits[0]["evidence_role"] == "configuration"

