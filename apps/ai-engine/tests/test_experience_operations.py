import os
from unittest.mock import MagicMock

import pytest

from engine.application.interview import experience as bank
from engine.application.interview import seed_experience as seed


@pytest.mark.parametrize("source,expected", [
    ('@GetMapping("/all") public Response<List<Job>> list() {}', "http_get_list"),
    ('@GetMapping("/{id}") Job one(@PathVariable Long id) {}', "http_get_detail"),
    ("@GetMapping public Page<Job> list(Pageable page) {}", "http_get_page"),
    ("@GetMapping public void delete(Long id) {}", "http_get_delete"),
    ("@PostMapping public Object updateForm() { service.create(); }", "http_post_update"),
    ("@RequestMapping(method=RequestMethod.POST) public void delete(Long id) {}", "http_post_delete"),
    ("@Post() @Endpoint({summary: 'x'}) async createItem(@Body() dto: Item) {}", "http_post_create"),
    ("@Get(':id') async findOne(@Param() id: number) {}", "http_get_detail"),
    ("@Get() async list(): Promise<Item[]> {}", "http_get_list"),
    ("@Post() @UseInterceptors(FileInterceptor('file')) upload() {}", "http_post_file"),
    ("@Put() put() {}", "http_put"),
    ("@Delete() remove() {}", "http_delete"),
    ("@Patch() modify() {}", "http_patch"),
    ("// @PostMapping\n@GetMapping String view() { return \"@DeleteMapping\"; }","http_get"),
    ("@PostMapping void create() {} @GetMapping Object find() {}", "unknown"),
    ("@Bean ApplicationRunner init() {}", "startup"),
    ("public Mono<Data> load() {return webClient.get().retrieve();}", "http_client"),
    ("public List<Job> findJobs() {var q = builder.createQuery();}", "read"),
    ("public void save(Job job) {store.save(job);}", "save"),
    ("public JobDTO toDto(Job job) {return job.getValue();}", "map"),
    ("public void process() {}", "unknown"),
    ("private void clearUserCaches(User user) {}", "cache_invalidate"),
])
def test_operation(source,expected):
    assert bank.operation_for({"code":source}) == expected


def test_questions_are_frozen_and_separate_from_student_learning():
    assert 150 <= len(bank.CATALOG) <= 300
    probes = {(repo,path,method) for repo,path,method,_ in seed.PROBES}
    for pattern, row in bank.CATALOG.items():
        assert seed.passes(row["checks"])
        assert ((row["repo"],row["sha"]),row["path"],row["method"]) not in probes
        assert not bank.compatible(row["tag"],pattern)
        assert bank.question_for(row["tag"],row["stack"],row["operation"],pattern)==row["question"]
        assert bank.question_for(row["tag"],row["stack"],"unknown",pattern) is None


def test_metadata_delete_does_not_imply_removing_files():
    question="Khi xóa một tệp tin, bạn kiểm tra điều gì?"
    assert not bank.fits_source(question,dict(code="@Delete() deleteAssetMetadata() {}"))
    assert not bank.fits_source(question,dict(code="@Delete() deleteItem() {}"))
    assert bank.fits_source(question,dict(code="@Delete() deleteFile() {}"))


def test_mismatch_cannot_inject_model_prose():
    cur = MagicMock()
    cur.fetchall.return_value = [("a","arbitrary question","node-nest","http_get_list",1)]
    assert bank.retrieve(cur,"s",[dict(name="NestJS",refs=["a"])],
                         {"a":dict(file="a.ts",code="@Get() list() {}")}) == []


@pytest.mark.skipif(not os.getenv("EVI_TEST_DB"),reason="QA PostgreSQL only")
def test_exact_operation_before_ranking_and_per_anchor():
    import psycopg
    with psycopg.connect(os.environ["DATABASE_URL"]) as db,db.cursor() as cur:
        cur.execute("CREATE TEMP TABLE evi_examples (LIKE public.evi_examples INCLUDING ALL) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE interview_sources(session_id text, source_key text,chunk_id int,repo_id int) ON COMMIT DROP")
        cur.execute("CREATE TEMP TABLE code_chunks(id int,repo_id int,embedding vector(1024)) ON COMMIT DROP")
        def vector(s):
            return str([s,(1-s*s)**.5]+[0]*1022)
        cur.execute("INSERT INTO pg_temp.code_chunks VALUES(1,1,%s::vector),(2,1,%s::vector)",(vector(1),vector(-1)))
        cur.execute("INSERT INTO pg_temp.interview_sources VALUES ('s','a',1,1),('s','b',2,1)")
        for idx,(op,p,score) in enumerate([
                ("http_post_create","validation",1),("http_delete","retry",.99),
                ("http_get_detail","failure",.98),("http_get_list","boundary",.75),
                ("http_get_list","tradeoff",.69),("http_patch","test",-1)]):
            cur.execute("""INSERT INTO pg_temp.evi_examples
                (id,skill,question,skill_tag,stack,pattern_id,operation,embedding,approved,quality_score)
                VALUES(%s,'NestJS','discard','nestjs','node-nest',%s,%s,%s::vector,true,5)""",
                (idx,p,op,vector(score)))
        sources={"a":dict(file="x.ts",code="@Get() list() {}"),
                 "b":dict(file="x.ts",code="@Patch() update() {}")}
        result=bank.retrieve(cur,"s",[dict(name="NestJS",refs=["a","b"])],sources)
        assert [(x["source_key"],x["question"]) for x in result]==[
            ("b",bank.PATTERNS["test"]),("a",bank.PATTERNS["boundary"])]
