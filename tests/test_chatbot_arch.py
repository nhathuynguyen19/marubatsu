"""Regression kien truc chatbot moi 14/12/2026: embedding 3 muc
mac dinh Nhe, tool calling + RAG du phong, du lieu ca nhan mac
dinh tat, phien/context/thinking/tool, metadata context provider,
hoi thoai loi 02:12 (hello/moi phim/the nai/dong tu 3 cot)."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCRIPT = r"""
const c = require(process.argv[1]);
const catalog = {
  courses: [{id:'c1', code:'A1-1'}],
  lessons: [{id:'l1', course_id:'c1', lesson_number:1, book_type:'katsudoo', name:'Bài 1'}],
  words: [
    {id:'w1', written_form:'映画', reading:'えいが', meaning:'phim', lesson_id:'l1'},
    {id:'w2', written_form:'雑誌', reading:'ざっし', meaning:'tạp chí', lesson_id:'l1'},
  ],
  grammar_points: [{id:'g1', title:'〜ませんか', pattern:'V-ませんか', meaning_vi:'mời/rủ',
    formula:'V bỏ ます + ませんか', usage:'mời ai đó cùng làm', lesson_id:'l1',
    examples:['いっしょに映画を見に行きませんか。']}],
  occurrences: [{word_id:'w1', lesson_id:'l1'}],
};
const foundations = [{id:'f1', topic:'Chia thể động từ', summary:'thể ない, thể ます',
  content:'Nhóm 1 đổi âm cuối sang hàng a rồi thêm ない.', example:'書く → 書かない'}];
const docs = c.buildDocs(catalog, [], foundations);
const index = c.buildIndex(docs);
const out = {};
out.defaults = c.archSettings({});
out.tiers = c.EMBED_TIERS.map(t => [t.id, c.embedText('映画 phim', t.id).length]);
out.selfCos = c.cosine(c.embedText('映画 phim', 'light'), c.embedText('映画 phim', 'light'));
let vec = c.buildVectorIndex(docs, 'light');
const docs2 = docs.concat([{id:'word:w9', type:'word', title:'本', text:'本 ほん sách', body:'本 — sách', href:'/lookup'}])
  .filter(d => d.id !== 'word:w2');
const delta = c.applyVectorDelta(vec, docs2, 'light');
out.delta = {added: delta.added, removed: delta.removed, reused: delta.reused};
out.hybrid = c.searchHybrid(index, vec, '映画 phim', 3).map(h => h.doc.id);
out.toolsOff = c.toolDefinitions({}).map(t => t.function.name);
out.toolsOn = c.toolDefinitions({personalData:true}).map(t => t.function.name);
const seen = {};
const t1 = c.executeTool('search_vocabulary', {query:'映画', limit:99},
  {index, vecIndex: vec, seen, settings:{}});
const t2 = c.executeTool('search_vocabulary', {query:'映画'},
  {index, vecIndex: vec, seen, settings:{}});
out.tool1 = t1.items; out.tool2 = t2.items;
out.personalOff = c.executeTool('search_personal', {query:'映画'},
  {personalDocs: c.personalDocs({customWords:[{id:'x', written_form:'映画', meaning:'phim của tôi', email:'a@b.c'}]}), settings:{}});
const pDocs = c.personalDocs({
  customWords:[{id:'x', written_form:'映画', reading:'えいが', meaning:'phim của tôi', email:'a@b.c', name:'Ai'}],
  progress:[{word_id:'w1', written_form:'映画', mastery:'known', reps:3}],
  currentLesson:{label:'A1-1 Bài 1', position:'từ 5'}});
out.personalDocs = pDocs;
out.personalOn = c.executeTool('search_personal', {query:'映画'},
  {personalDocs: pDocs, settings:{personalData:true}});
out.metaOpenRouter = c.parseContextMetadata(
  {data:{endpoints:[{context_length:128000},{context_length:64000}]}}, 'm');
out.metaModels = c.parseContextMetadata(
  {data:[{id:'m', top_provider:{context_length:32000}}]}, 'm');
out.metaUrl = c.metadataRequest({provider:'openrouter', baseUrl:'https://openrouter.ai/api/v1', model:'a/b', apiKey:'k'}).url;
out.known = c.knownModelContext('gpt-4o-mini');
out.usage = c.contextUsage([{content:'x'.repeat(3000)}], 2000);
out.shouldSum = c.shouldSummarize({pct:85}, {});
let sess = c.newSession(1000);
for (let i=0;i<10;i++) sess.messages.push({role: i%2?'assistant':'user', content:'tin '+i});
out.titleBefore = c.sessionTitle(sess);
c.summarizeSession(sess, 4);
out.summary = {len: sess.messages.length, has: sess.summary.includes('tin 0')};
const req = c.archProviderRequest(
  {provider:'openrouter', baseUrl:'https://x/v1', model:'m', apiKey:'k'},
  sess, 'hello', {});
out.archReq = JSON.parse(req.options.body);
const reqNoTools = c.archProviderRequest(
  {baseUrl:'https://x/v1', model:'m', apiKey:'k', supportsTools:false}, sess, 'hi', {});
out.noTools = !('tools' in JSON.parse(reqNoTools.options.body));
out.toolCalls = c.parseToolCalls({choices:[{message:{tool_calls:[
  {id:'1', function:{name:'search_grammar', arguments:'{"query":"ませんか","limit":2}'}}]}}]});
out.thinking = c.parseThinking({choices:[{message:{reasoning_content:'đang nghĩ'}}]});
// Hoi thoai loi 02:12: truy xuat dung muc cho tung cau
out.invite = c.searchHybrid(index, vec, 'cách mời người khác đi xem phim', 4).map(h=>h.doc.id);
out.nai = c.searchHybrid(index, vec, 'thể nai', 4).map(h=>h.doc.id);
console.log(JSON.stringify(out));
"""


def run():
    proc = subprocess.run(
        ["node", "-e", SCRIPT, str(ROOT / "frontend/assets/chatbot.js")],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_embedding_tiers_default_light_and_delta():
    r = run()
    assert r["defaults"]["embedTier"] == "light"
    assert r["defaults"]["personalData"] is False
    assert r["defaults"]["toolRounds"] == 6
    assert r["defaults"]["toolLimitMax"] == 4
    assert r["defaults"]["summaryThreshold"] == 80
    assert r["tiers"] == [["light", 64], ["balanced", 128], ["accurate", 256]]
    assert r["selfCos"] > 0.99
    assert r["delta"]["added"] == 1 and r["delta"]["removed"] == 1
    assert r["delta"]["reused"] >= 3  # khong dung lai toan bo
    assert "word:w1" in r["hybrid"]


def test_tool_calling_and_personal_default_off():
    r = run()
    assert "search_personal" not in r["toolsOff"]
    assert "search_personal" in r["toolsOn"]
    assert r["tool1"] and r["tool1"][0]["source_id"] == "word:w1"
    assert r["tool1"][0]["already_in_context"] is False
    # v12: muc da co trong phien bi loai han, bu muc moi du top_k.
    assert all(i["source_id"] != "word:w1" for i in r["tool2"])
    assert all(i["already_in_context"] is False for i in r["tool2"])
    assert all("content" in i for i in r["tool2"])
    assert r["personalOff"]["error"] == "personal_data_disabled"
    blob = json.dumps(r["personalDocs"], ensure_ascii=False)
    assert "a@b.c" not in blob  # khong email/ten/key vao context
    assert r["personalOn"]["items"]
    assert r["toolCalls"][0]["name"] == "search_grammar"
    assert r["toolCalls"][0]["args"]["limit"] == 2
    assert r["thinking"] == "đang nghĩ"
    assert r["archReq"]["tools"] and r["archReq"]["tool_choice"] == "auto"
    assert r["noTools"] is True  # RAG tu dong du phong


def test_context_metadata_session_summary():
    r = run()
    assert r["metaOpenRouter"] == 64000
    assert r["metaModels"] == 32000
    assert r["metaUrl"].endswith("/models/a/b/endpoints")
    assert r["known"] == 128000
    assert r["usage"]["label"].endswith("k/2k")
    assert r["shouldSum"] is True
    assert r["summary"]["len"] == 4 and r["summary"]["has"] is True


def test_conversation_0212_retrieval():
    r = run()
    assert any(i.startswith("grammar:") or i == "word:w1" for i in r["invite"])
    assert "foundation:f1" in r["nai"]
