"""New bounded research consumers, independent of upstream callers and A2 tests.
These are not C1 tasks, deployed business use, or admission authority.
"""
import importlib
import json
import sys

NAMES = ['strip_syntax','normalize_from_import_string','bound','wrap','absolute_url',
         'prepend_www','is_insecure_scheme','update_scheme','url_equal','url_concat','diff_day','get_q_date']
functions = {name:getattr(importlib.import_module(name),name) for name in NAMES}


def import_inventory(lines, providers):
    return [{'preview':providers['normalize_from_import_string'](line),
             'search':providers['strip_syntax'](line)} for line in lines]


def instrument_panel(samples, providers):
    return [{'command':providers['bound'](demand,-100,100),
             'bearing':providers['wrap'](angle,0,360)} for demand,angle in samples]


def period_report(year, start, quarters, providers):
    rows=[]
    for quarter in quarters:
        end=providers['get_q_date'](year,quarter)
        rows.append({'end':end,'days_from_start':providers['diff_day'](start,end)})
    return rows


def media_links(base, path, providers):
    resolved=providers['absolute_url'](base,path)
    secure=providers['update_scheme']('https://policy.example',resolved,True)
    return {'resolved':resolved,'display':providers['prepend_www'](secure),
            'downgrade_warning':providers['is_insecure_scheme']('https','http'),
            'segment':providers['url_concat'](secure,'segment.ts'),
            'same_asset':providers['url_equal'](secure,secure+'#preview',False,False,False,False,False,True)}


def evaluate(p):
    actual = {
        'imports':import_inventory(['from  ledger import amount, tax','from  reports import total'],p),
        'panel':instrument_panel([(-150,-450),(50,450),(500,360)],p),
        'periods':period_report(2024,'2024-01-01',[1,2,3,4],p),
        'media':media_links('http://cdn.example/catalog/index','../media',p)}
    expected = {
        'imports':[{'preview':'from ledger import amount, tax','search':'ledger amount tax'},
                   {'preview':'from reports import total','search':'reports total'}],
        'panel':[{'command':-100,'bearing':270},{'command':50,'bearing':90},{'command':100,'bearing':360}],
        'periods':[{'end':'2024-03-31','days_from_start':90},{'end':'2024-06-30','days_from_start':181},
                   {'end':'2024-09-30','days_from_start':273},{'end':'2024-12-31','days_from_start':365}],
        'media':{'resolved':'http://cdn.example/media','display':'https://www.cdn.example/media',
                 'downgrade_warning':True,'segment':'https://cdn.example/media/segment.ts','same_asset':True}}
    return actual == expected, actual


if __name__=='__main__':
    ok,actual=evaluate(functions)
    mutations=[]
    for name in NAMES:
        changed=dict(functions)
        changed[name]=lambda *a,**k: None
        try:
            survived,_=evaluate(changed)
        except Exception:
            survived=False
        mutations.append({'symbol':name,'mutation':'replace candidate with constant None','detected':not survived})
    passed=ok and all(m['detected'] for m in mutations)
    print(json.dumps({'status':'PASS' if passed else 'FAIL','actual':actual,'mutations':mutations,
        'consumer_count':4,'candidate_count':len(NAMES),'environment':sys.version.split()[0],
        'scope':'new self-authored bounded research reuse, not deployed external business evidence'}))
    raise SystemExit(not passed)
