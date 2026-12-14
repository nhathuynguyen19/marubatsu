import pathlib, re, subprocess, json
ROOT=pathlib.Path(__file__).resolve().parents[1]
def test_den_han_fsrs_thong_nhat():
    s=(ROOT/'frontend/src/content/study/index.html').read_text()
    for name in ['statsEntryDue','statsBucket']:
        assert f'function {name}' in s
    layout=(ROOT/'frontend/assets/layout.js').read_text()
    due_js=re.search(r'function dueIntervalDays.*?window\.MarubatsuDue = \{.*?\};',layout,re.S).group(0)
    js='global.window=global;\n'+due_js+'\n'+re.search(r'function statsEntryDue.*?function statsCountsForWords',s,re.S).group(0).rsplit('function statsCountsForWords',1)[0]
    code=js+"""
const now=Date.now(), d=n=>new Date(now-n*86400000).toISOString();
const E=(m,ago,S=5,extra={})=>({mastery_level:m,last_marked_at:d(ago),stability:S,...extra});
const cases={knownDue:E('known',10),knownNot:E('known',1),halfDue:E('half',10),halfNot:E('half',1),unknownDue:E('unknown',10),unknownNot:E('unknown',1),forgottenDue:E('forgotten',10),customDue:E('half',10,5,{custom_word_id:'c1'}),noDate:{mastery_level:'unknown'}};
console.log(JSON.stringify(Object.fromEntries(Object.entries(cases).map(([k,v])=>[k,statsBucket(v)]))));
"""
    out=json.loads(subprocess.check_output(['node','-e',code],text=True))
    assert out=={'knownDue':'due','knownNot':'known','halfDue':'due','halfNot':'half','unknownDue':'due','unknownNot':'waiting','forgottenDue':'due','customDue':'due','noDate':'due'}
    # filter predicate same statsEntryDue; global includes custom; 4th segment present
    assert 'if (f === "due") return statsEntryDue(e);' in s
    assert 'k.charAt(0) === "c"' in s and 'lessonBarWaiting' in s and 'totalBarWaiting' in s
    assert 'statsCustomExtraTotal' in s and 'window.MarubatsuDue.entryDue(e)' in s
if __name__=='__main__': test_den_han_fsrs_thong_nhat(); print('PASS')
